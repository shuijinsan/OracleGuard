"""Trace/span recording for Agent nodes, tools and model calls.

The recorder writes one immutable JSON object per completed span.  It is
intentionally file-based and dependency-free for the local single-process
version; a later exporter can consume the same JSONL schema.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

SENSITIVE_KEY_RE = re.compile(
    r"(?i)(api[_-]?key|authorization|secret|password|passwd|token|dsn|cookie)"
)
MAX_SUMMARY_CHARS = 2000


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def summarize(value: Any, *, max_chars: int = MAX_SUMMARY_CHARS) -> Any:
    """Return a JSON-safe, size-bounded summary with secret-like fields masked."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        text = value
        if len(text) > max_chars:
            return text[:max_chars] + "...[truncated]"
        return text
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            key_text = str(key)
            if SENSITIVE_KEY_RE.search(key_text):
                result[key_text] = "***REDACTED***"
            else:
                result[key_text] = summarize(item, max_chars=max_chars)
        return result
    if isinstance(value, (list, tuple, set)):
        items = list(value)
        summarized = [summarize(item, max_chars=max_chars) for item in items[:50]]
        if len(items) > 50:
            summarized.append(f"...{len(items) - 50} more items truncated")
        return summarized
    if hasattr(value, "model_dump"):
        try:
            return summarize(value.model_dump(mode="json"), max_chars=max_chars)
        except Exception:  # noqa: BLE001 - defensive summary path
            return str(type(value).__name__)
    return summarize(str(value), max_chars=max_chars)


class TraceSpan(BaseModel):
    trace_id: str
    span_id: str
    parent_span_id: str | None = None
    span_type: str = "tool"
    name: str
    status: str = "ok"
    started_at: str = Field(default_factory=utc_now)
    ended_at: str | None = None
    duration_ms: int | None = None
    input_summary: Any = None
    output_summary: Any = None
    error_type: str | None = None
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TraceRecorder:
    """Append completed spans to ``trace.jsonl`` and keep an in-memory copy."""

    def __init__(self, trace_id: str | None = None, path: str | Path | None = None):
        self.trace_id = trace_id or _new_id("trace")
        self.path = Path(path) if path is not None else None
        self.spans: list[TraceSpan] = []
        self._lock = threading.Lock()
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def start_span(
        self,
        name: str,
        *,
        span_type: str = "tool",
        parent_span_id: str | None = None,
        input_data: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[str, float, dict[str, Any]]:
        span_id = _new_id("span")
        started = time.perf_counter()
        context = {
            "trace_id": self.trace_id,
            "span_id": span_id,
            "parent_span_id": parent_span_id,
            "span_type": span_type,
            "name": name,
            "started_at": utc_now(),
            "input_summary": summarize(input_data),
            "metadata": summarize(metadata or {}),
        }
        return span_id, started, context

    def finish_span(
        self,
        context: dict[str, Any],
        *,
        output_data: Any = None,
        status: str = "ok",
        error: BaseException | str | None = None,
        error_type: str | None = None,
    ) -> TraceSpan:
        ended = time.perf_counter()
        error_text: str | None = None
        resolved_type = error_type
        if error is not None:
            status = "error"
            if isinstance(error, BaseException):
                error_text = str(error)[:MAX_SUMMARY_CHARS]
                resolved_type = resolved_type or type(error).__name__
            else:
                error_text = str(error)[:MAX_SUMMARY_CHARS]

        started_at = context.get("started_at") or utc_now()
        duration_ms = None
        if "_perf_started" in context:
            duration_ms = max(0, int((ended - context.pop("_perf_started")) * 1000))

        span = TraceSpan(
            trace_id=context["trace_id"],
            span_id=context["span_id"],
            parent_span_id=context.get("parent_span_id"),
            span_type=context.get("span_type", "tool"),
            name=context["name"],
            status=status,
            started_at=started_at,
            ended_at=utc_now(),
            duration_ms=duration_ms,
            input_summary=context.get("input_summary"),
            output_summary=summarize(output_data),
            error_type=resolved_type,
            error=error_text,
            metadata=context.get("metadata") or {},
        )
        payload = span.model_dump(mode="json")
        with self._lock:
            self.spans.append(span)
            if self.path is not None:
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
        return span

    def span(
        self,
        name: str,
        *,
        span_type: str = "tool",
        parent_span_id: str | None = None,
        input_data: Any = None,
        metadata: dict[str, Any] | None = None,
    ):
        recorder = self

        class _SpanContext:
            def __init__(self):
                self.span_id = None
                self._started = None
                self._context = None

            def __enter__(self):
                self.span_id, self._started, self._context = recorder.start_span(
                    name,
                    span_type=span_type,
                    parent_span_id=parent_span_id,
                    input_data=input_data,
                    metadata=metadata,
                )
                self._context["_perf_started"] = self._started
                return self

            def __exit__(self, exc_type, exc, tb):
                if exc is None:
                    recorder.finish_span(self._context)
                else:
                    recorder.finish_span(self._context, error=exc)
                return False

        return _SpanContext()
