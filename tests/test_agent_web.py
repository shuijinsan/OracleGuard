from __future__ import annotations

import json
import socket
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


def _session_token(base: str) -> str:
    with urlopen(base + "/api/session", timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))["token"]


def _post(base: str, path: str, payload: dict):
    request = Request(
        base + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-OracleGuard-Token": _session_token(base),
        },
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
    assert "/api/manifests/upload" in html
    assert "/api/repair-candidates" in html
    assert "retryDiagnose" in html

    status, _, body = _get(base, "/api/runs")
    assert status == 200
    assert json.loads(body) == []


def test_terminology_endpoint_exposes_business_labels(client):
    base, _ = client
    status, _, body = _get(base, "/api/terminology")
    assert status == 200
    terms = json.loads(body)["terms"]
    assert terms["field"]["manifest"] == "验收配置文件"
    assert terms["category"]["LOST"] == "原有检出能力丢失"
    assert terms["decision"]["REGRESSION"] == "发现质量退化"


def test_manifest_list_reports_versioned_configs(client):
    base, repo = client
    folder = repo / "results" / "verification_manifests"
    folder.mkdir(parents=True)
    (folder / "S01_demo.json").write_text(
        json.dumps(
            {
                "function": "natural_list",
                "expected_mutant_ids": ["M001", "M002"],
                "tests": {"t0": "t0.py", "t1": "t1.py"},
                "note": "demo",
            }
        ),
        encoding="utf-8",
    )

    status, _, body = _get(base, "/api/manifests")

    assert status == 200
    manifests = json.loads(body)["manifests"]
    assert manifests == [
        {
            "path": "results/verification_manifests/S01_demo.json",
            "name": "S01_demo",
            "function": "natural_list",
            "expected_count": 2,
            "has_t0": True,
            "has_t1": True,
            "note": "demo",
            "source": "versioned",
        }
    ]


def test_manifest_upload_validates_json_and_lists_uploaded_file(client):
    base, repo = client
    payload = {
        "filename": "custom-manifest.json",
        "content": json.dumps(
            {
                "function": "custom",
                "expected_mutant_ids": ["M001"],
                "tests": {"t0": "t0.py", "t1": "t1.py"},
            }
        ),
    }

    status, body = _post(base, "/api/manifests/upload", payload)

    assert status == 200
    manifest = body["manifest"]
    assert manifest["source"] == "uploaded"
    assert manifest["path"].startswith("agent_uploads/manifests/")
    assert manifest["expected_count"] == 1
    assert (repo / manifest["path"]).is_file()

    status, _, list_body = _get(base, "/api/manifests")
    assert status == 200
    paths = [item["path"] for item in json.loads(list_body)["manifests"]]
    assert manifest["path"] in paths


def test_manifest_upload_rejects_invalid_json_and_unsafe_name(client):
    base, _ = client

    status, body = _post(
        base,
        "/api/manifests/upload",
        {"filename": "bad.json", "content": "{not json"},
    )
    assert status == 400
    assert "invalid JSON" in body["error"]

    status, body = _post(
        base,
        "/api/manifests/upload",
        {"filename": "bad.txt", "content": "{}"},
    )
    assert status == 400
    assert ".json" in body["error"]


def test_repair_candidate_list_only_returns_python_files(client):
    base, repo = client
    folder = repo / "fixtures" / "repairs"
    folder.mkdir(parents=True)
    (folder / "S01_repair.py").write_text("# candidate\n", encoding="utf-8")
    (folder / "notes.txt").write_text("not code", encoding="utf-8")

    status, _, body = _get(base, "/api/repair-candidates")

    assert status == 200
    candidates = json.loads(body)["candidates"]
    expected_size = (folder / "S01_repair.py").stat().st_size
    assert candidates == [
        {
            "path": "fixtures/repairs/S01_repair.py",
            "name": "S01_repair.py",
            "size": expected_size,
        }
    ]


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
    (round_dir / "verify.stderr.log").write_text("repair stderr evidence\n", encoding="utf-8")

    status, _, body = _get(base, "/api/runs/og_demo_1")
    assert status == 200
    data = json.loads(body)
    assert data["task"]["task_id"] == "og_demo_1"
    assert data["diagnosis"]["gained"] == ["M006"]
    assert data["rounds"][0]["diff"] == "+ restored case"
    assert "repair stderr evidence" in data["rounds"][0]["logs"]["stderr"]


def test_failed_run_detail_returns_error_logs_and_events(client):
    base, repo = client
    task_dir = repo / "agent_runs" / "og_failed_1"
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps(
            {
                "task_id": "og_failed_1",
                "status": "FAILED",
                "error": "verify_result.json unreadable: JSONDecodeError",
                "repo_root": str(repo),
                "manifest_path": "manifest.json",
                "task_dir": str(task_dir),
                "events_path": str(task_dir / "events.jsonl"),
            }
        ),
        encoding="utf-8",
    )
    (task_dir / "verify.stderr.log").write_text("pytest crashed\n", encoding="utf-8")
    (task_dir / "events.jsonl").write_text(
        json.dumps({"type": "verify_failed", "data": {"error": "bad json"}}) + "\n",
        encoding="utf-8",
    )

    status, _, body = _get(base, "/api/runs/og_failed_1")
    assert status == 200
    data = json.loads(body)
    assert data["task"]["status"] == "FAILED"
    assert "JSONDecodeError" in data["task"]["error"]
    assert "pytest crashed" in data["core_logs"]["stderr"]
    assert data["events"][0]["type"] == "verify_failed"


def test_inconclusive_run_detail_reads_preflight_manifest(client):
    base, repo = client
    task_dir = repo / "agent_runs" / "og_inconclusive_1"
    core_dir = task_dir / "core"
    core_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps(
            {
                "task_id": "og_inconclusive_1",
                "status": "NEEDS_HUMAN",
                "core_decision": "INCONCLUSIVE",
                "repo_root": str(repo),
                "manifest_path": "manifest.json",
                "task_dir": str(task_dir),
                "events_path": str(task_dir / "events.jsonl"),
            }
        ),
        encoding="utf-8",
    )
    (core_dir / "run_manifest.json").write_text(
        json.dumps(
            {
                "decision": "INCONCLUSIVE",
                "reason": "baseline_preflight",
                "preflight": {"t1": {"status": "ERROR", "tests": 1, "errors": 1}},
                "excluded": {"t1_invalid": [{"id": "M012", "status": "ERROR"}]},
            }
        ),
        encoding="utf-8",
    )

    status, _, body = _get(base, "/api/runs/og_inconclusive_1")
    assert status == 200
    data = json.loads(body)
    assert data["core_result"]["reason"] == "baseline_preflight"
    assert data["core_result"]["preflight"]["t1"]["errors"] == 1
    assert data["core_result"]["excluded"]["t1_invalid"][0]["id"] == "M012"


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


def test_preflight_endpoint_reports_integrity(client, monkeypatch):
    base, repo = client
    manifest = repo / "manifest.json"
    manifest.write_text(json.dumps({"schema_version": "og.verify.v1"}), encoding="utf-8")

    class FakeReport:
        ok = True
        checked = 44
        failures = []
        detail = {"expected_mutant_ids": 11}

    monkeypatch.setattr(web, "verify_verification_manifest", lambda path, root: FakeReport())
    status, body = _post(base, "/api/preflight", {"manifest": "manifest.json"})

    assert status == 200
    assert body["ok"] is True
    assert body["checked"] == 44
    assert body["detail"]["expected_mutant_ids"] == 11


def test_runtime_preflight_endpoint(client, monkeypatch):
    base, repo = client
    manifest = repo / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")

    def fake_runtime_preflight(path, root, timeout_s=60):
        return {
            "ok": True,
            "stage": "runtime",
            "checked": 30,
            "checks": {"t0": {"tests": 8}, "t1": {"tests": 10}},
        }

    monkeypatch.setattr(web, "runtime_preflight", fake_runtime_preflight)
    status, body = _post(base, "/api/runtime-preflight", {"manifest": "manifest.json"})

    assert status == 200
    assert body["ok"] is True
    assert body["checks"]["t1"]["tests"] == 10


def test_preflight_missing_manifest_returns_400(client):
    base, _ = client
    status, body = _post(base, "/api/preflight", {"manifest": "missing.json"})
    assert status == 400
    assert "not found" in body["error"]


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


def _persisted_repair_task(repo: Path, task_id: str) -> Path:
    from oracle_guard.integrity import file_sha

    t1 = repo / "t1_test.py"
    t1.write_text("def test_t1():\n    assert True\n", encoding="utf-8")
    manifest = repo / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": "og.verify.v1",
                "function": "natural_list",
                "baseline": {"path": "baseline.py", "sha256_bytes": "baseline"},
                "tests": {
                    "t0": {"path": "t1_test.py", "sha256_bytes": file_sha(t1)},
                    "t1": {"path": "t1_test.py", "sha256_bytes": file_sha(t1)},
                },
                "mutants": {"path": "mutants.json", "sha256_bytes": "mutants"},
                "expected_mutant_ids": ["M012"],
            }
        ),
        encoding="utf-8",
    )
    (repo / "repair_candidate.py").write_text(
        "def test_t1():\n    assert True\n\n\ndef test_m012():\n    assert True\n",
        encoding="utf-8",
    )
    task_dir = repo / "agent_runs" / task_id
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps(
            {
                "task_id": task_id,
                "status": "AWAITING_REPAIR_AUTHORIZATION",
                "repo_root": str(repo),
                "manifest_path": str(manifest),
                "task_dir": str(task_dir),
                "events_path": str(task_dir / "events.jsonl"),
                "core_decision": "REGRESSION",
                "core_exit_code": 1,
                "lost": ["M012"],
                "repair_round": 0,
                "budget": {"max_repair_rounds": 2},
            }
        ),
        encoding="utf-8",
    )
    return task_dir


def test_repair_endpoint_returns_verified_result(client, monkeypatch):
    base, repo = client
    task_id = "og_repair_ok"
    task_dir = _persisted_repair_task(repo, task_id)

    def fake_repair(**kwargs):
        return RepairResult(
            task_id=task_id,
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
            repair_manifest_path=str(task_dir / "repairs" / "round_1" / "repair_manifest.json"),
            verify_dir=str(task_dir / "verify"),
            core_exit_code=0,
            core_decision="NO_OBSERVED_REGRESSION",
            lost=[],
        )

    monkeypatch.setattr(web, "apply_authorized_repair", fake_repair)
    status, body = _post(
        base,
        f"/api/runs/{task_id}/repair",
        {
            "authorize": True,
            "authorized_by": "tester",
            "authorization_note": "ok",
            "repaired_file": "repair_candidate.py",
        },
    )

    assert status == 200
    assert body["status"] == "REPAIR_VERIFIED"
    assert body["lost"] == []
    assert body["graph"]["final_status"] == "REPAIR_VERIFIED"
    assert (task_dir / "trace.jsonl").is_file()


def test_markdown_and_json_report_export(client):
    base, repo = client
    task_dir = repo / "agent_runs" / "og_report_1"
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps(
            {
                "task_id": "og_report_1",
                "status": "AWAITING_REPAIR_AUTHORIZATION",
                "core_decision": "REGRESSION",
                "core_exit_code": 1,
                "manifest_path": "results/manifest.json",
            }
        ),
        encoding="utf-8",
    )
    (task_dir / "diagnosis.json").write_text(
        json.dumps(
            {
                "task_id": "og_report_1",
                "decision": "REGRESSION",
                "lost": ["M012"],
                "gained": ["M006"],
                "retained": ["M010"],
                "mutation_score": {"t0": 0.6363636, "t1": 0.9090909},
                "explanation": {"summary": "M012 的二元列表断言被删除。", "repair_steps": ["恢复参数化用例"]},
                "evidence": [
                    {
                        "mutant_id": "M012",
                        "t0_status": "KILLED",
                        "t1_status": "SURVIVED",
                        "t0_tests": 8,
                        "t1_tests": 10,
                        "t0_failures": 2,
                        "t1_failures": 0,
                        "t0_failure_evidence": ["AssertionError: 'b and b' == 'a and b'"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    request = Request(base + "/api/runs/og_report_1/report?format=md")
    with urlopen(request, timeout=10) as response:
        markdown = response.read().decode("utf-8")
        disposition = response.headers.get("Content-Disposition", "")
        content_type = response.headers.get("Content-Type", "")

    assert response.status == 200
    assert "text/markdown" in content_type
    assert "oracleguard-og_report_1-acceptance.md" in disposition
    assert "OracleGuard 验收报告" in markdown
    assert "REGRESSION" in markdown
    assert "M012" in markdown
    assert "63.6%" in markdown and "90.9%" in markdown
    assert "恢复参数化用例" in markdown

    status, _, body = _get(base, "/api/runs/og_report_1/report?format=json")
    assert status == 200
    assert json.loads(body)["diagnosis"]["lost"] == ["M012"]


def test_report_export_rejects_unknown_format(client):
    base, _ = client
    request = Request(base + "/api/runs/og_x/report?format=xml")
    try:
        urlopen(request, timeout=10)
        raise AssertionError("expected HTTP 400")
    except HTTPError as exc:
        assert exc.code == 400
        payload = json.loads(exc.read().decode("utf-8"))
        assert "format" in payload["error"]


def test_run_detail_builds_interactive_matrix(client):
    base, repo = client
    task_dir = repo / "agent_runs" / "og_matrix_1"
    verify_dir = task_dir / "core"
    verify_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps({"task_id": "og_matrix_1", "status": "AWAITING_REPAIR_AUTHORIZATION"}),
        encoding="utf-8",
    )
    (verify_dir / "verify_result.json").write_text(
        json.dumps(
            {
                "decision": "REGRESSION",
                "exit_code": 1,
                "mutation_score": {"t0": 0.636, "t1": 0.909},
                "lost": ["M012"],
                "gained": ["M006"],
                "retained": [],
                "expected_mutant_ids": ["M006", "M012"],
                "events": [
                    {"mutant_id": "M006", "t0": "SURVIVED", "t1": "KILLED"},
                    {"mutant_id": "M012", "t0": "KILLED", "t1": "SURVIVED"},
                ],
            }
        ),
        encoding="utf-8",
    )
    mutant_dir = repo / "mutants"
    mutant_dir.mkdir()
    (mutant_dir / "manifest.json").write_text(
        json.dumps(
            {
                "records": [
                    {
                        "mutant_id": "M012",
                        "function": "natural_list",
                        "fault_description": "uses last item twice",
                        "witness_input": ["a", "b"],
                        "expected_original": "a and b",
                        "expected_mutant": "b and b",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    status, _, body = _get(base, "/api/runs/og_matrix_1")
    assert status == 200
    data = json.loads(body)
    matrix = data["matrices"][0]
    assert matrix["key"] == "initial"
    assert matrix["counts"]["LOST"] == 1
    assert matrix["counts"]["GAINED"] == 1
    m012 = next(item for item in matrix["items"] if item["mutant_id"] == "M012")
    assert m012["category"] == "LOST"
    assert m012["fault_description"] == "uses last item twice"
    assert m012["witness_input"] == ["a", "b"]
    assert m012["expected_original"] == "a and b"
    assert m012["expected_mutant"] == "b and b"


def test_matrix_evidence_endpoint(client, monkeypatch):
    base, repo = client
    task_dir = repo / "agent_runs" / "og_evidence_1"
    (task_dir / "core").mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps({"task_id": "og_evidence_1", "status": "AWAITING_REPAIR_AUTHORIZATION"}),
        encoding="utf-8",
    )

    def fake_evidence(task_dir_arg, matrix_key, mutant_id):
        assert matrix_key == "initial"
        assert mutant_id == "M012"
        return {"mutant_id": "M012", "t0_status": "KILLED", "t1_status": "SURVIVED"}

    monkeypatch.setattr(web, "get_matrix_evidence", fake_evidence)
    status, _, body = _get(base, "/api/runs/og_evidence_1/evidence/M012?matrix=initial")
    body = json.loads(body)
    assert status == 200
    assert body["t1_status"] == "SURVIVED"


def test_loopback_host_validation_rejects_foreign_host(client):
    base, _ = client
    host, port = base.replace("http://", "").split(":")
    with socket.create_connection((host, int(port)), timeout=10) as sock:
        sock.sendall(
            b"GET /api/health HTTP/1.1\r\n"
            b"Host: oracleguard.example\r\n"
            b"Connection: close\r\n\r\n"
        )
        raw = sock.recv(4096).decode("utf-8", errors="replace")

    assert "403" in raw.splitlines()[0]
