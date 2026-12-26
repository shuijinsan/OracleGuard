"""Model-backed repair in explicit stages: propose → human approval → apply.

Nothing here writes to the repository.  Stage 1 (``propose_model_repair``) runs
the graph only as far as "a gated candidate + reviewer opinion is waiting for a
human", persists the graph checkpoint and returns a diff the reviewer can read.
Stage 2 (``apply_approved_repair``) resumes that checkpoint with an approval
token; the apply node re-verifies the token against the staged bytes, the task,
the round and the acceptance-contract digest before any Core subprocess runs.

``run_model_repair_via_graph`` is the old single-call convenience used by tests
and one-shot scripts; it is implemented on top of the two stages and issues its
token only after stage 1 returned an approved candidate.
"""

from __future__ import annotations

import difflib
import json
from pathlib import Path
from typing import Any

from ..authorization import (
    ApprovalError,
    contract_digest,
    issue_approval,
    verify_approval,
)
from ..guard_tools import resolve_within
from ..repair_service import apply_authorized_repair
from ..storage import read_json, write_json
from .runtime import create_task_graph_runtime, resolve_task_dir
from .state import (
    APPROVAL_APPROVED,
    HARD_TERMINAL_STATUSES,
    create_initial_state,
)

ACCEPTING_STATUSES = {"AWAITING_REPAIR_AUTHORIZATION", "REGRESSION", "COMPLETED"}


def _load_task(directory: Path) -> dict[str, Any]:
    task_path = directory / "task.json"
    if not task_path.is_file():
        raise FileNotFoundError(f"task.json not found in {directory}")
    return read_json(task_path)


def _load_lost(directory: Path, task: dict[str, Any]) -> list[str]:
    diagnosis_path = directory / "diagnosis.json"
    if diagnosis_path.is_file():
        diagnosis = read_json(diagnosis_path)
        lost = diagnosis.get("lost")
        if isinstance(lost, list) and lost:
            return [str(item) for item in lost]
    lost = task.get("lost")
    return [str(item) for item in lost] if isinstance(lost, list) else []


def build_model_repair_state(
    *,
    repo_root: str | Path,
    task_dir: str | Path,
    maintenance_request: str = "",
) -> dict[str, Any]:
    """Rebuild a state that routes straight to ``generate_patch``."""

    repo = Path(repo_root).resolve()
    directory = resolve_within(repo, task_dir)
    task = _load_task(directory)
    status = str(task.get("status") or "")
    if status not in ACCEPTING_STATUSES:
        raise ValueError(f"task status {status or 'unknown'} does not accept a repair round")

    manifest_path = resolve_within(repo, str(task["manifest_path"]))
    manifest = read_json(manifest_path)
    t1_rel = str(manifest["tests"]["t1"]["path"])
    lost = _load_lost(directory, task)
    if not lost:
        raise ValueError("task has no lost mutants; nothing to repair")

    state = create_initial_state(
        task_id=str(task["task_id"]),
        repository_path=str(repo),
        manifest_reference=str(task["manifest_path"]),
        user_goal=str(task.get("request") or ""),
        maintenance_request=maintenance_request or "model-generated repair via graph",
        budget=dict(task.get("budget") or {}) or None,
        verification_scope={"t1": t1_rel},
    )
    state.update(
        {
            "verification_result": {
                "preflight": {"ok": True, "source": "persisted_task"},
                "core": {
                    "decision": str(task.get("core_decision") or "REGRESSION"),
                    "exit_code": task.get("core_exit_code"),
                    "lost": lost,
                },
            },
            "regression_evidence": [{"mutant_id": mutant} for mutant in lost],
            "repair_round": int(task.get("repair_round", 0)),
            "execution_budget": dict(task.get("budget") or {}),
        }
    )
    return state


def _checkpoint_saver(directory: Path) -> tuple[Any, Any]:
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver

    conn = sqlite3.connect(directory / "graph_checkpoints.sqlite", check_same_thread=False)
    saver = SqliteSaver(conn)
    saver.setup()
    return conn, saver


def _diff(original: str, candidate: str, target_path: str) -> str:
    return "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            candidate.splitlines(keepends=True),
            fromfile=f"a/{target_path}",
            tofile=f"b/{target_path}",
        )
    )


def _run_paths(directory: Path) -> dict[str, str]:
    return {
        "trace": str(directory / "trace.jsonl"),
        "events": str(directory / "events.jsonl"),
        "checkpoint": str(directory / "graph_checkpoints.sqlite"),
    }


def proposal_path(directory: Path, repair_round: int) -> Path:
    return directory / "proposals" / f"round_{int(repair_round)}.json"


def load_proposal(*, repo_root: str | Path, task_dir: str | Path, repair_round: int) -> dict[str, Any]:
    """Read the persisted stage-1 proposal that a token must match."""

    repo = Path(repo_root).resolve()
    directory = resolve_task_dir(repo, task_dir)
    path = proposal_path(directory, repair_round)
    if not path.is_file():
        raise ApprovalError("PROPOSAL_MISSING", f"no proposal persisted for round {repair_round}")
    return read_json(path)


def propose_model_repair(
    *,
    repo_root: str | Path,
    task_dir: str | Path,
    patch_generator: Any,
    timeout_s: int = 300,
    maintenance_request: str = "",
) -> dict[str, Any]:
    """Stage 1: generate, gate and review a candidate; stop before any apply."""

    repo = Path(repo_root).resolve()
    directory = resolve_task_dir(repo, task_dir)
    state = build_model_repair_state(repo_root=repo, task_dir=directory, maintenance_request=maintenance_request)

    conn, saver = _checkpoint_saver(directory)
    try:
        runtime = create_task_graph_runtime(
            repo_root=repo,
            task_dir=directory,
            checkpointer=saver,
            repair_timeout_s=timeout_s,
            trace_id=state["task_id"],
            extra_services={"patch_generator": patch_generator},
        )
        final = runtime.invoke(state)
    finally:
        conn.close()

    candidate = final.get("repair_candidate") or {}
    review = final.get("review_result") or {}
    proposal_round = int(candidate.get("round") or int(final.get("repair_round", 0)) + 1)
    payload: dict[str, Any] = {
        "stage": "propose",
        "task_id": state["task_id"],
        "generated": bool(candidate),
        "approval_required": bool(candidate) and review.get("approved") is True,
        "candidate": candidate,
        "candidate_sha256": candidate.get("candidate_sha256"),
        "repair_round": proposal_round,
        "diff": _diff(
            (Path(repo) / str(candidate.get("target_path", ""))).read_text(encoding="utf-8")
            if candidate and (Path(repo) / str(candidate.get("target_path", ""))).is_file()
            else "",
            str(candidate.get("candidate_text") or ""),
            str(candidate.get("target_path") or ""),
        )
        if candidate
        else "",
        "review": review,
        "review_approved": review.get("approved"),
        "review_findings": review.get("findings") or [],
        "evidence_audit": final.get("evidence_audit"),
        "contract_digest": contract_digest(repo_root=repo, manifest_reference=str(state["manifest_reference"])),
        "final_status": final.get("final_status"),
        "graph": _run_paths(directory),
        "errors": final.get("errors") or [],
    }
    stats = getattr(patch_generator, "stats", None)
    if callable(stats):
        payload["generator"] = stats()

    # Persist what the human is about to approve.  Stage 2 verifies the token
    # against *this* record before it touches the checkpoint, so a token for a
    # different round/candidate is rejected without consuming the proposal.
    stored = {
        key: payload.get(key)
        for key in (
            "task_id",
            "repair_round",
            "candidate_sha256",
            "contract_digest",
            "generated",
            "approval_required",
            "review_approved",
            "review_findings",
            "evidence_audit",
            "diff",
        )
    }
    stored["target_path"] = str(candidate.get("target_path") or "")
    stored["proposal_path"] = str(proposal_path(directory, proposal_round))
    stored["final_status"] = payload["final_status"]
    path = proposal_path(directory, proposal_round)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, stored)
    payload["proposal_path"] = str(path)
    return payload


def apply_approved_repair(
    *,
    repo_root: str | Path,
    task_dir: str | Path,
    approval_token: dict[str, Any],
    timeout_s: int = 300,
    apply_service: Any = None,
) -> dict[str, Any]:
    """Stage 2: resume the checkpointed proposal with a verified approval token."""

    repo = Path(repo_root).resolve()
    directory = resolve_task_dir(repo, task_dir)
    if not (directory / "graph_checkpoints.sqlite").is_file():
        raise FileNotFoundError(
            f"no proposal checkpoint in {directory}; run propose_model_repair first"
        )
    if not isinstance(approval_token, dict) or not approval_token:
        raise ValueError("approval_token is required")
    authorized_by = str(approval_token.get("authorized_by") or "").strip()
    if not authorized_by:
        raise ValueError("approval_token has no authorized_by")

    # Pre-flight: validate the token against the persisted proposal *before*
    # resuming.  A rejected token must not consume the checkpoint, otherwise a
    # mistyped or stale approval would destroy the proposal a human is about to
    # approve.  The graph node re-checks the same binding after resume.
    proposal = load_proposal(
        repo_root=repo,
        task_dir=directory,
        repair_round=int(approval_token.get("repair_round", -1)),
    )
    verify_approval(
        approval_token,
        task_id=str(proposal["task_id"]),
        repair_round=int(proposal["repair_round"]),
        candidate_sha256=str(proposal["candidate_sha256"]),
        contract_digest_value=contract_digest(
            repo_root=repo,
            manifest_reference=_load_task(directory)["manifest_path"],
        ),
    )
    if not proposal.get("generated") or not proposal.get("review_approved"):
        raise ApprovalError("PROPOSAL_NOT_APPROVED", "the proposal was never approved by the Reviewer")

    conn, saver = _checkpoint_saver(directory)
    try:
        runtime = create_task_graph_runtime(
            repo_root=repo,
            task_dir=directory,
            checkpointer=saver,
            repair_timeout_s=timeout_s,
            trace_id=str(approval_token.get("task_id") or directory.name),
            extra_services={"apply_authorized_repair": apply_service or apply_authorized_repair},
        )
        final = runtime.resume(
            {
                "approval_status": APPROVAL_APPROVED,
                "approval_token": approval_token,
                "authorized_by": authorized_by,
                "authorization_note": str(approval_token.get("note") or "approved via token"),
                "final_status": None,
            }
        )
    finally:
        conn.close()

    repair_result = final.get("repair_result") or {}
    return {
        "stage": "apply",
        "task_id": final.get("task_id") or approval_token.get("task_id"),
        "approval_resumed": True,
        "approval_token_id": approval_token.get("token_id"),
        "proposal_path": proposal.get("proposal_path"),
        "final_status": final.get("final_status"),
        "hard_terminal": final.get("final_status") in HARD_TERMINAL_STATUSES,
        "repair_status": repair_result.get("status"),
        "repair_quality": final.get("repair_quality"),
        "reverification": final.get("reverification_result"),
        "repair_history": final.get("repair_history") or [],
        "graph": _run_paths(directory),
        "errors": final.get("errors") or [],
    }


def issue_approval_for_proposal(
    proposal: dict[str, Any],
    *,
    authorized_by: str,
    note: str = "",
    ttl_seconds: int = 900,
) -> dict[str, Any]:
    """Turn a propose payload into a token bound to its exact candidate."""

    if not proposal.get("generated") or not proposal.get("review_approved"):
        raise ValueError("proposal is not approved; there is nothing to authorize")
    # A proposal read back from disk keeps the same keys at the top level; the
    # in-memory payload nests them under "candidate".  Both must work, otherwise
    # the token silently ends up with an empty scope.
    target = str((proposal.get("candidate") or {}).get("target_path") or proposal.get("target_path") or "")
    if not target:
        raise ValueError("proposal has no target_path; refusing to issue a scopeless approval")
    return issue_approval(
        task_id=str(proposal["task_id"]),
        repair_round=int(proposal["repair_round"]),
        candidate_sha256=str(proposal["candidate_sha256"]),
        contract_digest_value=str(proposal["contract_digest"]),
        authorized_by=authorized_by,
        note=note or "approved after reading the diff",
        scope=[target],
        ttl_seconds=ttl_seconds,
    )


def run_model_repair_via_graph(
    *,
    repo_root: str | Path,
    task_dir: str | Path,
    patch_generator: Any,
    authorized_by: str,
    authorization_note: str = "",
    timeout_s: int = 300,
    maintenance_request: str = "",
    use_checkpoint: bool = True,
    apply_service: Any = None,
) -> dict[str, Any]:
    """Convenience wrapper: propose, issue a token, apply — for tests and scripts.

    Product surfaces (Web/CLI) must call the two stages separately so a human
    actually reads the diff between them.
    """

    if not str(authorized_by or "").strip():
        raise ValueError("authorized_by must identify the human or approved integration")

    proposal = propose_model_repair(
        repo_root=repo_root,
        task_dir=task_dir,
        patch_generator=patch_generator,
        timeout_s=timeout_s,
        maintenance_request=maintenance_request,
    )
    payload: dict[str, Any] = {
        "task_id": proposal["task_id"],
        "generated": proposal["generated"],
        "candidate_sha256": proposal["candidate_sha256"],
        "review_approved": proposal["review_approved"],
        "review_findings": proposal["review_findings"],
        "evidence_audit": proposal.get("evidence_audit"),
        "approval_resumed": False,
        "final_status": proposal["final_status"],
        "hard_terminal": proposal["final_status"] in HARD_TERMINAL_STATUSES,
        "repair_status": None,
        "graph": proposal["graph"],
        "errors": proposal["errors"],
    }
    if proposal.get("generator"):
        payload["generator"] = proposal["generator"]

    if not proposal.get("approval_required"):
        return payload

    token = issue_approval_for_proposal(
        proposal,
        authorized_by=str(authorized_by).strip(),
        note=authorization_note or "model patch reviewed by deterministic gate + reviewer",
    )
    applied = apply_approved_repair(
        repo_root=repo_root,
        task_dir=task_dir,
        approval_token=token,
        timeout_s=timeout_s,
        apply_service=apply_service,
    )
    payload.update(
        {
            "approval_resumed": True,
            "final_status": applied["final_status"],
            "hard_terminal": applied["hard_terminal"],
            "repair_status": applied["repair_status"],
            "repair_quality": applied.get("repair_quality"),
            "repair_history": applied.get("repair_history") or [],
            "errors": applied["errors"],
        }
    )
    return payload


def dump_payload(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, default=str)
