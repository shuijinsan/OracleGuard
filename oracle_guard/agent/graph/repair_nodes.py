"""LangGraph bridge to the authorized repair and same-scope Core service.

The graph never applies a patch merely because a model or Reviewer approved it.
The supervisor only reaches this node after explicit human approval state, and
the existing repair service remains the authority for task status, audit files,
derived manifests and Core reverification.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...integrity import file_sha
from .. import authorization
from ..authorization import ApprovalError
from ..contracts import TaskStatus
from ..execution_gate import ExecutionDenied, authorize_execution
from ..guard_tools import AgentToolError, resolve_within
from ..quality import evaluate_repair_quality, write_repair_quality
from ..repair_service import apply_authorized_repair
from .state import APPROVAL_APPROVED, AgentGraphState, GraphStatus, reset_round_fields


def _error(status: str, code: str, message: str) -> dict[str, Any]:
    return {
        "final_status": status,
        "errors": [{"type": code, "message": message[:2000], "node": "apply_repair"}],
        "current_step": "apply_repair",
    }


def _task_dir(state: AgentGraphState, services: dict[str, Any], repo: Path) -> Path:
    configured = services.get("task_dir")
    if configured:
        return resolve_within(repo, configured)
    task_id = state.get("task_id")
    if not task_id:
        raise ValueError("task_id or services.task_dir is required")
    return resolve_within(repo, Path("agent_runs") / str(task_id))


def _result_to_core(result: Any) -> dict[str, Any]:
    return {
        "decision": result.core_decision,
        "exit_code": result.core_exit_code,
        "lost": list(result.lost or []),
        "gained": list(result.gained or []),
        "retained": list(result.retained or []),
        "mutation_score": result.mutation_score or {},
        "status": getattr(result.status, "value", str(result.status)),
    }


def apply_authorized_repair_node(state: AgentGraphState, deps: Any) -> dict[str, Any]:
    services = getattr(deps, "services", None) or {}
    repo = Path(state["repository_path"]).resolve()

    if state.get("approval_status") != APPROVAL_APPROVED:
        return _error(
            GraphStatus.NEEDS_HUMAN,
            "AuthorizationRequired",
            "apply_repair node requires APPROVED human authorization",
        )
    if not str(state.get("authorized_by") or "").strip():
        return _error(
            GraphStatus.NEEDS_HUMAN,
            "AuthorizedIdentityMissing",
            "authorized_by is required before repair application",
        )

    candidate = state.get("repair_candidate")
    review = state.get("review_result")
    if not isinstance(candidate, dict):
        return _error(GraphStatus.NEEDS_HUMAN, "MissingPatchCandidate", "no repair candidate to apply")
    if not isinstance(review, dict) or review.get("approved") is not True:
        return _error(GraphStatus.NEEDS_HUMAN, "ReviewNotApproved", "deterministic Reviewer has not approved this patch")

    candidate_text = candidate.get("candidate_text")
    expected_sha = candidate.get("candidate_sha256") or candidate.get("sha256")
    if not isinstance(candidate_text, str) or not candidate_text or not expected_sha:
        return _error(
            GraphStatus.NEEDS_HUMAN,
            "PatchContentOrHashMissing",
            "candidate_text and candidate_sha256 are required for hash-bound application",
        )

    try:
        task_dir = _task_dir(state, services, repo)
        staging_dir = resolve_within(repo, task_dir / "graph_candidates")
        staging_dir.mkdir(parents=True, exist_ok=True)
        staging_path = staging_dir / f"{str(expected_sha)[:16]}.py"
        # Write bytes, not text: Windows newline translation must not change the
        # UTF-8 bytes whose SHA-256 passed the patch gate.
        staging_path.write_bytes(candidate_text.encode("utf-8"))
        actual_sha = file_sha(staging_path)
        if actual_sha != expected_sha:
            staging_path.unlink(missing_ok=True)
            return _error(
                GraphStatus.NEEDS_HUMAN,
                "CandidateHashMismatch",
                f"staged candidate hash {actual_sha} does not match approved {expected_sha}",
            )
    except AgentToolError as exc:
        return _error(GraphStatus.NEEDS_HUMAN, type(exc).__name__, str(exc))
    except Exception as exc:  # noqa: BLE001 - graph boundary persists failure state
        return _error(GraphStatus.FAILED, type(exc).__name__, str(exc))

    apply_round = int(candidate.get("round") or int(state.get("repair_round", 0)) + 1)
    # Duplicate-application guard: resuming the same checkpoint twice must not run
    # Core twice for one approved round.
    previous = state.get("repair_result") or {}
    if previous and int(previous.get("round") or 0) >= apply_round:
        return _error(
            GraphStatus.NEEDS_HUMAN,
            "DUPLICATE_APPLICATION",
            f"round {apply_round} was already applied; refusing to execute it again",
        )
    budget = state.get("execution_budget") or {}
    max_rounds = budget.get("max_repair_rounds")

    try:
        contract = authorization.contract_digest(
            repo_root=repo,
            manifest_reference=str(state.get("manifest_reference") or ""),
        )
        grant = authorize_execution(
            repo_root=repo,
            task_id=str(state["task_id"]),
            repair_round=apply_round,
            candidate_path=staging_path,
            candidate_sha256=expected_sha,
            contract_digest_value=contract,
            approval_token=state.get("approval_token"),
            target_rel_path=str(candidate.get("target_path") or ""),
            max_repair_rounds=int(max_rounds) if max_rounds is not None else None,
        )
    except ApprovalError as exc:
        return _error(GraphStatus.NEEDS_HUMAN, exc.code, exc.message)
    except ExecutionDenied as exc:
        return _error(GraphStatus.NEEDS_HUMAN, exc.code, exc.message)

    try:
        repair_fn = services.get("apply_authorized_repair") or apply_authorized_repair
        timeout_s = int(services.get("repair_timeout_s", 300))
        result = repair_fn(
            repo_root=repo,
            task_dir=task_dir,
            repaired_file=staging_path,
            authorized_by=str(state["authorized_by"]),
            authorize=True,
            authorization_note=str(state.get("authorization_note") or "LangGraph authorized repair"),
            timeout_s=timeout_s,
        )
    except AgentToolError as exc:
        return _error(GraphStatus.NEEDS_HUMAN, type(exc).__name__, str(exc))
    except Exception as exc:  # noqa: BLE001 - graph boundary persists failure state
        return _error(GraphStatus.FAILED, type(exc).__name__, str(exc))

    result_data = result.model_dump(mode="json") if hasattr(result, "model_dump") else dict(result)
    graph_audit: dict[str, Any] = {}
    quality: dict[str, Any] | None = None
    try:
        round_dir = resolve_within(repo, Path(result.repair_manifest_path).parent)
        candidate_audit_path = round_dir / "patch_candidate.json"
        review_audit_path = round_dir / "patch_review.json"
        candidate_audit_path.write_text(
            json.dumps(candidate, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        review_audit_path.write_text(
            json.dumps(review, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        (round_dir / "approval_grant.json").write_text(
            json.dumps(grant, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        graph_audit = {
            "patch_candidate_path": str(candidate_audit_path),
            "patch_review_path": str(review_audit_path),
            "approval_grant_path": str(round_dir / "approval_grant.json"),
            "candidate_sha256": expected_sha,
            "authorized_by": state["authorized_by"],
        }
    except Exception as exc:  # noqa: BLE001 - Core repair already completed; do not replay it
        graph_audit = {"audit_persist_error": f"{type(exc).__name__}: {exc}"}
    result_data["graph_audit"] = graph_audit

    core_result = _result_to_core(result)
    status = getattr(result.status, "value", str(result.status))

    before_core = (state.get("verification_result") or {}).get("core") or {}
    if not before_core:
        # A second round compares against the previous round's reverification,
        # which is the newest Core evidence we actually have.
        history = state.get("repair_history") or []
        if history:
            before_core = (history[-1] or {}).get("reverification") or {}
    if before_core:
        try:
            quality = evaluate_repair_quality(before_core, core_result)
            quality_dir = resolve_within(repo, Path(result.repair_manifest_path).parent)
            write_repair_quality(quality_dir, quality)
        except Exception as exc:  # noqa: BLE001 - quality metrics must never change the Core verdict
            quality = {"version": "repair_quality.v1", "verdict": "UNKNOWN", "error": f"{type(exc).__name__}: {exc}"}

    update: dict[str, Any] = {
        "repair_applied": True,
        "repair_round": int(getattr(result, "round", state.get("repair_round", 0) + 1)),
        "repair_result": result_data,
        "staged_repair_file": str(staging_path),
        "reverification_result": core_result,
        "verification_result": {"repair_core": core_result},
        "repair_quality": quality,
        "current_step": "apply_repair",
    }

    if status == TaskStatus.REPAIR_VERIFIED.value:
        # Let the deterministic supervisor route through finalize so graph spans
        # and final report generation remain in the normal graph path.
        update["final_status"] = None
    elif status == TaskStatus.REPAIR_BUDGET_EXHAUSTED.value:
        update["final_status"] = GraphStatus.BUDGET_EXHAUSTED
    elif status == TaskStatus.FAILED.value:
        update["final_status"] = GraphStatus.FAILED
        update["errors"] = [{"type": "RepairVerificationFailed", "message": getattr(result, "error", "") or "repair failed"}]
    elif status == TaskStatus.NEEDS_HUMAN.value:
        update["final_status"] = GraphStatus.NEEDS_HUMAN
    else:
        # AWAITING_REPAIR_AUTHORIZATION with remaining Lost and budget: drop the
        # consumed candidate, review and *approval* so the next round must earn
        # its own authorization.  The applied round is archived in repair_history.
        archived = reset_round_fields({**state, "reverification_result": core_result})
        archived["repair_history"] = list(state.get("repair_history") or []) + [
            {
                "repair_round": update["repair_round"],
                "candidate_sha256": expected_sha,
                "review_approved": True,
                "approval_status": APPROVAL_APPROVED,
                "repair_result_status": status,
                "reverification": core_result,
                "staged_repair_file": str(staging_path),
                "repair_quality": quality,
            }
        ]
        update.update(archived)
        update["final_status"] = None
        update["repair_round"] = int(getattr(result, "round", state.get("repair_round", 0) + 1))

    return update


def reverify_node(state: AgentGraphState, deps: Any) -> dict[str, Any]:
    """Explicit external reverify port.

    The bundled repair service already performs same-scope verification inside
    ``apply_authorized_repair``.  A separate reverify integration must be
    injected by a later job runner; this node fails closed instead of claiming
    that an external repair was verified.
    """

    if isinstance(state.get("reverification_result"), dict):
        return {"current_step": "reverify"}
    return _error(
        GraphStatus.NEEDS_HUMAN,
        "ReverifyServiceNotConfigured",
        "external repair application requires a configured same-scope reverify service",
    )
