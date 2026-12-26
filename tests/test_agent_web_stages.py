from __future__ import annotations

import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from oracle_guard.agent import web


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


def _token(base: str) -> str:
    with urlopen(base + "/api/session", timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))["token"]


def _post(base: str, path: str, payload: dict):
    request = Request(
        base + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-OracleGuard-Token": _token(base)},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def _task(repo: Path, task_id: str = "og_stage_1") -> None:
    task_dir = repo / "agent_runs" / task_id
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps({"task_id": task_id, "status": "AWAITING_REPAIR_AUTHORIZATION"}),
        encoding="utf-8",
    )


def test_propose_route_returns_diff_and_approval_requirement(client, monkeypatch):
    base, repo = client
    _task(repo)

    def fake_propose(**kwargs):
        assert kwargs["task_id"] == "og_stage_1"
        assert kwargs["provider"] == "scripted"
        return {
            "stage": "propose",
            "task_id": "og_stage_1",
            "provider": "scripted",
            "generated": True,
            "approval_required": True,
            "review_approved": True,
            "diff": "+ restored",
            "repair_round": 1,
            "candidate_sha256": "abc",
        }

    monkeypatch.setattr(web, "propose_stage", fake_propose)
    status, body = _post(base, "/api/runs/og_stage_1/repair/propose", {"provider": "scripted"})
    assert status == 200
    assert body["diff"] == "+ restored"
    assert body["approval_required"] is True


def test_propose_route_rejects_unknown_provider(client):
    base, repo = client
    _task(repo)
    status, body = _post(base, "/api/runs/og_stage_1/repair/propose", {"provider": "gpt5"})
    assert status == 400
    assert "provider" in body["error"]


def test_propose_route_returns_404_for_missing_task(client):
    base, _ = client
    status, body = _post(base, "/api/runs/og_missing/repair/propose", {"provider": "scripted"})
    assert status == 404
    assert "not found" in body["error"]


def test_approve_route_requires_authorize_and_identity(client, monkeypatch):
    base, repo = client
    _task(repo)

    def forbidden(**kwargs):
        raise AssertionError("must not execute without authorization")

    monkeypatch.setattr(web, "approve_stage", forbidden)

    status, body = _post(base, "/api/runs/og_stage_1/repair/approve", {"authorized_by": "tester", "repair_round": 1})
    assert status == 400
    assert "authorize" in body["error"]

    status, body = _post(
        base, "/api/runs/og_stage_1/repair/approve", {"authorize": True, "repair_round": 1}
    )
    assert status == 400
    assert "authorized_by" in body["error"]


def test_approve_route_validates_round(client, monkeypatch):
    base, repo = client
    _task(repo)
    monkeypatch.setattr(web, "approve_stage", lambda **kwargs: pytest.fail("must not run"))

    status, body = _post(
        base, "/api/runs/og_stage_1/repair/approve", {"authorize": True, "authorized_by": "tester"}
    )
    assert status == 400
    assert "repair_round" in body["error"]

    status, body = _post(
        base,
        "/api/runs/og_stage_1/repair/approve",
        {"authorize": True, "authorized_by": "tester", "repair_round": "one"},
    )
    assert status == 400
    assert "integer" in body["error"]


def test_approve_route_reports_approval_errors_as_400(client, monkeypatch):
    base, repo = client
    _task(repo)

    from oracle_guard.agent.authorization import ApprovalError

    def stale(**kwargs):
        raise ApprovalError("PROPOSAL_MISSING", "no proposal persisted for round 9")

    monkeypatch.setattr(web, "approve_stage", stale)
    status, body = _post(
        base,
        "/api/runs/og_stage_1/repair/approve",
        {"authorize": True, "authorized_by": "tester", "repair_round": 9},
    )
    assert status == 400
    assert "PROPOSAL_MISSING" in body["error"]


def test_approve_route_returns_quality_after_resume(client, monkeypatch):
    base, repo = client
    _task(repo)
    monkeypatch.setattr(
        web,
        "approve_stage",
        lambda **kwargs: {
            "stage": "approve",
            "task_id": "og_stage_1",
            "approval_token_id": "tok",
            "approval_resumed": True,
            "final_status": "REPAIR_VERIFIED",
            "repair_status": "REPAIR_VERIFIED",
            "repair_quality": {"verdict": "RECOVERED", "recovery_rate": 1.0},
            "reverification": {"decision": "NO_OBSERVED_REGRESSION"},
            "errors": [],
        },
    )
    status, body = _post(
        base,
        "/api/runs/og_stage_1/repair/approve",
        {"authorize": True, "authorized_by": "tester", "repair_round": 1},
    )
    assert status == 200
    assert body["repair_quality"]["verdict"] == "RECOVERED"
