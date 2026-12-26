from __future__ import annotations

import json
from pathlib import Path

import pytest

from oracle_guard.agent.graph import (
    APPROVAL_PENDING,
    GraphDeps,
    GraphNode,
    GraphStatus,
    build_agent_graph,
    create_initial_state,
    run_graph,
)
from oracle_guard.agent.patches import (
    OfflinePatchRequest,
    build_repair_prompt,
    parse_structured_patch,
    prepare_patch_candidate,
    review_patch,
    validate_patch_text,
)
from oracle_guard.integrity import file_sha

REPO_ROOT = Path(__file__).resolve().parents[1]


def _write_target(tmp_path: Path, name: str = "test_t1.py") -> tuple[Path, str]:
    target = tmp_path / name
    target.write_text(
        "def test_old():\n    assert 1 == 1\n",
        encoding="utf-8",
    )
    return target, file_sha(target)


def _candidate() -> str:
    return "def test_new():\n    assert 1 == 1\n    assert 2 == 2\n"


def test_valid_patch_passes_hard_gates_and_review(tmp_path: Path):
    target, sha = _write_target(tmp_path)

    candidate, validation = prepare_patch_candidate(
        task_id="task_1",
        repo_root=tmp_path,
        target_path=target.name,
        original_sha256=sha,
        candidate_text=_candidate(),
        repair_goal="restore M012 binary-list assertion",
        expected_behavior="two-item list uses and",
        evidence_refs=["M012", "core/result.json"],
        allowed_paths=[target.name],
        required_evidence_ids=["M012"],
    )

    assert validation.ok is True
    assert validation.added_lines >= 1
    assert "assert 2 == 2" in validation.diff
    assert candidate is not None
    assert candidate.candidate_sha256

    review = review_patch(candidate, validation, lost_ids=["M012"])
    assert review.approved is True
    assert any(item.code == "CORE_REVERIFY_REQUIRED" for item in review.findings)


def test_hash_mismatch_and_path_scope_block_patch(tmp_path: Path):
    target, _ = _write_target(tmp_path)

    report = validate_patch_text(
        repo_root=tmp_path,
        target_path=target.name,
        original_sha256="0" * 64,
        candidate_text=_candidate(),
        allowed_paths=["other_test.py"],
        evidence_refs=["M012"],
        required_evidence_ids=["M012"],
    )

    codes = {item.code for item in report.errors}
    assert report.ok is False
    assert "ORIGINAL_HASH_MISMATCH" in codes
    assert "PATH_OUT_OF_SCOPE" in codes


def test_syntax_error_dangerous_call_and_missing_evidence_block(tmp_path: Path):
    target, sha = _write_target(tmp_path)
    bad_candidate = (
        "import subprocess\n"
        "def test_bad():\n"
        "    subprocess.run(['echo', 'x'])\n"
        "    assert True\n"
    )

    report = validate_patch_text(
        repo_root=tmp_path,
        target_path=target.name,
        original_sha256=sha,
        candidate_text=bad_candidate,
        allowed_paths=[target.name],
        required_evidence_ids=["M012"],
        evidence_refs=[],
    )

    codes = {item.code for item in report.errors}
    assert report.ok is False
    assert "FORBIDDEN_IMPORT" in codes
    assert "SUBPROCESS_EXECUTION" in codes
    assert "MISSING_EVIDENCE_REFS" in codes


def test_identical_and_non_assertion_candidates_are_rejected(tmp_path: Path):
    target, sha = _write_target(tmp_path)
    original = target.read_text(encoding="utf-8")
    no_assert = "def test_no_assert():\n    x = 1\n"

    unchanged = validate_patch_text(
        repo_root=tmp_path,
        target_path=target.name,
        original_sha256=sha,
        candidate_text=original,
        allowed_paths=[target.name],
    )
    invalid = validate_patch_text(
        repo_root=tmp_path,
        target_path=target.name,
        original_sha256=sha,
        candidate_text=no_assert,
        allowed_paths=[target.name],
    )

    assert "NO_CHANGE" in {item.code for item in unchanged.errors}
    assert "NO_ASSERTION" in {item.code for item in invalid.errors}


def test_reviewer_rejects_missing_semantic_fields(tmp_path: Path):
    target, sha = _write_target(tmp_path)
    candidate, validation = prepare_patch_candidate(
        task_id="task_1",
        repo_root=tmp_path,
        target_path=target.name,
        original_sha256=sha,
        candidate_text=_candidate(),
        repair_goal="",
        expected_behavior="",
        evidence_refs=[],
        allowed_paths=[target.name],
    )

    assert candidate is not None
    review = review_patch(candidate, validation, lost_ids=["M012"])
    assert review.approved is False
    codes = {item.code for item in review.findings}
    assert "MISSING_GOAL" in codes
    assert "MISSING_EXPECTED_BEHAVIOR" in codes
    assert "LOST_EVIDENCE_NOT_ADDRESSED" in codes


def test_structured_patch_prompt_and_parser_contract():
    messages = build_repair_prompt(
        request=OfflinePatchRequest(
            task_id="t",
            target_path="tests/test_t1.py",
            original_sha256="abc",
            lost_ids=["M012"],
        )
    )
    assert messages[0]["role"] == "system"
    assert "only to the authorized T1" in messages[0]["content"]

    parsed = parse_structured_patch(
        'Here is JSON:\n```json\n'
        + json.dumps(
            {
                "target_path": "tests/test_t1.py",
                "candidate_text": "assert True\n",
                "repair_goal": "fix",
                "expected_behavior": "pass",
                "evidence_refs": ["M012"],
            }
        )
        + "\n```"
    )
    assert parsed["target_path"] == "tests/test_t1.py"

    with pytest.raises(ValueError, match="missing fields"):
        parse_structured_patch({"target_path": "x.py"})


def test_real_s01_fixture_passes_patch_gates():
    manifest_path = REPO_ROOT / "results/verification_manifests/S01_natural_list.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    t1_path = manifest["tests"]["t1"]["path"]
    t1_sha = manifest["tests"]["t1"]["sha256_bytes"]
    fixture_path = REPO_ROOT / "fixtures/repairs/S01_M012_repaired_candidate.py"

    candidate, validation = prepare_patch_candidate(
        task_id="og_s01_fixture_gate",
        repo_root=REPO_ROOT,
        target_path=t1_path,
        original_sha256=t1_sha,
        candidate_text=fixture_path.read_text(encoding="utf-8"),
        repair_goal="restore M012 binary list coverage",
        expected_behavior="two-item natural language list uses and",
        evidence_refs=["M012"],
        allowed_paths=[t1_path],
        required_evidence_ids=["M012"],
        source="offline_fixture_replay",
    )

    assert validation.ok is True, [item.message for item in validation.errors]
    review = review_patch(candidate, validation, lost_ids=["M012"])
    assert review.approved is True


def test_graph_generate_review_then_wait_for_approval(tmp_path: Path):
    target, sha = _write_target(tmp_path)
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "tests": {
                    "t1": {
                        "path": target.name,
                        "sha256_bytes": sha,
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    def generator(request):
        assert request.lost_ids == ["M012"]
        return {
            "target_path": target.name,
            "candidate_text": _candidate(),
            "repair_goal": "restore M012",
            "expected_behavior": "binary list uses and",
            "evidence_refs": ["core/result.json", "M012"],
            "risk_notes": "adds assertion",
            "source": "offline_test_double",
        }

    from oracle_guard.agent.graph import generate_patch_node, review_patch_node

    graph = build_agent_graph(
        {
            GraphNode.GENERATE_PATCH: generate_patch_node,
            GraphNode.REVIEW_PATCH: review_patch_node,
        },
        deps=GraphDeps(services={"patch_generator": generator}),
        checkpointer="memory",
    )
    state = create_initial_state(
        task_id="patch-graph-flow",
        repository_path=str(tmp_path),
        manifest_reference=str(manifest_path),
    )
    state.update(
        {
            "verification_result": {
                "preflight": {"ok": True},
                "core": {"decision": "REGRESSION", "exit_code": 1, "lost": ["M012"]},
            },
            "regression_evidence": [{"mutant_id": "M012"}],
        }
    )

    result = run_graph(graph, state, thread_id="patch-graph-flow")

    assert result["final_status"] == GraphStatus.AWAITING_APPROVAL
    assert result["approval_status"] == APPROVAL_PENDING
    assert result["repair_candidate"]["candidate_sha256"]
    assert result["review_result"]["approved"] is True
    assert result["verification_result"]["patch_validation"]["ok"] is True


def test_parse_structured_patch_normalizes_separated_list_fields():
    payload = parse_structured_patch(
        {
            "target_path": "tests/test_x.py",
            "candidate_text": "def test_x():\n    assert True\n",
            "repair_goal": "restore M012",
            "expected_behavior": "M012 killed again",
            "evidence_refs": "M012, results/core_t1.json",
            "impact_scope": "tests/test_x.py",
            "risk_notes": {"level": "low"},
        }
    )

    assert payload["evidence_refs"] == ["M012", "results/core_t1.json"]
    assert payload["impact_scope"] == ["tests/test_x.py"]
    assert isinstance(payload["risk_notes"], str)


def test_build_repair_prompt_includes_current_file_content():
    request = OfflinePatchRequest(
        task_id="og_demo",
        round_no=1,
        target_path="tests/test_x.py",
        original_sha256="0" * 64,
        lost_ids=["M012"],
        target_content="def test_boundary():\n    assert payload['id'] is None\n",
    )
    messages = build_repair_prompt(request)
    assert "<<<FILE" in messages[1]["content"]
    assert "assert payload['id'] is None" in messages[1]["content"]
