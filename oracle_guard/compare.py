"""Differential acceptance gate: per-mutant capability retention.

Core invariant: a gained detection can NEVER offset a lost one.

v3 P0: an explicit expected mutant set can be supplied. Missing, extra and
invalid IDs are reported separately; only a complete trusted expected set can
yield NO_OBSERVED_REGRESSION. Verified lost detections still take priority over
merely incomplete runtime evidence, but an untrusted/incomplete expected set
makes the comparison INCONCLUSIVE rather than silently comparable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable


@dataclass
class DiffResult:
    decision: str          # REGRESSION | INCONCLUSIVE | NO_OBSERVED_REGRESSION
    lost: list[str]
    gained: list[str]
    retained: list[str]
    valid_set: list[str]
    excluded: dict
    ms0: float | None
    ms1: float | None
    retention: float | None
    reason: str = ""
    expected_ids: list[str] = field(default_factory=list)
    missing_from_runs: list[str] = field(default_factory=list)
    extra_ids: list[str] = field(default_factory=list)
    input_integrity_failed: bool = False


def compare_kill_sets(
    t0_status: dict[str, str],
    t1_status: dict[str, str],
    valid_statuses: Iterable[str] = ("KILLED", "SURVIVED"),
    expected_ids: Iterable[str] | None = None,
) -> DiffResult:
    """Compare two kill sets on the SAME mutant set.

    Only mutants with a valid KILLED/SURVIVED status in BOTH runs form V.
    When expected_ids is supplied, it is the trusted frozen identifier set:
    IDs absent from either run and IDs present but not expected are explicit
    integrity failures. Anything else (INVALID/ERROR/TIMEOUT/INCONCLUSIVE) is
    excluded and listed, never counted as KILLED or SURVIVED.
    """
    valid = set(valid_statuses)
    expected = set(expected_ids) if expected_ids is not None else None
    excluded = {"t0_invalid": [], "t1_invalid": [], "missing_in_either": []}
    observed_ids = set(t0_status) | set(t1_status)
    universe = observed_ids | (expected or set())

    V: list[str] = []
    for mid in sorted(universe):
        if expected is not None and mid not in expected:
            excluded.setdefault("extra_ids", []).append(mid)
            continue
        s0, s1 = t0_status.get(mid), t1_status.get(mid)
        if s0 is None or s1 is None:
            # Includes the case where the expected ID is absent from both runs.
            excluded["missing_in_either"].append(mid)
            continue
        if s0 not in valid:
            excluded["t0_invalid"].append({"id": mid, "status": s0})
        if s1 not in valid:
            excluded["t1_invalid"].append({"id": mid, "status": s1})
        if s0 in valid and s1 in valid:
            V.append(mid)

    K0 = {m for m in V if t0_status[m] == "KILLED"}
    K1 = {m for m in V if t1_status[m] == "KILLED"}
    lost = sorted(K0 - K1)
    gained = sorted(K1 - K0)
    retained = sorted(K0 & K1)

    ms0 = len(K0) / len(V) if V else None
    ms1 = len(K1) / len(V) if V else None
    retention = len(retained) / len(K0) if K0 else None

    missing_expected = sorted((expected or set()) - observed_ids)
    extra_ids = sorted(observed_ids - expected) if expected is not None else []
    integrity_failed = bool(expected is not None and (not expected or missing_expected or extra_ids))
    has_runtime_incomplete = any(excluded.values())

    if integrity_failed:
        decision = "INCONCLUSIVE"
        reason = "expected mutant set incomplete or extra observed IDs; results not trusted"
    elif lost:
        decision = "REGRESSION"
        reason = ("lost mutants detected; gained does not offset"
                  + ("; other runtime evidence incomplete" if has_runtime_incomplete else ""))
    elif has_runtime_incomplete or not V or not K0:
        decision = "INCONCLUSIVE"
        reason = "no lost, but evidence incomplete or empty valid set"
    else:
        decision = "NO_OBSERVED_REGRESSION"
        reason = "no lost on complete valid set"

    return DiffResult(
        decision, lost, gained, retained, V, excluded, ms0, ms1, retention, reason,
        expected_ids=sorted(expected or []),
        missing_from_runs=missing_expected,
        extra_ids=extra_ids,
        input_integrity_failed=integrity_failed,
    )


def method_C(t0: dict, t1: dict, expected_ids: Iterable[str] | None = None) -> str:
    """Traditional mutation score gate: alert only if MS1 < MS0.

    P1/P0 fix: return UNKNOWN when comparison evidence or expected-set
    integrity is incomplete, so an incomplete run cannot be silently PASS.
    """
    r = compare_kill_sets(t0, t1, expected_ids=expected_ids)
    if r.ms0 is None or r.ms1 is None or r.input_integrity_failed:
        return "UNKNOWN"
    if any(r.excluded.values()):
        return "UNKNOWN"
    return "ALERT" if r.ms1 < r.ms0 else "PASS"


def method_DE(t0: dict, t1: dict, subset: set[str] | None = None,
              expected_ids: Iterable[str] | None = None) -> str:
    """D/E: per-mutant lost gate. subset restricts to fixed-operator (D) or all (E)."""
    if subset is not None:
        expected_ids = set(subset)
        t0 = {k: v for k, v in t0.items() if k in subset}
        t1 = {k: v for k, v in t1.items() if k in subset}
    elif expected_ids is not None:
        keep = set(expected_ids)
        t0 = {k: v for k, v in t0.items() if k in keep}
        t1 = {k: v for k, v in t1.items() if k in keep}
    r = compare_kill_sets(t0, t1, expected_ids=expected_ids)
    if r.input_integrity_failed:
        return "UNKNOWN"
    if r.decision == "REGRESSION":
        return "ALERT"
    if r.decision == "INCONCLUSIVE":
        return "UNKNOWN"
    return "PASS"


def method_A(diff_lines: list[str]) -> str:
    return "ALERT" if diff_lines else "PASS"


def method_B(cov0: float | None, cov1: float | None, eps: float = 1e-9) -> str:
    if cov0 is None or cov1 is None:
        return "UNKNOWN"
    return "ALERT" if cov1 < cov0 - eps else "PASS"


if __name__ == "__main__":
    # minimal self-demo with explicit synthetic data
    t0 = {"M1": "KILLED", "M2": "KILLED", "M3": "SURVIVED"}
    t1 = {"M1": "KILLED", "M2": "SURVIVED", "M3": "KILLED"}
    r = compare_kill_sets(t0, t1)
    print(r.decision, "lost", r.lost, "gained", r.gained,
          "MS", r.ms0, r.ms1, "retention", r.retention)
