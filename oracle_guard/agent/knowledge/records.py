"""Knowledge records with an explicit evidence status.

ADR-008: only Core-verified outcomes may be recalled as verified experience.
Observed-but-unverified repair attempts and hypotheses are stored separately and
never promoted to "verified knowledge".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

EVIDENCE_HYPOTHESIS = "HYPOTHESIS"
EVIDENCE_OBSERVED = "OBSERVED"
EVIDENCE_VERIFIED = "VERIFIED"

EVIDENCE_RANK = {
    EVIDENCE_HYPOTHESIS: 0,
    EVIDENCE_OBSERVED: 1,
    EVIDENCE_VERIFIED: 2,
}

KIND_REPAIR_CASE = "repair_case"
KIND_FAILURE_MODE = "failure_mode"
KIND_CORE_RULE = "core_rule"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


@dataclass
class KnowledgeRecord:
    record_id: str
    kind: str
    title: str
    text: str
    evidence_status: str
    source: str
    task_id: str | None = None
    mutant_ids: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    created_at: str = ""

    def __post_init__(self) -> None:
        if not self.created_at:
            self.created_at = _now()
        if self.evidence_status not in EVIDENCE_RANK:
            raise ValueError(f"unknown evidence status: {self.evidence_status}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "kind": self.kind,
            "title": self.title,
            "text": self.text,
            "evidence_status": self.evidence_status,
            "source": self.source,
            "task_id": self.task_id,
            "mutant_ids": list(self.mutant_ids),
            "files": list(self.files),
            "tags": list(self.tags),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "KnowledgeRecord":
        return cls(
            record_id=str(data["record_id"]),
            kind=str(data.get("kind") or KIND_REPAIR_CASE),
            title=str(data.get("title") or ""),
            text=str(data.get("text") or ""),
            evidence_status=str(data.get("evidence_status") or EVIDENCE_HYPOTHESIS),
            source=str(data.get("source") or ""),
            task_id=data.get("task_id"),
            mutant_ids=[str(item) for item in data.get("mutant_ids") or []],
            files=[str(item) for item in data.get("files") or []],
            tags=[str(item) for item in data.get("tags") or []],
            created_at=str(data.get("created_at") or ""),
        )
