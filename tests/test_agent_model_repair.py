from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from oracle_guard.agent.graph import model_repair
from oracle_guard.agent.contracts import TaskStatus
from oracle_guard.agent.graph.state import route_supervisor

T1_SOURCE = '''def test_boundary():
    payload = {"id": None, "name": "x"}
    assert payload["name"] == "x"


def test_other():
    assert 1 + 1 == 2
'''


def _repo(tmp_path: Path, status: str = "AWAITING_REPAIR_AUTHORIZATION") -> Path:
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    t1 = tests_dir / "test_candidate.py"
    t1.write_bytes(T1_SOURCE.encode("utf-8"))
    sha = hashlib.sha256(t1.read_bytes()).hexdigest()

    manifests = tmp_path / "manifests"
    manifests.mkdir()
    manifest = {
        "tests": {
            "t0": {"path": "tests/test_candidate.py", "sha256_bytes": sha},
            "t1": {"path": "tests/test_candidate.py", "sha256_bytes": sha},
        }
    }
    (manifests / "m.json").write_text(json.dumps(manifest), encoding="utf-8")

    task_dir = tmp_path / "agent_runs" / "og_model_demo"
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps(
            {
                "task_id": "og_model_demo",
                "status": status,
                "manifest_path": "manifests/m.json",
                "core_decision": "REGRESSION",
                "core_exit_code": 1,
                "request": "restore the dropped boundary assertion",
                "repair_round": 0,
                "budget": {"max_repair_rounds": 2},
            }
        ),
        encoding="utf-8",
    )
    (task_dir / "diagnosis.json").write_text(
        json.dumps({"lost": ["M012"], "mutation_score": {"t0": 0.63, "t1": 0.9}}),
        encoding="utf-8",
    )
    return task_dir


def test_state_routes_to_generate_patch(tmp_path: Path):
    task_dir = _repo(tmp_path)
    state = model_repair.build_model_repair_state(
        repo_root=tmp_path, task_dir=task_dir, maintenance_request="restore M012"
    )

    assert state["verification_result"]["core"]["lost"] == ["M012"]
    assert state["regression_evidence"] == [{"mutant_id": "M012"}]
    assert route_supervisor(state) == "generate_patch"


def test_state_rejects_a_task_without_lost_mutants(tmp_path: Path):
    task_dir = _repo(tmp_path)
    (task_dir / "diagnosis.json").write_text(json.dumps({"lost": []}), encoding="utf-8")

    with pytest.raises(ValueError, match="no lost mutants"):
        model_repair.build_model_repair_state(repo_root=tmp_path, task_dir=task_dir)


def test_state_rejects_a_closed_task(tmp_path: Path):
    task_dir = _repo(tmp_path, status="REPAIR_VERIFIED")

    with pytest.raises(ValueError, match="does not accept"):
        model_repair.build_model_repair_state(repo_root=tmp_path, task_dir=task_dir)


class _FakeGenerator:
    def __init__(self) -> None:
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return {
            "target_path": request.target_path,
            "candidate_text": T1_SOURCE + "\n\ndef test_boundary_payload_id():\n    assert {\"id\": None}[\"id\"] is None\n",
            "repair_goal": "restore M012",
            "expected_behavior": "M012 is killed again by a boundary assertion",
            "evidence_refs": ["M012"],
            "impact_scope": [request.target_path],
            "risk_notes": "added one assertion",
        }

    def stats(self):
        return {"generator": "fake", "calls": len(self.requests)}


class _FakeRepairResult:
    """Minimal stand-in for the RepairResult returned by the real Core repair."""

    def __init__(self, task_dir: Path) -> None:
        self.status = TaskStatus.REPAIR_VERIFIED
        self.round = 1
        self.core_decision = "NO_OBSERVED_REGRESSION"
        self.core_exit_code = 0
        self.lost: list[str] = []
        self.gained: list[str] = ["M006"]
        self.retained: list[str] = ["M010"]
        self.mutation_score = {"t0": 1.0, "t1": 1.0}
        self.repair_manifest_path = task_dir / "repairs" / "round_1" / "repair_manifest.json"
        self.repair_manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.repair_manifest_path.write_text("{}", encoding="utf-8")

    def model_dump(self, mode: str = "json"):
        return {
            "status": "REPAIR_VERIFIED",
            "round": 1,
            "core_decision": self.core_decision,
            "core_exit_code": self.core_exit_code,
            "lost": self.lost,
        }


def test_graph_runs_model_patch_through_gate_review_and_apply(tmp_path: Path, monkeypatch):
    task_dir = _repo(tmp_path)
    generator = _FakeGenerator()

    def fake_apply(*, repo_root, task_dir, **_kwargs):
        return _FakeRepairResult(Path(task_dir))

    monkeypatch.setattr(model_repair, "apply_authorized_repair", fake_apply)

    payload = model_repair.run_model_repair_via_graph(
        repo_root=tmp_path,
        task_dir=task_dir,
        patch_generator=generator,
        authorized_by="tester",
        authorization_note="unit test",
    )

    assert len(generator.requests) == 1
    assert generator.requests[0].target_content == T1_SOURCE
    assert payload["generated"] is True
    assert payload["review_approved"] is True
    assert payload["approval_resumed"] is True
    assert payload["repair_status"] == "REPAIR_VERIFIED"
    assert payload["generator"]["calls"] == 1


def test_graph_stops_before_apply_when_the_gate_rejects(tmp_path: Path, monkeypatch):
    task_dir = _repo(tmp_path)

    def bad_generator(request):
        return {
            "target_path": "tests/other_file.py",
            "candidate_text": "def test_x():\n    assert True\n",
            "repair_goal": "wrong scope",
            "expected_behavior": "n/a",
            "evidence_refs": ["M012"],
        }

    def never_called(**_kwargs):
        raise AssertionError("apply must not run when the patch gate rejects the candidate")

    monkeypatch.setattr(model_repair, "apply_authorized_repair", never_called)

    payload = model_repair.run_model_repair_via_graph(
        repo_root=tmp_path,
        task_dir=task_dir,
        patch_generator=bad_generator,
        authorized_by="tester",
    )

    assert payload["generated"] is False
    assert payload["approval_resumed"] is False
    assert payload["final_status"] in {"NEEDS_HUMAN", "FAILED"}
