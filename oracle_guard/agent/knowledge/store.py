"""Persist and harvest knowledge records for cross-task memory.

Records live in a JSONL file (``agent_runs/_knowledge/knowledge.jsonl`` by
default, so runtime data stays out of git). A separate, human-curated seed file
(``eval/knowledge_seed.jsonl``) carries the project rules that are safe to ship.

Harvesting reads the audit files a repair round already wrote; it never invents
a result and never promotes an unverified attempt to ``VERIFIED``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from ..storage import read_json
from .records import (
    EVIDENCE_OBSERVED,
    EVIDENCE_VERIFIED,
    KIND_FAILURE_MODE,
    KIND_REPAIR_CASE,
    KnowledgeRecord,
)

DEFAULT_STORE = ("agent_runs", "_knowledge", "knowledge.jsonl")


class KnowledgeStore:
    def __init__(self, root: str | Path, path: str | Path | None = None) -> None:
        self.root = Path(root).resolve()
        self.path = Path(path) if path else self.root.joinpath(*DEFAULT_STORE)

    def all(self) -> list[KnowledgeRecord]:
        if not self.path.is_file():
            return []
        records: list[KnowledgeRecord] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                records.append(KnowledgeRecord.from_dict(json.loads(line)))
            except (json.JSONDecodeError, KeyError, ValueError):
                continue
        return records

    def add(self, record: KnowledgeRecord) -> bool:
        existing = {item.record_id for item in self.all()}
        if record.record_id in existing:
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record.to_dict(), ensure_ascii=False, sort_keys=True) + "\n")
        return True

    def add_many(self, records: Iterable[KnowledgeRecord]) -> list[KnowledgeRecord]:
        added = []
        for record in records:
            if self.add(record):
                added.append(record)
        return added

    def size(self) -> int:
        return len(self.all())


def load_records(*paths: str | Path) -> list[KnowledgeRecord]:
    """Load records from explicit JSONL files, keeping the first of each id."""

    records: list[KnowledgeRecord] = []
    seen: set[str] = set()
    for path in paths:
        target = Path(path)
        if not target.is_file():
            continue
        for line in target.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                record = KnowledgeRecord.from_dict(json.loads(line))
            except (json.JSONDecodeError, KeyError, ValueError):
                continue
            if record.record_id in seen:
                continue
            seen.add(record.record_id)
            records.append(record)
    return records


def _round_dirs(task_dir: Path) -> list[Path]:
    repairs = task_dir / "repairs"
    if not repairs.is_dir():
        return []
    return sorted(path for path in repairs.glob("round_*") if path.is_dir())


def harvest_task(
    repo_root: str | Path, task_id: str
) -> list[KnowledgeRecord]:
    """Derive knowledge records from one task's persisted repair audit."""

    repo = Path(repo_root).resolve()
    task_dir = repo / "agent_runs" / task_id
    if not (task_dir / "repairs").is_dir():
        return []

    records: list[KnowledgeRecord] = []
    for round_dir in _round_dirs(task_dir):
        result_path = round_dir / "repair_result.json"
        if not result_path.is_file():
            continue
        result = read_json(result_path)
        review: dict[str, Any] = {}
        if (round_dir / "patch_review.json").is_file():
            review = read_json(round_dir / "patch_review.json")
        candidate: dict[str, Any] = {}
        if (round_dir / "patch_candidate.json").is_file():
            candidate = read_json(round_dir / "patch_candidate.json")

        decision = str(result.get("core_decision") or "")
        status = str(result.get("status") or "")
        approved = bool(review.get("approved"))
        verified = status == "REPAIR_VERIFIED" and decision == "NO_OBSERVED_REGRESSION" and approved
        evidence = EVIDENCE_VERIFIED if verified else EVIDENCE_OBSERVED

        target = str(candidate.get("target_path") or result.get("original_t1_path") or "")
        lost_before = [str(item) for item in candidate.get("evidence_refs") or []]
        retained = [str(item) for item in result.get("retained") or []]
        gained = [str(item) for item in result.get("gained") or []]
        score = result.get("mutation_score") or {}
        summary = (
            f"repair round {result.get('round')} on {target or 'unknown target'}: "
            f"decision={decision or 'unknown'}, status={status or 'unknown'}, "
            f"lost_before={lost_before or 'none'}, retained={len(retained)}, "
            f"gained={gained or 'none'}, mutation_score={score.get('t0')}->{score.get('t1')}, "
            f"reviewer_approved={approved}"
        )

        records.append(
            KnowledgeRecord(
                record_id=f"rep_{task_id}_r{result.get('round')}",
                kind=KIND_REPAIR_CASE if verified else KIND_FAILURE_MODE,
                title=(
                    f"{'已验证修复' if verified else '未验证修复尝试'}："
                    f"{target or task_id} 第 {result.get('round')} 轮"
                ),
                text=summary,
                evidence_status=evidence,
                source=f"agent_runs/{task_id}/repairs/{round_dir.name}",
                task_id=task_id,
                mutant_ids=sorted(set(lost_before + gained)),
                files=[target] if target else [],
                tags=["repair", "core", decision or "unknown"],
            )
        )
    return records


def harvest_all(repo_root: str | Path, store: KnowledgeStore | None = None) -> dict[str, Any]:
    """Harvest every finished task into the store; returns a small summary."""

    repo = Path(repo_root).resolve()
    store = store or KnowledgeStore(repo)
    runs = repo / "agent_runs"
    added: list[KnowledgeRecord] = []
    scanned = 0
    if runs.is_dir():
        for task_dir in sorted(path for path in runs.iterdir() if path.is_dir()):
            if task_dir.name.startswith("_"):
                continue
            scanned += 1
            added.extend(store.add_many(harvest_task(repo, task_dir.name)))
    return {
        "scanned_tasks": scanned,
        "added": len(added),
        "total": store.size(),
        "store": str(store.path),
    }
