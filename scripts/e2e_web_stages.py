"""Real HTTP end-to-end: diagnose → propose → approve → detail over the dashboard API.

Runs against the real S01 Core in a throwaway task.  The patch generator is the
documented `scripted` stand-in so the loop costs no model tokens; everything else
(Core subprocesses, gate, token, reverification, quality metrics) is real.
"""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

REPO = Path(r"C:\Users\mijj5\Downloads\WINTER2027\projects\PRJ-01_OracleGuard\OracleGuard-github-audit")
sys.path.insert(0, str(REPO))

from oracle_guard.agent import web  # noqa: E402


def main() -> int:
    httpd = web.serve(REPO, host="127.0.0.1", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address
    base = f"http://{host}:{port}"
    try:
        with urlopen(base + "/api/session", timeout=10) as response:
            token = json.loads(response.read().decode("utf-8"))["token"]

        def post(path: str, payload: dict) -> tuple[int, dict]:
            request = Request(
                base + path,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "X-OracleGuard-Token": token},
                method="POST",
            )
            try:
                with urlopen(request, timeout=900) as response:
                    return response.status, json.loads(response.read().decode("utf-8"))
            except HTTPError as exc:
                return exc.code, json.loads(exc.read().decode("utf-8"))

        status, diagnosis = post(
            "/api/diagnose",
            {
                "manifest": "results/verification_manifests/S01_natural_list.json",
                "provider": "deterministic",
                "request": "网页闭环真实验收：诊断 → 生成 → 授权 → 复验",
            },
        )
        print("== diagnose ==")
        print(json.dumps({"http": status, **{k: diagnosis.get(k) for k in ("task_id", "status", "core_decision", "core_exit_code")}}))
        if status != 200:
            print(json.dumps(diagnosis, ensure_ascii=False, indent=2))
            return 1
        task_id = diagnosis["task_id"]

        status, proposal = post(f"/api/runs/{task_id}/repair/propose", {"provider": "scripted"})
        print("== propose ==")
        print(
            json.dumps(
                {
                    "http": status,
                    "generated": proposal.get("generated"),
                    "review_approved": proposal.get("review_approved"),
                    "approval_required": proposal.get("approval_required"),
                    "repair_round": proposal.get("repair_round"),
                    "candidate_sha256": proposal.get("candidate_sha256"),
                    "evidence_audit": proposal.get("evidence_audit"),
                    "diff_lines": len((proposal.get("diff") or "").splitlines()),
                    "final_status": proposal.get("final_status"),
                },
                ensure_ascii=False,
            )
        )
        if status != 200 or not proposal.get("approval_required"):
            print(json.dumps(proposal, ensure_ascii=False, indent=2)[:2000])
            return 1

        status, denied = post(
            f"/api/runs/{task_id}/repair/approve",
            {"authorize": True, "authorized_by": "web-reviewer", "repair_round": 9},
        )
        print("== approve with wrong round (must be refused) ==")
        print(json.dumps({"http": status, "error": denied.get("error")}, ensure_ascii=False))

        status, approved = post(
            f"/api/runs/{task_id}/repair/approve",
            {
                "authorize": True,
                "authorized_by": "web-reviewer",
                "repair_round": proposal["repair_round"],
                "note": "读完 diff 后在网页内授权",
            },
        )
        print("== approve ==")
        print(
            json.dumps(
                {
                    "http": status,
                    "approval_token_id": approved.get("approval_token_id"),
                    "final_status": approved.get("final_status"),
                    "repair_status": approved.get("repair_status"),
                    "repair_quality": approved.get("repair_quality"),
                    "reverification": {
                        k: (approved.get("reverification") or {}).get(k)
                        for k in ("decision", "exit_code", "lost", "gained")
                    },
                    "errors": approved.get("errors"),
                },
                ensure_ascii=False,
                indent=2,
                default=str,
            )
        )

        with urlopen(f"{base}/api/runs/{task_id}", timeout=60) as response:
            detail = json.loads(response.read().decode("utf-8"))
        print("== run detail ==")
        print(
            json.dumps(
                {
                    "status": (detail.get("task") or {}).get("status"),
                    "rounds": len(detail.get("rounds") or []),
                    "matrices": [m.get("key") for m in detail.get("matrices") or []],
                },
                ensure_ascii=False,
            )
        )
        return 0 if approved.get("final_status") == "REPAIR_VERIFIED" else 1
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=3)


if __name__ == "__main__":
    raise SystemExit(main())
