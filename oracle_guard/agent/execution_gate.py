"""Single execution gate shared by Web, CLI, Python API and LangGraph.

Every path that is allowed to hand candidate bytes to the Core repair service
must pass through :func:`authorize_execution`.  The gate re-checks the bytes on
disk (not just the hash recorded in a candidate JSON), the approval token, the
execution scope and the repair budget, so a caller cannot skip a check by
choosing another entry point.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from ..integrity import file_sha
from .authorization import ApprovalError, approval_summary, verify_approval
from .guard_tools import AgentToolError, resolve_within


class ExecutionDenied(Exception):
    """Execution is refused; ``code`` is stable and safe to log."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _relative(repo: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(repo).as_posix()
    except ValueError as exc:
        raise ExecutionDenied("PATH_OUT_OF_SCOPE", f"{path} is outside {repo}") from exc


def authorize_execution(
    *,
    repo_root: str | Path,
    task_id: str,
    repair_round: int,
    candidate_path: str | Path,
    candidate_sha256: str,
    contract_digest_value: str,
    approval_token: dict[str, Any] | None,
    target_rel_path: str | None = None,
    max_repair_rounds: int | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Return an execution grant, or raise :class:`ExecutionDenied`."""

    repo = Path(repo_root).resolve()
    round_no = int(repair_round)
    if max_repair_rounds is not None and round_no > int(max_repair_rounds):
        raise ExecutionDenied(
            "BUDGET_EXHAUSTED",
            f"repair round {round_no} exceeds max_repair_rounds={int(max_repair_rounds)}",
        )

    try:
        path = resolve_within(repo, candidate_path)
    except AgentToolError as exc:
        raise ExecutionDenied("PATH_OUT_OF_SCOPE", str(exc)) from exc
    if not path.is_file():
        raise ExecutionDenied("CANDIDATE_MISSING", f"candidate file not found: {path}")

    actual = file_sha(path)
    if actual != str(candidate_sha256):
        raise ExecutionDenied(
            "CANDIDATE_HASH_MISMATCH",
            f"file hash {actual} does not match approved {candidate_sha256}",
        )

    try:
        token = verify_approval(
            approval_token,
            task_id=task_id,
            repair_round=round_no,
            candidate_sha256=str(candidate_sha256),
            contract_digest_value=str(contract_digest_value),
            now=now,
        )
    except ApprovalError as exc:
        raise ExecutionDenied(exc.code, exc.message) from exc

    rel = _relative(repo, path)
    # The token scope names the file(s) the human approved editing, not the
    # internal staging path that holds those same bytes.
    scope_target = str(target_rel_path or rel)
    scope = [str(item) for item in token.get("scope") or []]
    if scope and scope_target not in scope:
        raise ExecutionDenied("SCOPE_VIOLATION", f"{scope_target} is not inside the approved scope {scope}")

    return {
        "granted": True,
        "candidate_path": str(path),
        "candidate_rel_path": rel,
        "target_rel_path": scope_target,
        "candidate_sha256": actual,
        "task_id": str(task_id),
        "repair_round": round_no,
        "contract_digest": str(contract_digest_value),
        "approval": approval_summary(token),
    }
