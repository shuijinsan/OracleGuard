from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from oracle_guard.agent import agent_service, cli, guard_tools
from oracle_guard.agent.contracts import ModelProvider, TaskStatus
from oracle_guard.agent.diagnosis_agent import DiagnosisAgent
from oracle_guard.agent.guard_tools import PathSecurityError, get_mutant_evidence, resolve_within


def _write_evidence(run_dir: Path, mutant_id: str) -> None:
    for side, status, failures in (
        ("t0", "KILLED", ["failure:AssertionError: old assertion failed"]),
        ("t1", "SURVIVED", []),
    ):
        evidence_dir = run_dir / "evidence" / f"{mutant_id}_{side}"
        evidence_dir.mkdir(parents=True, exist_ok=True)
        (evidence_dir / "result.json").write_text(
            json.dumps(
                {
                    "status": status,
                    "exit_code": 1 if side == "t0" else 0,
                    "tests": 8 if side == "t0" else 10,
                    "failures": 2 if side == "t0" else 0,
                    "errors": 0,
                    "failure_evidence": failures,
                }
            ),
            encoding="utf-8",
        )


def _fake_verify_factory():
    def fake_verify(*, repo_root, manifest_path, run_dir, timeout_s):
        run_dir = Path(run_dir)
        run_dir.mkdir(parents=True, exist_ok=True)
        _write_evidence(run_dir, "M012")
        result = {
            "run_id": "test-run",
            "decision": "REGRESSION",
            "reason": "lost mutants detected; gained does not offset",
            "exit_code": 1,
            "mutation_score": {"t0": 0.636, "t1": 0.909},
            "lost": ["M012"],
            "gained": ["M006"],
            "retained": ["M010"],
            "excluded": {"t0_invalid": [], "t1_invalid": [], "missing_in_either": []},
            "events": [{"mutant_id": "M012", "t0": "KILLED", "t1": "SURVIVED"}],
        }
        (run_dir / "verify_result.json").write_text(json.dumps(result), encoding="utf-8")
        return {
            "exit_code": 1,
            "run_dir": str(run_dir),
            "result_path": str(run_dir / "verify_result.json"),
            "result": result,
        }

    return fake_verify


def test_resolve_within_rejects_path_traversal(tmp_path: Path):
    with pytest.raises(PathSecurityError):
        resolve_within(tmp_path, "../outside.txt")


def test_get_mutant_evidence_rejects_invalid_id(tmp_path: Path):
    with pytest.raises(Exception):
        get_mutant_evidence(tmp_path, "../../etc/passwd")


def test_diagnosis_service_creates_audit_files(tmp_path: Path, monkeypatch):
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(agent_service, "run_oracle_verify", _fake_verify_factory())

    state = agent_service.run_diagnosis(
        repo_root=tmp_path,
        manifest_path=manifest,
        request="restore lost assertion detection",
        provider=ModelProvider.DETERMINISTIC,
    )

    assert state.status == TaskStatus.AWAITING_REPAIR_AUTHORIZATION
    assert state.core_decision == "REGRESSION"
    assert Path(state.diagnosis_path).is_file()
    assert Path(state.repair_task_path).is_file()
    assert Path(state.events_path).is_file()

    diagnosis = json.loads(Path(state.diagnosis_path).read_text(encoding="utf-8"))
    assert diagnosis["lost"] == ["M012"]
    assert diagnosis["gained"] == ["M006"]
    assert diagnosis["evidence"][0]["t0_status"] == "KILLED"
    assert diagnosis["evidence"][0]["t1_status"] == "SURVIVED"
    assert "不能抵消" in diagnosis["explanation"]["summary"]

    repair_text = Path(state.repair_task_path).read_text(encoding="utf-8")
    assert "M012" in repair_text
    assert "不得修改冻结变异集" in repair_text


def test_verify_adapter_falls_back_to_preflight_run_manifest(tmp_path: Path, monkeypatch):
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    out_dir = tmp_path / "core"

    def fake_subprocess_run(cmd, **kwargs):
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "run_manifest.json").write_text(
            json.dumps(
                {
                    "decision": "INCONCLUSIVE",
                    "reason": "baseline_preflight",
                    "preflight": {"t1": {"status": "ERROR", "errors": 1}},
                }
            ),
            encoding="utf-8",
        )
        return type("Proc", (), {"returncode": 2, "stdout": "", "stderr": "PREFLIGHT FAILED"})()

    monkeypatch.setattr(guard_tools.subprocess, "run", fake_subprocess_run)
    envelope = guard_tools.run_oracle_verify(
        repo_root=tmp_path,
        manifest_path=manifest,
        run_dir=out_dir,
    )

    assert envelope["exit_code"] == 2
    assert envelope["result_source"] == "run_manifest"
    assert envelope["result"]["reason"] == "baseline_preflight"
    assert "PREFLIGHT FAILED" in envelope["stderr_tail"]


def test_baseline_preflight_manifest_maps_to_needs_human(tmp_path: Path, monkeypatch):
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")

    def preflight_verify(*, repo_root, manifest_path, run_dir, timeout_s):
        Path(run_dir).mkdir(parents=True, exist_ok=True)
        payload = {
            "decision": "INCONCLUSIVE",
            "reason": "baseline_preflight",
            "preflight": {"t0": {"status": "ERROR", "errors": 1}},
            "lost": [],
            "gained": [],
            "retained": [],
            "excluded": {},
        }
        return {"exit_code": 2, "result": payload, "run_dir": str(run_dir)}

    monkeypatch.setattr(agent_service, "run_oracle_verify", preflight_verify)
    state = agent_service.run_diagnosis(
        repo_root=tmp_path,
        manifest_path=manifest,
        provider=ModelProvider.DETERMINISTIC,
    )

    assert state.status == TaskStatus.NEEDS_HUMAN
    assert state.core_decision == "INCONCLUSIVE"
    events = [json.loads(line) for line in Path(state.events_path).read_text().splitlines()]
    assert any(event.get("type") == "verify_inconclusive" for event in events)


def test_mutant_evidence_exposes_junit_parse_error(tmp_path: Path):
    run_dir = tmp_path / "verify"
    evidence_dir = run_dir / "evidence" / "M012_t1"
    evidence_dir.mkdir(parents=True)
    (evidence_dir / "result.json").write_text(
        json.dumps(
            {
                "status": "INCONCLUSIVE",
                "tests": 0,
                "failures": 0,
                "errors": 0,
                "failure_evidence": [],
                "junit_error": "ParseError: mismatched tag",
            }
        ),
        encoding="utf-8",
    )

    evidence = guard_tools.get_mutant_evidence(run_dir, "M012")
    assert evidence.t1_status == "INCONCLUSIVE"
    assert "mismatched tag" in evidence.t1_junit_error


def test_diagnosis_persists_unreadable_verify_result_as_failed(tmp_path: Path, monkeypatch):
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")

    def fake_verify(*, repo_root, manifest_path, run_dir, timeout_s):
        Path(run_dir).mkdir(parents=True, exist_ok=True)
        return {
            "exit_code": 2,
            "run_dir": str(run_dir),
            "result": None,
            "result_error": "verify_result.json unreadable: JSONDecodeError",
            "stderr_log_path": str(Path(run_dir).parent / "verify.stderr.log"),
        }

    monkeypatch.setattr(agent_service, "run_oracle_verify", fake_verify)
    state = agent_service.run_diagnosis(
        repo_root=tmp_path,
        manifest_path=manifest,
        provider=ModelProvider.DETERMINISTIC,
    )

    assert state.status == TaskStatus.FAILED
    assert "JSONDecodeError" in state.error
    events = [json.loads(line) for line in Path(state.events_path).read_text().splitlines()]
    assert any(event.get("type") == "verify_failed" for event in events)


def test_diagnosis_persists_timeout_as_failed(tmp_path: Path, monkeypatch):
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")

    def timeout_verify(**kwargs):
        raise agent_service.VerifyTimeoutError("timed out after 1s")

    monkeypatch.setattr(agent_service, "run_oracle_verify", timeout_verify)
    state = agent_service.run_diagnosis(
        repo_root=tmp_path,
        manifest_path=manifest,
        provider=ModelProvider.DETERMINISTIC,
    )

    assert state.status == TaskStatus.FAILED
    assert "timed out" in state.error
    events = [json.loads(line) for line in Path(state.events_path).read_text().splitlines()]
    assert any(event.get("type") == "verify_timeout" for event in events)


class FakeDeepSeekClient:
    def __init__(self, run_dir: Path):
        self.run_dir = run_dir
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return {
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call-1",
                            "type": "function",
                            "function": {
                                "name": "get_mutant_evidence",
                                "arguments": json.dumps({"mutant_id": "M012"}),
                            },
                        }
                    ],
                },
                "usage": {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14},
                "model": "fake-deepseek",
            }
        return {
            "message": {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-2",
                        "type": "function",
                        "function": {
                            "name": "submit_diagnosis",
                            "arguments": json.dumps(
                                {
                                    "summary": "M012 evidence shows weakened assertions.",
                                    "likely_cause": "T1 removed a parameterized assertion case.",
                                    "repair_steps": ["Restore the missing assertion."],
                                    "needs_human": False,
                                }
                            ),
                        },
                    }
                ],
            },
            "usage": {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28},
            "model": "fake-deepseek",
        }


def test_deepseek_tool_loop_uses_evidence_and_submission(tmp_path: Path):
    run_dir = tmp_path / "core"
    run_dir.mkdir()
    _write_evidence(run_dir, "M012")
    result = {"decision": "REGRESSION", "lost": ["M012"], "gained": [], "retained": []}
    evidence = [
        {
            "mutant_id": "M012",
            "available": True,
            "t0_status": "KILLED",
            "t1_status": "SURVIVED",
            "t0_failure_evidence": ["old failure"],
            "t1_failure_evidence": [],
        }
    ]

    agent = DiagnosisAgent(provider="deepseek", client=FakeDeepSeekClient(run_dir))
    explanation = agent.explain(
        request="maintain list formatting",
        run_dir=str(run_dir),
        result=result,
        evidence=evidence,
        git=agent_service.GitContext(available=False),
    )

    assert explanation.provider == "deepseek"
    assert explanation.model_status == "ok"
    assert "M012" in explanation.summary
    assert explanation.repair_steps == ["Restore the missing assertion."]
    assert explanation.usage.total_tokens == 42
    assert explanation.usage.calls == 2


def test_model_failure_falls_back_without_changing_verdict(tmp_path: Path):
    class BrokenClient:
        def complete(self, messages, tools):
            raise RuntimeError("network unavailable")

    agent = DiagnosisAgent(provider="deepseek", client=BrokenClient())
    explanation = agent.explain(
        request="",
        run_dir=str(tmp_path),
        result={"decision": "REGRESSION", "lost": ["M012"], "gained": ["M006"]},
        evidence=[],
        git=agent_service.GitContext(available=False),
    )

    assert explanation.model_status == "fallback"
    assert "network unavailable" in explanation.fallback_reason
    assert "M012" in explanation.summary


def test_load_repo_dotenv_sets_missing_values(tmp_path: Path):
    key = "OG_TEST_DOTENV_VALUE"
    os.environ.pop(key, None)
    try:
        (tmp_path / ".env").write_text(f"# comment\n{key}=from-file\n", encoding="utf-8")
        cli.load_repo_dotenv(tmp_path)
        assert os.environ[key] == "from-file"
    finally:
        os.environ.pop(key, None)
