"""Application service for one OracleGuard Agent diagnosis run."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from .contracts import (
    AgentExplanation,
    Diagnosis,
    ExecutionBudget,
    GitContext,
    ModelProvider,
    TaskState,
    TaskStatus,
)
from .diagnosis_agent import DiagnosisAgent, ProviderConfigurationError
from .git_tools import read_git_context
from .guard_tools import (
    AgentToolError,
    collect_lost_evidence,
    render_repair_markdown,
    resolve_within,
    run_oracle_verify,
    VerifyTimeoutError,
)
from .storage import append_event, ensure_dir, save_state, write_json


def _new_task_id() -> str:
    return "og_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _render_summary(diagnosis: Diagnosis, status: TaskStatus) -> str:
    lines = [
        "# OracleGuard Agent 诊断摘要",
        "",
        f"- 任务：`{diagnosis.task_id}`",
        f"- Agent 状态：`{status.value}`",
        f"- Core 决策：`{diagnosis.core_decision or 'UNKNOWN'}`（退出码 `{diagnosis.core_exit_code}`）",
        f"- Lost：`{', '.join(diagnosis.lost) if diagnosis.lost else '无'}`",
        f"- Gained：`{', '.join(diagnosis.gained) if diagnosis.gained else '无'}`",
        "",
        "## Agent 解释",
        "",
        diagnosis.explanation.summary,
        "",
    ]
    if diagnosis.explanation.likely_cause:
        lines.extend(["### 可能原因", "", diagnosis.explanation.likely_cause, ""])
    if diagnosis.explanation.repair_steps:
        lines.extend(["### 建议步骤", ""])
        lines.extend(f"{i}. {step}" for i, step in enumerate(diagnosis.explanation.repair_steps, 1))
        lines.append("")
    if diagnosis.explanation.needs_human:
        lines.extend(["### 需要人工确认", ""])
        lines.extend(f"- {q}" for q in diagnosis.explanation.approval_questions)
        lines.append("")
    if diagnosis.repair_task_path:
        lines.extend(["## 修复工单", "", f"[`repair_task.md`]({Path(diagnosis.repair_task_path).name})", ""])
    if diagnosis.explanation.model_status == "fallback":
        lines.extend(
            [
                "## 模型降级说明",
                "",
                f"DeepSeek 调用未成功，已使用离线规则结果：{diagnosis.explanation.fallback_reason}",
                "",
            ]
        )
    return "\n".join(lines)


def run_diagnosis(
    *,
    repo_root: str | Path,
    manifest_path: str | Path,
    output_root: str | Path | None = None,
    request: str = "",
    provider: ModelProvider | str = ModelProvider.DETERMINISTIC,
    budget: ExecutionBudget | None = None,
    model_client: object | None = None,
) -> TaskState:
    repo = Path(repo_root).resolve()
    budget = budget or ExecutionBudget()
    provider_value = provider.value if isinstance(provider, ModelProvider) else str(provider)

    if provider_value == ModelProvider.DEEPSEEK.value and model_client is None:
        if not os.getenv("DEEPSEEK_API_KEY"):
            raise ProviderConfigurationError(
                "DEEPSEEK_API_KEY is not set; use deterministic provider or configure the key."
            )

    manifest = resolve_within(repo, manifest_path)
    if not manifest.is_file():
        raise AgentToolError(f"manifest not found: {manifest}")

    out_root = resolve_within(repo, output_root or (repo / "agent_runs"))
    task_id = _new_task_id()
    task_dir = ensure_dir(out_root / task_id)
    events_path = task_dir / "events.jsonl"

    state = TaskState(
        task_id=task_id,
        request=request,
        provider=ModelProvider(provider_value),
        repo_root=str(repo),
        manifest_path=str(manifest),
        task_dir=str(task_dir),
        events_path=str(events_path),
        budget=budget,
    )
    append_event(events_path, "task_created", {"request": request, "provider": provider_value})
    save_state(state)

    try:
        state.status = TaskStatus.COLLECTING_GIT
        save_state(state)
        git = read_git_context(repo, timeout_s=budget.git_timeout_s)
        append_event(events_path, "git_context", git.model_dump())

        state.status = TaskStatus.VERIFYING
        core_dir = task_dir / "core"
        state.core_run_dir = str(core_dir)
        save_state(state)

        envelope = run_oracle_verify(
            repo_root=repo,
            manifest_path=manifest,
            run_dir=core_dir,
            timeout_s=budget.verify_timeout_s,
        )
        result = envelope.get("result")
        state.core_exit_code = envelope.get("exit_code")
        append_event(
            events_path,
            "verify_completed",
            {"exit_code": state.core_exit_code, "has_result": result is not None},
        )

        if result is None:
            state.status = TaskStatus.FAILED
            state.error = envelope.get("result_error") or (
                "OracleGuard verify finished without a readable verify_result.json"
            )
            append_event(
                events_path,
                "verify_failed",
                {
                    "exit_code": state.core_exit_code,
                    "error": state.error,
                    "stdout_log_path": envelope.get("stdout_log_path"),
                    "stderr_log_path": envelope.get("stderr_log_path"),
                },
            )
            save_state(state)
            return state

        state.core_decision = result.get("decision")
        if state.core_decision == "INCONCLUSIVE":
            append_event(
                events_path,
                "verify_inconclusive",
                {
                    "reason": result.get("reason"),
                    "result_source": envelope.get("result_source"),
                    "failures": result.get("failures", []),
                },
            )
        state.status = TaskStatus.ANALYZING_EVIDENCE
        save_state(state)

        evidence_models = collect_lost_evidence(result, core_dir)
        evidence_dicts = [item.model_dump() for item in evidence_models]

        agent = DiagnosisAgent(
            provider=provider_value,
            client=model_client,
            max_model_calls=budget.max_model_calls,
            max_tool_calls=budget.max_tool_calls,
        )
        explanation: AgentExplanation = agent.explain(
            request=request,
            run_dir=str(core_dir),
            result=result,
            evidence=evidence_dicts,
            git=git,
        )
        state.model_usage = explanation.usage

        repair_path: Path | None = None
        lost = list(result.get("lost", []))
        if lost:
            repair_path = task_dir / "repair_task.md"
            repair_path.write_text(
                render_repair_markdown(result, evidence_models), encoding="utf-8"
            )

        diagnosis = Diagnosis(
            task_id=task_id,
            request=request,
            repo_root=str(repo),
            manifest_path=str(manifest),
            core_run_dir=str(core_dir),
            core_exit_code=state.core_exit_code,
            core_decision=state.core_decision,
            mutation_score=result.get("mutation_score", {}),
            lost=lost,
            gained=list(result.get("gained", [])),
            retained=list(result.get("retained", [])),
            excluded=result.get("excluded", {}),
            git=git,
            evidence=evidence_models,
            explanation=explanation,
            repair_task_path=str(repair_path) if repair_path else None,
        )
        diagnosis_path = task_dir / "diagnosis.json"
        write_json(diagnosis_path, diagnosis)
        (task_dir / "summary.md").write_text(
            _render_summary(diagnosis, _status_for_result(state.core_exit_code, state.core_decision)),
            encoding="utf-8",
        )

        state.diagnosis_path = str(diagnosis_path)
        state.repair_task_path = str(repair_path) if repair_path else None
        state.status = _status_for_result(state.core_exit_code, state.core_decision)
        save_state(state)
        return state

    except VerifyTimeoutError as exc:
        state.status = TaskStatus.FAILED
        state.error = str(exc)[:1000]
        append_event(events_path, "verify_timeout", {"error": state.error})
        save_state(state)
        return state

    except Exception as exc:
        state.status = TaskStatus.FAILED
        state.error = f"{type(exc).__name__}: {str(exc)[:1000]}"
        append_event(events_path, "task_failed", {"error": state.error})
        save_state(state)
        raise


def _status_for_result(exit_code: int | None, decision: str | None) -> TaskStatus:
    if exit_code == 0 and decision == "NO_OBSERVED_REGRESSION":
        return TaskStatus.COMPLETED
    if exit_code == 1 and decision == "REGRESSION":
        return TaskStatus.AWAITING_REPAIR_AUTHORIZATION
    if exit_code == 2 or decision == "INCONCLUSIVE":
        return TaskStatus.NEEDS_HUMAN
    return TaskStatus.NEEDS_HUMAN
