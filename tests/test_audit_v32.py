"""Regression tests for the 2026-11-25 independent-audit fixes.

Covers:
  5.3  overall decision preserves a confirmed fixed-set REGRESSION in experiment mode
  5.4  KILLED needs explicit assertion evidence AND pytest exit code 1
  5.5  evidence_state / valid_executions / unknown status aggregation
  5.6  candidate dedup is round-independent; early returns carry full metrics
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from oracle_guard.generator import Candidate, candidate_hash  # noqa: E402
from oracle_guard.runner import RunSpec, run_suite, _has_explicit_assertion_evidence  # noqa: E402
from oracle_guard.search import AdaptiveSearch, SearchConfig  # noqa: E402


class _EmptyProvider:
    mode = "rule"

    def generate(self, context, risk, feedback, mode="rule", n=1):
        return []


# ---------------------------------------------------------------- 5.4 KILL semantics

def _spec(tmp: Path):
    base = tmp / "toy_base.py"
    base.write_text("def toy(x):\n    return x + 1\n", encoding="utf-8")
    test = tmp / "test_suite.py"
    test.write_text("from toy_base import toy\ndef test_ok():\n    assert toy(1) == 2\n", encoding="utf-8")
    return RunSpec(baseline=base, function="toy", test_file=test, workdir=tmp / "wd")


def _fake_junit(message: str, failure: bool = True, returncode: int = 1):
    def fake_run(*args, **kwargs):
        wd = Path(kwargs["cwd"])
        node = "failure" if failure else "error"
        xml = (f'<testsuite tests="1" failures="{1 if failure else 0}" '
               f'errors="{0 if failure else 1}" skipped="0">'
               f'<testcase classname="suite_under_test" name="test_ok">'
               f'<{node} message="{message}">{message}</{node}>'
               f'</testcase></testsuite>')
        (wd / "junit.xml").write_text(xml, encoding="utf-8")
        return SimpleNamespace(stdout="1 failed", stderr="", returncode=returncode)
    return fake_run


def test_explicit_assertion_evidence_accepts_real_pytest_format():
    assert _has_explicit_assertion_evidence(
        ["failure::AssertionError: assert '111st' == '111th'"]) is True


def test_bare_unexpected_marker_is_not_assertion_evidence():
    """A ValueError whose message contains 'unexpected' must not count as a KILL."""
    assert _has_explicit_assertion_evidence(
        ["failure::ValueError: unexpected value"]) is False


def test_error_node_is_not_assertion_evidence():
    assert _has_explicit_assertion_evidence(
        ["error:ValueError: unexpected value"]) is False


def test_unexpected_valueerror_is_not_killed(monkeypatch, tmp_path):
    monkeypatch.setattr("oracle_guard.runner.subprocess.run",
                        _fake_junit("ValueError: unexpected value"))
    r = run_suite(_spec(tmp_path))
    assert r.status == "ERROR", r.status


def test_real_assertion_failure_with_exit1_is_killed(monkeypatch, tmp_path):
    monkeypatch.setattr("oracle_guard.runner.subprocess.run",
                        _fake_junit("AssertionError: assert 1 == 2"))
    r = run_suite(_spec(tmp_path))
    assert r.status == "KILLED", r.status


def test_assertion_evidence_with_abnormal_exit_is_not_killed(monkeypatch, tmp_path):
    """exit_code != 1 (usage / internal error) is not a clean KILL."""
    monkeypatch.setattr("oracle_guard.runner.subprocess.run",
                        _fake_junit("AssertionError: assert 1 == 2", returncode=2))
    r = run_suite(_spec(tmp_path))
    assert r.status == "ERROR", r.status


# ---------------------------------------------------------------- 5.3 overall decision

def _search(tmp_path, config):
    return AdaptiveSearch(
        ROOT / "fixtures/baselines/ordinal_base.py", "ordinal",
        ROOT / "fixtures/t0/test_ordinal_t0.py",
        ROOT / "fixtures/cases/ordinal_weakened_llm.py",
        ROOT / "mutants/manifest.json", _EmptyProvider(),
        tmp_path / "search_out", config)


def test_experiment_mode_preserves_fixed_regression(monkeypatch, tmp_path):
    """audit 5.3: fixed=REGRESSION with no dynamic counterexample must stay REGRESSION."""
    s = _search(tmp_path, SearchConfig(mode="experiment", skip_fixed=False,
                                       max_rounds=1, max_candidates=1))
    monkeypatch.setattr(s, "_preflight", lambda: True)
    monkeypatch.setattr(s, "_fixed", lambda: "REGRESSION")
    r = s.run()
    assert r.fixed_decision == "REGRESSION"
    assert r.dynamic_decision == "NO_COUNTEREXAMPLE_WITHIN_BUDGET"
    assert r.decision == "REGRESSION"
    assert "fixed set" in r.reason


def test_skip_fixed_with_empty_provider_is_no_counterexample(monkeypatch, tmp_path):
    """F2-F5 path: fixed skipped, no anomaly -> conservative no-counterexample."""
    s = _search(tmp_path, SearchConfig(mode="experiment", skip_fixed=True,
                                       max_rounds=1, max_candidates=1))
    monkeypatch.setattr(s, "_preflight", lambda: True)
    r = s.run()
    assert r.decision == "NO_COUNTEREXAMPLE_WITHIN_BUDGET"
    assert r.metrics["evidence_state"] == "no_valid_candidate"
    assert r.metrics["valid_executions"] == 0
    assert r.decision != "REGRESSION"


# ---------------------------------------------------------------- 5.5 / 5.6 evidence & dedup

def test_preflight_failure_returns_complete_metrics(monkeypatch, tmp_path):
    """audit 5.6: early return must not make experiment scripts KeyError."""
    s = _search(tmp_path, SearchConfig(mode="experiment"))
    monkeypatch.setattr(s, "_preflight", lambda: False)
    r = s.run()
    required = {"candidates", "executions", "rounds", "model_calls", "elapsed_s",
                "valid_candidates", "counterexamples", "first_hit", "feedback_rows",
                "valid_executions", "execution_anomalies", "evidence_state"}
    assert required.issubset(r.metrics)
    assert r.decision == "INCONCLUSIVE"
    assert (tmp_path / "search_out" / "search_result.json").exists()


def test_candidate_hash_ignores_round_and_metadata():
    a = Candidate(source="llm_feedback", round=1, risk_id="R001",
                  fault_description="first",
                  edit={"op": "replace_constant", "index": 0, "value": 1000},
                  witness={"args": ["111"], "kwargs": {}})
    b = Candidate(source="replay", round=3, risk_id="R009",
                  fault_description="different wording",
                  edit={"op": "replace_constant", "index": 0, "value": 1000},
                  witness={"args": ["111"], "kwargs": {}})
    assert candidate_hash(a) == candidate_hash(b)


def test_candidate_hash_distinguishes_different_edits():
    a = Candidate(source="rule", round=1, risk_id="R1", fault_description="x",
                  edit={"op": "replace_constant", "index": 0, "value": 1000},
                  witness={"args": ["111"], "kwargs": {}})
    b = Candidate(source="rule", round=1, risk_id="R1", fault_description="x",
                  edit={"op": "replace_constant", "index": 1, "value": 1000},
                  witness={"args": ["111"], "kwargs": {}})
    assert candidate_hash(a) != candidate_hash(b)
