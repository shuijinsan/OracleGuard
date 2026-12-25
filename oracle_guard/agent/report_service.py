"""Render exportable acceptance reports from persisted Agent task evidence.

The report is a presentation layer over files already written by the
deterministic core and repair workflow. It never recomputes a verdict.
"""

from __future__ import annotations

import json
from typing import Any


def _pct(value: Any) -> str:
    if isinstance(value, (int, float)):
        return f"{value * 100:.1f}%"
    return "N/A"


def _join_ids(values: Any) -> str:
    if not values:
        return "无"
    if isinstance(values, list):
        return ", ".join(str(item) for item in values) or "无"
    return str(values)


def _code_block(value: str, language: str = "text", limit: int = 12000) -> list[str]:
    text = (value or "").strip()
    if not text:
        return []
    if len(text) > limit:
        text = text[:limit] + "\n...[报告导出截断，完整内容请查看原始证据文件]"
    return [f"```{language}", text, "```"]


def render_acceptance_report(detail: dict[str, Any]) -> str:
    """Build a Markdown acceptance report from ``web.get_run_detail`` output."""

    task = detail.get("task") or {}
    diagnosis = detail.get("diagnosis") or {}
    score = diagnosis.get("mutation_score") or {}
    explanation = diagnosis.get("explanation") or {}
    rounds = detail.get("rounds") or []
    events = detail.get("events") or []
    evidence = diagnosis.get("evidence") or []

    task_id = task.get("task_id") or diagnosis.get("task_id") or "unknown"
    status = task.get("status") or diagnosis.get("status") or "UNKNOWN"
    decision = task.get("core_decision") or diagnosis.get("decision") or "N/A"
    exit_code = task.get("core_exit_code")
    manifest = task.get("manifest_path") or "N/A"

    lines = [
        "# OracleGuard 验收报告",
        "",
        f"- 任务 ID：`{task_id}`",
        f"- 任务状态：`{status}`",
        f"- Core 判定：`{decision}`",
        f"- Core 退出码：`{exit_code if exit_code is not None else 'N/A'}`",
        f"- Manifest：`{manifest}`",
        f"- 生成方式：根据任务目录已持久化证据导出，未重新执行测试。",
        "",
        "## 1. 结论摘要",
        "",
    ]

    if decision == "REGRESSION" or diagnosis.get("lost"):
        lines.extend(
            [
                "当前冻结验证范围内发现原有错误检出能力丢失。新增检出项不能抵消丢失项；",
                "应查看具体 Lost 证据，恢复对应测试断言或进入人工契约变更确认。",
                "",
            ]
        )
    elif decision == "NO_OBSERVED_REGRESSION":
        lines.extend(
            [
                "当前冻结验证范围内未观察到原有检出能力丢失。该结论不代表程序不存在其他缺陷，",
                "也不外推到冻结错误样本集合之外。",
                "",
            ]
        )
    elif decision == "INCONCLUSIVE" or status in {"NEEDS_HUMAN", "FAILED"}:
        lines.extend(
            [
                "当前证据不足以形成完整验收结论，或执行过程中出现需要人工处理的问题。",
                "应先处理完整性、预检、超时、执行异常或授权问题，再重新验证。",
                "",
            ]
        )
    else:
        lines.extend(["当前任务尚未形成最终验收结论，请结合任务状态和事件记录判断。", ""])

    lines.extend(
        [
            "## 2. 核心指标",
            "",
            "| 指标 | 值 |",
            "|---|---:|",
            f"| 旧测试检出率 T0 | {_pct(score.get('t0'))} |",
            f"| 当前/修复后测试检出率 T1 | {_pct(score.get('t1'))} |",
            f"| Lost（原有能力丢失） | {len(diagnosis.get('lost') or [])} |",
            f"| Gained（新增检出） | {len(diagnosis.get('gained') or [])} |",
            f"| Retained（保留检出） | {len(diagnosis.get('retained') or [])} |",
            "",
            f"- Lost IDs：{_join_ids(diagnosis.get('lost'))}",
            f"- Gained IDs：{_join_ids(diagnosis.get('gained'))}",
            f"- Retained IDs：{_join_ids(diagnosis.get('retained'))}",
            "",
        ]
    )

    if explanation.get("summary"):
        lines.extend(["## 3. Agent 解释", "", str(explanation["summary"]).strip(), ""])
        steps = explanation.get("repair_steps") or []
        if steps:
            lines.append("建议步骤：")
            lines.append("")
            for index, step in enumerate(steps, 1):
                lines.append(f"{index}. {step}")
            lines.append("")

    lines.extend(["## 4. 逐项退化证据", ""])
    if not evidence:
        lines.append("当前诊断没有展开的 Lost 证据。")
        lines.append("")
    else:
        for item in evidence:
            mutant_id = item.get("mutant_id", "UNKNOWN")
            lines.extend(
                [
                    f"### {mutant_id}",
                    "",
                    f"- T0：`{item.get('t0_status', 'N/A')}`；"
                    f"测试数 {item.get('t0_tests', 'N/A')}；失败 {item.get('t0_failures', 'N/A')}",
                    f"- T1：`{item.get('t1_status', 'N/A')}`；"
                    f"测试数 {item.get('t1_tests', 'N/A')}；失败 {item.get('t1_failures', 'N/A')}",
                ]
            )
            if item.get("error"):
                lines.append(f"- 证据读取异常：{item['error']}")
            lines.append("")
            t0_evidence = item.get("t0_failure_evidence") or []
            t1_evidence = item.get("t1_failure_evidence") or []
            if t0_evidence:
                lines.append("T0 失败证据：")
                lines.extend(_code_block("\n".join(map(str, t0_evidence[:4]))))
            if t1_evidence:
                lines.append("T1 执行证据：")
                lines.extend(_code_block("\n".join(map(str, t1_evidence[:4]))))

    if rounds:
        lines.extend(["## 5. 授权修复与复验轮次", ""])
        for round_item in rounds:
            result = round_item.get("result") or {}
            authorization = round_item.get("authorization") or {}
            round_no = round_item.get("round", result.get("round", "?"))
            lines.extend(
                [
                    f"### Round {round_no}",
                    "",
                    f"- 状态：`{result.get('status', 'N/A')}`",
                    f"- Core 决策：`{result.get('core_decision', 'N/A')}`",
                    f"- Core 退出码：`{result.get('core_exit_code', 'N/A')}`",
                    f"- Lost：{_join_ids(result.get('lost'))}",
                    f"- Gained：{_join_ids(result.get('gained'))}",
                    f"- 授权人：`{authorization.get('authorized_by', result.get('authorized_by', 'N/A'))}`",
                    f"- 授权时间：`{authorization.get('authorized_at_utc', 'N/A')}`",
                    "",
                ]
            )
            if round_item.get("summary"):
                lines.extend(_code_block(round_item["summary"], "markdown", limit=6000))
            if round_item.get("diff"):
                lines.append("<details><summary>修复 diff</summary>")
                lines.extend(_code_block(round_item["diff"], "diff", limit=12000))
                lines.append("</details>")
                lines.append("")

    if events:
        lines.extend(["## 6. 最近执行事件", ""])
        for event in events[-20:]:
            timestamp = event.get("ts_utc") or event.get("timestamp") or ""
            event_type = event.get("type") or event.get("event") or "event"
            message = event.get("message") or event.get("status") or ""
            lines.append(f"- `{timestamp}` **{event_type}** {message}")
        lines.append("")

    lines.extend(
        [
            "## 7. 证据边界",
            "",
            "- 本报告的结论以 OracleGuard Core 写入的 `verify_result.json`、JUnit/测试输出和任务状态为准。",
            "- Agent 解释不改变 Core 判定；模型不可用或输出异常时，确定性结果仍然保留。",
            "- 修复只应在授权轮次目录中生成副本和派生 Manifest；baseline、T0、冻结变异集、expected IDs 与比较规则不应被修改。",
            "- 若业务需求合法删除了受测行为，应走人工契约/范围变更确认，并保留原始 REGRESSION 证据。",
            "",
            "## 8. 原始索引",
            "",
            f"- 任务状态：`task.json`",
            f"- 诊断结果：`diagnosis.json`",
            f"- 修复工单：`repair_task.md`",
            f"- 任务摘要：`summary.md`",
            f"- 事件流：`events.jsonl`",
            "",
        ]
    )

    return "\n".join(lines)


def report_filename(task_id: str, report_format: str) -> str:
    suffix = "json" if report_format == "json" else "md"
    safe_id = "".join(ch for ch in str(task_id) if ch.isalnum() or ch in {"-", "_"}) or "report"
    return f"oracleguard-{safe_id}-acceptance.{suffix}"


def render_json_report(detail: dict[str, Any]) -> str:
    return json.dumps(detail, ensure_ascii=False, indent=2, default=str)
