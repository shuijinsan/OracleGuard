"""Unit tests for adaptive risk extraction, validation and feedback search."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from oracle_guard.generator import Candidate, ReplayProvider  # noqa: E402
from oracle_guard.risk_diff import Risk, extract_risks, norm_value  # noqa: E402
from oracle_guard.search import AdaptiveSearch, SearchConfig  # noqa: E402
from oracle_guard.validation import apply_edit, validate_candidate  # noqa: E402


def test_norm_value_preserves_types():
    assert norm_value(True).startswith("bool:")
    assert norm_value(1).startswith("int:")
    assert norm_value("1").startswith("str:")
    assert norm_value(1.0).startswith("float:")
    assert norm_value([1, "1"]) != norm_value(["1", 1])


def test_extract_risks_finds_deleted_case_and_generic():
    t0 = "import pytest\nfrom toy_base import toy\n" \
         "@pytest.mark.parametrize('x, expected', [(1, 2), (2, 3)])\n" \
         "def test_t0(x, expected):\n    assert toy(x) == expected\n"
    t1 = "import pytest\nfrom toy_base import toy\n" \
         "@pytest.mark.parametrize('x, expected', [(1, 2)])\n" \
         "def test_t1(x, expected):\n    assert toy(x) == expected\n"
    risks, meta = extract_risks(t0, t1, "toy")
    kinds = [r.kind for r in risks]
    assert "deleted_case" in kinds
    assert kinds[-1] == "generic_risk"
    deleted = next(r for r in risks if r.kind == "deleted_case")
    assert deleted.witness_args == [2]
    assert meta["t0_cases"] == 2 and meta["t1_cases"] == 1


def test_apply_edit_only_accepts_bounded_ops():
    src = "def toy(x):\n    return x + 1\n"
    code, summary = apply_edit(src, "toy", {"op": "replace_constant", "index": 0, "value": 2})
    assert "return x + 2" in code
    assert summary == "replace_constant#0"
    with pytest.raises(ValueError):
        apply_edit(src, "toy", {"op": "eval", "index": 0})


def test_validation_rejects_unsafe_and_equivalent(tmp_path):
    base = tmp_path / "toy_base.py"
    base.write_text("def toy(x):\n    return x + 1\n", encoding="utf-8")
    c = Candidate(source="rule", round=1, risk_id="R001",
                  fault_description="bad op", edit={"op": "danger", "index": 0},
                  witness={"args": [1], "kwargs": {}})
    ok, reason, _ = validate_candidate(c, base, "toy", {"R001"})
    assert not ok and "unsupported" in reason
    c2 = Candidate(source="rule", round=1, risk_id="R001",
                   fault_description="equivalent", edit={"op": "replace_constant", "index": 0, "value": 1},
                   witness={"args": [1], "kwargs": {}})
    ok2, reason2, _ = validate_candidate(c2, base, "toy", {"R001"})
    assert not ok2 and "equivalent" in reason2


def test_replay_provider_marks_replay(tmp_path):
    p = tmp_path / "replay.jsonl"
    p.write_text(json.dumps({"risk_id": "R001", "fault_description": "x",
                             "edit": {"op": "replace_constant", "index": 0, "value": 2},
                             "witness": {"args": [1], "kwargs": {}}}) + "\n", encoding="utf-8")
    prov = ReplayProvider(p)
    c = prov.generate({}, {"risk_id": "R001"}, [], mode="replay", n=1)[0]
    assert c.replay is True and c.source == "replay"


def test_feedback_changes_risk_selection():
    s = AdaptiveSearch(ROOT / "fixtures/baselines/ordinal_base.py", "ordinal",
                       ROOT / "fixtures/t0/test_ordinal_t0.py",
                       ROOT / "fixtures/cases/ordinal_weakened_llm.py",
                       ROOT / "mutants/manifest.json", object(), ROOT / "results/runs/test_select",
                       SearchConfig())
    risks = [{"risk_id": "R1", "priority": 3, "kind": "deleted_case"},
             {"risk_id": "R2", "priority": 1, "kind": "generic_risk"}]
    assert s._select_risk(risks)["risk_id"] == "R1"
    s.feedback.extend([
        {"risk_id": "R1", "kind": "invalid"}, {"risk_id": "R1", "kind": "duplicate"},
        {"risk_id": "R1", "kind": "both_killed"},
    ])
    s.attempts["R1"] = 3
    assert s._select_risk(risks)["risk_id"] == "R2"
