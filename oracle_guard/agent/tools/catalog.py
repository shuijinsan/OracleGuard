"""Default read/execute tool catalog wrapping existing OracleGuard services.

The first catalog intentionally excludes arbitrary patch writes.  Patch
application will be added behind hash-bound human approval in a later P0 step.
"""

from __future__ import annotations

import re
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from ...integrity import verify_verification_manifest
from ...preflight import runtime_preflight
from ..git_tools import read_git_context
from ..guard_tools import resolve_within, run_oracle_verify
from ..matrix_service import get_matrix_evidence
from ..storage import read_json
from .base import ToolContext, ToolDefinition, ToolPermission, ToolRegistry

TASK_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
DEFAULT_MANIFEST = "results/verification_manifests/S01_natural_list.json"


class EmptyArgs(BaseModel):
    pass


class ManifestArgs(BaseModel):
    manifest: str = Field(default=DEFAULT_MANIFEST, description="仓库内 Manifest 相对路径或仓库内绝对路径")


class PreflightArgs(ManifestArgs):
    timeout_s: int = Field(default=60, ge=1, le=300)


class VerifyArgs(ManifestArgs):
    timeout_s: int = Field(default=300, ge=1, le=900)


class TaskStatusArgs(BaseModel):
    task_id: str | None = Field(default=None, description="任务 ID；使用当前任务上下文时可省略")


class EvidenceArgs(BaseModel):
    mutant_id: str = Field(..., description="变异样本 ID，例如 M012")
    matrix_key: str = Field(default="initial", description="矩阵轮次：initial 或 round_N")


class ReportArgs(BaseModel):
    task_id: str
    format: Literal["md", "json"] = "md"


def _task_dir(ctx: ToolContext, task_id: str | None = None) -> Path:
    if ctx.task_dir is not None and (not task_id or ctx.task_dir.name == task_id):
        return ctx.task_dir
    resolved_id = task_id or ctx.task_id
    if not resolved_id or not TASK_ID_RE.fullmatch(resolved_id):
        raise ValueError("valid task_id or task_dir context is required")
    path = resolve_within(ctx.repo_root, Path("agent_runs") / resolved_id)
    if not path.is_dir():
        raise FileNotFoundError(f"task directory not found: {resolved_id}")
    return path


def _inspect_repository(_: EmptyArgs, ctx: ToolContext) -> dict:
    git = read_git_context(ctx.repo_root)
    return {
        "repo_root": str(ctx.repo_root),
        "exists": ctx.repo_root.is_dir(),
        "git": git.model_dump(mode="json"),
    }


def _inspect_changes(_: EmptyArgs, ctx: ToolContext) -> dict:
    git = read_git_context(ctx.repo_root)
    return git.model_dump(mode="json")


def _check_manifest(args: ManifestArgs, ctx: ToolContext) -> dict:
    manifest = resolve_within(ctx.repo_root, args.manifest)
    report = verify_verification_manifest(manifest, ctx.repo_root)
    result = asdict(report)
    result["manifest_path"] = str(manifest)
    return result


def _run_preflight(args: PreflightArgs, ctx: ToolContext) -> dict:
    manifest = resolve_within(ctx.repo_root, args.manifest)
    if not manifest.is_file():
        raise FileNotFoundError(f"manifest not found: {manifest}")
    return runtime_preflight(manifest, ctx.repo_root, timeout_s=args.timeout_s)


def _verify_acceptance(args: VerifyArgs, ctx: ToolContext) -> dict:
    task_dir = _task_dir(ctx)
    manifest = resolve_within(ctx.repo_root, args.manifest)
    run_dir = task_dir / "tool_verify"
    envelope = run_oracle_verify(
        repo_root=ctx.repo_root,
        manifest_path=manifest,
        run_dir=run_dir,
        timeout_s=args.timeout_s,
    )
    return envelope


def _get_task_status(args: TaskStatusArgs, ctx: ToolContext) -> dict:
    task_dir = _task_dir(ctx, args.task_id)
    state = read_json(task_dir / "task.json")
    return {
        "task_id": state.get("task_id"),
        "status": state.get("status"),
        "core_decision": state.get("core_decision"),
        "core_exit_code": state.get("core_exit_code"),
        "repair_round": state.get("repair_round"),
        "error": state.get("error"),
        "updated_utc": state.get("updated_utc"),
    }


def _get_regression_evidence(args: EvidenceArgs, ctx: ToolContext) -> dict:
    task_dir = _task_dir(ctx)
    return get_matrix_evidence(task_dir, args.matrix_key, args.mutant_id)


def _export_report(args: ReportArgs, ctx: ToolContext) -> dict:
    # Local import avoids a tools -> web -> tools import cycle in later phases.
    from ..report_service import report_filename, render_json_report, render_acceptance_report
    from ..web import get_run_detail

    detail = get_run_detail(ctx.repo_root, args.task_id)
    if args.format == "json":
        content = render_json_report(detail)
    else:
        content = render_acceptance_report(detail)
    return {
        "task_id": args.task_id,
        "format": args.format,
        "filename": report_filename(args.task_id, args.format),
        "content": content,
    }


def _list_verification_manifests(_: EmptyArgs, ctx: ToolContext) -> list[dict]:
    from ..web import list_manifests

    return list_manifests(ctx.repo_root)


def _list_repair_candidates(_: EmptyArgs, ctx: ToolContext) -> list[dict]:
    from ..web import list_repair_candidates

    return list_repair_candidates(ctx.repo_root)


def create_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    tools = [
        ToolDefinition(
            name="inspect_repository",
            description="读取当前 OracleGuard 仓库的基本信息和只读 Git 上下文。",
            args_model=EmptyArgs,
            handler=_inspect_repository,
            permission=ToolPermission.READ,
            timeout_s=30,
        ),
        ToolDefinition(
            name="inspect_changes",
            description="读取工作区状态、diff 统计和当前提交，用于理解 AI 编程改动范围。",
            args_model=EmptyArgs,
            handler=_inspect_changes,
            permission=ToolPermission.READ,
            timeout_s=30,
        ),
        ToolDefinition(
            name="check_manifest",
            description="校验验收 Manifest 的结构、文件哈希、T0/T1 与变异样本绑定。",
            args_model=ManifestArgs,
            handler=_check_manifest,
            permission=ToolPermission.READ,
            timeout_s=30,
        ),
        ToolDefinition(
            name="run_preflight",
            description="执行 Manifest 完整性检查和未变异基线 T0/T1 试跑。",
            args_model=PreflightArgs,
            handler=_run_preflight,
            permission=ToolPermission.EXECUTE,
            timeout_s=90,
        ),
        ToolDefinition(
            name="verify_acceptance",
            description="通过 OracleGuard Core 子进程执行冻结范围验收并保存原始结果。",
            args_model=VerifyArgs,
            handler=_verify_acceptance,
            permission=ToolPermission.EXECUTE,
            timeout_s=300,
        ),
        ToolDefinition(
            name="get_task_status",
            description="读取 OracleGuard Agent 任务的持久化状态、退出码和错误摘要。",
            args_model=TaskStatusArgs,
            handler=_get_task_status,
            permission=ToolPermission.READ,
            timeout_s=10,
        ),
        ToolDefinition(
            name="get_regression_evidence",
            description="读取指定变异样本在初始验收或修复轮中的 T0/T1 证据。",
            args_model=EvidenceArgs,
            handler=_get_regression_evidence,
            permission=ToolPermission.READ,
            timeout_s=30,
        ),
        ToolDefinition(
            name="export_report",
            description="生成指定任务的 Markdown 或 JSON 验收报告内容。",
            args_model=ReportArgs,
            handler=_export_report,
            permission=ToolPermission.READ,
            timeout_s=30,
        ),
        ToolDefinition(
            name="list_verification_manifests",
            description="列出仓库版本化和本地上传的验收 Manifest。",
            args_model=EmptyArgs,
            handler=_list_verification_manifests,
            permission=ToolPermission.READ,
            timeout_s=30,
        ),
        ToolDefinition(
            name="list_repair_candidates",
            description="列出已准备的修复候选文件；仅读取列表，不应用补丁。",
            args_model=EmptyArgs,
            handler=_list_repair_candidates,
            permission=ToolPermission.READ,
            timeout_s=30,
        ),
    ]
    for tool in tools:
        registry.register(tool)
    return registry
