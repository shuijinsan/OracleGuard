"""Task-scoped LangGraph runtime wiring.

This is the production composition root for a graph run: one Agent task
directory receives ``trace.jsonl`` and graph events appended to
``events.jsonl``, while repair nodes reuse the existing authorized repair
service.  Web/CLI entry points can construct this runtime and resume it with a
checkpointer; no model call is hidden in this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from ..storage import read_json
from ..tools import create_default_registry
from ..tracing import TraceRecorder
from .builder import GraphDeps, build_agent_graph
from .state import AgentGraphState


@dataclass
class TaskGraphRuntime:
    graph: Any
    deps: GraphDeps
    trace: TraceRecorder
    task_dir: Path
    thread_id: str

    def invoke(self, state: AgentGraphState | None = None, *, recursion_limit: int = 50):
        config = {
            "configurable": {"thread_id": self.thread_id},
            "recursion_limit": recursion_limit,
        }
        return self.graph.invoke(state, config)

    def resume(self, updates: dict[str, Any] | None = None, *, recursion_limit: int = 50):
        """Resume an interrupted/checkpointed graph after a state update."""
        config = {
            "configurable": {"thread_id": self.thread_id},
            "recursion_limit": recursion_limit,
        }
        if updates:
            self.graph.update_state(config, updates)
        return self.graph.invoke(None, config)


def resolve_task_dir(repo_root: str | Path, task_dir: str | Path) -> Path:
    root = Path(repo_root).resolve()
    path = Path(task_dir)
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def create_task_graph_runtime(
    *,
    repo_root: str | Path,
    task_dir: str | Path,
    handlers: dict[str, Any] | None = None,
    checkpointer: Any | Literal["memory"] = None,
    repair_timeout_s: int = 300,
    trace_id: str | None = None,
    extra_services: dict[str, Any] | None = None,
) -> TaskGraphRuntime:
    root = Path(repo_root).resolve()
    directory = resolve_task_dir(root, task_dir)
    directory.mkdir(parents=True, exist_ok=True)

    task_id = directory.name
    task_json = directory / "task.json"
    if task_json.is_file():
        try:
            task_id = str(read_json(task_json).get("task_id") or task_id)
        except Exception:  # noqa: BLE001 - directory name remains a safe fallback
            pass

    trace = TraceRecorder(trace_id=trace_id or task_id, path=directory / "trace.jsonl")
    services: dict[str, Any] = {
        "repo_root": str(root),
        "task_dir": str(directory),
        "events_path": str(directory / "events.jsonl"),
        "repair_timeout_s": repair_timeout_s,
    }
    services.update(extra_services or {})
    deps = GraphDeps(
        registry=create_default_registry(),
        trace=trace,
        services=services,
    )
    graph = build_agent_graph(handlers=handlers, deps=deps, checkpointer=checkpointer)
    return TaskGraphRuntime(
        graph=graph,
        deps=deps,
        trace=trace,
        task_dir=directory,
        thread_id=task_id,
    )
