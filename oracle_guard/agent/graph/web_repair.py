"""HTTP-facing authorized repair that runs through the LangGraph task runtime.

The Web API previously called ``apply_authorized_repair`` directly, so a real
browser repair round produced no graph events, no node spans and no structured
Reviewer audit.  This module rebuilds the graph state from the persisted task
and routes the repair through the same nodes used by the Agent runtime, while
the repair service keeps its authority over rounds, manifests, Core rerun and
audit files.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from ..authorization import contract_digest, issue_approval
from ..contracts import TaskStatus
from ..guard_tools import AgentToolError, resolve_within
from ..knowledge import KnowledgeStore, load_records, search as search_knowledge
from ..patches import prepare_patch_candidate, review_patch
from ..storage import read_json
from .runtime import create_task_graph_runtime
from .state import (
    APPROVAL_APPROVED,
    APPROVAL_PENDING,
    HARD_TERMINAL_STATUSES,
    GraphStatus,
    create_initial_state,
)
from ..repair_service import apply_authorized_repair

ACCEPTING_STATUSES = {
    TaskStatus.AWAITING_REPAIR_AUTHORIZATION.value,
    TaskStatus.REPAIR_BUDGET_EXHAUSTED.value,
}


def _load_task(task_dir: Path) -> dict[str, Any]:
    path = task_dir / "task.json"
    if not path.is_file():
        raise AgentToolError(
            f"task.json missing in {task_dir}; graph repair requires a persisted Agent task"
        )
    return read_json(path)


def _load_lost(task_dir: Path, task: dict[str, Any]) -> list[str]:
    lost = task.get("lost")
    diagnosis_path = task_dir / "diagnosis.json"
    if diagnosis_path.is_file():
        diagnosis = read_json(diagnosis_path)
        if isinstance(diagnosis.get("lost"), list):
            lost = diagnosis["lost"]
    return [str(item) for item in (lost or [])]


def _retrieve_knowledge(repo: Path, target_path: str, lost: list[str]) -> list[dict[str, Any]]:
    """Best-effort retrieval over curated + harvested knowledge for this repair."""

    try:
        records = load_records(
            repo / "eval" / "knowledge_seed.jsonl", KnowledgeStore(repo).path
        )
        query = " ".join([target_path, *lost]).strip()
        if not query:
            return []
        return search_knowledge(records, query, top_k=3)
    except Exception:  # noqa: BLE001 - knowledge must never block a repair
        return []


def build_authorized_repair_state(
    *,
    repo_root: str | Path,
    task_dir: str | Path,
    repaired_file: str | Path,
    authorized_by: str,
    authorization_note: str = "",
) -> dict[str, Any]:
    """Rebuild the graph state for a human-authorized repair of one task."""

    if not str(authorized_by or "").strip():
        raise AgentToolError("authorized_by must identify the human or approved integration")

    repo = Path(repo_root).resolve()
    directory = resolve_within(repo, task_dir)
    task = _load_task(directory)

    status = str(task.get("status") or "")
    if status not in ACCEPTING_STATUSES:
        raise AgentToolError(f"task status {status or 'unknown'} does not accept repair")

    manifest_path = resolve_within(repo, task["manifest_path"])
    manifest = read_json(manifest_path)
    t1_rel = str(manifest["tests"]["t1"]["path"])
    t1_sha = str(manifest["tests"]["t1"]["sha256_bytes"])

    candidate_file = resolve_within(repo, repaired_file)
    if not candidate_file.is_file():
        raise AgentToolError(f"repaired test file not found: {candidate_file}")
    candidate_text = candidate_file.read_bytes().decode("utf-8")

    lost = _load_lost(directory, task)
    next_round = int(task.get("repair_round", 0)) + 1
    knowledge_hits = _retrieve_knowledge(repo, t1_rel, lost)

    candidate, report = prepare_patch_candidate(
        task_id=str(task["task_id"]),
        repo_root=repo,
        target_path=t1_rel,
        original_sha256=t1_sha,
        candidate_text=candidate_text,
        repair_goal=f"restore lost mutants {', '.join(lost) or 'unknown'} for {t1_rel}",
        expected_behavior="same-scope Core rerun must report NO_OBSERVED_REGRESSION with empty Lost",
        evidence_refs=lost,
        round_no=next_round,
        allowed_paths=[t1_rel],
        required_evidence_ids=lost,
        impact_scope=[t1_rel],
        risk_notes=authorization_note or "human authorized web repair",
        source="web-authorized-repair",
        metadata={"repaired_file": str(candidate_file), "task_status": status},
    )
    if candidate is None:
        details = "; ".join(f"{item.code}: {item.message}" for item in report.errors) or "unknown"
        raise AgentToolError(f"patch gate rejected candidate: {details}")

    review = review_patch(candidate, report, lost_ids=lost)
    if not review.approved:
        details = "; ".join(f"{item.code}: {item.message}" for item in review.findings if item.severity == "error")
        raise AgentToolError(f"deterministic Reviewer rejected candidate: {details}")

    # The human click is the approval decision; the token is the artifact that
    # binds that decision to this task, round, candidate bytes and contract.
    contract = contract_digest(repo_root=repo, manifest_reference=str(task["manifest_path"]))
    approval_token = issue_approval(
        task_id=str(task["task_id"]),
        repair_round=next_round,
        candidate_sha256=str(candidate.candidate_sha256),
        contract_digest_value=contract,
        authorized_by=authorized_by,
        note=authorization_note or "authorized repair via web API",
        scope=[t1_rel],
    )

    core_decision = str(task.get("core_decision") or "REGRESSION")
    state = create_initial_state(
        task_id=str(task["task_id"]),
        repository_path=str(repo),
        manifest_reference=str(task["manifest_path"]),
        user_goal=str(task.get("request") or ""),
        maintenance_request="authorized repair via web API",
    )
    state.update(
        {
            "verification_result": {
                "preflight": {"ok": True, "source": "persisted_task"},
                "core": {
                    "decision": core_decision,
                    "exit_code": task.get("core_exit_code"),
                    "lost": lost,
                },
            },
            "regression_evidence": [{"mutant_id": mutant} for mutant in lost],
            "repair_candidate": candidate.model_dump(mode="json"),
            "review_result": review.model_dump(mode="json"),
            "approval_status": APPROVAL_APPROVED,
            "approval_token": approval_token,
            "authorized_by": str(authorized_by).strip(),
            "authorization_note": authorization_note,
            "repair_round": int(task.get("repair_round", 0)),
            "execution_budget": dict(task.get("budget") or {}),
            "retrieved_knowledge": knowledge_hits,
        }
    )
    return state


def run_authorized_repair_via_graph(
    *,
    repo_root: str | Path,
    task_dir: str | Path,
    repaired_file: str | Path,
    authorized_by: str,
    authorization_note: str = "",
    timeout_s: int = 300,
    services: dict[str, Any] | None = None,
    use_checkpoint: bool = True,
) -> dict[str, Any]:
    """Run the authorized repair through the LangGraph runtime and return its result."""

    repo = Path(repo_root).resolve()
    directory = resolve_within(repo, task_dir)
    state = build_authorized_repair_state(
        repo_root=repo,
        task_dir=directory,
        repaired_file=repaired_file,
        authorized_by=authorized_by,
        authorization_note=authorization_note,
    )

    extra_services = {"apply_authorized_repair": apply_authorized_repair}
    extra_services.update(services or {})

    conn: sqlite3.Connection | None = None
    checkpointer: Any = "memory"
    if use_checkpoint:
        from langgraph.checkpoint.sqlite import SqliteSaver

        conn = sqlite3.connect(directory / "graph_checkpoints.sqlite", check_same_thread=False)
        checkpointer = SqliteSaver(conn)
        checkpointer.setup()

    try:
        runtime = create_task_graph_runtime(
            repo_root=repo,
            task_dir=directory,
            checkpointer=checkpointer,
            repair_timeout_s=timeout_s,
            trace_id=state["task_id"],
            extra_services=extra_services,
        )
        config = {"configurable": {"thread_id": runtime.thread_id}}
        existing = dict((runtime.graph.get_state(config).values or {}))

        pending_hash = str((existing.get("repair_candidate") or {}).get("candidate_sha256") or "")
        requested_hash = str(state["repair_candidate"]["candidate_sha256"])
        if existing.get("final_status") in HARD_TERMINAL_STATUSES and existing.get("approval_status") != APPROVAL_PENDING:
            raise AgentToolError(
                f"task graph already finished with {existing.get('final_status')}; refusing to apply another repair"
            )
        if existing.get("approval_status") == APPROVAL_PENDING:
            if pending_hash and pending_hash != requested_hash:
                raise AgentToolError(
                    "an approval is pending for a different candidate hash; revoke or wait before applying this file"
                )
            final_state = runtime.resume(
                {
                    "approval_status": APPROVAL_APPROVED,
                    "approval_token": state["approval_token"],
                    "authorized_by": str(authorized_by).strip(),
                    "authorization_note": authorization_note,
                    "final_status": None,
                    "repair_candidate": state["repair_candidate"],
                    "review_result": state["review_result"],
                }
            )
        else:
            final_state = runtime.invoke(state)
    finally:
        if conn is not None:
            conn.close()

    if final_state.get("final_status") == GraphStatus.AWAITING_APPROVAL:
        raise AgentToolError("repair requires human approval before the apply node can run")

    repair_result = final_state.get("repair_result")
    if not isinstance(repair_result, dict):
        errors = final_state.get("errors") or []
        detail = "; ".join(str(item.get("message", item)) for item in errors) or "repair node did not produce a result"
        raise AgentToolError(detail)

    payload = dict(repair_result)
    payload["knowledge_hits"] = list(final_state.get("retrieved_knowledge") or [])
    payload["graph"] = {
        "final_status": final_state.get("final_status"),
        "repair_applied": bool(final_state.get("repair_applied")),
        "repair_round": final_state.get("repair_round"),
        "staged_repair_file": final_state.get("staged_repair_file"),
        "checkpoint": str(directory / "graph_checkpoints.sqlite") if use_checkpoint else None,
        "trace": str(directory / "trace.jsonl"),
    }
    return payload
