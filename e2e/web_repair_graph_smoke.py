"""HTTP end-to-end smoke: diagnose then authorized repair through the graph runtime.

This script runs the real Core verification twice (initial acceptance and
same-scope repair rerun), so it is slower than the unit tests and is not part of
``pytest``.  It proves that the Web repair entry now produces LangGraph events,
node spans and a structured Reviewer audit for a real task.
"""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from oracle_guard.agent import web  # noqa: E402

MANIFEST = "results/verification_manifests/S01_natural_list.json"
CANDIDATE = "fixtures/repairs/S01_M012_repaired_candidate.py"


def post(base: str, path: str, payload: dict, *, timeout: int = 900):
    request = Request(
        base + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def main() -> int:
    repo = Path(__file__).resolve().parents[1]
    httpd = web.serve(repo, host="127.0.0.1", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address
    base = f"http://{host}:{port}"
    checks: list[tuple[str, bool, str]] = []
    try:
        status, task = post(
            base,
            "/api/diagnose",
            {
                "manifest": MANIFEST,
                "request": "S01 natural_list 变异回归验证",
                "provider": "deterministic",
                "timeout_s": 300,
            },
        )
        checks.append(("diagnose_http_200", status == 200, f"status={status}"))
        task_id = task["task_id"]
        checks.append(
            ("diagnose_regression", task.get("status") == "AWAITING_REPAIR_AUTHORIZATION", task.get("status", ""))
        )

        status, repaired = post(
            base,
            f"/api/runs/{task_id}/repair",
            {
                "authorize": True,
                "authorized_by": "e2e-graph-repair",
                "authorization_note": "E2E：S01 M012 修复候选，经 LangGraph 授权节点执行",
                "repaired_file": CANDIDATE,
                "timeout_s": 300,
            },
            timeout=900,
        )
        checks.append(("repair_http_200", status == 200, f"status={status}"))
        checks.append(("repair_verified", repaired.get("status") == "REPAIR_VERIFIED", repaired.get("status", "")))
        checks.append(("repair_lost_empty", repaired.get("lost") == [], str(repaired.get("lost"))))
        graph = repaired.get("graph") or {}
        checks.append(
            (
                "graph_final_verified",
                graph.get("final_status") == "REPAIR_VERIFIED" and graph.get("repair_applied") is True,
                json.dumps({k: graph.get(k) for k in ("final_status", "repair_applied", "repair_round")}, ensure_ascii=False),
            )
        )

        task_dir = repo / "agent_runs" / task_id
        trace_path = task_dir / "trace.jsonl"
        spans = [
            json.loads(line)
            for line in trace_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ] if trace_path.is_file() else []
        checks.append(
            (
                "trace_has_apply_span",
                any(span.get("name") == "graph:apply_repair" and span.get("status") == "ok" for span in spans),
                f"spans={len(spans)}",
            )
        )
        events = [
            json.loads(line)
            for line in (task_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        checks.append(
            (
                "events_have_graph_nodes",
                sum(1 for item in events if item.get("type") == "graph_node_completed") >= 3,
                f"graph_events={sum(1 for item in events if item.get('type') == 'graph_node_completed')}",
            )
        )
        round_dir = task_dir / "repairs" / "round_1"
        checks.append(("review_audit_saved", (round_dir / "patch_review.json").is_file(), str(round_dir)))
        checks.append(
            ("checkpoint_saved", (task_dir / "graph_checkpoints.sqlite").is_file(), str(task_dir))
        )
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)

    failed = [name for name, ok, _ in checks if not ok]
    for name, ok, detail in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
