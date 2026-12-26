from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

from oracle_guard.agent import web


@pytest.fixture
def client(tmp_path: Path):
    httpd = web.serve(tmp_path, host="127.0.0.1", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address
    try:
        yield f"http://{host}:{port}", tmp_path
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def _task_dir(repo: Path, task_id: str) -> Path:
    task_dir = repo / "agent_runs" / task_id
    task_dir.mkdir(parents=True)
    return task_dir


def _write_task(task_dir: Path, status: str) -> None:
    (task_dir / "task.json").write_text(
        json.dumps({"task_id": task_dir.name, "status": status}), encoding="utf-8"
    )


def _append_event(task_dir: Path, event_type: str, **data) -> None:
    with (task_dir / "events.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"type": event_type, "data": data}, ensure_ascii=False) + "\n")


def _read_stream(url: str, limit: int = 200) -> list[dict]:
    """Parse SSE frames until the ``end`` event (or the line budget runs out)."""

    frames: list[dict] = []
    current: dict = {}
    with urlopen(url, timeout=30) as response:
        assert response.headers.get("Content-Type", "").startswith("text/event-stream")
        deadline = time.time() + 20
        while time.time() < deadline:
            raw = response.readline()
            if not raw:
                break
            line = raw.decode("utf-8").rstrip("\r\n")
            if line.startswith("event:"):
                current["event"] = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                current["data"] = json.loads(line.split(":", 1)[1].strip())
            elif line == "":
                if current:
                    frames.append(current)
                    if current.get("event") == "end":
                        return frames
                current = {}
                if len(frames) > limit:
                    break
    return frames


def test_stream_replays_events_and_ends_on_terminal_status(client):
    base, repo = client
    task_dir = _task_dir(repo, "og_stream_demo")
    _write_task(task_dir, "VERIFYING")
    _append_event(task_dir, "state_changed", status="VERIFYING")
    _append_event(task_dir, "verify_completed", exit_code=1)

    def finish() -> None:
        time.sleep(0.8)
        _append_event(task_dir, "repair_completed", status="REPAIR_VERIFIED")
        _write_task(task_dir, "REPAIR_VERIFIED")

    threading.Thread(target=finish, daemon=True).start()

    frames = _read_stream(f"{base}/api/streams/tasks/og_stream_demo?timeout_s=15")

    data_frames = [frame for frame in frames if frame.get("event") != "end"]
    assert [frame["data"]["seq"] for frame in data_frames] == [1, 2, 3]
    assert data_frames[1]["data"]["event"]["type"] == "verify_completed"
    end = frames[-1]
    assert end["event"] == "end"
    assert end["data"]["reason"] == "terminal"
    assert end["data"]["status"] == "REPAIR_VERIFIED"
    assert end["data"]["events"] == 3


def test_stream_respects_since_cursor(client):
    base, repo = client
    task_dir = _task_dir(repo, "og_stream_cursor")
    _write_task(task_dir, "REPAIR_VERIFIED")
    for index in range(3):
        _append_event(task_dir, "state_changed", status=f"S{index}")

    frames = _read_stream(f"{base}/api/streams/tasks/og_stream_cursor?since=2&timeout_s=5")

    data_frames = [frame for frame in frames if frame.get("event") != "end"]
    assert [frame["data"]["seq"] for frame in data_frames] == [3]
    assert frames[-1]["data"]["events"] == 3


def test_stream_times_out_without_terminal_status(client):
    base, repo = client
    task_dir = _task_dir(repo, "og_stream_running")
    _write_task(task_dir, "REPAIR_RUNNING")
    _append_event(task_dir, "repair_started", round=1)

    started = time.time()
    frames = _read_stream(f"{base}/api/streams/tasks/og_stream_running?timeout_s=2")
    elapsed = time.time() - started

    assert frames[-1]["event"] == "end"
    assert frames[-1]["data"]["reason"] == "timeout"
    assert elapsed < 15


def test_stream_unknown_task_returns_404(client):
    base, _repo = client
    with pytest.raises(HTTPError) as error:
        urlopen(f"{base}/api/streams/tasks/og_missing?timeout_s=1", timeout=10)
    assert error.value.code == 404
