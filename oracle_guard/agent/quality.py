"""Repair-quality metrics that are *not* part of the frozen Core decision.

The Core only answers one question: did any previously killed mutant survive?
That is a binary acceptance answer and it must stay frozen.  A repair can still
be poor in other ways — it may recover one lost mutant while quietly dropping
another, it may lose the tests' new detections, or it may spend three rounds to
get back to the starting point.  This module measures those properties with
separate rules and never rewrites ``decision``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

QUALITY_VERSION = "repair_quality.v1"


def _ids(core: dict[str, Any], key: str) -> list[str]:
    return sorted({str(item) for item in (core.get(key) or [])})


def _score(core: dict[str, Any], key: str) -> float | None:
    value = (core.get("mutation_score") or {}).get(key)
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def evaluate_repair_quality(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compare a pre-repair Core result with the post-repair Core result."""

    lost_before = _ids(before, "lost")
    lost_after = _ids(after, "lost")
    gained_before = _ids(before, "gained")
    retained_after = _ids(after, "retained") + _ids(after, "gained")

    recovered = sorted(set(lost_before) - set(lost_after))
    still_lost = sorted(set(lost_before) & set(lost_after))
    secondary = sorted(set(lost_after) - set(lost_before))
    kept_gains = sorted(set(gained_before) & set(retained_after))
    dropped_gains = sorted(set(gained_before) - set(retained_after))

    recovery_rate = 1.0 if not lost_before else round(len(recovered) / len(lost_before), 4)
    gain_retention_rate = 1.0 if not gained_before else round(len(kept_gains) / len(gained_before), 4)

    if secondary:
        verdict = "SECONDARY_REGRESSION"
    elif not lost_after and str(after.get("decision") or "").upper() == "NO_OBSERVED_REGRESSION":
        verdict = "RECOVERED"
    elif recovered:
        verdict = "PARTIAL"
    else:
        verdict = "NO_CHANGE"

    return {
        "version": QUALITY_VERSION,
        "verdict": verdict,
        "recovery_rate": recovery_rate,
        "gain_retention_rate": gain_retention_rate,
        "secondary_regression": secondary,
        "has_secondary_regression": bool(secondary),
        "final_detection_rate": _score(after, "t1"),
        "baseline_detection_rate": _score(before, "t0"),
        "pre_repair_detection_rate": _score(before, "t1"),
        "recovered_mutants": recovered,
        "still_lost": still_lost,
        "dropped_gains": dropped_gains,
        "note": "quality rules are independent of the frozen Core decision; they never change it",
    }


def write_repair_quality(round_dir: str | Path, quality: dict[str, Any]) -> Path:
    directory = Path(round_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "repair_quality.json"
    path.write_text(json.dumps(quality, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return path


def human_summary(quality: dict[str, Any]) -> str:
    """One line a product reviewer can paste into a report."""

    verdict = quality.get("verdict")
    recovery = float(quality.get("recovery_rate") or 0.0) * 100
    retention = float(quality.get("gain_retention_rate") or 0.0) * 100
    detection = quality.get("final_detection_rate")
    detection_text = f"{detection:.2f}%" if isinstance(detection, (int, float)) else "未知"
    extra = "，并出现二次退化" if quality.get("has_secondary_regression") else ""
    return (
        f"{verdict}：原有检出能力恢复 {recovery:.1f}%，新增检出能力保留 {retention:.1f}%，"
        f"最终检出率 {detection_text}{extra}"
    )
