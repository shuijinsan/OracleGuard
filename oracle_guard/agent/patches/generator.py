"""Repair patch generation prompt and structured response parsing.

No paid model client is invoked here.  A graph/service caller may supply an
offline function or an authorized model adapter that returns the documented
JSON object.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field


class OfflinePatchRequest(BaseModel):
    task_id: str
    round_no: int = 1
    target_path: str
    original_sha256: str
    lost_ids: list[str] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    user_request: str = ""
    target_content: str = ""


REPAIR_JSON_CONTRACT = {
    "target_path": "必须等于给定 T1 测试相对路径",
    "candidate_text": "完整修复后的 Python 测试文件内容，而不是只有 diff",
    "repair_goal": "本次修复目标",
    "expected_behavior": "修复后应恢复的可观察行为",
    "evidence_refs": "引用的 Lost MID、结果文件或证据路径",
    "impact_scope": "实际影响文件列表，P0 只允许 T1 测试文件",
    "risk_notes": "可能风险和需要人工重点审查的断言变化",
}


def build_repair_prompt(request: OfflinePatchRequest) -> list[dict[str, str]]:
    evidence_text = json.dumps(request.evidence, ensure_ascii=False, indent=2, default=str)
    contract_text = json.dumps(REPAIR_JSON_CONTRACT, ensure_ascii=False, indent=2)
    system = (
        "You are the Repair Agent for OracleGuard. "
        "You may propose changes only to the authorized T1 test file. "
        "Do not modify baseline code, T0 tests, mutants, manifests or expected IDs. "
        "Do not claim verification success; OracleGuard Core is authoritative. "
        "Return only one JSON object matching the contract."
    )
    user = "\n".join(
        [
            f"task_id: {request.task_id}",
            f"round: {request.round_no}",
            f"target_path: {request.target_path}",
            f"original_sha256: {request.original_sha256}",
            f"lost_ids: {', '.join(request.lost_ids)}",
            f"user_request: {request.user_request}",
            "",
            "Current file content (authoritative; return it complete and edited, not a diff):",
            "<<<FILE",
            request.target_content[:60000] or "(not provided)",
            "FILE",
            "",
            "Evidence:",
            evidence_text[:20000],
            "",
            "JSON contract:",
            contract_text,
        ]
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def parse_structured_patch(response: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(response, dict):
        payload = response
    else:
        text = response.strip()
        fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
        if fenced:
            text = fenced.group(1)
        else:
            start = text.find("{")
            end = text.rfind("}")
            if start < 0 or end <= start:
                raise ValueError("repair response does not contain a JSON object")
            text = text[start : end + 1]
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"repair response JSON is invalid: {exc}") from exc

    required = {"target_path", "candidate_text", "repair_goal", "expected_behavior", "evidence_refs"}
    missing = sorted(required - set(payload))
    if missing:
        raise ValueError(f"repair response missing fields: {missing}")
    if not isinstance(payload["candidate_text"], str) or not payload["candidate_text"].strip():
        raise ValueError("candidate_text must be a non-empty string")
    # Models occasionally return comma-separated strings for list fields; normalize
    # the shape here. The path/hash/evidence gates still run afterwards unchanged.
    payload["evidence_refs"] = _as_list(payload["evidence_refs"], "evidence_refs")
    if "impact_scope" in payload:
        payload["impact_scope"] = _as_list(payload["impact_scope"], "impact_scope")
    if payload.get("risk_notes") is not None and not isinstance(payload["risk_notes"], str):
        payload["risk_notes"] = json.dumps(payload["risk_notes"], ensure_ascii=False)
    return payload


def _as_list(value: Any, field: str) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if isinstance(value, str):
        parts = [item.strip() for item in re.split(r"[,，;；\n]", value)]
        return [item for item in parts if item]
    raise ValueError(f"{field} must be a list or a separated string")
