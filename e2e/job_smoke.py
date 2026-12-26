"""HTTP smoke test for the single-machine background job path (A008 slice 1).

Runs the real dashboard server, submits one background diagnosis job through
``POST /api/jobs``, polls it, then re-submits the same idempotency key and checks
that the settled job is reused instead of launching a second Core run.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from oracle_guard.agent import web  # noqa: E402

MANIFEST = "results/verification_manifests/S01_natural_list.json"


def _post(base: str, path: str, payload: dict):
    request = Request(
        base + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def _get(base: str, path: str):
    try:
        with urlopen(base + path, timeout=30) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def main() -> int:
    httpd = web.serve(ROOT, host="127.0.0.1", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address
    base = f"http://{host}:{port}"
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")

    try:
        status, payload = _post(
            base,
            "/api/jobs",
            {
                "manifest": MANIFEST,
                "request": "S01 background job smoke",
                "provider": "deterministic",
                "timeout_s": 300,
                "idempotency_key": "e2e-job-smoke",
            },
        )
        check("submit_http_202", status == 202, f"status={status}")
        job_id = payload.get("job_id")
        check("submit_returns_job_id", bool(job_id), str(job_id))

        final: dict = {}
        deadline = time.time() + 300
        while time.time() < deadline:
            _, final = _get(base, f"/api/jobs/{job_id}")
            if final.get("status") in {"SUCCEEDED", "FAILED", "CANCELLED", "INTERRUPTED"}:
                break
            time.sleep(1.0)

        check("job_succeeded", final.get("status") == "SUCCEEDED", str(final.get("status")))
        task_id = final.get("task_id") or ""
        check("job_records_task_id", bool(task_id), task_id)
        check("job_started_and_finished", bool(final.get("started_at")) and bool(final.get("finished_at")))

        task_dir = ROOT / "agent_runs" / task_id
        check("task_dir_exists", task_dir.is_dir(), str(task_dir))

        status, task_detail = _get(base, f"/api/runs/{task_id}")
        check(
            "task_status_regression",
            task_detail.get("task", {}).get("status") == "AWAITING_REPAIR_AUTHORIZATION"
            or task_detail.get("task", {}).get("core_decision") == "REGRESSION",
            str(task_detail.get("task", {}).get("core_decision")),
        )

        status, repeated = _post(
            base,
            "/api/jobs",
            {
                "manifest": MANIFEST,
                "request": "S01 background job smoke",
                "provider": "deterministic",
                "idempotency_key": "e2e-job-smoke",
            },
        )
        check(
            "idempotent_resubmit",
            status == 202 and repeated.get("reused") is True and repeated.get("job_id") == job_id,
            f"status={status} reused={repeated.get('reused')}",
        )

        status, listing = _get(base, "/api/jobs")
        ids = [item.get("job_id") for item in listing.get("jobs", [])]
        check("jobs_listing_has_one", ids.count(job_id) == 1, f"jobs={len(ids)}")
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)

    passed = sum(1 for _, ok, _ in checks if ok)
    print(f"\n{passed}/{len(checks)} checks passed")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
