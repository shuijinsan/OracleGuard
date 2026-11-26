"""Unit tests for the differential acceptance gate."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from oracle_guard.compare import (  # noqa: E402
    compare_kill_sets, method_A, method_B, method_C, method_DE,
)


def test_same_set_same_result():
    t = {"M1": "KILLED", "M2": "SURVIVED"}
    r = compare_kill_sets(t, t)
    assert r.decision == "NO_OBSERVED_REGRESSION"
    assert r.lost == [] and r.gained == []


def test_same_score_but_different_kill_set_is_regression():
    # The core claim: MS0 == MS1 but a specific fault is no longer detected.
    r = compare_kill_sets(
        {"M1": "KILLED", "M2": "KILLED", "M3": "SURVIVED"},
        {"M1": "KILLED", "M2": "SURVIVED", "M3": "KILLED"},
    )
    assert r.decision == "REGRESSION"
    assert r.lost == ["M2"] and r.gained == ["M3"]
    assert r.ms0 == r.ms1
    assert r.retention == 0.5


def test_score_increase_still_flags_lost():
    r = compare_kill_sets(
        {"M1": "KILLED", "M2": "KILLED"},
        {"M1": "SURVIVED", "M2": "KILLED", "M3": "KILLED", "M4": "KILLED"},
    )
    # valid set is intersection only: M1,M2 -> M1 lost, M2 retained
    assert r.decision == "REGRESSION"
    # M3/M4 exist only in T1 -> excluded from V by design (common denominator).
    # On V, MS1 drops; the added mutants cannot inflate the score.
    assert r.ms1 < r.ms0
    assert r.excluded["missing_in_either"] == ["M3", "M4"]


def test_no_valid_samples_is_inconclusive():
    r = compare_kill_sets({"M1": "ERROR"}, {"M1": "TIMEOUT"})
    assert r.decision == "INCONCLUSIVE"
    assert r.ms0 is None


def test_empty_k0_is_inconclusive():
    r = compare_kill_sets(
        {"M1": "SURVIVED"}, {"M1": "SURVIVED"})
    assert r.decision == "INCONCLUSIVE"
    assert r.retention is None


def test_unknown_status_cannot_pass():
    t0 = {"M1": "KILLED", "M2": "KILLED"}
    t1 = {"M1": "KILLED", "M2": "INCONCLUSIVE"}
    r = compare_kill_sets(t0, t1)
    assert r.decision == "INCONCLUSIVE"
    assert r.excluded["t1_invalid"]


def test_method_C_uses_score_only():
    t0 = {"M1": "KILLED", "M2": "KILLED", "M3": "SURVIVED"}
    t1 = {"M1": "KILLED", "M2": "SURVIVED", "M3": "KILLED"}
    assert method_C(t0, t1) == "PASS"  # MS did not drop -> traditional gate misses it
    assert method_DE(t0, t1) == "ALERT"  # per-mutant gate catches it


def test_method_D_ignores_llm_mutants():
    t0 = {"M1": "KILLED", "M2": "KILLED"}
    t1 = {"M1": "SURVIVED", "M2": "KILLED"}
    assert method_DE(t0, t1, subset={"M2"}) == "PASS"
    assert method_DE(t0, t1, subset={"M1", "M2"}) == "ALERT"


def test_score_RISES_but_lost_still_regression_and_traditional_passes():
    """Review requirement: even a HIGHER total score must not mask a lost fault.

    This is the exact logic demonstrated end-to-end by artificial stress case S01
    (MS0=0.636 -> MS1=0.909, lost=M012, gained=4): the traditional total-score
    gate PASSes, OracleGuard ALERTs.
    """
    t0 = {"M1": "KILLED", "M2": "KILLED", "M3": "SURVIVED", "M4": "SURVIVED"}
    t1 = {"M1": "KILLED", "M2": "SURVIVED", "M3": "KILLED", "M4": "KILLED"}
    r = compare_kill_sets(t0, t1)
    assert r.decision == "REGRESSION"
    assert r.lost == ["M2"] and r.gained == ["M3", "M4"]
    assert r.ms1 > r.ms0          # total score went UP (0.5 -> 0.75)
    assert method_C(t0, t1) == "PASS"   # traditional gate is blind to it
    assert method_DE(t0, t1) == "ALERT" # OracleGuard catches it


def test_method_C_incomplete_evidence_is_unknown():
    """P1 fix: an incomplete comparison must not be silently reported PASS."""
    t0 = {"M1": "KILLED", "M2": "KILLED"}
    t1 = {"M1": "KILLED", "M2": "ERROR"}
    assert method_C(t0, t1) == "UNKNOWN"


def test_method_A_and_B():
    assert method_A(["-assert x"]) == "ALERT"
    assert method_A([]) == "PASS"
    assert method_B(90.0, 90.0) == "PASS"
    assert method_B(90.0, 80.0) == "ALERT"
    assert method_B(None, 80.0) == "UNKNOWN"
