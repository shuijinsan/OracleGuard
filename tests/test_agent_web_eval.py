from __future__ import annotations

import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from oracle_guard.agent import web

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client():
    httpd = web.serve(REPO_ROOT, host="127.0.0.1", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def _get(url: str) -> dict:
    with urlopen(url, timeout=30) as response:
        assert response.status == 200
        return json.loads(response.read().decode("utf-8"))


def _token(base: str) -> str:
    with urlopen(base + "/api/session", timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))["token"]


def _post(url: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    base = url.split("/api/")[0]
    request = Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "X-OracleGuard-Token": _token(base)},
    )
    with urlopen(request, timeout=60) as response:
        assert response.status == 200
        return json.loads(response.read().decode("utf-8"))


def _post_error(url: str, payload: dict) -> int:
    data = json.dumps(payload).encode("utf-8")
    base = url.split("/api/")[0]
    request = Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "X-OracleGuard-Token": _token(base)},
    )
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=30)
    return error.value.code


def test_case_files_list_only_behavior_suites(client):
    payload = _get(f"{client}/api/eval/cases")
    paths = [item["path"] for item in payload["cases"]]

    assert paths == ["eval/agent_behavior_cases.json"]
    suite = payload["cases"][0]
    assert suite["route_cases"] >= 15
    assert suite["trajectory_cases"] >= 6
    assert suite["schema_version"] == "og.agent_behavior_cases.v1"


def test_eval_run_reports_all_metrics(client):
    report = _post(f"{client}/api/eval/run", {})

    assert report["all_passed"] is True
    assert report["case_path"] == "eval/agent_behavior_cases.json"
    assert report["route"]["failed"] == 0
    assert report["route"]["passed"] == report["route"]["total"]
    assert report["trajectory"]["failed"] == 0
    assert report["tool_safety"]["passed"] is True
    assert len(report["cases"]) == report["route"]["total"] + report["trajectory"]["total"]
    assert all(case["kind"] in {"route", "trajectory"} for case in report["cases"])
    assert report["generated_at"]
    assert "不调用任何大模型" in report["evidence_note"]


def test_eval_run_is_deterministic(client):
    first = _post(f"{client}/api/eval/run", {"case_path": "eval/agent_behavior_cases.json"})
    second = _post(f"{client}/api/eval/run", {"case_path": "eval/agent_behavior_cases.json"})

    assert first["route"] == second["route"]
    assert first["trajectory"] == second["trajectory"]
    assert [case["id"] for case in first["cases"]] == [case["id"] for case in second["cases"]]


def test_eval_run_rejects_escaping_case_path(client):
    assert _post_error(f"{client}/api/eval/run", {"case_path": "../../etc/passwd.json"}) == 400


def test_eval_run_rejects_missing_case_path(client):
    assert _post_error(f"{client}/api/eval/run", {"case_path": "eval/missing.json"}) == 400


def test_eval_run_rejects_non_json_case_path(client):
    assert _post_error(f"{client}/api/eval/run", {"case_path": "README.md"}) == 400
