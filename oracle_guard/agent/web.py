"""Local-only dashboard HTTP API for OracleGuard Agent.

The dashboard intentionally uses the Python standard library so a reviewer can
start it from the existing virtualenv without installing Node, Docker or a
database. It binds to 127.0.0.1 by default and exposes no public network service.
"""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse
from uuid import uuid4

from .agent_service import run_diagnosis
from .contracts import ExecutionBudget, TaskStatus
from .diagnosis_agent import ProviderConfigurationError
from .evaluation import build_task_trajectory, run_offline_eval
from .graph.web_repair import run_authorized_repair_via_graph
from .jobs import JobNotFound, JobNotResumable, JobRunner
from .knowledge import MODES as KNOWLEDGE_MODES
from .knowledge import KnowledgeStore, load_records, search as search_knowledge
from .guard_tools import AgentToolError, resolve_within
from .matrix_service import get_matrix_evidence, task_matrices
from .repair_service import apply_authorized_repair
from .sandbox import status_payload as sandbox_status
from .repair_stages import PROVIDERS as PATCH_PROVIDERS
from .repair_stages import approve_stage, propose_stage
from .authorization import ApprovalError
from .report_service import report_filename, render_acceptance_report, render_json_report
from .terminology import terminology_payload
from .web_security import (
    SECURITY_HEADERS,
    SecurityError,
    SecurityPolicy,
    check_host,
    check_write_request,
    inject_bootstrap,
)
from ..integrity import verify_verification_manifest
from ..preflight import runtime_preflight

TASK_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
DEFAULT_MANIFEST = "results/verification_manifests/S01_natural_list.json"
DEFAULT_REPAIRED_FILE = "fixtures/repairs/S01_M012_repaired_candidate.py"
SECURITY = SecurityPolicy()
STREAM_TERMINAL_STATUSES = {
    "REPAIR_VERIFIED",
    "REPAIR_BUDGET_EXHAUSTED",
    "AWAITING_REPAIR_AUTHORIZATION",
    "NEEDS_HUMAN",
    "FAILED",
    "COMPLETED",
}

from .dashboard_html import DASHBOARD_HTML

class HttpError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_optional_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _read_log_tail(path: Path, limit: int = 12_000) -> str:
    text = _read_text(path)
    return text[-limit:] if len(text) > limit else text


def _runs_root(repo: Path) -> Path:
    return resolve_within(repo, "agent_runs")


def _task_dir(repo: Path, task_id: str) -> Path:
    if not TASK_ID_RE.fullmatch(task_id):
        raise HttpError(400, "invalid task id")
    root = _runs_root(repo)
    path = (root / task_id).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_dir():
        raise HttpError(404, f"task not found: {task_id}")
    return path


def _run_summary(task_dir: Path) -> dict[str, Any] | None:
    task_path = task_dir / "task.json"
    if not task_path.is_file():
        return None
    task = _read_json(task_path)
    diagnosis_path = task_dir / "diagnosis.json"
    diagnosis = _read_json(diagnosis_path) if diagnosis_path.is_file() else {}
    return {
        "task_id": task.get("task_id", task_dir.name),
        "status": task.get("status"),
        "provider": task.get("provider"),
        "core_decision": task.get("core_decision"),
        "core_exit_code": task.get("core_exit_code"),
        "created_utc": task.get("created_utc"),
        "repair_round": task.get("repair_round", 0),
        "lost": diagnosis.get("lost", []),
        "mutation_score": diagnosis.get("mutation_score", {}),
    }


def _rounds(task_dir: Path) -> list[dict[str, Any]]:
    repair_root = task_dir / "repairs"
    if not repair_root.is_dir():
        return []
    items = []
    for directory in sorted(repair_root.glob("round_*")):
        result_path = directory / "repair_result.json"
        authorization_path = directory / "authorization.json"
        review_path = directory / "patch_review.json"
        candidate_audit_path = directory / "patch_candidate.json"
        items.append(
            {
                "round": directory.name.replace("round_", ""),
                "result": _read_json(result_path) if result_path.is_file() else None,
                "authorization": _read_json(authorization_path) if authorization_path.is_file() else None,
                "review": _read_json(review_path) if review_path.is_file() else None,
                "candidate_audit": _read_json(candidate_audit_path) if candidate_audit_path.is_file() else None,
                "summary": _read_text(directory / "repair_summary.md"),
                "diff": _read_text(directory / "repair.diff"),
                "logs": {
                    "stdout": _read_log_tail(directory / "verify.stdout.log"),
                    "stderr": _read_log_tail(directory / "verify.stderr.log"),
                    "timeout": _read_log_tail(directory / "verify.timeout.log"),
                },
            }
        )
    return items


def _read_events(task_dir: Path) -> list[dict[str, Any]]:
    path = task_dir / "events.jsonl"
    if not path.is_file():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def get_run_detail(repo: Path, task_id: str) -> dict[str, Any]:
    task_dir = _task_dir(repo, task_id)
    task_path = task_dir / "task.json"
    if not task_path.is_file():
        raise HttpError(404, "task.json missing")
    events = []
    events_path = task_dir / "events.jsonl"
    if events_path.is_file():
        for line in events_path.read_text(encoding="utf-8").splitlines()[-30:]:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    core_result = _read_optional_json(task_dir / "core" / "verify_result.json")
    if core_result is None:
        core_result = _read_optional_json(task_dir / "core" / "run_manifest.json")
    task = _read_json(task_path)
    diagnosis = _read_json(task_dir / "diagnosis.json") if (task_dir / "diagnosis.json").is_file() else None
    rounds = _rounds(task_dir)

    return {
        "task": task,
        "core_result": core_result,
        "diagnosis": diagnosis,
        "repair_task_markdown": _read_text(task_dir / "repair_task.md"),
        "summary_markdown": _read_text(task_dir / "summary.md"),
        "rounds": rounds,
        "trajectory": build_task_trajectory(
            task_dir,
            task=task,
            diagnosis=diagnosis,
            rounds=rounds,
        ),
        "events": events,
        "core_logs": {
            "stdout": _read_log_tail(task_dir / "verify.stdout.log"),
            "stderr": _read_log_tail(task_dir / "verify.stderr.log"),
            "timeout": _read_log_tail(task_dir / "verify.timeout.log"),
        },
        "matrices": task_matrices(repo, task_dir),
    }


def list_runs(repo: Path) -> list[dict[str, Any]]:
    root = _runs_root(repo)
    if not root.is_dir():
        return []
    summaries = [item for path in root.iterdir() if path.is_dir() and (item := _run_summary(path))]
    return sorted(summaries, key=lambda x: x.get("task_id", ""), reverse=True)


MANIFEST_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*\.json$")


def _manifest_summary(path: Path, repo: Path, source: str) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, json.JSONDecodeError):
        data = {}
    ids = data.get("expected_mutant_ids") or []
    tests = data.get("tests") or {}
    return {
        "path": str(path.relative_to(repo)).replace("\\", "/"),
        "name": path.stem,
        "function": data.get("function") or "",
        "expected_count": len(ids) if isinstance(ids, list) else 0,
        "has_t0": bool(tests.get("t0")),
        "has_t1": bool(tests.get("t1")),
        "note": data.get("note") or "",
        "source": source,
    }


def list_manifests(repo: Path) -> list[dict[str, Any]]:
    """List versioned and locally uploaded manifests available to this repo."""
    roots = [
        (repo / "results" / "verification_manifests", "versioned"),
        (repo / "agent_uploads" / "manifests", "uploaded"),
    ]
    items: list[dict[str, Any]] = []
    for root, source in roots:
        if not root.is_dir():
            continue
        for path in sorted(root.glob("*.json")):
            items.append(_manifest_summary(path, repo, source))
    return sorted(items, key=lambda item: item["path"])


def upload_manifest(repo: Path, body: dict[str, Any]) -> dict[str, Any]:
    raw_name = str(body.get("filename") or "uploaded-manifest.json")
    filename = Path(raw_name).name
    if not MANIFEST_NAME_RE.fullmatch(filename):
        raise HttpError(400, "filename must be a safe .json filename")

    content = body.get("content")
    if not isinstance(content, str) or not content.strip():
        raise HttpError(400, "manifest JSON content is required")
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise HttpError(400, f"invalid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise HttpError(400, "manifest must be a JSON object")

    upload_dir = resolve_within(repo, "agent_uploads/manifests")
    upload_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = upload_dir / f"{stamp}_{uuid4().hex[:8]}_{filename}"
    target.write_text(content, encoding="utf-8")
    return {"ok": True, "manifest": _manifest_summary(target, repo, "uploaded")}


def list_repair_candidates(repo: Path) -> list[dict[str, Any]]:
    root = repo / "fixtures" / "repairs"
    if not root.is_dir():
        return []
    items = []
    for path in sorted(root.glob("*.py")):
        if not path.is_file():
            continue
        items.append(
            {
                "path": str(path.relative_to(repo)).replace("\\", "/"),
                "name": path.name,
                "size": path.stat().st_size,
            }
        )
    return items


def preflight(repo: Path, body: dict[str, Any]) -> dict[str, Any]:
    manifest = resolve_within(repo, str(body.get("manifest") or DEFAULT_MANIFEST))
    if not manifest.is_file():
        raise AgentToolError(f"manifest not found: {manifest}")
    report = verify_verification_manifest(manifest, repo)
    return {
        "ok": report.ok,
        "checked": report.checked,
        "failures": report.failures,
        "detail": report.detail,
        "manifest": str(manifest),
    }


def runtime_preflight_api(repo: Path, body: dict[str, Any]) -> dict[str, Any]:
    manifest = resolve_within(repo, str(body.get("manifest") or DEFAULT_MANIFEST))
    if not manifest.is_file():
        raise AgentToolError(f"manifest not found: {manifest}")
    timeout = int(body.get("timeout_s") or 60)
    return runtime_preflight(manifest, repo, timeout_s=timeout)


def diagnose(repo: Path, body: dict[str, Any]) -> dict[str, Any]:
    manifest = str(body.get("manifest") or DEFAULT_MANIFEST)
    provider = str(body.get("provider") or "deterministic")
    request = str(body.get("request") or "")
    timeout = int(body.get("timeout_s") or 300)
    state = run_diagnosis(
        repo_root=repo,
        manifest_path=manifest,
        request=request,
        provider=provider,
        budget=ExecutionBudget(verify_timeout_s=timeout),
    )
    return state.model_dump(mode="json")


_JOB_RUNNERS: dict[str, JobRunner] = {}
_JOB_LOCK = threading.Lock()


def knowledge_payload(
    repo: Path,
    query: str,
    *,
    mode: str = "hybrid",
    top_k: int = 5,
    min_evidence: str = "VERIFIED",
) -> dict[str, Any]:
    """Search curated seed knowledge plus harvested task memory."""

    if mode not in KNOWLEDGE_MODES:
        raise HttpError(400, f"mode must be one of {', '.join(KNOWLEDGE_MODES)}")
    records = load_records(repo / "eval" / "knowledge_seed.jsonl", KnowledgeStore(repo).path)
    return {
        "mode": mode,
        "records": len(records),
        "min_evidence": min_evidence,
        "hits": search_knowledge(
            records, query, mode=mode, top_k=top_k, min_evidence=min_evidence
        ),
    }


def list_eval_case_files(repo: Path) -> list[dict[str, Any]]:
    """List the offline evaluation case files shipped under eval/."""

    items: list[dict[str, Any]] = []
    for path in sorted((repo / "eval").glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        route_cases = data.get("route_cases")
        trajectory_cases = data.get("trajectory_cases")
        route_count = len(route_cases) if isinstance(route_cases, list) else 0
        trajectory_count = len(trajectory_cases) if isinstance(trajectory_cases, list) else 0
        if not route_count and not trajectory_count:
            continue
        items.append(
            {
                "path": path.relative_to(repo).as_posix(),
                "schema_version": str(data.get("schema_version") or ""),
                "description": str(data.get("description") or ""),
                "route_cases": route_count,
                "trajectory_cases": trajectory_count,
            }
        )
    return items


def run_eval_api(repo: Path, body: dict[str, Any]) -> dict[str, Any]:
    """Run the deterministic offline evaluation and return its report."""

    case_path = str(body.get("case_path") or "").strip()
    resolved = "eval/agent_behavior_cases.json"
    if case_path:
        candidate = resolve_within(repo, case_path)
        if candidate.suffix != ".json" or not candidate.is_file():
            raise HttpError(400, f"case_path must be an existing .json file: {case_path}")
        resolved = candidate.relative_to(repo).as_posix()
    report = run_offline_eval(repo, case_path=resolved)
    payload = report.to_dict()
    payload["case_path"] = resolved
    payload["generated_at"] = datetime.now(timezone.utc).isoformat()
    payload["evidence_note"] = (
        "确定性离线评测：路由由规则函数判定，轨迹为策略用例，工具安全为注册表契约检查；"
        "不调用任何大模型，不代表模型通过率或线上成功率。"
    )
    return payload


def job_runner(repo: Path) -> JobRunner:
    """Return the process-wide background job runner for one repository."""

    key = str(repo)
    with _JOB_LOCK:
        runner = _JOB_RUNNERS.get(key)
        if runner is None:
            runner = JobRunner(repo, worker=lambda payload: diagnose(repo, payload))
            runner.recover()
            _JOB_RUNNERS[key] = runner
        return runner


def repair(repo: Path, task_id: str, body: dict[str, Any]) -> dict[str, Any]:
    task_dir = _task_dir(repo, task_id)
    if body.get("authorize") is not True:
        raise HttpError(400, "authorize must be true")
    authorized_by = str(body.get("authorized_by") or "").strip()
    if not authorized_by:
        raise HttpError(400, "authorized_by is required")
    repaired_file = str(body.get("repaired_file") or DEFAULT_REPAIRED_FILE)
    result = run_authorized_repair_via_graph(
        repo_root=repo,
        task_dir=task_dir,
        repaired_file=repaired_file,
        authorized_by=authorized_by,
        authorization_note=str(body.get("authorization_note") or ""),
        timeout_s=int(body.get("timeout_s") or 300),
        services={"apply_authorized_repair": apply_authorized_repair},
    )
    return result


def propose_repair(repo: Path, task_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Stage 1: generate + gate + review a candidate and stop for a human."""

    task_dir = _task_dir(repo, task_id)
    if not (task_dir / "task.json").is_file():
        raise HttpError(404, f"task not found: {task_id}")
    provider = str(body.get("provider") or "deepseek").strip().lower()
    if provider not in PATCH_PROVIDERS:
        raise HttpError(400, f"provider must be one of {PATCH_PROVIDERS}")
    try:
        return propose_stage(
            repo_root=repo,
            task_id=task_id,
            provider=provider,
            maintenance_request=str(body.get("request") or ""),
            timeout_s=int(body.get("timeout_s") or 300),
        )
    except ApprovalError as exc:
        raise HttpError(400, f"{exc.code}: {exc.message}") from exc


def approve_repair(repo: Path, task_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Stage 2: bind an approval token to the proposal and execute it."""

    task_dir = _task_dir(repo, task_id)
    if not (task_dir / "task.json").is_file():
        raise HttpError(404, f"task not found: {task_id}")
    if body.get("authorize") is not True:
        raise HttpError(400, "authorize must be true")
    authorized_by = str(body.get("authorized_by") or "").strip()
    if not authorized_by:
        raise HttpError(400, "authorized_by is required")
    try:
        repair_round = int(body.get("repair_round") or 0)
    except (TypeError, ValueError) as exc:
        raise HttpError(400, "repair_round must be an integer") from exc
    if repair_round <= 0:
        raise HttpError(400, "repair_round is required")
    try:
        return approve_stage(
            repo_root=repo,
            task_id=task_id,
            repair_round=repair_round,
            authorized_by=authorized_by,
            note=str(body.get("note") or ""),
            timeout_s=int(body.get("timeout_s") or 300),
        )
    except ApprovalError as exc:
        raise HttpError(400, f"{exc.code}: {exc.message}") from exc


def make_handler(repo: Path):
    class DashboardHandler(BaseHTTPRequestHandler):
        server_version = "OracleGuardAgent/0.3"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _security_headers(self) -> None:
            for name, value in SECURITY_HEADERS.items():
                self.send_header(name, value)

        def _send_json(self, status: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self._security_headers()
            self.end_headers()
            self.wfile.write(raw)

        def _send_html(self, html: str) -> None:
            raw = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self._security_headers()
            self.end_headers()
            self.wfile.write(raw)

        def _send_download(self, filename: str, content: str, content_type: str) -> None:
            raw = content.encode("utf-8")
            encoded_name = quote(filename)
            self.send_response(200)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header(
                "Content-Disposition",
                f"attachment; filename=\"{filename}\"; filename*=UTF-8''{encoded_name}",
            )
            self.send_header("Content-Length", str(len(raw)))
            self._security_headers()
            self.end_headers()
            self.wfile.write(raw)

        def _check_loopback_host(self) -> None:
            try:
                check_host(self.headers.get("Host", ""))
            except SecurityError as exc:
                raise HttpError(exc.status, exc.message) from exc

        def _check_write_request(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            try:
                check_write_request(self.headers, length, SECURITY)
            except SecurityError as exc:
                raise HttpError(exc.status, exc.message) from exc

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            if length > SECURITY.max_body_bytes:
                raise HttpError(413, "request body too large")
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise HttpError(400, f"invalid JSON: {exc}") from exc
            if not isinstance(data, dict):
                raise HttpError(400, "JSON object required")
            return data

        def _stream_task_events(self, task_id: str, since: int, timeout_s: float) -> None:
            """Server-sent events over a task's events.jsonl, ending at a terminal status."""

            task_dir = _task_dir(repo, task_id)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            cursor = max(int(since), 0)
            deadline = time.monotonic() + max(float(timeout_s), 1.0)
            try:
                while True:
                    events = _read_events(task_dir)
                    for index in range(cursor, len(events)):
                        payload = {"seq": index + 1, "event": events[index]}
                        chunk = (
                            f"id: {index + 1}\n"
                            f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                        )
                        self.wfile.write(chunk.encode("utf-8"))
                    cursor = len(events)
                    task_path = task_dir / "task.json"
                    task = _read_json(task_path) if task_path.is_file() else {}
                    status = str(task.get("status") or "")
                    if status in STREAM_TERMINAL_STATUSES or time.monotonic() >= deadline:
                        tail = json.dumps(
                            {
                                "status": status,
                                "events": cursor,
                                "reason": "terminal" if status in STREAM_TERMINAL_STATUSES else "timeout",
                            },
                            ensure_ascii=False,
                        )
                        self.wfile.write(f"event: end\ndata: {tail}\n\n".encode("utf-8"))
                        self.wfile.flush()
                        return
                    self.wfile.flush()
                    time.sleep(0.5)
            except (BrokenPipeError, ConnectionResetError):
                return

        def do_GET(self) -> None:  # noqa: N802
            try:
                self._check_loopback_host()
                parsed = urlparse(self.path)
                path = parsed.path
                if path == "/":
                    self._send_html(DASHBOARD_HTML)
                elif path == "/api/session":
                    self._send_json(200, SECURITY.session_payload())
                elif path == "/api/health":
                    self._send_json(200, {"ok": True, "service": "oracle-guard-agent"})
                elif path == "/api/sandbox":
                    self._send_json(200, sandbox_status())
                elif path == "/api/terminology":
                    self._send_json(200, terminology_payload())
                elif path == "/api/runs":
                    self._send_json(200, list_runs(repo))
                elif path == "/api/manifests":
                    self._send_json(200, {"manifests": list_manifests(repo)})
                elif path == "/api/repair-candidates":
                    self._send_json(200, {"candidates": list_repair_candidates(repo)})
                elif path == "/api/jobs":
                    self._send_json(200, {"jobs": job_runner(repo).list()})
                elif stream_match := re.fullmatch(r"/api/streams/tasks/([A-Za-z0-9_-]+)", path):
                    params = parse_qs(parsed.query)
                    self._stream_task_events(
                        stream_match.group(1),
                        since=int(params.get("since", ["0"])[0] or 0),
                        timeout_s=min(float(params.get("timeout_s", ["20"])[0] or 20), 30.0),
                    )
                elif path == "/api/eval/cases":
                    self._send_json(200, {"cases": list_eval_case_files(repo)})
                elif path == "/api/knowledge":
                    params = parse_qs(parsed.query)
                    self._send_json(
                        200,
                        knowledge_payload(
                            repo,
                            params.get("q", [""])[0],
                            mode=params.get("mode", ["hybrid"])[0],
                            top_k=int(params.get("top_k", ["5"])[0]),
                            min_evidence=params.get("min_evidence", ["VERIFIED"])[0],
                        ),
                    )
                elif job_match := re.fullmatch(r"/api/jobs/([A-Za-z0-9_-]+)", path):
                    self._send_json(200, job_runner(repo).get(job_match.group(1)))
                elif report_match := re.fullmatch(
                    r"/api/runs/([A-Za-z0-9_-]+)/report", path
                ):
                    report_format = parse_qs(parsed.query).get("format", ["md"])[0]
                    if report_format not in {"md", "json"}:
                        raise HttpError(400, "format must be md or json")
                    task_id = report_match.group(1)
                    detail = get_run_detail(repo, task_id)
                    filename = report_filename(task_id, report_format)
                    if report_format == "json":
                        self._send_download(
                            filename,
                            render_json_report(detail),
                            "application/json",
                        )
                    else:
                        self._send_download(
                            filename,
                            render_acceptance_report(detail),
                            "text/markdown",
                        )
                elif evidence_match := re.fullmatch(
                    r"/api/runs/([A-Za-z0-9_-]+)/evidence/(M\d{3,})", path
                ):
                    task_dir = _task_dir(repo, evidence_match.group(1))
                    matrix_key = parse_qs(parsed.query).get("matrix", ["initial"])[0]
                    evidence = get_matrix_evidence(
                        task_dir, matrix_key, evidence_match.group(2)
                    )
                    self._send_json(200, evidence)
                elif match := re.fullmatch(r"/api/runs/([A-Za-z0-9_-]+)", path):
                    self._send_json(200, get_run_detail(repo, match.group(1)))
                else:
                    self._send_json(404, {"error": "not found"})
            except HttpError as exc:
                self._send_json(exc.status, {"error": str(exc)})
            except JobNotFound as exc:
                self._send_json(404, {"error": f"job not found: {exc}"})
            except AgentToolError as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001 - local API boundary
                self._send_json(500, {"error": f"{type(exc).__name__}: {exc}"})

        def do_POST(self) -> None:  # noqa: N802
            try:
                self._check_write_request()
                path = urlparse(self.path).path
                body = self._body()
                if path == "/api/diagnose":
                    self._send_json(200, diagnose(repo, body))
                elif path == "/api/manifests/upload":
                    self._send_json(200, upload_manifest(repo, body))
                elif path == "/api/preflight":
                    self._send_json(200, preflight(repo, body))
                elif path == "/api/runtime-preflight":
                    self._send_json(200, runtime_preflight_api(repo, body))
                elif propose_match := re.fullmatch(r"/api/runs/([A-Za-z0-9_-]+)/repair/propose", path):
                    self._send_json(200, propose_repair(repo, propose_match.group(1), body))
                elif approve_match := re.fullmatch(r"/api/runs/([A-Za-z0-9_-]+)/repair/approve", path):
                    self._send_json(200, approve_repair(repo, approve_match.group(1), body))
                elif match := re.fullmatch(r"/api/runs/([A-Za-z0-9_-]+)/repair", path):
                    self._send_json(200, repair(repo, match.group(1), body))
                elif path == "/api/eval/run":
                    self._send_json(200, run_eval_api(repo, body))
                elif resume_match := re.fullmatch(
                    r"/api/jobs/([A-Za-z0-9_-]+)/resume", path
                ):
                    record = job_runner(repo).resume(
                        resume_match.group(1), reason=str(body.get("reason") or "").strip()
                    )
                    self._send_json(202, record)
                elif path == "/api/jobs":
                    if not str(body.get("manifest") or "").strip():
                        raise HttpError(400, "manifest is required for a background diagnosis job")
                    record = job_runner(repo).submit(
                        kind="diagnose",
                        payload=body,
                        idempotency_key=str(body.get("idempotency_key") or "").strip() or None,
                        timeout_s=int(body.get("timeout_s") or 300),
                    )
                    self._send_json(202, record)
                else:
                    self._send_json(404, {"error": "not found"})
            except HttpError as exc:
                self._send_json(exc.status, {"error": str(exc)})
            except JobNotFound as exc:
                self._send_json(404, {"error": f"job not found: {exc}"})
            except JobNotResumable as exc:
                self._send_json(409, {"error": str(exc)})
            except (AgentToolError, ProviderConfigurationError) as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001 - local API boundary
                self._send_json(500, {"error": f"{type(exc).__name__}: {exc}"})

    return DashboardHandler


def serve(repo_root: str | Path, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    repo = Path(repo_root).resolve()
    global DASHBOARD_HTML
    DASHBOARD_HTML = inject_bootstrap(DASHBOARD_HTML, SECURITY)
    httpd = ThreadingHTTPServer((host, port), make_handler(repo))
    return httpd
