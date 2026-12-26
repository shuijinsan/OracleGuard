from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from oracle_guard.agent import web
from oracle_guard.agent.jobs import (
    JOB_CANCELLED,
    JOB_FAILED,
    JOB_INTERRUPTED,
    JOB_RUNNING,
    JOB_SUCCEEDED,
    JobNotResumable,
    JobRunner,
    JobStore,
)


@pytest.fixture
def client(tmp_path: Path):
    httpd = web.serve(tmp_path, host="127.0.0.1", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address
    base = f"http://{host}:{port}"
    try:
        yield base, tmp_path
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def _get(base: str, path: str):
    try:
        with urlopen(base + path, timeout=10) as response:
            return response.status, response.read().decode("utf-8")
    except HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


def _post(base: str, path: str, payload: dict):
    with urlopen(base + "/api/session", timeout=10) as response:
        token = json.loads(response.read().decode("utf-8"))["token"]
    request = Request(
        base + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-OracleGuard-Token": token},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def _runner(tmp_path: Path, worker, **kwargs) -> JobRunner:
    return JobRunner(tmp_path, worker, **kwargs)


def test_job_succeeds_and_records_task_id(tmp_path: Path):
    calls: list[dict] = []

    def worker(payload):
        calls.append(payload)
        return {"task_id": "og_job_demo", "status": "REGRESSION"}

    runner = _runner(tmp_path, worker)
    try:
        record = runner.submit(kind="diagnose", payload={"manifest": "m.json"})
        assert record["reused"] is False
        final = runner.wait(record["job_id"], timeout_s=10)
    finally:
        runner.shutdown()

    assert final["status"] == JOB_SUCCEEDED
    assert final["task_id"] == "og_job_demo"
    assert final["attempts"] == 1
    assert final["started_at"] and final["finished_at"]
    assert calls == [{"manifest": "m.json"}]
    assert (tmp_path / "agent_runs" / "_jobs" / f"{final['job_id']}.json").is_file()


def test_idempotency_key_reuses_settled_job(tmp_path: Path):
    calls: list[int] = []

    def worker(payload):
        calls.append(1)
        return {"task_id": "og_idem"}

    runner = _runner(tmp_path, worker)
    try:
        first = runner.submit(
            kind="diagnose", payload={"manifest": "m.json"}, idempotency_key="req-1"
        )
        runner.wait(first["job_id"], timeout_s=10)
        second = runner.submit(
            kind="diagnose", payload={"manifest": "m.json"}, idempotency_key="req-1"
        )
        total = len(runner.list())
    finally:
        runner.shutdown()

    assert second["reused"] is True
    assert second["job_id"] == first["job_id"]
    assert len(calls) == 1
    assert total == 1


def test_worker_failure_is_recorded_instead_of_raised(tmp_path: Path):
    def worker(payload):
        raise RuntimeError("core exploded")

    runner = _runner(tmp_path, worker)
    try:
        record = runner.submit(kind="diagnose", payload={"manifest": "m.json"})
        final = runner.wait(record["job_id"], timeout_s=10)
    finally:
        runner.shutdown()

    assert final["status"] == JOB_FAILED
    assert "RuntimeError: core exploded" in final["error"]
    assert final["task_id"] is None


def test_cancel_before_start_skips_the_worker(tmp_path: Path):
    release = threading.Event()
    started = threading.Event()
    calls: list[str] = []

    def worker(payload):
        calls.append(str(payload.get("name")))
        if payload.get("name") == "blocker":
            started.set()
            release.wait(timeout=10)
        return {"task_id": "og_x"}

    runner = _runner(tmp_path, worker, max_workers=1)
    try:
        blocker = runner.submit(kind="diagnose", payload={"name": "blocker"})
        assert started.wait(timeout=10)
        queued = runner.submit(kind="diagnose", payload={"name": "queued"})
        cancelled = runner.cancel(queued["job_id"], reason="user cancelled")
        assert cancelled["status"] == JOB_CANCELLED
        release.set()
        runner.wait(blocker["job_id"], timeout_s=10)
        deadline = time.time() + 5
        while time.time() < deadline:
            if runner.get(queued["job_id"])["attempts"]:
                break
            time.sleep(0.05)
        final = runner.get(queued["job_id"])
    finally:
        runner.shutdown()

    assert final["status"] == JOB_CANCELLED
    assert "queued" not in calls
    assert final["attempts"] == 0


def test_cancel_while_running_is_cooperative(tmp_path: Path):
    release = threading.Event()
    started = threading.Event()

    def worker(payload):
        started.set()
        release.wait(timeout=10)
        return {"task_id": "og_slow"}

    runner = _runner(tmp_path, worker)
    try:
        record = runner.submit(kind="diagnose", payload={"manifest": "m.json"})
        assert started.wait(timeout=10)
        cancelled = runner.cancel(record["job_id"])
        assert cancelled["status"] == JOB_RUNNING
        assert cancelled["cancel_requested"] is True
        assert "not interrupted" in cancelled["note"]
        release.set()
        final = runner.wait(record["job_id"], timeout_s=10)
    finally:
        runner.shutdown()

    assert final["status"] == JOB_SUCCEEDED


def test_recover_marks_jobs_left_by_a_dead_process(tmp_path: Path):
    store = JobStore(tmp_path)
    leftover = store.create(kind="diagnose", payload={"manifest": "m.json"})
    store.update(leftover["job_id"], status=JOB_RUNNING, started_at="2026-12-26T00:00:00+00:00")

    runner = _runner(tmp_path, lambda payload: {"task_id": "unused"})
    try:
        interrupted = runner.recover()
        record = runner.get(leftover["job_id"])
    finally:
        runner.shutdown()

    assert [item["job_id"] for item in interrupted] == [leftover["job_id"]]
    assert record["status"] == JOB_INTERRUPTED
    assert "checkpoint" in record["note"]


def test_jobs_api_lists_and_requires_a_manifest(client):
    base, _repo = client
    status, body = _get(base, "/api/jobs")
    assert status == 200
    assert json.loads(body) == {"jobs": []}

    status, payload = _post(base, "/api/jobs", {})
    assert status == 400
    assert "manifest is required" in payload["error"]

    status, body = _get(base, "/api/jobs/job_doesnotexist")
    assert status == 404
    assert "job not found" in json.loads(body)["error"]


def test_jobs_api_runs_a_background_diagnosis(client, monkeypatch):
    base, _repo = client
    calls: list[dict] = []

    def fake_diagnose(repo_path, body):
        calls.append(dict(body))
        return {"task_id": "og_bg_demo", "status": "REGRESSION"}

    monkeypatch.setattr(web, "diagnose", fake_diagnose)

    status, payload = _post(
        base,
        "/api/jobs",
        {"manifest": "results/verification_manifests/S01_natural_list.json", "request": "bg"},
    )
    assert status == 202
    job_id = payload["job_id"]

    body = payload
    deadline = time.time() + 10
    while time.time() < deadline:
        _, raw = _get(base, f"/api/jobs/{job_id}")
        body = json.loads(raw)
        if body["status"] in {JOB_SUCCEEDED, JOB_FAILED}:
            break
        time.sleep(0.05)

    assert body["status"] == JOB_SUCCEEDED
    assert body["task_id"] == "og_bg_demo"
    assert calls and calls[0]["request"] == "bg"


def test_resume_reenqueues_an_interrupted_job(tmp_path: Path):
    store = JobStore(tmp_path)
    leftover = store.create(
        kind="diagnose", payload={"manifest": "m.json"}, idempotency_key="req-7"
    )
    store.update(leftover["job_id"], status=JOB_INTERRUPTED, attempts=1)

    calls: list[dict] = []

    def worker(payload):
        calls.append(payload)
        return {"task_id": "og_resumed", "status": "REGRESSION"}

    runner = _runner(tmp_path, worker)
    try:
        resumed = runner.resume(leftover["job_id"], reason="process restarted")
        final = runner.wait(resumed["job_id"], timeout_s=10)
    finally:
        runner.shutdown()

    assert resumed["job_id"] != leftover["job_id"]
    assert resumed["resumed_from"] == leftover["job_id"]
    assert resumed["resume_count"] == 1
    assert resumed["idempotency_key"] == "req-7#resume1"
    assert final["status"] == JOB_SUCCEEDED
    assert final["task_id"] == "og_resumed"
    assert final["attempts"] == 2
    assert calls == [{"manifest": "m.json"}]
    assert runner.get(leftover["job_id"])["status"] == JOB_INTERRUPTED


def test_resume_refuses_live_and_successful_jobs(tmp_path: Path):
    release = threading.Event()
    started = threading.Event()

    def worker(payload):
        started.set()
        release.wait(timeout=10)
        return {"task_id": "og_live"}

    runner = _runner(tmp_path, worker)
    try:
        running = runner.submit(kind="diagnose", payload={"manifest": "m.json"})
        assert started.wait(timeout=10)
        with pytest.raises(JobNotResumable):
            runner.resume(running["job_id"])
        release.set()
        runner.wait(running["job_id"], timeout_s=10)
        with pytest.raises(JobNotResumable):
            runner.resume(running["job_id"])
    finally:
        runner.shutdown()


def test_resume_api_returns_202_and_409(client, monkeypatch):
    base, repo = client
    store = JobStore(repo)
    interrupted = store.create(kind="diagnose", payload={"manifest": "m.json"})
    store.update(interrupted["job_id"], status=JOB_INTERRUPTED)
    done = store.create(kind="diagnose", payload={"manifest": "m.json"})
    store.update(done["job_id"], status=JOB_SUCCEEDED, task_id="og_done")

    monkeypatch.setattr(web, "diagnose", lambda repo_path, body: {"task_id": "og_retry"})

    status, payload = _post(base, f"/api/jobs/{interrupted['job_id']}/resume", {})
    assert status == 202
    assert payload["resumed_from"] == interrupted["job_id"]

    deadline = time.time() + 10
    body = payload
    while time.time() < deadline:
        _, raw = _get(base, f"/api/jobs/{payload['job_id']}")
        body = json.loads(raw)
        if body["status"] in {JOB_SUCCEEDED, JOB_FAILED}:
            break
        time.sleep(0.05)
    assert body["status"] == JOB_SUCCEEDED
    assert body["task_id"] == "og_retry"

    status, payload = _post(base, f"/api/jobs/{done['job_id']}/resume", {})
    assert status == 409
    assert "already succeeded" in payload["error"]

    status, payload = _post(base, "/api/jobs/job_missing/resume", {})
    assert status == 404
