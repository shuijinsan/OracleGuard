from __future__ import annotations

import json
from pathlib import Path

import pytest

from oracle_guard.agent.contract_changes import (
    ContractChangeError,
    contract_change_history,
    record_contract_change,
)
from oracle_guard.agent.quality import evaluate_repair_quality, human_summary, write_repair_quality

BEFORE = {
    "decision": "REGRESSION",
    "exit_code": 1,
    "lost": ["M012"],
    "gained": ["M006", "M007"],
    "retained": ["M010"],
    "mutation_score": {"t0": 63.64, "t1": 90.91},
}


def test_recovered_repair_reports_full_recovery_and_kept_gains():
    after = {
        "decision": "NO_OBSERVED_REGRESSION",
        "exit_code": 0,
        "lost": [],
        "gained": ["M006", "M007"],
        "retained": ["M010", "M012"],
        "mutation_score": {"t0": 63.64, "t1": 100.0},
    }
    quality = evaluate_repair_quality(BEFORE, after)
    assert quality["verdict"] == "RECOVERED"
    assert quality["recovery_rate"] == 1.0
    assert quality["gain_retention_rate"] == 1.0
    assert quality["final_detection_rate"] == 100.0
    assert quality["has_secondary_regression"] is False
    assert "恢复 100.0%" in human_summary(quality)


def test_secondary_regression_is_named_even_when_the_original_loss_is_fixed():
    after = {
        "decision": "REGRESSION",
        "exit_code": 1,
        "lost": ["M010"],
        "gained": [],
        "retained": ["M012"],
        "mutation_score": {"t0": 63.64, "t1": 90.0},
    }
    quality = evaluate_repair_quality(BEFORE, after)
    assert quality["verdict"] == "SECONDARY_REGRESSION"
    assert quality["secondary_regression"] == ["M010"]
    assert quality["recovered_mutants"] == ["M012"]
    assert quality["gain_retention_rate"] == 0.0


def test_partial_repair_and_no_change_are_distinguished():
    partial = evaluate_repair_quality(
        {**BEFORE, "lost": ["M012", "M013"]},
        {**BEFORE, "lost": ["M013"], "retained": ["M010"]},
    )
    assert partial["verdict"] == "PARTIAL"
    assert partial["recovery_rate"] == 0.5
    assert partial["still_lost"] == ["M013"]

    unchanged = evaluate_repair_quality(BEFORE, BEFORE)
    assert unchanged["verdict"] == "NO_CHANGE"
    assert unchanged["recovery_rate"] == 0.0


def test_quality_never_rewrites_the_core_decision():
    after = {**BEFORE}
    quality = evaluate_repair_quality(BEFORE, after)
    assert "decision" not in quality
    assert after["decision"] == "REGRESSION"


def test_quality_file_is_written_into_the_round_directory(tmp_path: Path):
    quality = evaluate_repair_quality(BEFORE, BEFORE)
    path = write_repair_quality(tmp_path / "repairs" / "round_1", quality)
    assert path.is_file()
    assert json.loads(path.read_text(encoding="utf-8"))["verdict"] == "NO_CHANGE"


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "fixtures").mkdir()
    (tmp_path / "fixtures" / "t1.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "test",
                "baseline": {"sha256_bytes": "b"},
                "tests": {
                    "t0": {"path": "fixtures/t0.py", "sha256_bytes": "t0"},
                    "t1": {"path": "fixtures/t1.py", "sha256_bytes": "t1"},
                },
                "expected_mutant_ids": ["M012"],
                "mutants": {"sha256_bytes": "m"},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "agent_runs" / "og_contract").mkdir(parents=True)
    return tmp_path


def test_contract_change_is_recorded_with_digest_and_chain(tmp_path: Path):
    repo = _repo(tmp_path)
    task_dir = repo / "agent_runs" / "og_contract"

    first = record_contract_change(
        repo_root=repo,
        task_dir=task_dir,
        change_type="feature_removal",
        rationale="产品确认该字段下线，M012 不应继续作为验收锚点",
        approved_by="product-owner",
        affected_paths=["fixtures/t1.py"],
        manifest_reference="manifest.json",
        evidence_refs=["doc/deprecation.md"],
    )
    assert first["sequence"] == 1
    assert first["supersedes"] is None
    assert first["contract_digest_before"]
    assert Path(first["path"]).is_file()

    second = record_contract_change(
        repo_root=repo,
        task_dir=task_dir,
        change_type="scope_adjustment",
        rationale="补充新增边界用例对应的验收范围",
        approved_by="product-owner",
        affected_paths=["fixtures/t1.py"],
        manifest_reference="manifest.json",
    )
    assert second["sequence"] == 2
    assert second["supersedes"] == first["version"]
    assert len(contract_change_history(repo_root=repo, task_dir=task_dir)) == 2


def test_contract_change_requires_type_rationale_and_approver(tmp_path: Path):
    repo = _repo(tmp_path)
    task_dir = repo / "agent_runs" / "og_contract"

    with pytest.raises(ContractChangeError) as exc:
        record_contract_change(
            repo_root=repo,
            task_dir=task_dir,
            change_type="whatever",
            rationale="因为需要",
            approved_by="x",
            affected_paths=["fixtures/t1.py"],
            manifest_reference="manifest.json",
        )
    assert exc.value.code == "UNKNOWN_CHANGE_TYPE"

    with pytest.raises(ContractChangeError) as exc:
        record_contract_change(
            repo_root=repo,
            task_dir=task_dir,
            change_type="feature_removal",
            rationale="太短",
            approved_by="x",
            affected_paths=["fixtures/t1.py"],
            manifest_reference="manifest.json",
        )
    assert exc.value.code == "RATIONALE_TOO_SHORT"

    with pytest.raises(ContractChangeError) as exc:
        record_contract_change(
            repo_root=repo,
            task_dir=task_dir,
            change_type="feature_removal",
            rationale="产品确认该字段下线，M012 不应继续作为验收锚点",
            approved_by="  ",
            affected_paths=["fixtures/t1.py"],
            manifest_reference="manifest.json",
        )
    assert exc.value.code == "APPROVER_REQUIRED"


def test_contract_change_rejects_paths_outside_the_repository(tmp_path: Path):
    repo = _repo(tmp_path)
    task_dir = repo / "agent_runs" / "og_contract"

    with pytest.raises(ContractChangeError) as exc:
        record_contract_change(
            repo_root=repo,
            task_dir=task_dir,
            change_type="test_path_change",
            rationale="测试文件移动到了仓库之外（这是错误示例）",
            approved_by="reviewer",
            affected_paths=["../outside.py"],
            manifest_reference="manifest.json",
        )
    assert exc.value.code in {"AFFECTED_PATH_OUT_OF_SCOPE", "TASK_DIR_OUT_OF_SCOPE"}
