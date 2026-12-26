from __future__ import annotations

import json
from pathlib import Path

import pytest

from oracle_guard.agent import sandbox
from oracle_guard.agent.sandbox import (
    SandboxSpec,
    SandboxUnavailable,
    build_command,
    candidate_pytest_argv,
    container_name_of,
    probe,
)


def test_command_carries_every_isolation_flag(tmp_path: Path):
    command = build_command(
        runtime="docker",
        repo=tmp_path / "repo",
        work_dir=tmp_path / "work",
        spec=SandboxSpec(),
        argv=candidate_pytest_argv("fixtures/stress/candidate.py"),
    )
    joined = " ".join(command)

    assert command[0] == "docker" and command[1] == "run"
    assert "--network none" in joined
    assert "--cap-drop ALL" in joined
    assert "no-new-privileges" in joined
    assert "--user 65534:65534" in joined
    assert "--cpus 1.0" in joined
    assert "--memory 1g" in joined
    assert "--pids-limit 128" in joined
    assert f"-v {tmp_path / 'repo'}:/repo:ro" in joined
    assert f"-v {tmp_path / 'work'}:/work:rw" in joined
    assert "-w /work" in joined
    assert command[-1] == "/repo/fixtures/stress/candidate.py"
    assert container_name_of(command).startswith("oracleguard-sbx-")


def test_candidate_argv_drops_cache_and_targets_one_file():
    argv = candidate_pytest_argv("fixtures/t1.py")
    assert argv[:4] == ["python", "-m", "pytest", "-q"]
    assert "no:cacheprovider" in argv
    assert argv[-1] == "/repo/fixtures/t1.py"


def test_probe_reports_unavailable_without_a_runtime(monkeypatch):
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: None)
    status = probe()
    assert status["status"] == "UNAVAILABLE"
    assert status["runtime"] is None
    assert status["isolation_verified"] is False
    assert "no docker or podman" in status["reason"]


def test_probe_is_honest_when_the_runtime_fails(monkeypatch):
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: "/usr/bin/docker")

    class Failing:
        returncode = 1
        stdout = ""
        stderr = "Cannot connect to the Docker daemon"

    monkeypatch.setattr(sandbox.subprocess, "run", lambda *a, **k: Failing())
    status = probe()
    assert status["status"] == "UNAVAILABLE"
    assert "daemon" in status["reason"]
    assert status["isolation_verified"] is False


def test_run_isolated_refuses_without_a_runtime(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: None)
    with pytest.raises(SandboxUnavailable) as exc:
        sandbox.run_isolated(
            repo_root=tmp_path,
            work_dir=tmp_path.parent / "work",
            argv=["python", "-c", "print(1)"],
        )
    assert "no docker or podman" in str(exc.value)


def test_run_isolated_rejects_a_workdir_inside_the_repo(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: "/usr/bin/docker")

    class Ok:
        returncode = 0
        stdout = "27.0.0"
        stderr = ""

    monkeypatch.setattr(sandbox.subprocess, "run", lambda *a, **k: Ok())
    with pytest.raises(SandboxUnavailable) as exc:
        sandbox.run_isolated(
            repo_root=tmp_path,
            work_dir=tmp_path / "agent_runs" / "og_x" / "verify",
            argv=["python", "-c", "print(1)"],
        )
    assert "outside the repository" in str(exc.value)


def test_status_payload_is_json_serialisable(monkeypatch):
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: None)
    payload = sandbox.status_payload()
    json.dumps(payload)
    assert payload["status"] == "UNAVAILABLE"
    assert payload["spec"]["network"] == "none"
    assert payload["image"] == "python:3.12-slim"


def test_staged_copy_keeps_code_and_drops_secrets(tmp_path: Path):
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "tests" / "test_t1.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    (repo / ".env").write_text("DEEPSEEK_API_KEY=sk-secret\n", encoding="utf-8")
    (repo / ".env.local").write_text("TOKEN=secret\n", encoding="utf-8")
    (repo / "agent_runs" / "og_1").mkdir(parents=True)
    (repo / "agent_runs" / "og_1" / "task.json").write_text("{}", encoding="utf-8")
    (repo / ".venv" / "Lib").mkdir(parents=True)
    (repo / ".venv" / "Lib" / "x.py").write_text("# venv\n", encoding="utf-8")

    info = sandbox.stage_repo_copy(repo, tmp_path / "staged")

    staged = tmp_path / "staged"
    assert (staged / "tests" / "test_t1.py").is_file()
    assert not (staged / ".env").exists()
    assert not (staged / ".env.local").exists()
    assert not (staged / "agent_runs").exists()
    assert not (staged / ".venv").exists()
    assert info["files"] == 1
    assert ".env" in info["excluded"]


def test_staged_copy_refuses_to_write_inside_the_repository(tmp_path: Path):
    with pytest.raises(SandboxUnavailable):
        sandbox.stage_repo_copy(tmp_path, tmp_path / "staged")
