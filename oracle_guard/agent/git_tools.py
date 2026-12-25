"""Read-only Git tools.

M1 deliberately uses fixed argv lists. The model cannot supply arbitrary Git
arguments or write through this module.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .contracts import GitContext


def _run_git(repo: Path, args: list[str], timeout: int) -> tuple[int, str, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def read_git_context(repo_root: str | Path, timeout_s: int = 30) -> GitContext:
    repo = Path(repo_root).resolve()
    if not (repo / ".git").exists():
        return GitContext(available=False, error="not a git worktree")

    try:
        _, branch, branch_err = _run_git(repo, ["rev-parse", "--abbrev-ref", "HEAD"], timeout_s)
        _, status, status_err = _run_git(repo, ["status", "--porcelain"], timeout_s)
        _, diff_stat, diff_err = _run_git(repo, ["diff", "--stat"], timeout_s)
        _, staged_stat, staged_err = _run_git(repo, ["diff", "--cached", "--stat"], timeout_s)
        _, head, head_err = _run_git(repo, ["rev-parse", "--short", "HEAD"], timeout_s)

        errors = [e for e in (branch_err, status_err, diff_err, staged_err, head_err) if e]
        return GitContext(
            available=True,
            branch=branch or None,
            status_porcelain=status,
            diff_stat=diff_stat,
            staged_diff_stat=staged_stat,
            head_commit=head or None,
            error="; ".join(errors)[:500] if errors else None,
        )
    except subprocess.TimeoutExpired:
        return GitContext(available=False, error=f"git command timed out after {timeout_s}s")
    except OSError as exc:
        return GitContext(available=False, error=str(exc)[:500])
