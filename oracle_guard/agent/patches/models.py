"""Structured patch and review contracts."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PatchFinding(BaseModel):
    severity: Literal["error", "warning", "info"]
    code: str
    message: str
    path: str | None = None


class PatchValidationReport(BaseModel):
    ok: bool
    target_path: str
    original_sha256: str
    candidate_sha256: str | None = None
    changed_files: list[str] = Field(default_factory=list)
    added_lines: int = 0
    deleted_lines: int = 0
    findings: list[PatchFinding] = Field(default_factory=list)
    diff: str = ""

    @property
    def errors(self) -> list[PatchFinding]:
        return [item for item in self.findings if item.severity == "error"]

    @property
    def warnings(self) -> list[PatchFinding]:
        return [item for item in self.findings if item.severity == "warning"]


class PatchCandidate(BaseModel):
    schema_version: str = "og.patch_candidate.v1"
    task_id: str
    round: int = 1
    target_path: str
    original_sha256: str
    candidate_sha256: str
    candidate_text: str
    diff: str
    repair_goal: str
    expected_behavior: str
    evidence_refs: list[str] = Field(default_factory=list)
    impact_scope: list[str] = Field(default_factory=list)
    risk_notes: str = ""
    source: str = "unknown"
    generated_utc: str = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ReviewResult(BaseModel):
    schema_version: str = "og.patch_review.v1"
    reviewer: str = "deterministic-policy-v1"
    approved: bool
    summary: str
    findings: list[PatchFinding] = Field(default_factory=list)
    reviewed_utc: str = Field(default_factory=utc_now)
