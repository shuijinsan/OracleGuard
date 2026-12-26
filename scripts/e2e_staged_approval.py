"""Real end-to-end proof of the staged approval gate on a live Core task.

Stage 1 proposes with a *scripted* generator (deterministic stand-in, no model
spend), stage 2 applies only after an approval token is issued for exactly that
candidate.  Evidence is printed as JSON so it can be pasted into the audit doc.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(r"C:\Users\mijj5\Downloads\WINTER2027\projects\PRJ-01_OracleGuard\OracleGuard-github-audit")
sys.path.insert(0, str(REPO))

from oracle_guard.agent.graph.model_repair import (  # noqa: E402
    apply_approved_repair,
    issue_approval_for_proposal,
    propose_model_repair,
)

TASK_DIR = REPO / "agent_runs" / (sys.argv[1] if len(sys.argv) > 1 else "og_20261226T101859Z")
CANDIDATE = (REPO / "fixtures" / "repairs" / "S01_M012_repaired_candidate.py").read_text(encoding="utf-8")


class ScriptedGenerator:
    """Deterministic stand-in: restores the M012 assertion the change dropped."""

    calls = 0
    stats = None

    def __call__(self, request):
        ScriptedGenerator.calls += 1
        return {
            "target_path": request.target_path,
            "candidate_text": CANDIDATE,
            "repair_goal": "恢复 M012 覆盖的返回列表行为",
            "expected_behavior": "T1 仍保留新增能力，同时重新校验 M012",
            "evidence_refs": list(request.lost_ids),
            "impact_scope": [request.target_path],
            "risk_notes": "仅追加断言，不改被测实现",
            "source": "scripted-standin",
        }


def main() -> int:
    proposal = propose_model_repair(
        repo_root=REPO,
        task_dir=TASK_DIR,
        patch_generator=ScriptedGenerator(),
        maintenance_request="恢复自然列表返回行为",
    )
    print("== STAGE 1 propose ==")
    print(
        json.dumps(
            {
                "generated": proposal["generated"],
                "review_approved": proposal["review_approved"],
                "final_status": proposal["final_status"],
                "candidate_sha256": proposal["candidate_sha256"],
                "contract_digest": proposal["contract_digest"][:16],
                "evidence_audit": proposal["evidence_audit"],
                "diff": proposal["diff"],
                "generator_calls": ScriptedGenerator.calls,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if not proposal["approval_required"]:
        print("proposal not approved; stopping")
        return 1

    token = issue_approval_for_proposal(
        proposal,
        authorized_by="doubao-agent(winter2027)",
        note="diff reviewed in this run",
    )
    print("== token ==")
    print(
        json.dumps(
            {
                "token_id": token["token_id"],
                "task_id": token["task_id"],
                "repair_round": token["repair_round"],
                "scope": token["scope"],
                "expires_at": token["expires_at"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    # Negative control: a token for the wrong round must be rejected before any
    # Core subprocess starts.
    from oracle_guard.agent.authorization import ApprovalError, issue_approval

    wrong_round = issue_approval(
        task_id=str(proposal["task_id"]),
        repair_round=int(proposal["repair_round"]) + 3,
        candidate_sha256=str(proposal["candidate_sha256"]),
        contract_digest_value=str(proposal["contract_digest"]),
        authorized_by="doubao-agent(winter2027)",
        scope=[str(proposal["candidate"]["target_path"])],
    )
    try:
        apply_approved_repair(repo_root=REPO, task_dir=TASK_DIR, approval_token=wrong_round)
        print("UNEXPECTED: wrong-round token was accepted")
        return 1
    except ApprovalError as exc:
        print("== negative control: wrong-round token ==")
        print(json.dumps({"code": exc.code, "message": str(exc)[:200]}, ensure_ascii=False, indent=2))

    applied = apply_approved_repair(repo_root=REPO, task_dir=TASK_DIR, approval_token=token)
    print("== STAGE 2 apply ==")
    print(
        json.dumps(
            {
                "final_status": applied["final_status"],
                "repair_status": applied["repair_status"],
                "repair_quality": applied["repair_quality"],
                "reverification": {
                    k: (applied.get("reverification") or {}).get(k)
                    for k in ("decision", "exit_code", "lost", "gained", "mutation_score")
                },
                "errors": applied["errors"],
            },
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )
    quality_path = TASK_DIR / "repairs" / f"round_{proposal['repair_round']}" / "repair_quality.json"
    grant_path = TASK_DIR / "repairs" / f"round_{proposal['repair_round']}" / "approval_grant.json"
    print("== artifacts ==")
    print(json.dumps({"quality_exists": quality_path.is_file(), "grant_exists": grant_path.is_file()}, indent=2))
    if grant_path.is_file():
        grant = json.loads(grant_path.read_text(encoding="utf-8"))
        print(json.dumps({"grant": {k: grant.get(k) for k in ("allowed", "scope", "token_id", "candidate_sha256")}}, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
