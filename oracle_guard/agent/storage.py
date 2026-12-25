"""Small JSON/JSONL persistence helpers for resumable agent tasks."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .contracts import TaskState, utc_now


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_json(path: Path, value: Any) -> None:
    ensure_dir(path.parent)
    data = value.model_dump() if hasattr(value, "model_dump") else value
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def append_event(events_path: Path, event_type: str, data: dict[str, Any] | None = None) -> None:
    ensure_dir(events_path.parent)
    event = {"ts": utc_now(), "type": event_type, "data": data or {}}
    with events_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")


def save_state(state: TaskState) -> None:
    state.touch()
    write_json(Path(state.task_dir) / "task.json", state)
    append_event(Path(state.events_path), "state_changed", {"status": state.status.value})
