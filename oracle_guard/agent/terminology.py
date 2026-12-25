"""Single source of truth for user-facing Chinese terminology.

Backend status codes and JSON fields stay unchanged; the web layer uses this
mapping to present business language while keeping codes available in the
technical evidence area.
"""

from __future__ import annotations

from typing import Any

TERMINOLOGY: dict[str, dict[str, str]] = {
    "field": {
        "manifest": "验收配置文件",
        "provider": "结果分析方式",
        "deterministic": "本地规则分析",
        "deepseek": "AI 智能分析",
        "request": "本次代码修改目标",
        "preflight": "检查验收文件完整性",
        "runtime_preflight": "检查测试能否正常运行",
        "t0": "修改前的测试",
        "t1": "修改后的测试",
        "baseline": "统一比较使用的基准程序",
        "mutant": "人为构造的错误版本",
        "diff": "具体修改内容",
        "stdout": "标准输出日志",
        "stderr": "错误输出日志",
        "json_evidence": "结构化技术证据",
    },
    "mutation_status": {
        "KILLED": "成功发现错误",
        "SURVIVED": "错误通过测试",
        "ERROR": "执行异常",
        "TIMEOUT": "执行超时",
        "INCONCLUSIVE": "证据不足",
    },
    "category": {
        "LOST": "原有检出能力丢失",
        "GAINED": "新增错误检出能力",
        "RETAINED": "原有检出能力保留",
        "SURVIVED_BOTH": "新旧测试均漏检",
        "INVALID": "样本证据异常",
    },
    "metric": {
        "Lost": "丢失项：原有检出能力丢失",
        "Gained": "新增项：新增错误检出能力",
        "Retained": "保留项：原有检出能力保留",
        "SURVIVED_BOTH": "新旧测试均漏检",
        "mutation_score_t0": "修改前错误检出率",
        "mutation_score_t1": "修改后错误检出率",
        "retention_rate": "原有能力保留率",
        "effective_samples": "有效样本数量",
    },
    "operation": {
        "Hash Check": "检查验收文件完整性",
        "Runtime Preflight": "检查测试能否正常运行",
        "Baseline": "统一比较使用的基准程序",
        "Mutant": "人为构造的错误版本",
        "Diff": "具体修改内容",
        "stdout/stderr": "程序运行日志",
        "JSON Evidence": "结构化技术证据",
    },
    "decision": {
        "REGRESSION": "发现质量退化",
        "NO_OBSERVED_REGRESSION": "当前验证范围内未观察到退化",
        "INCONCLUSIVE": "验收证据不足",
    },
    "task_status": {
        "CREATED": "任务已创建",
        "COLLECTING_GIT": "读取代码上下文",
        "VERIFYING": "验收执行中",
        "ANALYZING_EVIDENCE": "分析验收证据",
        "AWAITING_REPAIR_AUTHORIZATION": "等待确认修复方案",
        "REPAIR_RUNNING": "修复复验执行中",
        "REPAIR_VERIFIED": "修复复验完成",
        "REPAIR_BUDGET_EXHAUSTED": "修复轮次已用完",
        "COMPLETED": "验收完成",
        "NEEDS_HUMAN": "需要人工核对证据",
        "FAILED": "任务执行中断",
    },
    "event": {
        "task_created": "任务已创建",
        "git_context": "代码上下文已读取",
        "verify_completed": "Core 验收执行完成",
        "verify_failed": "验收结果读取异常",
        "verify_timeout": "验收执行超时",
        "verify_inconclusive": "验收证据不足",
        "state_changed": "任务状态更新",
        "repair_started": "授权修复已开始",
        "repair_completed": "修复复验完成",
        "repair_failed": "修复轮执行中断",
    },
    "repair_source": {
        "builtin": "人工预置修复候选",
        "ai_generated": "AI 生成修复建议",
        "auto_generated": "自动生成修复补丁",
    },
}


def terminology_payload() -> dict[str, Any]:
    return {"terms": TERMINOLOGY}
