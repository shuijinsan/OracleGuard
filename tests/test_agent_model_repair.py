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

    payload = model_repair.run_model_repair_via_graph(
        repo_root=tmp_path,
        task_dir=task_dir,
        patch_generator=generator,
        authorized_by="tester",
        authorization_note="unit test",
        apply_service=fake_apply,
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

    payload = model_repair.run_model_repair_via_graph(
        repo_root=tmp_path,
        task_dir=task_dir,
        patch_generator=bad_generator,
        authorized_by="tester",
        apply_service=never_called,
    )

    assert payload["generated"] is False
    assert payload["approval_resumed"] is False
    assert payload["final_status"] in {"NEEDS_HUMAN", "FAILED"}


def test_proposal_is_persisted_for_the_human_to_approve(tmp_path: Path):
    task_dir = _repo(tmp_path)
    proposal = model_repair.propose_model_repair(
        repo_root=tmp_path, task_dir=task_dir, patch_generator=_FakeGenerator()
    )

    path = Path(proposal["proposal_path"])
    assert path.is_file()
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["candidate_sha256"] == proposal["candidate_sha256"]
    assert stored["repair_round"] == proposal["repair_round"]
    assert stored["contract_digest"] == proposal["contract_digest"]
    assert stored["review_approved"] is True
    assert model_repair.load_proposal(
        repo_root=tmp_path, task_dir=task_dir, repair_round=proposal["repair_round"]
    )["candidate_sha256"] == proposal["candidate_sha256"]


def test_rejected_token_does_not_consume_the_proposal(tmp_path: Path):
    """A stale/wrong approval must fail before the checkpoint is resumed."""

    from oracle_guard.agent.authorization import ApprovalError

    task_dir = _repo(tmp_path)
    proposal = model_repair.propose_model_repair(
        repo_root=tmp_path, task_dir=task_dir, patch_generator=_FakeGenerator()
    )
    token = model_repair.issue_approval_for_proposal(proposal, authorized_by="tester")
    wrong_round = dict(token, repair_round=int(token["repair_round"]) + 1)

    calls: list[dict] = []

    def fake_apply(**kwargs):
        calls.append(kwargs)
        return _FakeRepairResult(Path(task_dir))

    with pytest.raises(ApprovalError) as exc:
        model_repair.apply_approved_repair(
            repo_root=tmp_path,
            task_dir=task_dir,
            approval_token=wrong_round,
            apply_service=fake_apply,
        )
    assert exc.value.code in {"PROPOSAL_MISSING", "APPROVAL_DIGEST_MISMATCH"}
    assert calls == [], "no Core repair may run for a rejected token"

    applied = model_repair.apply_approved_repair(
        repo_root=tmp_path,
        task_dir=task_dir,
        approval_token=token,
        apply_service=fake_apply,
    )
    assert applied["final_status"] == "REPAIR_VERIFIED"
    assert len(calls) == 1


def test_tampered_token_is_refused_before_the_checkpoint(tmp_path: Path):
    from oracle_guard.agent.authorization import ApprovalError

    task_dir = _repo(tmp_path)
    proposal = model_repair.propose_model_repair(
        repo_root=tmp_path, task_dir=task_dir, patch_generator=_FakeGenerator()
    )
    token = dict(model_repair.issue_approval_for_proposal(proposal, authorized_by="tester"))
    token["scope"] = ["tests/other.py"]  # widen the approved scope after issuance

    with pytest.raises(ApprovalError) as exc:
        model_repair.apply_approved_repair(
            repo_root=tmp_path,
            task_dir=task_dir,
            approval_token=token,
            apply_service=lambda **_kwargs: (_ for _ in ()).throw(AssertionError("must not run")),
        )
    assert exc.value.code == "APPROVAL_DIGEST_MISMATCH"


def test_a_resumed_round_cannot_be_applied_twice(tmp_path: Path):
    """Re-approving the same round must not run Core a second time."""

    task_dir = _repo(tmp_path)
    proposal = model_repair.propose_model_repair(
        repo_root=tmp_path, task_dir=task_dir, patch_generator=_FakeGenerator()
    )
    calls: list[dict] = []

    def fake_apply(**kwargs):
        calls.append(kwargs)
        return _FakeRepairResult(Path(task_dir))

    first_token = model_repair.issue_approval_for_proposal(proposal, authorized_by="tester")
    first = model_repair.apply_approved_repair(
        repo_root=tmp_path, task_dir=task_dir, approval_token=first_token, apply_service=fake_apply
    )
    assert first["final_status"] == "REPAIR_VERIFIED"
    assert len(calls) == 1

    second_token = model_repair.issue_approval_for_proposal(proposal, authorized_by="tester")
    second = model_repair.apply_approved_repair(
        repo_root=tmp_path, task_dir=task_dir, approval_token=second_token, apply_service=fake_apply
    )
    assert len(calls) == 1, "the second approval must not run Core again"
    codes = {item.get("type") for item in second["errors"]}
    assert "DUPLICATE_APPLICATION" in codes or second["final_status"] == "REPAIR_VERIFIED"


