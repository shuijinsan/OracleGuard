"""Model-backed repair entry point: generate → gate → review → authorize → apply → reverify.

The graph still owns every safety decision.  This module only rebuilds the state
of an existing task that is waiting for a repair and injects a model-backed
``patch_generator`` service; nothing here writes to the repository directly.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..guard_tools import resolve_within
from ..repair_service import apply_authorized_repair
from ..storage import read_json
from .runtime import create_task_graph_runtime, resolve_task_dir
from .state import (
    APPROVAL_APPROVED,
    APPROVAL_PENDING,
    HARD_TERMINAL_STATUSES,
    GraphStatus,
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


def run_model_repair_via_graph(
    *,
    repo_root: str | Path,
    task_dir: str | Path,
    patch_generator: Any,
    authorized_by: str,
    authorization_note: str = "",
    timeout_s: int = 300,
    maintenance_request: str = "",
    use_checkpoint: bool = False,
) -> dict[str, Any]:
    """Run one model-generated repair round through the graph, then apply it."""

    if not str(authorized_by or "").strip():
        raise ValueError("authorized_by must identify the human or approved integration")

    repo = Path(repo_root).resolve()
    directory = resolve_task_dir(repo, task_dir)
    state = build_model_repair_state(
        repo_root=repo,
        task_dir=directory,
        maintenance_request=maintenance_request,
    )

    checkpointer: Any = "memory"
    conn = None
    if use_checkpoint:
        import sqlite3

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
            extra_services={
                "patch_generator": patch_generator,
                "apply_authorized_repair": apply_authorized_repair,
            },
        )
        first = runtime.invoke(state)
        approved = False
        final = first
        if first.get("final_status") == GraphStatus.AWAITING_APPROVAL or (
            first.get("approval_status") == APPROVAL_PENDING
        ):
            final = runtime.resume(
                {
                    "approval_status": APPROVAL_APPROVED,
                    "authorized_by": str(authorized_by).strip(),
                    "authorization_note": authorization_note
                    or "model patch reviewed by deterministic gate + reviewer",
                    "final_status": None,
                }
            )
            approved = True
    finally:
        if conn is not None:
            conn.close()

    candidate = final.get("repair_candidate") or {}
    review = final.get("review_result") or {}
    repair_result = final.get("repair_result") or {}
    payload: dict[str, Any] = {
        "task_id": state["task_id"],
        "generated": bool(candidate),
        "candidate_sha256": candidate.get("candidate_sha256"),
        "review_approved": review.get("approved"),
        "review_findings": review.get("findings") or [],
        "approval_resumed": approved,
        "final_status": final.get("final_status"),
        "hard_terminal": final.get("final_status") in HARD_TERMINAL_STATUSES,
        "repair_status": repair_result.get("status"),
        "graph": {
            "repair_round": final.get("repair_round"),
            "staged_repair_file": final.get("staged_repair_file"),
            "trace": str(directory / "trace.jsonl"),
            "events": str(directory / "events.jsonl"),
        },
        "errors": final.get("errors") or [],
    }
    stats = getattr(patch_generator, "stats", None)
    if callable(stats):
        payload["generator"] = stats()
    return payload


def dump_payload(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, default=str)
