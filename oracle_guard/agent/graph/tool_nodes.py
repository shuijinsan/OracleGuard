"""Graph nodes backed by the unified OracleGuard tool registry."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..tools import ToolContext, ToolRegistry, create_default_registry
from .state import AgentGraphState, GraphStatus


def run_preflight_node(
    state: AgentGraphState,
    deps: Any,
) -> dict[str, Any]:
    """Run Manifest integrity and baseline preflight through the tool layer."""
    registry: ToolRegistry = getattr(deps, "registry", None) or create_default_registry()
    trace = getattr(deps, "trace", None)
    timeout_s = 60

    ctx = ToolContext(
        repo_root=Path(state["repository_path"]),
        task_id=state.get("task_id"),
        actor="langgraph",
        trace=trace,
    )
    result = registry.call(
        "run_preflight",
        {
            "manifest": state["manifest_reference"],
            "timeout_s": timeout_s,
        },
        ctx,
    )

    if not result.ok:
        error = {
            "type": result.error_type or "PreflightToolError",
            "message": result.error or "preflight tool failed",
            "span_id": result.span_id,
        }
        return {
            "final_status": GraphStatus.FAILED,
            "verification_result": {
                "preflight": {"ok": False, "failures": [error["message"]]},
            },
            "errors": [error],
        }

    data = result.data if isinstance(result.data, dict) else {"ok": True, "raw": result.data}
    update: dict[str, Any] = {"verification_result": {"preflight": data}}
    if data.get("ok") is False:
        # The supervisor routes integrity/runtime failures to a human node; this
        # is an evidence-backed business state, not a graph execution exception.
        update["current_step"] = "preflight"
    return update
