"""Keyword and hybrid retrieval over knowledge records.

No vector store yet: ADR-008 asks for a keyword baseline first so any later
embedding model can be compared against a measured floor. ``mode="none"`` is the
explicit no-retrieval baseline used by the offline comparison.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any, Iterable

from .records import EVIDENCE_RANK, EVIDENCE_VERIFIED, KnowledgeRecord

MODE_NONE = "none"
MODE_KEYWORD = "keyword"
MODE_HYBRID = "hybrid"
MODES = (MODE_NONE, MODE_KEYWORD, MODE_HYBRID)

_ASCII_TOKEN = re.compile(r"[a-z0-9_]+")
_CJK = re.compile(r"[\u4e00-\u9fff]")


def tokenize(text: str) -> list[str]:
    lowered = (text or "").lower()
    tokens = _ASCII_TOKEN.findall(lowered)
    cjk_chars = _CJK.findall(lowered)
    tokens.extend(cjk_chars)
    tokens.extend(
        "".join(cjk_chars[index : index + 2]) for index in range(len(cjk_chars) - 1)
    )
    return tokens


def _document_tokens(record: KnowledgeRecord) -> list[str]:
    parts = [
        record.title,
        record.text,
        " ".join(record.mutant_ids),
        " ".join(record.files),
        " ".join(record.tags),
    ]
    return tokenize(" ".join(parts))


def _bm25(
    records: list[KnowledgeRecord], query_tokens: list[str], *, k1: float = 1.5, b: float = 0.75
) -> list[float]:
    if not records:
        return []
    docs = [_document_tokens(record) for record in records]
    lengths = [len(doc) or 1 for doc in docs]
    avg_len = sum(lengths) / len(lengths)
    df = Counter()
    for doc in docs:
        for token in set(doc):
            df[token] += 1
    total = len(docs)
    scores = []
    for doc, length in zip(docs, lengths):
        counts = Counter(doc)
        score = 0.0
        for token in query_tokens:
            if token not in counts:
                continue
            idf = math.log(1 + (total - df[token] + 0.5) / (df[token] + 0.5))
            tf = counts[token]
            score += idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * length / avg_len))
        scores.append(score)
    return scores


def _structured_boost(record: KnowledgeRecord, query: str, query_tokens: list[str]) -> tuple[float, list[str]]:
    boost = 0.0
    reasons: list[str] = []
    upper_query = query.upper()
    for mutant in record.mutant_ids:
        if re.search(rf"\b{re.escape(mutant.upper())}\b", upper_query):
            boost += 2.0
            reasons.append(f"mutant {mutant}")
    for path in record.files:
        name = path.rsplit("/", 1)[-1].lower()
        if name and name in query.lower():
            boost += 1.0
            reasons.append(f"file {name}")
    if record.evidence_status == EVIDENCE_VERIFIED:
        boost += 0.5
        reasons.append("verified evidence")
    if record.kind and record.kind.lower().replace("_", " ") in query.lower():
        boost += 0.5
        reasons.append(f"kind {record.kind}")
    return boost, reasons


def search(
    records: Iterable[KnowledgeRecord],
    query: str,
    *,
    mode: str = MODE_HYBRID,
    top_k: int = 5,
    min_evidence: str = EVIDENCE_VERIFIED,
) -> list[dict[str, Any]]:
    """Return ranked knowledge hits; an unknown mode raises ``ValueError``."""

    if mode not in MODES:
        raise ValueError(f"unknown retrieval mode: {mode}")
    if mode == MODE_NONE:
        return []

    minimum = EVIDENCE_RANK.get(min_evidence, EVIDENCE_RANK[EVIDENCE_VERIFIED])
    candidates = [
        record
        for record in records
        if EVIDENCE_RANK[record.evidence_status] >= minimum
    ]
    query_tokens = tokenize(query)
    if not query_tokens or not candidates:
        return []

    scores = _bm25(candidates, query_tokens)
    hits: list[dict[str, Any]] = []
    for record, base in zip(candidates, scores):
        boost, reasons = (0.0, [])
        if mode == MODE_HYBRID:
            boost, reasons = _structured_boost(record, query, query_tokens)
        total = base + boost
        if total <= 0:
            continue
        hits.append(
            {
                "record_id": record.record_id,
                "title": record.title,
                "text": record.text,
                "kind": record.kind,
                "evidence_status": record.evidence_status,
                "source": record.source,
                "mutant_ids": list(record.mutant_ids),
                "files": list(record.files),
                "score": round(total, 4),
                "why": reasons,
            }
        )
    hits.sort(key=lambda item: item["score"], reverse=True)
    return hits[: max(int(top_k), 1)]
