"""Authorized business-contract changes (feature removal, expectation change...).

The frozen manifest answers "what must stay detected".  When a business really
removes a feature, keeping that mutant in the contract is wrong — but silently
editing the manifest would make every past verdict meaningless.  This module
therefore records a *versioned change request with rationale and approver* and
returns the contract digest before/after, so a later manifest version can be
derived from an auditable chain instead of an edit someone forgot about.

It never mutates `mutants/`, `baseline` or an existing manifest.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .authorization import ApprovalError, contract_digest
from .guard_tools import AgentToolError, resolve_within

CHANGE_TYPES = {
    "feature_removal": "业务功能合法删除",
    "expected_behavior_change": "预期行为调整",
    "test_path_change": "测试文件路径变化",
    "scope_adjustment": "验收范围调整",
}
MIN_RATIONALE_CHARS = 10


class ContractChangeError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _existing_changes(task_dir: Path) -> list[dict[str, Any]]:
    directory = task_dir / "contract_changes"
    if not directory.is_dir():
        return []
    records = []
    for path in sorted(directory.glob("change_*.json")):
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return records


def record_contract_change(
    *,
    repo_root: str | Path,
    task_dir: str | Path,
    change_type: str,
    rationale: str,
    approved_by: str,
    affected_paths: list[str],
    manifest_reference: str,
    expected_ids_after: list[str] | None = None,
    evidence_refs: list[str] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Persist one contract-change record and return it."""

    if change_type not in CHANGE_TYPES:
        raise ContractChangeError("UNKNOWN_CHANGE_TYPE", f"{change_type} is not one of {sorted(CHANGE_TYPES)}")
    if len(str(rationale or "").strip()) < MIN_RATIONALE_CHARS:
        raise ContractChangeError("RATIONALE_TOO_SHORT", f"rationale must be at least {MIN_RATIONALE_CHARS} characters")
    if not str(approved_by or "").strip():
        raise ContractChangeError("APPROVER_REQUIRED", "approved_by must identify the approver")
    if not affected_paths:
        raise ContractChangeError("AFFECTED_PATHS_REQUIRED", "at least one affected path is required")

    repo = Path(repo_root).resolve()
    try:
        directory = resolve_within(repo, task_dir)
    except AgentToolError as exc:
        raise ContractChangeError("TASK_DIR_OUT_OF_SCOPE", str(exc)) from exc
    normalized_paths = []
    for item in affected_paths:
        try:
            normalized_paths.append(resolve_within(repo, item).relative_to(repo).as_posix())
        except (AgentToolError, ValueError) as exc:
            raise ContractChangeError("AFFECTED_PATH_OUT_OF_SCOPE", f"{item}: {exc}") from exc

    try:
        digest_before = contract_digest(repo_root=repo, manifest_reference=manifest_reference)
    except ApprovalError as exc:
        raise ContractChangeError(exc.code, exc.message) from exc

    stamp = now or datetime.now(timezone.utc)
    history = _existing_changes(directory)
    sequence = len(history) + 1
    record = {
        "version": f"contract_change.v1#{sequence}",
        "sequence": sequence,
        "change_type": change_type,
        "change_label": CHANGE_TYPES[change_type],
        "rationale": str(rationale).strip(),
        "approved_by": str(approved_by).strip(),
        "affected_paths": sorted(dict.fromkeys(normalized_paths)),
        "manifest_reference": str(manifest_reference),
        "contract_digest_before": digest_before,
        "expected_ids_after": sorted(str(item) for item in (expected_ids_after or [])),
        "evidence_refs": sorted({str(item) for item in (evidence_refs or [])}),
        "created_at": stamp.isoformat(),
        "supersedes": history[-1]["version"] if history else None,
        "note": (
            "record only: this does not rewrite the frozen manifest; "
            "a new manifest version must be derived from this chain"
        ),
    }

    changes_dir = directory / "contract_changes"
    changes_dir.mkdir(parents=True, exist_ok=True)
    path = changes_dir / f"change_{sequence:02d}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    record["path"] = str(path)
    return record


def contract_change_history(*, repo_root: str | Path, task_dir: str | Path) -> list[dict[str, Any]]:
    repo = Path(repo_root).resolve()
    try:
        directory = resolve_within(repo, task_dir)
    except AgentToolError as exc:
        raise ContractChangeError("TASK_DIR_OUT_OF_SCOPE", str(exc)) from exc
    return _existing_changes(directory)
