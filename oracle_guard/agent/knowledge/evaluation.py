"""Offline retrieval-quality comparison: no retrieval vs keyword vs hybrid.

The numbers describe a small curated case set, not a model benchmark. They exist
to justify (or reject) retrieval before any embedding model is added.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from .records import EVIDENCE_VERIFIED, KnowledgeRecord
from .retrieval import MODE_HYBRID, MODE_KEYWORD, MODE_NONE, MODES, search


def load_cases(path: str | Path) -> list[dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    cases = data.get("cases") if isinstance(data, dict) else data
    if not isinstance(cases, list):
        raise ValueError("retrieval cases must be a list or {'cases': [...]}")
    result = []
    for index, case in enumerate(cases, start=1):
        result.append(
            {
                "case_id": str(case.get("case_id") or f"C{index:03d}"),
                "query": str(case.get("query") or ""),
                "expected_ids": [str(item) for item in case.get("expected_ids") or []],
                "note": str(case.get("note") or ""),
            }
        )
    return result


def evaluate_mode(
    records: Iterable[KnowledgeRecord],
    cases: list[dict[str, Any]],
    *,
    mode: str,
    k: int = 3,
    min_evidence: str = EVIDENCE_VERIFIED,
) -> dict[str, Any]:
    records = list(records)
    recall_sum = 0.0
    rr_sum = 0.0
    hits_cases = 0
    misses: list[dict[str, Any]] = []
    for case in cases:
        expected = set(case["expected_ids"])
        hits = search(records, case["query"], mode=mode, top_k=k, min_evidence=min_evidence)
        returned = [hit["record_id"] for hit in hits]
        matched = expected & set(returned)
        recall = len(matched) / len(expected) if expected else 0.0
        recall_sum += recall
        if matched:
            hits_cases += 1
            rank = min(returned.index(item) for item in matched) + 1
            rr_sum += 1.0 / rank
        else:
            misses.append(
                {
                    "case_id": case["case_id"],
                    "query": case["query"],
                    "expected": sorted(expected),
                    "returned": returned,
                }
            )
    total = len(cases) or 1
    return {
        "mode": mode,
        "k": k,
        "recall_at_k": round(recall_sum / total, 4),
        "mrr": round(rr_sum / total, 4),
        "hit_rate": round(hits_cases / total, 4),
        "misses": misses,
    }


def compare(
    records: Iterable[KnowledgeRecord],
    cases: list[dict[str, Any]],
    *,
    k: int = 3,
    modes: tuple[str, ...] = MODES,
    min_evidence: str = EVIDENCE_VERIFIED,
) -> dict[str, Any]:
    records = list(records)
    return {
        "records": len(records),
        "cases": len(cases),
        "k": k,
        "min_evidence": min_evidence,
        "modes": {
            mode: evaluate_mode(records, cases, mode=mode, k=k, min_evidence=min_evidence)
            for mode in modes
        },
    }


def render_table(result: dict[str, Any]) -> str:
    lines = [
        f"知识记录 {result['records']} 条，用例 {result['cases']} 个，k={result['k']}，"
        f"最低证据等级={result['min_evidence']}",
        "",
        "| 模式 | recall@k | MRR | 命中率 | 未命中用例 |",
        "|---|---|---|---|---|",
    ]
    labels = {MODE_NONE: "无检索（基线）", MODE_KEYWORD: "关键词 BM25", MODE_HYBRID: "混合（BM25+结构化）"}
    for mode, data in result["modes"].items():
        misses = ", ".join(item["case_id"] for item in data["misses"]) or "-"
        lines.append(
            f"| {labels.get(mode, mode)} | {data['recall_at_k']:.3f} | {data['mrr']:.3f} | "
            f"{data['hit_rate']:.3f} | {misses} |"
        )
    return "\n".join(lines)
