from __future__ import annotations

import json
from pathlib import Path

from oracle_guard.agent.graph import (
    APPROVAL_APPROVED,
    APPROVAL_PENDING,
    AgentGraphState,
    GraphDeps,
    GraphNode,
    GraphStatus,
    build_agent_graph,
    create_initial_state,
    route_supervisor,
    run_graph,
    run_preflight_node,
)
from oracle_guard.agent.tracing import TraceRecorder


def _state(**overrides) -> AgentGraphState:
    state = create_initial_state(
        task_id="task_graph_test",
        repository_path=".",
        manifest_reference="m.json",
    )
    state.update(overrides)
    return state


def _core(decision: str = "REGRESSION", **extra) -> dict:
    payload = {"decision": decision, "exit_code": 1 if decision == "REGRESSION" else 0}
    payload.update(extra)
    return payload


def test_supervisor_routes_evidence_and_approval_gates():
    assert route_supervisor(_state()) == GraphNode.PREFLIGHT

    preflight_failed = _state(
        verification_result={"preflight": {"ok": False, "failures": ["bad hash"]}}
    )
    assert route_supervisor(preflight_failed) == GraphNode.HUMAN_REQUIRED

    verified = _state(
        verification_result={
            "preflight": {"ok": True},
            "core": _core("NO_OBSERVED_REGRESSION", exit_code=0, lost=[]),
        }
    )
    assert route_supervisor(verified) == GraphNode.FINALIZE

    inconclusive = _state(
        verification_result={
            "preflight": {"ok": True},
            "core": _core("INCONCLUSIVE", exit_code=2),
        }
    )
    assert route_supervisor(inconclusive) == GraphNode.HUMAN_REQUIRED

    needs_diagnosis = _state(
        verification_result={"preflight": {"ok": True}, "core": _core(lost=["M012"])}
    )
    assert route_supervisor(needs_diagnosis) == GraphNode.DIAGNOSE

    needs_patch = _state(
        verification_result={"preflight": {"ok": True}, "core": _core(lost=["M012"])},
        regression_evidence=[{"mutant_id": "M012"}],
    )
    assert route_supervisor(needs_patch) == GraphNode.GENERATE_PATCH

    needs_review = _state(
        verification_result={"preflight": {"ok": True}, "core": _core(lost=["M012"])},
        regression_evidence=[{"mutant_id": "M012"}],
        repair_candidate={"sha256": "abc"},
    )
    assert route_supervisor(needs_review) == GraphNode.REVIEW_PATCH

    review_rejected = _state(
        verification_result={"preflight": {"ok": True}, "core": _core(lost=["M012"])},
        regression_evidence=[{"mutant_id": "M012"}],
        repair_candidate={"sha256": "abc"},
        review_result={"approved": False, "reason": "out of scope"},
    )
    assert route_supervisor(review_rejected) == GraphNode.HUMAN_REQUIRED

    needs_approval = _state(
        verification_result={"preflight": {"ok": True}, "core": _core(lost=["M012"])},
        regression_evidence=[{"mutant_id": "M012"}],
        repair_candidate={"sha256": "abc"},
        review_result={"approved": True},
    )
    assert route_supervisor(needs_approval) == GraphNode.REQUEST_APPROVAL

    pending = _state(approval_status=APPROVAL_PENDING)
    assert route_supervisor(pending) == GraphNode.END

    ready_to_apply = _state(
        verification_result={"preflight": {"ok": True}, "core": _core(lost=["M012"])},
        regression_evidence=[{"mutant_id": "M012"}],
        repair_candidate={"sha256": "abc"},
        review_result={"approved": True},
        approval_status=APPROVAL_APPROVED,
        authorized_by="tester",
    )
    assert route_supervisor(ready_to_apply) == GraphNode.APPLY_REPAIR


def test_supervisor_blocks_when_repair_budget_exhausted():
    state = _state(
        repair_round=2,
        execution_budget={"max_repair_rounds": 2},
        verification_result={"preflight": {"ok": True}, "core": _core(lost=["M012"])},
        regression_evidence=[{"mutant_id": "M012"}],
    )

    assert route_supervisor(state) == GraphNode.HUMAN_REQUIRED


def test_graph_waits_for_approval_then_resumes_and_reverifies():
    calls: list[str] = []

    def record(name: str, update: dict):
        def handler(state, deps):
            calls.append(name)
            return update

        return handler

    handlers = {
        GraphNode.PREFLIGHT: record(
            GraphNode.PREFLIGHT,
            {"verification_result": {"preflight": {"ok": True}}},
        ),
        GraphNode.VERIFY: record(
            GraphNode.VERIFY,
            {"verification_result": {"core": _core(lost=["M012"])}},
        ),
        GraphNode.DIAGNOSE: record(
            GraphNode.DIAGNOSE,
            {"regression_evidence": [{"mutant_id": "M012"}]},
        ),
        GraphNode.GENERATE_PATCH: record(
            GraphNode.GENERATE_PATCH,
            {"repair_candidate": {"path": "candidate.py", "sha256": "patch-hash"}},
        ),
        GraphNode.REVIEW_PATCH: record(
            GraphNode.REVIEW_PATCH,
            {"review_result": {"approved": True, "risk": "low"}},
        ),
        GraphNode.APPLY_REPAIR: record(
            GraphNode.APPLY_REPAIR,
            {"repair_applied": True},
        ),
        GraphNode.REVERIFY: record(
            GraphNode.REVERIFY,
            {
                "repair_round": 1,
                "reverification_result": {
                    "decision": "NO_OBSERVED_REGRESSION",
                    "exit_code": 0,
                    "lost": [],
                },
            },
        ),
    }

    graph = build_agent_graph(handlers, checkpointer="memory")
    config = {"configurable": {"thread_id": "approval-flow"}}

    first = graph.invoke(_state(task_id="approval-flow"), config)

    assert first["final_status"] == GraphStatus.AWAITING_APPROVAL
    assert first["approval_status"] == APPROVAL_PENDING
    assert GraphNode.APPLY_REPAIR not in calls
    assert calls == [
        GraphNode.PREFLIGHT,
        GraphNode.VERIFY,
        GraphNode.DIAGNOSE,
        GraphNode.GENERATE_PATCH,
        GraphNode.REVIEW_PATCH,
    ]
    assert GraphNode.REQUEST_APPROVAL in first["visited"]

    graph.update_state(
        config,
        {
            "approval_status": APPROVAL_APPROVED,
            "authorized_by": "human-reviewer",
            "authorization_note": "approve hash patch-hash",
            "final_status": None,
        },
    )
    resumed = graph.invoke(None, config)

    assert resumed["final_status"] == GraphStatus.REPAIR_VERIFIED
    assert resumed["repair_round"] == 1
    assert resumed["reverification_result"]["lost"] == []
    assert GraphNode.APPLY_REPAIR in calls
    assert GraphNode.REVERIFY in calls
    assert "OracleGuard Agent 图执行结果" in resumed["final_report"]


def test_budget_route_uses_default_human_node_without_patch_generation():
    calls: list[str] = []

    def generate(state, deps):
        calls.append("generate")
        return {"repair_candidate": {"sha256": "should-not-happen"}}

    graph = build_agent_graph(
        {GraphNode.GENERATE_PATCH: generate},
        checkpointer="memory",
    )
    state = _state(
        task_id="budget-flow",
        repair_round=2,
        execution_budget={"max_repair_rounds": 2},
        verification_result={
            "preflight": {"ok": True},
            "core": _core(lost=["M012"]),
        },
        regression_evidence=[{"mutant_id": "M012"}],
    )

    result = run_graph(graph, state, thread_id="budget-flow")

    assert result["final_status"] == GraphStatus.NEEDS_HUMAN
    assert calls == []


def test_node_exception_is_captured_and_graph_terminates(tmp_path: Path):
    def broken(state, deps):
        raise RuntimeError("boom")

    trace_path = tmp_path / "graph-trace.jsonl"
    deps = GraphDeps(trace=TraceRecorder(trace_id="graph-error", path=trace_path))
    graph = build_agent_graph(
        {GraphNode.PREFLIGHT: broken},
        deps=deps,
        checkpointer="memory",
    )

    result = run_graph(graph, _state(task_id="error-flow"), thread_id="error-flow")

    assert result["final_status"] == GraphStatus.FAILED
    assert result["errors"][0]["type"] == "RuntimeError"
    assert result["errors"][0]["node"] == GraphNode.PREFLIGHT

    spans = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()]
    assert any(span["name"] == "graph:preflight" and span["status"] == "error" for span in spans)


def test_sqlite_checkpoint_survives_new_graph_instance(tmp_path: Path):
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver

    db_path = tmp_path / "graph-checkpoints.db"
    config = {"configurable": {"thread_id": "sqlite-resume"}}
    state = _state(
        task_id="sqlite-resume",
        final_status=GraphStatus.NEEDS_HUMAN,
    )

    with sqlite3.connect(db_path, check_same_thread=False) as conn:
        saver = SqliteSaver(conn)
        saver.setup()
        graph = build_agent_graph(checkpointer=saver)
        run_graph(graph, state, thread_id="sqlite-resume")

    with sqlite3.connect(db_path, check_same_thread=False) as conn:
        reopened_saver = SqliteSaver(conn)
        reopened_graph = build_agent_graph(checkpointer=reopened_saver)
        snapshot = reopened_graph.get_state(config)

    assert snapshot.values["task_id"] == "sqlite-resume"
    assert snapshot.values["final_status"] == GraphStatus.NEEDS_HUMAN


def test_preflight_graph_node_uses_real_tool_boundary(tmp_path: Path):
    manifest = tmp_path / "invalid-manifest.json"
    manifest.write_text("{}", encoding="utf-8")

    graph = build_agent_graph(
        {GraphNode.PREFLIGHT: run_preflight_node},
        checkpointer="memory",
    )
    state = create_initial_state(
        task_id="preflight-tool-flow",
        repository_path=str(tmp_path),
        manifest_reference="invalid-manifest.json",
    )

    result = run_graph(graph, state, thread_id="preflight-tool-flow")

    assert result["final_status"] == GraphStatus.NEEDS_HUMAN
    preflight = result["verification_result"]["preflight"]
    assert preflight["ok"] is False
    assert preflight["failures"]
