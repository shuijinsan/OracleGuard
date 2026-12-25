"""Authorized repair candidate application and same-scope reverification.

M2 does not let the model mutate frozen anchors. It accepts a complete repaired
test candidate from an authorized worker (human, Codex or a prepared patch),
copies it into the task evidence directory, records an audit trail, derives a
new candidate manifest, and reruns OracleGuard Core.
"""

from __future__ import annotations

import difflib
import json
import shutil
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from ..integrity import file_sha
from .contracts import TaskState, TaskStatus, utc_now
from .guard_tools import (
    AgentToolError,
    VerifyTimeoutError,
    collect_lost_evidence,
    resolve_within,
    run_oracle_verify,
)
from .storage import append_event, read_json, save_state, write_json


class RepairAuthorization(BaseModel):
    schema_version: str = "og.repair_authorization.v1"
    task_id: str
    round: int
    lost_ids: list[str]
    allowed_test_paths: list[str]
    logical_test_path: str
    repaired_source_sha256: str
    authorized_by: str
    authorization_note: str = ""
    authorized_utc: str = Field(default_factory=utc_now)


class RepairResult(BaseModel):
    schema_version: str = "og.repair_result.v1"
    task_id: str
    round: int
    status: TaskStatus
    authorized_by: str
    original_t1_path: str
    original_t1_sha256: str
    repaired_source_path: str
    candidate_path: str
    candidate_sha256: str
    diff_path: str
    authorization_path: str
    repair_manifest_path: str
    verify_dir: str
    core_exit_code: int | None = None
    core_decision: str | None = None
    lost: list[str] = Field(default_factory=list)
    gained: list[str] = Field(default_factory=list)
    retained: list[str] = Field(default_factory=list)
    mutation_score: dict[str, float] = Field(default_factory=dict)
    excluded: dict[str, Any] = Field(default_factory=dict)
    reason: str = ""
    evidence_available: bool = False
    error: str | None = None
    created_utc: str = Field(default_factory=utc_now)


def _load_task(task_dir: Path) -> TaskState:
    path = task_dir / "task.json"
    if not path.is_file():
        raise AgentToolError(f"task.json not found: {path}")
    return TaskState.model_validate(read_json(path))


def _load_diagnosis(task_dir: Path) -> dict[str, Any]:
    path = task_dir / "diagnosis.json"
    if not path.is_file():
        raise AgentToolError(f"diagnosis.json not found: {path}")
    return read_json(path)


def _relative_posix(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _write_diff(
    diff_path: Path,
    *,
    original_path: str,
    candidate_path: str,
    original_text: str,
    repaired_text: str,
) -> None:
    diff = difflib.unified_diff(
        original_text.splitlines(),
        repaired_text.splitlines(),
        fromfile=f"a/{original_path}",
        tofile=f"b/{candidate_path}",
        lineterm="",
    )
    diff_path.write_text("\n".join(diff) + "\n", encoding="utf-8")


def _derive_repair_manifest(
    original_manifest: dict[str, Any],
    *,
    task_id: str,
    round_no: int,
    original_t1_rel: str,
    original_t1_sha: str,
    candidate_rel: str,
    candidate_abs: Path,
) -> dict[str, Any]:
    manifest = json.loads(json.dumps(original_manifest))  # deep copy JSON data
    manifest["created_at_utc"] = utc_now()
    manifest["note"] = (
        f"authorized repair round {round_no} for task {task_id}; "
        "P/T0/mutants/expected IDs remain bound to the original manifest."
    )
    manifest["tests"]["t1"] = {
        "path": candidate_rel,
        "sha256_bytes": file_sha(candidate_abs),
        "trusted": False,
        "note": f"authorized repaired candidate; original T1 {original_t1_rel} sha256={original_t1_sha}",
    }
    manifest["repair_lineage"] = {
        "task_id": task_id,
        "round": round_no,
        "original_manifest_created_at_utc": original_manifest.get("created_at_utc"),
        "original_t1_path": original_t1_rel,
        "original_t1_sha256": original_t1_sha,
        "repaired_t1_path": candidate_rel,
        "repaired_t1_sha256": file_sha(candidate_abs),
        "baseline_unchanged": True,
        "t0_unchanged": True,
        "mutants_unchanged": True,
        "expected_mutant_ids_unchanged": True,
    }
    return manifest


def _render_repair_summary(result: RepairResult) -> str:
    lines = [
        f"# M2 授权修复复验摘要（第 {result.round} 轮）",
        "",
        f"- 任务：`{result.task_id}`",
        f"- 状态：`{result.status.value}`",
        f"- 授权人：`{result.authorized_by}`",
        f"- Core 决策：`{result.core_decision}`（退出码 `{result.core_exit_code}`）",
        f"- Lost：`{', '.join(result.lost) if result.lost else '无'}`",
        f"- Gained：`{', '.join(result.gained) if result.gained else '无'}`",
        f"- 变异分数：{result.mutation_score}",
        "",
        "## 审计文件",
        "",
        f"- 修复 diff：[`repair.diff`](repair.diff)",
        f"- 授权记录：[`authorization.json`](authorization.json)",
        f"- 派生 manifest：[`repair_manifest.json`](repair_manifest.json)",
        f"- Core 原始输出：`{result.verify_dir}`",
        "",
    ]
    if result.error:
        lines.extend(["## 执行错误", "", result.error, ""])
    if result.status == TaskStatus.REPAIR_VERIFIED:
        lines.extend(
            [
                "结论：在 P、T0、冻结变异集和 expected IDs 不变的情况下，修复候选未再报告 Lost。",
                "",
                "注意：这只证明当前有限变异范围内未观察到原有检出能力丢失，不等同于完整业务正确性证明。",
            ]
        )
    elif result.status == TaskStatus.AWAITING_REPAIR_AUTHORIZATION:
        lines.append("仍有 Lost，需要下一轮授权修复或转人工处理。")
    else:
        lines.append("复验未形成通过结论，请检查 Core 证据、预检结果或修复预算。")
    return "\n".join(lines) + "\n"


def apply_authorized_repair(
    *,
    repo_root: str | Path,
    task_dir: str | Path,
    repaired_file: str | Path,
    authorized_by: str,
    authorize: bool,
    authorization_note: str = "",
    round_no: int | None = None,
    timeout_s: int = 300,
) -> RepairResult:
    if not authorize:
        raise AgentToolError("repair requires explicit authorize=True / --authorize-repair")
    if not authorized_by.strip():
        raise AgentToolError("authorized_by must identify the human or approved integration")

    repo = Path(repo_root).resolve()
    task_dir = resolve_within(repo, task_dir)
    repaired_source = resolve_within(repo, repaired_file)
    if not repaired_source.is_file():
        raise AgentToolError(f"repaired test file not found: {repaired_source}")

    state = _load_task(task_dir)
    diagnosis = _load_diagnosis(task_dir)
    if state.status not in (
        TaskStatus.AWAITING_REPAIR_AUTHORIZATION,
        TaskStatus.REPAIR_BUDGET_EXHAUSTED,
    ):
        raise AgentToolError(f"task status {state.status.value} does not accept repair")

    next_round = round_no or (state.repair_round + 1)
    if next_round != state.repair_round + 1:
        raise AgentToolError(
            f"invalid repair round {next_round}; expected {state.repair_round + 1}"
        )
    if next_round < 1 or next_round > state.budget.max_repair_rounds:
        state.status = TaskStatus.REPAIR_BUDGET_EXHAUSTED
        save_state(state)
        raise AgentToolError(
            f"repair round {next_round} exceeds max {state.budget.max_repair_rounds}"
        )

    original_manifest_path = Path(state.manifest_path)
    original_manifest = read_json(original_manifest_path)
    original_t1_rel = original_manifest["tests"]["t1"]["path"]
    original_t1_abs = resolve_within(repo, original_t1_rel)
    original_t1_sha = original_manifest["tests"]["t1"]["sha256_bytes"]
    original_text = original_t1_abs.read_text(encoding="utf-8")
    repaired_text = repaired_source.read_text(encoding="utf-8")

    lost_ids = list(diagnosis.get("lost", []))
    round_dir = task_dir / "repairs" / f"round_{next_round}"
    if round_dir.exists():
        raise AgentToolError(f"repair round directory already exists: {round_dir}")
    round_dir.mkdir(parents=True)

    candidate_path = round_dir / "candidate_test.py"
    shutil.copyfile(repaired_source, candidate_path)
    candidate_sha = file_sha(candidate_path)
    candidate_rel = _relative_posix(repo, candidate_path)

    diff_path = round_dir / "repair.diff"
    _write_diff(
        diff_path,
        original_path=original_t1_rel,
        candidate_path=candidate_rel,
        original_text=original_text,
        repaired_text=repaired_text,
    )

    authorization = RepairAuthorization(
        task_id=state.task_id,
        round=next_round,
        lost_ids=lost_ids,
        allowed_test_paths=[original_t1_rel],
        logical_test_path=original_t1_rel,
        repaired_source_sha256=file_sha(repaired_source),
        authorized_by=authorized_by,
        authorization_note=authorization_note,
    )
    authorization_path = round_dir / "authorization.json"
    write_json(authorization_path, authorization)

    repair_manifest = _derive_repair_manifest(
        original_manifest,
        task_id=state.task_id,
        round_no=next_round,
        original_t1_rel=original_t1_rel,
        original_t1_sha=original_t1_sha,
        candidate_rel=candidate_rel,
        candidate_abs=candidate_path,
    )
    manifest_path = round_dir / "repair_manifest.json"
    write_json(manifest_path, repair_manifest)

    state.repair_round = next_round
    state.last_repair_dir = str(round_dir)
    state.status = TaskStatus.REPAIR_RUNNING
    append_event(
        Path(state.events_path),
        "repair_started",
        {"round": next_round, "authorized_by": authorized_by, "lost_ids": lost_ids},
    )
    save_state(state)

    verify_dir = round_dir / "verify"
    verify_error: str | None = None
    envelope: dict[str, Any] = {}
    try:
        envelope = run_oracle_verify(
            repo_root=repo,
            manifest_path=manifest_path,
            run_dir=verify_dir,
            timeout_s=timeout_s,
        )
    except VerifyTimeoutError as exc:
        verify_error = str(exc)

    result = envelope.get("result") if not verify_error else None
    if not verify_error and result is None:
        verify_error = envelope.get("result_error") or (
            "repair verification produced a missing or unreadable verify_result.json"
        )

    if verify_error:
        failed_result = RepairResult(
            task_id=state.task_id,
            round=next_round,
            status=TaskStatus.FAILED,
            authorized_by=authorized_by,
            original_t1_path=original_t1_rel,
            original_t1_sha256=original_t1_sha,
            repaired_source_path=str(repaired_source),
            candidate_path=str(candidate_path),
            candidate_sha256=candidate_sha,
            diff_path=str(diff_path),
            authorization_path=str(authorization_path),
            repair_manifest_path=str(manifest_path),
            verify_dir=str(verify_dir),
            core_exit_code=envelope.get("exit_code"),
            error=verify_error,
        )
        write_json(round_dir / "repair_result.json", failed_result)
        (round_dir / "repair_summary.md").write_text(
            _render_repair_summary(failed_result), encoding="utf-8"
        )
        state.status = TaskStatus.FAILED
        state.error = verify_error
        append_event(
            Path(state.events_path),
            "repair_failed",
            {"round": next_round, "error": verify_error},
        )
        save_state(state)
        return failed_result

    remaining_lost = list(result.get("lost", []))
    evidence = collect_lost_evidence(result, verify_dir) if remaining_lost else []

    if envelope["exit_code"] == 0 and result.get("decision") == "NO_OBSERVED_REGRESSION" and not remaining_lost:
        status = TaskStatus.REPAIR_VERIFIED
    elif envelope["exit_code"] == 1 and result.get("decision") == "REGRESSION":
        if next_round < state.budget.max_repair_rounds:
            status = TaskStatus.AWAITING_REPAIR_AUTHORIZATION
        else:
            status = TaskStatus.REPAIR_BUDGET_EXHAUSTED
    else:
        status = TaskStatus.NEEDS_HUMAN

    repair_result = RepairResult(
        task_id=state.task_id,
        round=next_round,
        status=status,
        authorized_by=authorized_by,
        original_t1_path=original_t1_rel,
        original_t1_sha256=original_t1_sha,
        repaired_source_path=str(repaired_source),
        candidate_path=str(candidate_path),
        candidate_sha256=candidate_sha,
        diff_path=str(diff_path),
        authorization_path=str(authorization_path),
        repair_manifest_path=str(manifest_path),
        verify_dir=str(verify_dir),
        core_exit_code=envelope.get("exit_code"),
        core_decision=result.get("decision"),
        lost=remaining_lost,
        gained=list(result.get("gained", [])),
        retained=list(result.get("retained", [])),
        mutation_score=result.get("mutation_score", {}),
        excluded=result.get("excluded", {}),
        reason=str(result.get("reason", "")),
        evidence_available=bool(evidence),
    )
    write_json(round_dir / "repair_result.json", repair_result)
    (round_dir / "repair_summary.md").write_text(
        _render_repair_summary(repair_result), encoding="utf-8"
    )

    state.status = status
    state.core_exit_code = envelope.get("exit_code")
    state.core_decision = result.get("decision")
    state.diagnosis_path = str(task_dir / "diagnosis.json")
    state.repair_task_path = str(task_dir / "repair_task.md")
    append_event(
        Path(state.events_path),
        "repair_completed",
        {"round": next_round, "status": status.value, "lost": remaining_lost},
    )
    save_state(state)
    return repair_result
