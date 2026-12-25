from __future__ import annotations

import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from oracle_guard.agent import web
from oracle_guard.agent.contracts import TaskState, TaskStatus
from oracle_guard.agent.repair_service import RepairResult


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
    with urlopen(base + path, timeout=10) as response:
        return response.status, response.headers.get("Content-Type", ""), response.read().decode("utf-8")


def _post(base: str, path: str, payload: dict):
    request = Request(
        base + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_dashboard_health_and_empty_runs(client):
    base, _ = client
    status, content_type, html = _get(base, "/")
    assert status == 200
    assert "OracleGuard Agent" in html
    assert "text/html" in content_type

    status, _, body = _get(base, "/api/runs")
    assert status == 200
    assert json.loads(body) == []


def test_run_detail_reads_diagnosis_and_rounds(client):
    base, repo = client
    task_dir = repo / "agent_runs" / "og_demo_1"
    round_dir = task_dir / "repairs" / "round_1"
    round_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps(
            {
                "task_id": "og_demo_1",
                "status": "REPAIR_VERIFIED",
                "repo_root": str(repo),
                "manifest_path": "manifest.json",
                "task_dir": str(task_dir),
                "events_path": str(task_dir / "events.jsonl"),
            }
        ),
        encoding="utf-8",
    )
    (task_dir / "diagnosis.json").write_text(
        json.dumps({"task_id": "og_demo_1", "lost": [], "gained": ["M006"], "evidence": []}),
        encoding="utf-8",
    )
    (round_dir / "repair_result.json").write_text(
        json.dumps({"round": 1, "status": "REPAIR_VERIFIED", "lost": []}), encoding="utf-8"
    )
    (round_dir / "repair.diff").write_text("+ restored case", encoding="utf-8")

    status, _, body = _get(base, "/api/runs/og_demo_1")
    assert status == 200
    data = json.loads(body)
    assert data["task"]["task_id"] == "og_demo_1"
    assert data["diagnosis"]["gained"] == ["M006"]
    assert data["rounds"][0]["diff"] == "+ restored case"


def test_diagnose_endpoint_calls_service(client, monkeypatch):
    base, repo = client

    def fake_diagnose(**kwargs):
        task_dir = repo / "agent_runs" / "og_new"
        task_dir.mkdir(parents=True)
        return TaskState(
            task_id="og_new",
            status=TaskStatus.AWAITING_REPAIR_AUTHORIZATION,
            repo_root=str(repo),
            manifest_path=str(repo / "manifest.json"),
            task_dir=str(task_dir),
            events_path=str(task_dir / "events.jsonl"),
            core_decision="REGRESSION",
            core_exit_code=1,
        )

    monkeypatch.setattr(web, "run_diagnosis", fake_diagnose)
    status, body = _post(
        base,
        "/api/diagnose",
        {"manifest": "manifest.json", "provider": "deterministic", "request": "demo"},
    )

    assert status == 200
    assert body["task_id"] == "og_new"
    assert body["status"] == "AWAITING_REPAIR_AUTHORIZATION"


def test_repair_endpoint_requires_authorization(client, monkeypatch):
    base, repo = client
    task_dir = repo / "agent_runs" / "og_repair"
    task_dir.mkdir(parents=True)

    def forbidden(**kwargs):
        raise AssertionError("repair must not run without authorization")

    monkeypatch.setattr(web, "apply_authorized_repair", forbidden)
    status, body = _post(base, "/api/runs/og_repair/repair", {"authorized_by": "tester"})
    assert status == 400
    assert "authorize" in body["error"]


def test_repair_endpoint_returns_verified_result(client, monkeypatch):
    base, repo = client
    task_dir = repo / "agent_runs" / "og_repair_ok"
    task_dir.mkdir(parents=True)

    def fake_repair(**kwargs):
        return RepairResult(
            task_id="og_repair_ok",
            round=1,
            status=TaskStatus.REPAIR_VERIFIED,
            authorized_by=kwargs["authorized_by"],
            original_t1_path="t1.py",
            original_t1_sha256="old",
            repaired_source_path="repair.py",
            candidate_path=str(task_dir / "candidate.py"),
            candidate_sha256="new",
            diff_path=str(task_dir / "repair.diff"),
            authorization_path=str(task_dir / "authorization.json"),
            repair_manifest_path=str(task_dir / "manifest.json"),
            verify_dir=str(task_dir / "verify"),
            core_exit_code=0,
            core_decision="NO_OBSERVED_REGRESSION",
            lost=[],
        )

    monkeypatch.setattr(web, "apply_authorized_repair", fake_repair)
    status, body = _post(
        base,
        "/api/runs/og_repair_ok/repair",
        {"authorize": True, "authorized_by": "tester", "authorization_note": "ok"},
    )

    assert status == 200
    assert body["status"] == "REPAIR_VERIFIED"
    assert body["lost"] == []
