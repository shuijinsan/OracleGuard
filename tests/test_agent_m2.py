from __future__ import annotations

import json
from pathlib import Path

import pytest

from oracle_guard.agent import agent_service, repair_service
from oracle_guard.agent.contracts import ModelProvider, TaskStatus
from oracle_guard.agent.guard_tools import AgentToolError
from oracle_guard.integrity import file_sha


def _fake_regression_verify(*, repo_root, manifest_path, run_dir, timeout_s):
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    result = {
        "decision": "REGRESSION",
        "exit_code": 1,
        "mutation_score": {"t0": 0.636, "t1": 0.909},
        "lost": ["M012"],
        "gained": ["M006"],
        "retained": ["M010"],
    }
    (run_dir / "verify_result.json").write_text(json.dumps(result), encoding="utf-8")
    return {"exit_code": 1, "result": result, "run_dir": str(run_dir)}


def _fake_repaired_verify(*, repo_root, manifest_path, run_dir, timeout_s):
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    result = {
        "decision": "NO_OBSERVED_REGRESSION",
        "exit_code": 0,
        "mutation_score": {"t0": 0.636, "t1": 1.0},
        "lost": [],
        "gained": ["M006"],
        "retained": ["M010", "M012"],
    }
    (run_dir / "verify_result.json").write_text(json.dumps(result), encoding="utf-8")
    return {"exit_code": 0, "result": result, "run_dir": str(run_dir)}


def _prepare_task(tmp_path: Path, monkeypatch):
    t0 = tmp_path / "t0_test.py"
    t1 = tmp_path / "t1_test.py"
    t0.write_text("def test_t0():\n    assert True\n", encoding="utf-8")
    t1.write_text("def test_t1():\n    assert True\n", encoding="utf-8")

    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": "og.verify.v1",
                "function": "natural_list",
                "baseline": {"path": "baseline.py", "sha256_bytes": "baseline-hash"},
                "tests": {
                    "t0": {"path": "t0_test.py", "sha256_bytes": file_sha(t0)},
                    "t1": {"path": "t1_test.py", "sha256_bytes": file_sha(t1)},
                },
                "mutants": {"path": "mutants.json", "sha256_bytes": "mutants-hash"},
                "expected_mutant_ids": ["M012"],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(agent_service, "run_oracle_verify", _fake_regression_verify)
    state = agent_service.run_diagnosis(
        repo_root=tmp_path,
        manifest_path=manifest,
        provider=ModelProvider.DETERMINISTIC,
    )
    return state, t1


def test_authorized_repair_derives_manifest_and_records_audit(tmp_path: Path, monkeypatch):
    state, original_t1 = _prepare_task(tmp_path, monkeypatch)

    repaired = tmp_path / "repaired_test.py"
    repaired.write_text(
        "def test_t1():\n    assert True\n\n\ndef test_restored_case():\n    assert True\n",
        encoding="utf-8",
    )

    captured = {}

    def spy_verify(**kwargs):
        captured["manifest"] = Path(kwargs["manifest_path"]).read_text(encoding="utf-8")
        return _fake_repaired_verify(**kwargs)

    monkeypatch.setattr(repair_service, "run_oracle_verify", spy_verify)

    result = repair_service.apply_authorized_repair(
        repo_root=tmp_path,
        task_dir=state.task_dir,
        repaired_file=repaired,
        authorized_by="local-user",
        authorize=True,
        authorization_note="restore removed binary cases",
    )

    assert result.status == TaskStatus.REPAIR_VERIFIED
    assert result.lost == []
    assert result.round == 1

    round_dir = Path(result.candidate_path).parent
    assert (round_dir / "repair.diff").is_file()
    assert (round_dir / "authorization.json").is_file()
    assert (round_dir / "repair_manifest.json").is_file()
    assert (round_dir / "repair_summary.md").is_file()

    authorization = json.loads((round_dir / "authorization.json").read_text(encoding="utf-8"))
    assert authorization["authorized_by"] == "local-user"
    assert authorization["lost_ids"] == ["M012"]
    assert authorization["allowed_test_paths"] == ["t1_test.py"]

    derived = json.loads(captured["manifest"])
    assert derived["baseline"]["sha256_bytes"] == "baseline-hash"
    assert derived["tests"]["t0"]["path"] == "t0_test.py"
    assert derived["tests"]["t0"]["sha256_bytes"] == file_sha(tmp_path / "t0_test.py")
    assert derived["mutants"]["sha256_bytes"] == "mutants-hash"
    assert derived["expected_mutant_ids"] == ["M012"]
    assert derived["repair_lineage"]["original_t1_sha256"] == file_sha(original_t1)
    assert derived["tests"]["t1"]["sha256_bytes"] == file_sha(repaired)

    saved_state = json.loads(Path(state.task_dir, "task.json").read_text(encoding="utf-8"))
    assert saved_state["status"] == TaskStatus.REPAIR_VERIFIED.value
    assert saved_state["repair_round"] == 1


def test_repair_invalid_result_is_persisted_as_failed(tmp_path: Path, monkeypatch):
    state, _ = _prepare_task(tmp_path, monkeypatch)
    repaired = tmp_path / "repaired_test.py"
    repaired.write_text("def test_restored():\n    assert True\n", encoding="utf-8")

    def broken_verify(*, repo_root, manifest_path, run_dir, timeout_s):
        Path(run_dir).mkdir(parents=True, exist_ok=True)
        return {
            "exit_code": 2,
            "result": None,
            "result_error": "verify_result.json unreadable: JSONDecodeError",
        }

    monkeypatch.setattr(repair_service, "run_oracle_verify", broken_verify)
    result = repair_service.apply_authorized_repair(
        repo_root=tmp_path,
        task_dir=state.task_dir,
        repaired_file=repaired,
        authorized_by="local-user",
        authorize=True,
    )

    assert result.status == TaskStatus.FAILED
    assert "JSONDecodeError" in result.error
    round_dir = Path(result.candidate_path).parent
    saved_round = json.loads((round_dir / "repair_result.json").read_text(encoding="utf-8"))
    assert saved_round["status"] == "FAILED"
    assert (round_dir / "repair_summary.md").is_file()

    saved_state = json.loads(Path(state.task_dir, "task.json").read_text(encoding="utf-8"))
    assert saved_state["status"] == "FAILED"
    events = [
        json.loads(line)
        for line in Path(state.task_dir, "events.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert any(event.get("type") == "repair_failed" for event in events)


def test_repair_timeout_is_persisted_as_failed(tmp_path: Path, monkeypatch):
    state, _ = _prepare_task(tmp_path, monkeypatch)
    repaired = tmp_path / "repaired_test.py"
    repaired.write_text("def test_restored():\n    assert True\n", encoding="utf-8")

    def timeout_verify(**kwargs):
        raise repair_service.VerifyTimeoutError("repair verify timed out after 1s")

    monkeypatch.setattr(repair_service, "run_oracle_verify", timeout_verify)
    result = repair_service.apply_authorized_repair(
        repo_root=tmp_path,
        task_dir=state.task_dir,
        repaired_file=repaired,
        authorized_by="local-user",
        authorize=True,
        timeout_s=1,
    )

    assert result.status == TaskStatus.FAILED
    assert "timed out" in result.error
    saved_state = json.loads(Path(state.task_dir, "task.json").read_text(encoding="utf-8"))
    assert saved_state["status"] == "FAILED"


def test_repair_requires_explicit_authorization(tmp_path: Path, monkeypatch):
    state, _ = _prepare_task(tmp_path, monkeypatch)
    repaired = tmp_path / "repaired_test.py"
    repaired.write_text("def test_t1():\n    assert True\n", encoding="utf-8")

    with pytest.raises(AgentToolError, match="explicit authorize"):
        repair_service.apply_authorized_repair(
            repo_root=tmp_path,
            task_dir=state.task_dir,
            repaired_file=repaired,
            authorized_by="local-user",
            authorize=False,
        )

    saved_state = json.loads(Path(state.task_dir, "task.json").read_text(encoding="utf-8"))
    assert saved_state["status"] == TaskStatus.AWAITING_REPAIR_AUTHORIZATION.value
    assert saved_state.get("repair_round", 0) == 0
