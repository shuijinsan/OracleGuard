"""Aggregate fixed mutant results into an interactive comparison matrix.

This module only reads Core artifacts and the frozen mutant catalog. It does
not decide regression status; Lost/Gained/Retained sets come from Core.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .guard_tools import AgentToolError, get_mutant_evidence

MUTANT_ID_RE = re.compile(r"^M\d{3,}$")
ROUND_KEY_RE = re.compile(r"^round_(\d+)$")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _id_set(value: Any) -> set[str]:
    if not value:
        return set()
    result: set[str] = set()
    for item in value:
        if isinstance(item, str):
            result.add(item)
        elif isinstance(item, dict):
            mutant_id = item.get("mutant_id") or item.get("id")
            if mutant_id:
                result.add(str(mutant_id))
    return result


def load_mutant_catalog(repo_root: Path) -> dict[str, dict[str, Any]]:
    path = repo_root / "mutants" / "manifest.json"
    if not path.is_file():
        return {}
    try:
        data = _read_json(path)
    except (json.JSONDecodeError, OSError):
        return {}
    records = data.get("records") if isinstance(data, dict) else None
    if not isinstance(records, list):
        return {}
    return {
        str(record.get("mutant_id")): record
        for record in records
        if isinstance(record, dict) and record.get("mutant_id")
    }


def classify_event(
    mutant_id: str,
    t0_status: str | None,
    t1_status: str | None,
    result: dict[str, Any],
) -> str:
    """Return a UI category while preserving Core's set-based verdict."""

    lost = _id_set(result.get("lost"))
    gained = _id_set(result.get("gained"))
    retained = _id_set(result.get("retained"))
    excluded = result.get("excluded") if isinstance(result.get("excluded"), dict) else {}
    invalid = (
        _id_set(excluded.get("t0_invalid"))
        | _id_set(excluded.get("t1_invalid"))
        | _id_set(result.get("missing_from_runs"))
    )

    if mutant_id in lost:
        return "LOST"
    if mutant_id in gained:
        return "GAINED"
    if mutant_id in retained:
        return "RETAINED"
    if mutant_id in invalid:
        return "INVALID"

    valid_statuses = {"KILLED", "SURVIVED"}
    if t0_status not in valid_statuses or t1_status not in valid_statuses:
        return "INVALID"
    if t0_status == "KILLED" and t1_status == "KILLED":
        return "RETAINED"
    if t0_status == "SURVIVED" and t1_status == "KILLED":
        return "GAINED"
    if t0_status == "KILLED" and t1_status == "SURVIVED":
        return "LOST"
    return "SURVIVED_BOTH"


def _catalog_view(record: dict[str, Any] | None) -> dict[str, Any]:
    if not record:
        return {}
    return {
        "function": record.get("function"),
        "operator": record.get("operator"),
        "fault_description": record.get("fault_description"),
        "witness_input": record.get("witness_input"),
        "expected_original": record.get("expected_original"),
        "expected_mutant": record.get("expected_mutant"),
    }


def build_matrix(
    repo_root: Path,
    verify_dir: Path,
    *,
    key: str,
    label: str,
) -> dict[str, Any] | None:
    result_path = verify_dir / "verify_result.json"
    if not result_path.is_file():
        return None

    result = _read_json(result_path)
    catalog = load_mutant_catalog(repo_root)
    events = result.get("events") if isinstance(result.get("events"), list) else []
    by_id: dict[str, dict[str, Any]] = {}

    for event in events:
        if not isinstance(event, dict):
            continue
        mutant_id = str(event.get("mutant_id") or "")
        if not MUTANT_ID_RE.fullmatch(mutant_id):
            continue
        t0_status = event.get("t0")
        t1_status = event.get("t1")
        category = classify_event(mutant_id, t0_status, t1_status, result)
        by_id[mutant_id] = {
            "mutant_id": mutant_id,
            "t0_status": t0_status,
            "t1_status": t1_status,
            "category": category,
            **_catalog_view(catalog.get(mutant_id)),
        }

    # Preserve expected IDs even when an execution result is missing.
    for mutant_id in result.get("expected_mutant_ids") or []:
        mutant_id = str(mutant_id)
        if mutant_id in by_id:
            continue
        by_id[mutant_id] = {
            "mutant_id": mutant_id,
            "t0_status": None,
            "t1_status": None,
            "category": "INVALID",
            **_catalog_view(catalog.get(mutant_id)),
        }

    items = [by_id[mutant_id] for mutant_id in sorted(by_id)]
    counts: dict[str, int] = {}
    for item in items:
        counts[item["category"]] = counts.get(item["category"], 0) + 1

    return {
        "key": key,
        "label": label,
        "verify_dir": str(verify_dir),
        "decision": result.get("decision"),
        "reason": result.get("reason"),
        "exit_code": result.get("exit_code"),
        "mutation_score": result.get("mutation_score") or {},
        "lost": result.get("lost") or [],
        "gained": result.get("gained") or [],
        "retained": result.get("retained") or [],
        "excluded": result.get("excluded") or {},
        "elapsed_s": result.get("elapsed_s"),
        "items": items,
        "counts": counts,
    }


def resolve_verify_dir(task_dir: Path, matrix_key: str = "initial") -> Path:
    if matrix_key == "initial":
        return task_dir / "core"

    match = ROUND_KEY_RE.fullmatch(matrix_key)
    if not match:
        raise AgentToolError(f"invalid matrix source: {matrix_key}")
    round_no = int(match.group(1))
    if round_no < 1:
        raise AgentToolError("repair round must be positive")
    return task_dir / "repairs" / f"round_{round_no}" / "verify"


def task_matrices(repo_root: Path, task_dir: Path) -> list[dict[str, Any]]:
    matrices: list[dict[str, Any]] = []

    initial = build_matrix(repo_root, task_dir / "core", key="initial", label="初始验收")
    if initial:
        matrices.append(initial)

    repair_root = task_dir / "repairs"
    if repair_root.is_dir():
        for round_dir in sorted(repair_root.glob("round_*")):
            match = ROUND_KEY_RE.fullmatch(round_dir.name)
            if not match:
                continue
            matrix = build_matrix(
                repo_root,
                round_dir / "verify",
                key=match.group(0),
                label=f"修复第 {match.group(1)} 轮复验",
            )
            if matrix:
                matrices.append(matrix)

    return matrices


def get_matrix_evidence(task_dir: Path, matrix_key: str, mutant_id: str) -> dict[str, Any]:
    if not MUTANT_ID_RE.fullmatch(mutant_id.strip().upper()):
        raise AgentToolError(f"invalid mutant id: {mutant_id}")
    verify_dir = resolve_verify_dir(task_dir, matrix_key)
    evidence = get_mutant_evidence(verify_dir, mutant_id.upper())
    return evidence.model_dump(mode="json")
