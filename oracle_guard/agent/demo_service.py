"""One-command demo orchestration for the built-in S01 regression case."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .agent_service import run_diagnosis
from .contracts import ExecutionBudget, TaskStatus
from .guard_tools import AgentToolError
from .repair_service import apply_authorized_repair
from .storage import read_json

DEFAULT_MANIFEST = "results/verification_manifests/S01_natural_list.json"
DEFAULT_REPAIRED_FILE = "fixtures/repairs/S01_M012_repaired_candidate.py"


def run_s01_demo(
    *,
    repo_root: str | Path,
    provider: str = "deterministic",
    authorized_by: str = "demo-local-user",
    authorization_note: str = "OracleGuard Agent 一键演示：授权恢复 S01 二元列表测试覆盖",
    authorize_repair: bool = False,
    timeout_s: int = 300,
) -> dict[str, Any]:
    repo = Path(repo_root).resolve()
    state = run_diagnosis(
        repo_root=repo,
        manifest_path=DEFAULT_MANIFEST,
        request="演示：AI 优化测试后总分上升但丢失 M012 检出能力，授权修复并复验。",
        provider=provider,
        budget=ExecutionBudget(verify_timeout_s=timeout_s),
    )

    diagnosis = read_json(Path(state.diagnosis_path)) if state.diagnosis_path else {}
    lost = list(diagnosis.get("lost", []))

    if state.status == TaskStatus.COMPLETED and not lost:
        return {
            "diagnosis": state.model_dump(mode="json"),
            "repair": None,
            "demo_outcome": "already_green",
            "message": "首次诊断未发现 Lost，无需修复。",
        }

    if "M012" not in lost:
        return {
            "diagnosis": state.model_dump(mode="json"),
            "repair": None,
            "demo_outcome": "unsupported_builtin_repair",
            "message": f"一键修复仅内置支持 S01/M012；当前 Lost={lost}，请按修复工单处理。",
        }

    if not authorize_repair:
        return {
            "diagnosis": state.model_dump(mode="json"),
            "repair": None,
            "demo_outcome": "awaiting_authorization",
            "message": "诊断已完成；追加 --authorize-repair 后将执行内置修复候选和复验。",
        }

    repaired_file = repo / DEFAULT_REPAIRED_FILE
    if not repaired_file.is_file():
        raise AgentToolError(f"built-in repair candidate missing: {repaired_file}")

    repair = apply_authorized_repair(
        repo_root=repo,
        task_dir=Path(state.task_dir),
        repaired_file=repaired_file,
        authorized_by=authorized_by,
        authorization_note=authorization_note,
        authorize=True,
        timeout_s=timeout_s,
    )
    return {
        "diagnosis": state.model_dump(mode="json"),
        "repair": repair.model_dump(mode="json"),
        "demo_outcome": repair.status.value,
        "message": "S01 诊断、授权修复和同范围复验已完成。",
    }
