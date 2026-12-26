from __future__ import annotations

import json
from pathlib import Path

from oracle_guard.agent import agent_service, repair_service
from oracle_guard.agent.authorization import contract_digest, issue_approval
from oracle_guard.agent.contracts import ModelProvider, TaskStatus
from oracle_guard.agent.graph import (
    APPROVAL_APPROVED,
    APPROVAL_PENDING,
    GraphDeps,
    GraphNode,
    GraphStatus,
    apply_authorized_repair_node,
    build_agent_graph,
    create_initial_state,
    create_task_graph_runtime,
)
from oracle_guard.integrity import file_sha, sha_bytes


def _candidate(text: str = "def test_restored():\n    assert True\n") -> dict:
    return {
        "candidate_text": text,
        "candidate_sha256": sha_bytes(text.encode("utf-8")),
        "target_path": "t1_test.py",
    }


def _approved_state(tmp_path: Path, text: str | None = None) -> dict:
    candidate = _candidate(text or "def test_restored():\n    assert True\n")
    manifest = tmp_path / "manifest.json"
    if not manifest.is_file():
        manifest.write_text(
            json.dumps(
                {
                    "schema_version": "test",
                    "baseline": {"sha256_bytes": "baseline-sha"},
                    "tests": {
                        "t0": {"path": "t0.py", "sha256_bytes": "t0-sha"},
                        "t1": {"path": "t1_test.py", "sha256_bytes": "t1-sha"},
                    },
                    "expected_mutant_ids": ["M012"],
                    "mutants": {"sha256_bytes": "mutants-sha"},
                }
            ),
            encoding="utf-8",
        )
    state = create_initial_state(
        task_id="og_graph_repair",
        repository_path=str(tmp_path),
        manifest_reference="manifest.json",
    )
    token = issue_approval(
        task_id="og_graph_repair",
        repair_round=1,
        candidate_sha256=candidate["candidate_sha256"],
        contract_digest_value=contract_digest(repo_root=tmp_path, manifest_reference="manifest.json"),
        authorized_by="graph-user",
        note="approved in graph test",
        scope=["t1_test.py"],
    )
    state.update(
        {
            "repair_candidate": candidate,
            "review_result": {"approved": True},
            "approval_status": APPROVAL_APPROVED,
            "approval_token": token,
            "authorized_by": "graph-user",
            "authorization_note": "approved in graph test",
            "repair_round": 0,
            "verification_result": {
                "preflight": {"ok": True},
                "core": {"decision": "REGRESSION", "exit_code": 1, "lost": ["M012"]},
                "patch_validation": {"ok": True},
            },
            "regression_evidence": [{"mutant_id": "M012"}],
        }
    )
    return state


class _FakeRepairResult:
    status = TaskStatus.REPAIR_VERIFIED
    round = 1
    core_decision = "NO_OBSERVED_REGRESSION"
    core_exit_code = 0
    lost: list[str] = []
    gained = ["M006"]
    retained = ["M012"]
    mutation_score = {"t1": 1.0}
    error = None

    def model_dump(self, mode: str = "json") -> dict:
        return {"status": self.status.value, "round": self.round, "lost": self.lost}


def test_apply_node_requires_approval_without_calling_repair(tmp_path: Path):
    calls = []

    def fake_repair(**kwargs):
        calls.append(kwargs)
        raise AssertionError("unauthorized repair must not run")

    state = _approved_state(tmp_path)
    state["approval_status"] = APPROVAL_PENDING
    deps = GraphDeps(services={"apply_authorized_repair": fake_repair})

    result = apply_authorized_repair_node(state, deps)

    assert result["final_status"] == GraphStatus.NEEDS_HUMAN
    assert result["errors"][0]["type"] == "AuthorizationRequired"
    assert calls == []


def test_apply_node_rejects_hash_mismatch_without_repair(tmp_path: Path):
    calls = []

    def fake_repair(**kwargs):
        calls.append(kwargs)
        raise AssertionError("hash mismatch must not call repair service")

    state = _approved_state(tmp_path)
    state["repair_candidate"]["candidate_sha256"] = "wrong-hash"
    deps = GraphDeps(services={"apply_authorized_repair": fake_repair})

    result = apply_authorized_repair_node(state, deps)

    assert result["final_status"] == GraphStatus.NEEDS_HUMAN
    assert result["errors"][0]["type"] == "CandidateHashMismatch"
    assert calls == []


def test_graph_apply_node_calls_authorized_service_and_routes_to_verified(tmp_path: Path):
    calls = []

    def fake_repair(**kwargs):
        calls.append(kwargs)
        return _FakeRepairResult()

    task_dir = tmp_path / "agent_runs" / "og_graph_repair"
    task_dir.mkdir(parents=True)
    state = _approved_state(tmp_path)
    graph = build_agent_graph(
        handlers={GraphNode.APPLY_REPAIR: apply_authorized_repair_node},
        deps=GraphDeps(services={"task_dir": str(task_dir), "apply_authorized_repair": fake_repair}),
    )

    final_state = graph.invoke(state)

    assert final_state["repair_applied"] is True
    assert final_state["repair_round"] == 1
    assert final_state["final_status"] == GraphStatus.REPAIR_VERIFIED
    assert final_state["reverification_result"]["lost"] == []
    assert len(calls) == 1
    assert calls[0]["authorize"] is True
    assert calls[0]["authorized_by"] == "graph-user"
    assert Path(calls[0]["repaired_file"]).is_file()


def _prepare_real_task(tmp_path: Path, monkeypatch):
    t0 = tmp_path / "t0_test.py"
    t1 = tmp_path / "t1_test.py"
    t0.write_text("def test_t0():\n    assert True\n", encoding="utf-8")
    t1.write_text("def test_t1():\n    assert True\n", encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": "og.verify.v1",
                "function": "natural_list",
                "baseline": {"path": "baseline.py", "sha256_bytes": "baseline-hash"},
                "tests": {
                    "t0": {"path": "t0_test.py", "sha256_bytes": file_sha(t0)},
                    "t1": {"path": "t1_test.py", "sha256_bytes": file_sha(t1)},
                },
                "mutants": {"path": "mutants.json", "sha256_bytes": "mutants-hash"},
                "expected_mutant_ids": ["M012"],
            }
        ),
        encoding="utf-8",
    )

    def fake_initial_verify(**kwargs):
        run_dir = Path(kwargs["run_dir"])
        run_dir.mkdir(parents=True, exist_ok=True)
        result = {
            "decision": "REGRESSION",
            "exit_code": 1,
            "lost": ["M012"],
            "gained": [],
            "retained": [],
        }
        (run_dir / "verify_result.json").write_text(json.dumps(result), encoding="utf-8")
        return {"exit_code": 1, "result": result, "run_dir": str(run_dir)}

    def fake_repaired_verify(**kwargs):
        run_dir = Path(kwargs["run_dir"])
        run_dir.mkdir(parents=True, exist_ok=True)
        result = {
            "decision": "NO_OBSERVED_REGRESSION",
            "exit_code": 0,
            "lost": [],
            "gained": [],
            "retained": ["M012"],
        }
        (run_dir / "verify_result.json").write_text(json.dumps(result), encoding="utf-8")
        return {"exit_code": 0, "result": result, "run_dir": str(run_dir)}

    monkeypatch.setattr(agent_service, "run_oracle_verify", fake_initial_verify)
    monkeypatch.setattr(repair_service, "run_oracle_verify", fake_repaired_verify)

    task = agent_service.run_diagnosis(
        repo_root=tmp_path,
        manifest_path=manifest,
        provider=ModelProvider.DETERMINISTIC,
    )
    return task


def test_apply_node_bridges_to_real_repair_audit_and_verification(tmp_path: Path, monkeypatch):
    task = _prepare_real_task(tmp_path, monkeypatch)
    repaired_text = (
        "def test_t1():\n"
        "    assert True\n\n\n"
        "def test_m012_restored():\n"
        "    assert ['a', 'b'] and True\n"
    )
    state = _approved_state(tmp_path, repaired_text)
    state["task_id"] = task.task_id
    state["repair_round"] = 0
    # The stub state was approved for the generic task id; re-issue for this task.
    state["approval_token"] = issue_approval(
        task_id=task.task_id,
        repair_round=1,
        candidate_sha256=state["repair_candidate"]["candidate_sha256"],
        contract_digest_value=contract_digest(repo_root=tmp_path, manifest_reference="manifest.json"),
        authorized_by="graph-user",
        note="approved in graph test",
        scope=["t1_test.py"],
    )

    result = apply_authorized_repair_node(state, GraphDeps(services={}))

    assert result["repair_applied"] is True
    assert result["reverification_result"]["decision"] == "NO_OBSERVED_REGRESSION"
    assert result["reverification_result"]["lost"] == []
    round_dir = Path(task.task_dir) / "repairs" / "round_1"
    assert (round_dir / "authorization.json").is_file()
    assert (round_dir / "repair_manifest.json").is_file()
    assert (round_dir / "repair_result.json").is_file()
    assert (round_dir / "patch_candidate.json").is_file()
    assert (round_dir / "patch_review.json").is_file()
    review_audit = json.loads((round_dir / "patch_review.json").read_text(encoding="utf-8"))
    assert review_audit["approved"] is True
    authorization = json.loads((round_dir / "authorization.json").read_text(encoding="utf-8"))
    assert authorization["authorized_by"] == "graph-user"


def test_task_runtime_persists_graph_events_and_trace(tmp_path: Path):
    task_dir = tmp_path / "agent_runs" / "og_trace"
    state = create_initial_state(
        task_id="og_trace",
        repository_path=str(tmp_path),
        manifest_reference="manifest.json",
    )

    def preflight_node(state, deps):
        return {"verification_result": {"preflight": {"ok": True, "source": "test"}}}

    def verify_node(state, deps):
        return {
            "verification_result": {
                "core": {
                    "decision": "NO_OBSERVED_REGRESSION",
                    "exit_code": 0,
                    "lost": [],
                }
            }
        }

    runtime = create_task_graph_runtime(
        repo_root=tmp_path,
        task_dir=task_dir,
        handlers={
            GraphNode.PREFLIGHT: preflight_node,
            GraphNode.VERIFY: verify_node,
        },
        checkpointer="memory",
    )

    final_state = runtime.invoke(state)

    assert final_state["final_status"] == GraphStatus.COMPLETED
    events = [
        json.loads(line)
        for line in (task_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(
        event["type"] == "supervisor_routed" and event["data"]["next"] == GraphNode.PREFLIGHT
        for event in events
    )
    assert any(
        event["type"] == "graph_node_completed" and event["data"]["node"] == GraphNode.VERIFY
        for event in events
    )
    # Every graph event is persisted exactly once: the supervisor runs four times
    # (preflight, verify, finalize, end) and must not double-write its own events.
    supervisor_routes = [event for event in events if event["type"] == "supervisor_routed"]
    supervisor_done = [
        event
        for event in events
        if event["type"] == "graph_node_completed" and event["data"]["node"] == GraphNode.SUPERVISOR
    ]
    assert len(supervisor_routes) == 4
    assert len(supervisor_done) == 4
    assert [event["data"]["next"] for event in supervisor_routes] == [
        GraphNode.PREFLIGHT,
        GraphNode.VERIFY,
        GraphNode.FINALIZE,
        "__end__",
    ]

    spans = [
        json.loads(line)
        for line in (task_dir / "trace.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(span["name"] == f"graph:{GraphNode.PREFLIGHT}" for span in spans)
    assert any(span["name"] == f"graph:{GraphNode.FINALIZE}" for span in spans)
