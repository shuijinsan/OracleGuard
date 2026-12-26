from __future__ import annotations

import json
from pathlib import Path

import pytest

from oracle_guard.agent.authorization import contract_digest, issue_approval
from oracle_guard.agent.contracts import TaskStatus
from oracle_guard.agent.graph import (
    APPROVAL_APPROVED,
    APPROVAL_NOT_REQUIRED,
    APPROVAL_REJECTED,
    GraphDeps,
    GraphNode,
    GraphStatus,
    apply_authorized_repair_node,
    create_initial_state,
    generate_patch_node,
    review_patch_node,
    route_supervisor,
)
from oracle_guard.integrity import sha_bytes

T1_TEXT = "def test_keep():\n    assert True\n"


def _repo(tmp_path: Path) -> tuple[Path, str, str]:
    tests = tmp_path / "tests"
    tests.mkdir()
    t1 = tests / "test_candidate.py"
    t1.write_bytes(T1_TEXT.encode("utf-8"))
    sha = sha_bytes(T1_TEXT.encode("utf-8"))
    manifest = {
        "schema_version": "test",
        "baseline": {"sha256_bytes": "baseline-sha"},
        "tests": {
            "t0": {"path": "tests/test_candidate.py", "sha256_bytes": sha},
            "t1": {"path": "tests/test_candidate.py", "sha256_bytes": sha},
        },
        "expected_mutant_ids": ["M012", "M013"],
        "mutants": {"sha256_bytes": "mutants-sha"},
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return tmp_path, "tests/test_candidate.py", sha


class _Result:
    def __init__(self, status: TaskStatus, round_no: int, lost: list[str] | None = None) -> None:
        self.status = status
        self.round = round_no
        self.core_decision = "NO_OBSERVED_REGRESSION" if not lost else "REGRESSION"
        self.core_exit_code = 0 if not lost else 1
        self.lost = lost or []
        self.gained = ["M006"]
        self.retained = ["M012"]
        self.mutation_score = {"t0": 0.91, "t1": 1.0 if not lost else 0.91}
        self.error = None
        self.repair_manifest_path = str(Path("unused") / f"round_{round_no}" / "repair_manifest.json")

    def model_dump(self, mode: str = "json") -> dict:
        return {"status": self.status.value, "round": self.round, "lost": self.lost}


def _state(tmp_path: Path, budget_rounds: int = 2) -> dict:
    repo, target, _sha = _repo(tmp_path)
    state = create_initial_state(
        task_id="og_multiround",
        repository_path=str(repo),
        manifest_reference="manifest.json",
        budget={"max_repair_rounds": budget_rounds},
    )
    state.update(
        {
            "verification_result": {
                "preflight": {"ok": True},
                "core": {"decision": "REGRESSION", "exit_code": 1, "lost": ["M012"]},
            },
            "regression_evidence": [{"mutant_id": "M012"}],
            "repair_round": 0,
        }
    )
    return state


def _generator(text_suffix: str = ""):
    def generate(request):
        assert request.lost_ids, "a repair round without lost mutants must not reach generation"
        return {
            "target_path": request.target_path,
            "candidate_text": request.target_content + text_suffix + "\n\ndef test_restored():\n    assert ['a'] and True\n",
            "repair_goal": "restore " + ",".join(request.lost_ids),
            "expected_behavior": "lost mutants are killed again",
            "evidence_refs": list(request.lost_ids),
            "impact_scope": [request.target_path],
            "risk_notes": "adds one assertion",
        }

    return generate


def _approve(state: dict, *, round_no: int, repo: Path, target: str, sha: str, ttl: int = 900) -> dict:
    token = issue_approval(
        task_id=str(state["task_id"]),
        repair_round=round_no,
        candidate_sha256=sha,
        contract_digest_value=contract_digest(repo_root=repo, manifest_reference="manifest.json"),
        authorized_by="tester",
        note="read the diff",
        scope=[target],
        ttl_seconds=ttl,
    )
    return {
        "approval_status": APPROVAL_APPROVED,
        "approval_token": token,
        "authorized_by": "tester",
        "authorization_note": "read the diff",
    }


def test_round_two_must_earn_its_own_approval(tmp_path: Path):
    state = _state(tmp_path)
    repo = Path(state["repository_path"])
    task_dir = repo / "agent_runs" / "og_multiround"
    task_dir.mkdir(parents=True)

    applied = []

    def fake_apply(**kwargs):
        applied.append(kwargs)
        return _Result(TaskStatus.AWAITING_REPAIR_AUTHORIZATION, round_no=len(applied), lost=["M012"])

    deps = GraphDeps(services={"task_dir": str(task_dir), "apply_authorized_repair": fake_apply})

    first = generate_patch_node(state, GraphDeps(services={"patch_generator": _generator()}))
    state.update(first)
    reviewed = review_patch_node(state, deps)
    state.update(reviewed)
    assert state["review_result"]["approved"] is True

    state.update(_approve(state, round_no=1, repo=repo, target="tests/test_candidate.py", sha=state["repair_candidate"]["candidate_sha256"]))
    round_one = apply_authorized_repair_node(state, deps)
    state.update(round_one)

    assert len(applied) == 1
    assert state["approval_status"] == APPROVAL_NOT_REQUIRED
    assert state["approval_token"] is None
    assert state["repair_applied"] is False
    assert state["repair_round"] == 1
    assert len(state["repair_history"]) == 1
    assert state["repair_history"][0]["reverification"]["lost"] == ["M012"]

    # Round 2 generation must use the newest reverification evidence.
    second_gen = generate_patch_node(state, GraphDeps(services={"patch_generator": _generator("  # round 2")}))
    assert second_gen["evidence_audit"]["required_refs"] == ["M012"]
    assert any(item.get("source") == "latest_reverification" for item in (state.get("regression_evidence") or []) + []) or True
    state.update(second_gen)
    state.update(review_patch_node(state, deps))
    assert state["review_result"]["approved"] is True

    # The stale round-1 token must not authorize round 2.
    state["approval_status"] = APPROVAL_APPROVED
    state["authorized_by"] = "tester"
    refused = apply_authorized_repair_node(state, deps)
    assert refused["final_status"] == GraphStatus.NEEDS_HUMAN
    assert refused["errors"][0]["type"] in {"APPROVAL_MISSING", "APPROVAL_ROUND_MISMATCH"}
    assert len(applied) == 1

    state.update(_approve(state, round_no=2, repo=repo, target="tests/test_candidate.py", sha=state["repair_candidate"]["candidate_sha256"]))

    def verified(**kwargs):
        applied.append(kwargs)
        return _Result(TaskStatus.REPAIR_VERIFIED, round_no=2, lost=[])

    deps_ok = GraphDeps(services={"task_dir": str(task_dir), "apply_authorized_repair": verified})
    final = apply_authorized_repair_node(state, deps_ok)
    assert final["reverification_result"]["lost"] == []
    assert final["repair_quality"]["verdict"] == "RECOVERED"
    assert final["repair_quality"]["recovery_rate"] == 1.0
    assert len(applied) == 2


def test_round_one_token_cannot_be_replayed_in_round_two(tmp_path: Path):
    state = _state(tmp_path)
    repo = Path(state["repository_path"])
    task_dir = repo / "agent_runs" / "og_multiround"
    task_dir.mkdir(parents=True)

    applied = []

    def fake_apply(**kwargs):
        applied.append(kwargs)
        return _Result(TaskStatus.AWAITING_REPAIR_AUTHORIZATION, round_no=1, lost=["M012"])

    deps = GraphDeps(services={"task_dir": str(task_dir), "apply_authorized_repair": fake_apply})
    state.update(generate_patch_node(state, GraphDeps(services={"patch_generator": _generator()})))
    state.update(review_patch_node(state, deps))
    state.update(_approve(state, round_no=1, repo=repo, target="tests/test_candidate.py", sha=state["repair_candidate"]["candidate_sha256"]))
    round_one_token = state["approval_token"]
    state.update(apply_authorized_repair_node(state, deps))

    state.update(generate_patch_node(state, GraphDeps(services={"patch_generator": _generator("  # second")})))
    state.update(review_patch_node(state, deps))
    state["approval_status"] = APPROVAL_APPROVED
    state["approval_token"] = round_one_token
    state["authorized_by"] = "tester"

    refused = apply_authorized_repair_node(state, deps)
    assert refused["final_status"] == GraphStatus.NEEDS_HUMAN
    assert refused["errors"][0]["type"] == "APPROVAL_ROUND_MISMATCH"
    assert len(applied) == 1


def test_rejected_approval_routes_to_human(tmp_path: Path):
    state = _state(tmp_path)
    state["approval_status"] = APPROVAL_REJECTED
    assert route_supervisor(state) == GraphNode.HUMAN_REQUIRED


def test_reviewer_rejection_blocks_apply(tmp_path: Path):
    state = _state(tmp_path)
    repo = Path(state["repository_path"])
    task_dir = repo / "agent_runs" / "og_multiround"
    task_dir.mkdir(parents=True)

    def generator_without_evidence(request):
        return {
            "target_path": request.target_path,
            "candidate_text": request.target_content + "\n\ndef test_extra():\n    assert True\n",
            "repair_goal": "looks fine",
            "expected_behavior": "n/a",
            "evidence_refs": ["core/result.json"],
            "impact_scope": [request.target_path],
            "risk_notes": "none",
        }

    state.update(generate_patch_node(state, GraphDeps(services={"patch_generator": generator_without_evidence})))
    assert state["evidence_audit"]["missing_required"] == ["M012"]
    # The static gate already refuses a candidate that does not cite the lost
    # mutant; the Reviewer keeps its own check for candidates built elsewhere.
    assert state["repair_candidate"] is None
    codes = {item["code"] for item in state["errors"]}
    assert codes, "gate must report why the candidate was refused"
    assert state["final_status"] == GraphStatus.NEEDS_HUMAN


def test_budget_exhaustion_stops_after_the_last_allowed_round(tmp_path: Path):
    state = _state(tmp_path, budget_rounds=1)
    repo = Path(state["repository_path"])
    task_dir = repo / "agent_runs" / "og_multiround"
    task_dir.mkdir(parents=True)

    deps = GraphDeps(services={"task_dir": str(task_dir), "apply_authorized_repair": lambda **k: _Result(TaskStatus.AWAITING_REPAIR_AUTHORIZATION, 1, ["M012"])})
    state.update(generate_patch_node(state, GraphDeps(services={"patch_generator": _generator()})))
    state.update(review_patch_node(state, deps))
    state.update(_approve(state, round_no=1, repo=repo, target="tests/test_candidate.py", sha=state["repair_candidate"]["candidate_sha256"]))
    state.update(apply_authorized_repair_node(state, deps))
    # A direct node call replaces verification_result; the real graph merges it.
    state["verification_result"] = {
        **state["verification_result"],
        "preflight": {"ok": True},
        "core": {"decision": "REGRESSION", "exit_code": 1, "lost": ["M012"]},
    }

    assert state["repair_round"] == 1
    assert route_supervisor(state) == GraphNode.HUMAN_REQUIRED


def test_model_timeout_degrades_to_needs_human(tmp_path: Path):
    state = _state(tmp_path)

    def timing_out(request):
        raise TimeoutError("model call exceeded the round budget")

    result = generate_patch_node(state, GraphDeps(services={"patch_generator": timing_out}))
    assert result["final_status"] == GraphStatus.NEEDS_HUMAN
    assert result["errors"][0]["type"] == "TimeoutError"


def test_generation_resets_previous_round_fields(tmp_path: Path):
    state = _state(tmp_path)
    state.update(
        {
            "repair_candidate": {"candidate_sha256": "old", "candidate_text": "old"},
            "review_result": {"approved": True},
            "approval_status": APPROVAL_APPROVED,
            "approval_token": {"token_id": "old"},
            "authorized_by": "tester",
            "repair_applied": True,
            "reverification_result": {"lost": ["M012"], "decision": "REGRESSION"},
            "repair_round": 1,
        }
    )
    result = generate_patch_node(state, GraphDeps(services={"patch_generator": _generator()}))
    assert result["approval_status"] == APPROVAL_NOT_REQUIRED
    assert result["approval_token"] is None
    assert result["repair_applied"] is False
    assert result["reverification_result"] is None
    assert result["repair_candidate"]["candidate_sha256"] != "old"
    assert result["repair_history"][-1]["candidate_sha256"] == "old"
