"""Tool registry contracts, parameter validation and execution auditing.

The registry is the single local boundary used by future LangGraph nodes, MCP
server and Web job runner.  Read-only tools may execute directly; write tools
must be marked as requiring human approval and are denied before their handler
is invoked unless the caller supplies an approved execution context.
"""

from __future__ import annotations

import dataclasses
import inspect
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from ..tracing import TraceRecorder


class ToolPermission(str, Enum):
    READ = "read"
    EXECUTE = "execute"
    WRITE = "write"
    HUMAN_APPROVAL = "human_approval"


@dataclass
class ToolContext:
    repo_root: Path
    task_id: str | None = None
    task_dir: Path | None = None
    actor: str = "agent"
    approved: bool = False
    approval: dict[str, Any] | None = None
    trace: TraceRecorder | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class ToolCallResult(BaseModel):
    ok: bool
    tool: str
    data: Any = None
    error: str | None = None
    error_type: str | None = None
    duration_ms: int | None = None
    span_id: str | None = None


@dataclass
class ToolDefinition:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[..., Any]
    permission: ToolPermission = ToolPermission.READ
    timeout_s: int = 60
    retryable: bool = False
    write: bool = False
    requires_approval: bool = False
    version: str = "v1"

    def __post_init__(self) -> None:
        if self.write and not self.requires_approval:
            raise ValueError(f"write tool {self.name!r} must require approval")

    def openai_schema(self) -> dict[str, Any]:
        schema = self.args_model.model_json_schema()
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": schema,
            },
        }


def jsonable(value: Any) -> Any:
    """Convert common domain objects into JSON-compatible values."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(v) for v in value]
    if hasattr(value, "model_dump"):
        return jsonable(value.model_dump(mode="json"))
    if dataclasses.is_dataclass(value):
        return jsonable(dataclasses.asdict(value))
    return str(value)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        if tool.name in self._tools:
            raise ValueError(f"tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def names(self) -> list[str]:
        return sorted(self._tools)

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def schemas(self) -> list[dict[str, Any]]:
        return [self._tools[name].openai_schema() for name in self.names()]

    def call(self, name: str, arguments: dict[str, Any] | None, ctx: ToolContext) -> ToolCallResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolCallResult(
                ok=False,
                tool=name,
                error=f"unknown tool: {name}",
                error_type="ToolNotFound",
            )

        raw_args = dict(arguments or {})
        trace_ctx: dict[str, Any] | None = None
        started_perf = None
        if ctx.trace is not None:
            span_id, started_perf, trace_ctx = ctx.trace.start_span(
                f"tool:{name}",
                span_type="tool",
                input_data=raw_args,
                metadata={
                    "permission": tool.permission.value,
                    "write": tool.write,
                    "requires_approval": tool.requires_approval,
                    "actor": ctx.actor,
                    "task_id": ctx.task_id,
                },
            )

        def finish(result: ToolCallResult, *, output: Any = None, error: Exception | None = None) -> ToolCallResult:
            if ctx.trace is not None and trace_ctx is not None:
                trace_ctx["_perf_started"] = started_perf
                ctx.trace.finish_span(
                    trace_ctx,
                    output_data=output if output is not None else result.model_dump(mode="json"),
                    status="ok" if result.ok else "error",
                    error=error or result.error,
                    error_type=result.error_type,
                )
                result.span_id = trace_ctx["span_id"]
            return result

        try:
            args = tool.args_model(**raw_args)
        except ValidationError as exc:
            return finish(
                ToolCallResult(
                    ok=False,
                    tool=name,
                    error="invalid tool arguments",
                    error_type="ArgumentValidationError",
                    data={"issues": exc.errors(include_url=False)},
                ),
                error=exc,
            )

        if tool.requires_approval and not ctx.approved:
            return finish(
                ToolCallResult(
                    ok=False,
                    tool=name,
                    error="tool requires explicit human approval",
                    error_type="ApprovalRequired",
                    data={"permission": tool.permission.value},
                )
            )

        try:
            handler_result = tool.handler(args, ctx)
            if inspect.isawaitable(handler_result):
                raise RuntimeError("async tool handlers are not supported by the local registry yet")
            data = jsonable(handler_result)
            duration_ms = None
            if started_perf is not None:
                import time

                duration_ms = max(0, int((time.perf_counter() - started_perf) * 1000))
            return finish(
                ToolCallResult(ok=True, tool=name, data=data, duration_ms=duration_ms),
                output=data,
            )
        except Exception as exc:  # noqa: BLE001 - tool boundary must return structured error
            duration_ms = None
            if started_perf is not None:
                import time

                duration_ms = max(0, int((time.perf_counter() - started_perf) * 1000))
            return finish(
                ToolCallResult(
                    ok=False,
                    tool=name,
                    error=str(exc)[:2000],
                    error_type=type(exc).__name__,
                    duration_ms=duration_ms,
                ),
                error=exc,
            )
