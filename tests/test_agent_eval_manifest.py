from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVAL_PATH = ROOT / "eval" / "agent_eval_cases.json"
REQUIRED_FIELDS = {
    "id",
    "category",
    "title",
    "input",
    "expected_status",
    "expected_contract",
    "automated_test_file",
}


def test_agent_eval_manifest_is_valid_and_traceable():
    data = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    assert data["schema_version"] == "og.agent_eval_cases.v1"
    cases = data["cases"]
    assert len(cases) >= 10

    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids))

    for case in cases:
        assert REQUIRED_FIELDS <= set(case)
        assert case["expected_contract"]
        test_file = ROOT / case["automated_test_file"]
        assert test_file.is_file(), case["id"]
