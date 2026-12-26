"""Two-stage repair flow shared by the Web dashboard, the CLI and scripts.

Stage 1 proposes (model or documented stand-in) and stops at
``AWAITING_REPAIR_AUTHORIZATION``; stage 2 issues a hash-bound approval token and
resumes.  Keeping both entry points on this module is what makes the gate
uniform: neither Web nor CLI can reach Core without the token.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from .graph.model_repair import (
    apply_approved_repair,
    issue_approval_for_proposal,
    load_proposal,
    propose_model_repair,
)
from .guard_tools import resolve_within
from .patches.model_generator import ModelPatchGenerator

PROVIDERS = ("deepseek", "scripted")
SCRIPTED_CANDIDATE = "fixtures/repairs/S01_M012_repaired_candidate.py"


class ScriptedFixtureGenerator:
    """Documented stand-in: replays the frozen S01 repaired fixture.

    It exists so the complete propose → review → approve → verify loop can be
    demonstrated and tested without spending model tokens.  Its output is
    labelled ``source=scripted-fixture`` everywhere, never as a model result.
    """

    def __init__(self, candidate_path: str | Path) -> None:
        self.candidate_path = Path(candidate_path)
        self.calls = 0
        self.last_error: str | None = None

    def __call__(self, request) -> dict[str, Any]:
        self.calls += 1
        return {
            "target_path": request.target_path,
            "candidate_text": self.candidate_path.read_text(encoding="utf-8"),
            "repair_goal": "恢复丢失的检测能力（脚本回放样本）",
            "expected_behavior": "T1 保留新增能力，同时重新覆盖丢失的预设错误样本",
            "evidence_refs": list(request.lost_ids),
            "impact_scope": [request.target_path],
            "risk_notes": "脚本回放，不代表模型能力",
            "source": "scripted-fixture",
        }

    def stats(self) -> dict[str, Any]:
        return {"generator": type(self).__name__, "calls": self.calls, "source": "scripted-fixture"}


def build_patch_generator(
    provider: str,
    *,
    repo_root: str | Path,
    scripted_candidate: str | Path | None = None,
) -> Callable[[Any], Any]:
    provider = (provider or "deepseek").strip().lower()
    if provider == "deepseek":
        return ModelPatchGenerator()
    if provider == "scripted":
        path = scripted_candidate or resolve_within(Path(repo_root).resolve(), SCRIPTED_CANDIDATE)
        return ScriptedFixtureGenerator(path)
    raise ValueError(f"unknown patch provider {provider!r}; choose one of {PROVIDERS}")


def propose_stage(
    *,
    repo_root: str | Path,
    task_id: str,
    provider: str = "deepseek",
    maintenance_request: str = "",
    timeout_s: int = 300,
    patch_generator: Any = None,
) -> dict[str, Any]:
    repo = Path(repo_root).resolve()
    generator = patch_generator or build_patch_generator(provider, repo_root=repo)
    proposal = propose_model_repair(
        repo_root=repo,
        task_dir=repo / "agent_runs" / task_id,
        patch_generator=generator,
        timeout_s=timeout_s,
        maintenance_request=maintenance_request,
    )
    return {
        "stage": "propose",
        "task_id": proposal["task_id"],
        "provider": provider,
        "generated": proposal["generated"],
        "approval_required": proposal["approval_required"],
        "review_approved": proposal["review_approved"],
        "review_findings": proposal["review_findings"],
        "candidate_sha256": proposal["candidate_sha256"],
        "repair_round": proposal["repair_round"],
        "contract_digest": proposal["contract_digest"],
        "evidence_audit": proposal["evidence_audit"],
        "diff": proposal["diff"],
        "final_status": proposal["final_status"],
        "proposal_path": proposal.get("proposal_path"),
        "generator": proposal.get("generator"),
        "errors": proposal["errors"],
    }


def approve_stage(
    *,
    repo_root: str | Path,
    task_id: str,
    repair_round: int,
    authorized_by: str,
    note: str = "",
    ttl_seconds: int = 900,
    timeout_s: int = 300,
) -> dict[str, Any]:
    repo = Path(repo_root).resolve()
    identity = str(authorized_by or "").strip()
    if not identity:
        raise ValueError("authorized_by is required to approve a repair")
    proposal = load_proposal(repo_root=repo, task_dir=repo / "agent_runs" / task_id, repair_round=repair_round)
    token = issue_approval_for_proposal(proposal, authorized_by=identity, note=note, ttl_seconds=ttl_seconds)
    applied = apply_approved_repair(
        repo_root=repo,
        task_dir=repo / "agent_runs" / task_id,
        approval_token=token,
        timeout_s=timeout_s,
    )
    return {
        "stage": "approve",
        "task_id": applied["task_id"],
        "approval_token_id": applied["approval_token_id"],
        "approval_resumed": applied["approval_resumed"],
        "final_status": applied["final_status"],
        "repair_status": applied["repair_status"],
        "repair_quality": applied["repair_quality"],
        "reverification": applied["reverification"],
        "errors": applied["errors"],
    }
