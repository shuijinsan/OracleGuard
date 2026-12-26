"""LangGraph assembly for the OracleGuard Supervisor graph.

Business side effects are injected through node handlers.  This keeps the graph
executable with deterministic fakes in unit tests and lets existing services be
adapted incrementally without letting the LLM own the state machine.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from ..storage import append_event
from ..tools import ToolRegistry
from ..tracing import TraceRecorder
from .patch_nodes import generate_patch_node, review_patch_node
from .repair_nodes import apply_authorized_repair_node, reverify_node
from .state import (
    APPROVAL_PENDING,
    AgentGraphState,
    GraphNode,
    GraphStatus,
    _repair_verified,
    route_supervisor,
)

NodeHandler = Callable[[AgentGraphState, "GraphDeps"], dict[str, Any]]


@dataclass
class GraphDeps:
    registry: ToolRegistry | None = None
    trace: TraceRecorder | None = None
    services: dict[str, Any] = field(default_factory=dict)


def _unavailable_node(node_name: str) -> NodeHandler:
    def handler(state: AgentGraphState, deps: GraphDeps) -> dict[str, Any]:
        return {
            "final_status": GraphStatus.FAILED,
            "errors": [
                {
                    "type": "GraphNodeNotConfigured",
                    "node": node_name,
                    "message": f"graph node {node_name!r} has no production handler wired yet",
                }
            ],
        }

    return handler


def request_approval_node(state: AgentGraphState, deps: GraphDeps) -> dict[str, Any]:
    candidate = state.get("repair_candidate") or {}
    review = state.get("review_result") or {}
    if review.get("approved") is not True:
        return {
            "final_status": GraphStatus.NEEDS_HUMAN,
            "errors": [{"type": "ApprovalBlocked", "message": "review has not approved the patch"}],
        }
    candidate_hash = candidate.get("candidate_sha256") or candidate.get("sha256")
    if not candidate_hash:
        return {
            "final_status": GraphStatus.NEEDS_HUMAN,
            "errors": [{"type": "ApprovalBlocked", "message": "repair candidate sha256 is missing"}],
        }
    return {
        "approval_status": APPROVAL_PENDING,
        "final_status": GraphStatus.AWAITING_APPROVAL,
        "current_step": GraphNode.REQUEST_APPROVAL,
    }


def human_required_node(state: AgentGraphState, deps: GraphDeps) -> dict[str, Any]:
    if state.get("final_status") in {
        GraphStatus.BUDGET_EXHAUSTED,
        GraphStatus.REJECTED,
        GraphStatus.NEEDS_HUMAN,
    }:
        return {}
    return {
        "final_status": GraphStatus.NEEDS_HUMAN,
        "current_step": GraphNode.HUMAN_REQUIRED,
    }


def finalize_node(state: AgentGraphState, deps: GraphDeps) -> dict[str, Any]:
    result = state.get("reverification_result") if state.get("repair_applied") else None
    if not isinstance(result, dict):
        result = (state.get("verification_result") or {}).get("core") or {}

    verified = _repair_verified(state, result) if isinstance(result, dict) else False
    repair_round = int(state.get("repair_round", 0))
    status = GraphStatus.REPAIR_VERIFIED if verified and repair_round > 0 else GraphStatus.COMPLETED
    lost = result.get("lost", []) if isinstance(result, dict) else []
    report = state.get("final_report")
    if not report:
        report = "\n".join(
            [
                "# OracleGuard Agent 图执行结果",
                "",
                f"- 最终状态：`{status}`",
                f"- 修复轮次：`{repair_round}`",
                f"- 剩余 Lost：`{', '.join(lost) if lost else '无'}`",
                "",
                "该报告由确定性状态图生成；模型解释不能替代 Core 复验结论。",
            ]
        )
    return {
        "final_status": status,
        "final_report": report,
        "current_step": GraphNode.FINALIZE,
    }


DEFAULT_HANDLERS: dict[str, NodeHandler] = {
    GraphNode.GENERATE_PATCH: generate_patch_node,
    GraphNode.REVIEW_PATCH: review_patch_node,
    GraphNode.REQUEST_APPROVAL: request_approval_node,
    GraphNode.APPLY_REPAIR: apply_authorized_repair_node,
    GraphNode.REVERIFY: reverify_node,
    GraphNode.HUMAN_REQUIRED: human_required_node,
    GraphNode.FINALIZE: finalize_node,
}

WORKER_NODES = [
    GraphNode.PREFLIGHT,
    GraphNode.VERIFY,
    GraphNode.DIAGNOSE,
    GraphNode.GENERATE_PATCH,
    GraphNode.REVIEW_PATCH,
    GraphNode.REQUEST_APPROVAL,
    GraphNode.APPLY_REPAIR,
    GraphNode.REVERIFY,
    GraphNode.HUMAN_REQUIRED,
    GraphNode.FINALIZE,
]


def _persist_events(deps: GraphDeps, events: list[dict[str, Any]]) -> None:
    """Best-effort append graph events to an existing Agent task events.jsonl."""
    services = getattr(deps, "services", None) or {}
    sink = services.get("event_sink")
    events_path = services.get("events_path")
    for event in events:
        if not isinstance(event, dict) or not event.get("type"):
            continue
        try:
            if callable(sink):
                sink(event)
            if events_path:
                payload = {key: value for key, value in event.items() if key != "type"}
                append_event(Path(str(events_path)), str(event["type"]), payload)
        except Exception:  # noqa: BLE001 - observability must not replay a write/repair node
            continue


def _wrap_node(name: str, handler: NodeHandler, deps: GraphDeps) -> Callable[[AgentGraphState], dict[str, Any]]:
    def wrapped(state: AgentGraphState) -> dict[str, Any]:
        trace_ctx: dict[str, Any] | None = None
        started_perf = None
        if deps.trace is not None:
            span_id, started_perf, trace_ctx = deps.trace.start_span(
                f"graph:{name}",
                span_type="node",
                input_data={
                    "task_id": state.get("task_id"),
                    "repair_round": state.get("repair_round"),
                    "approval_status": state.get("approval_status"),
                },
            )

        try:
            update = dict(handler(state, deps) or {})
            update.setdefault("current_step", name)
            update["visited"] = [name]
            node_events = list(update.get("events") or [])
            node_events.append({"type": "graph_node_completed", "node": name})
            update["events"] = node_events
            _persist_events(deps, node_events)
            if deps.trace is not None and trace_ctx is not None:
                trace_ctx["_perf_started"] = started_perf
                deps.trace.finish_span(trace_ctx, output_data=update)
            return update
        except Exception as exc:  # noqa: BLE001 - graph boundary records and routes failure
            error = {
                "type": type(exc).__name__,
                "node": name,
                "message": str(exc)[:2000],
            }
            update = {
                "final_status": GraphStatus.FAILED,
                "current_step": name,
                "visited": [name],
                "events": [{"type": "graph_node_failed", "node": name, "error_type": error["type"]}],
                "errors": [error],
            }
            _persist_events(deps, update["events"])
            if deps.trace is not None and trace_ctx is not None:
                trace_ctx["_perf_started"] = started_perf
                deps.trace.finish_span(trace_ctx, output_data=update, error=exc)
            return update

    return wrapped


def _supervisor_node(state: AgentGraphState, deps: GraphDeps) -> dict[str, Any]:
    next_node = route_supervisor(state)
    # The node wrapper appends and persists the returned events exactly once.
    return {
        "active_agent": GraphNode.SUPERVISOR,
        "current_step": next_node,
        "visited": [GraphNode.SUPERVISOR],
        "events": [{"type": "supervisor_routed", "next": next_node}],
    }


def build_agent_graph(
    handlers: dict[str, NodeHandler] | None = None,
    *,
    deps: GraphDeps | None = None,
    checkpointer: Any | Literal["memory"] = None,
):
    """Compile the graph.

    ``checkpointer="memory"`` creates an in-process saver. A configured SQLite
    saver can be supplied by the caller for cross-process resume.
    """
    deps = deps or GraphDeps()
    merged_handlers = dict(DEFAULT_HANDLERS)
    merged_handlers.update(handlers or {})

    builder = StateGraph(AgentGraphState)
    builder.add_node(GraphNode.SUPERVISOR, _wrap_node(GraphNode.SUPERVISOR, _supervisor_node, deps))

    for name in WORKER_NODES:
        handler = merged_handlers.get(name) or _unavailable_node(name)
        builder.add_node(name, _wrap_node(name, handler, deps))

    builder.add_edge(START, GraphNode.SUPERVISOR)
    builder.add_conditional_edges(
        GraphNode.SUPERVISOR,
        route_supervisor,
        {name: name for name in WORKER_NODES} | {GraphNode.END: END},
    )
    for name in WORKER_NODES:
        builder.add_edge(name, GraphNode.SUPERVISOR)

    if checkpointer == "memory":
        checkpointer = InMemorySaver()
    return builder.compile(checkpointer=checkpointer)


def run_graph(graph: Any, state: AgentGraphState | None, *, thread_id: str, recursion_limit: int = 50):
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": recursion_limit,
    }
    return graph.invoke(state, config)
