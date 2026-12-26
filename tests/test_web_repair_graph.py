from __future__ import annotations

import json
from pathlib import Path

import pytest

from oracle_guard.agent.contracts import TaskStatus
from oracle_guard.agent.graph import (
    APPROVAL_PENDING,
    GraphStatus,
    create_task_graph_runtime,
    run_authorized_repair_via_graph,
)
from oracle_guard.agent.guard_tools import AgentToolError
from oracle_guard.integrity import file_sha

T1_TEXT = "def test_t1():\n    assert True\n"
CANDIDATE_TEXT = "def test_t1():\n    assert True\n\n\ndef test_m012():\n    assert True\n"


def _repo(tmp_path: Path, task_id: str = "og_web_graph", candidate: str = CANDIDATE_TEXT) -> tuple[Path, Path]:
    t1 = tmp_path / "t1_test.py"
    t1.write_text(T1_TEXT, encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": "og.verify.v1",
                "function": "natural_list",
                "baseline": {"path": "baseline.py", "sha256_bytes": "baseline"},
                "tests": {
                    "t0": {"path": "t1_test.py", "sha256_bytes": file_sha(t1)},
                    "t1": {"path": "t1_test.py", "sha256_bytes": file_sha(t1)},
                },
                "mutants": {"path": "mutants.json", "sha256_bytes": "mutants"},
                "expected_mutant_ids": ["M012"],
            }
        ),
        encoding="utf-8",
    )
    repair_file = tmp_path / "repair_candidate.py"
    repair_file.write_text(candidate, encoding="utf-8")

    task_dir = tmp_path / "agent_runs" / task_id
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps(
            {
                "task_id": task_id,
                "status": "AWAITING_REPAIR_AUTHORIZATION",
                "repo_root": str(tmp_path),
                "manifest_path": str(manifest),
                "task_dir": str(task_dir),
                "events_path": str(task_dir / "events.jsonl"),
                "core_decision": "REGRESSION",
                "core_exit_code": 1,
                "lost": ["M012"],
                "repair_round": 0,
                "budget": {"max_repair_rounds": 2},
            }
        ),
        encoding="utf-8",
    )
    return task_dir, repair_file


class _VerifiedRepair:
    status = TaskStatus.REPAIR_VERIFIED
    round = 1
    core_decision = "NO_OBSERVED_REGRESSION"
    core_exit_code = 0
    lost: list[str] = []
    gained = ["M012"]
    retained: list[str] = []
    mutation_score = {"t1": 1.0}
    error = None

    def __init__(self, task_dir: Path):
        self.repair_manifest_path = str(task_dir / "repairs" / "round_1" / "repair_manifest.json")

    def model_dump(self, mode: str = "json") -> dict:
        return {
            "task_id": "og_web_graph",
            "round": self.round,
            "status": self.status.value,
            "core_decision": self.core_decision,
            "core_exit_code": 0,
            "lost": [],
            "candidate_path": self.repair_manifest_path,
        }


def test_repaired_candidate_failing_gate_never_calls_repair(tmp_path: Path):
    task_dir, repair_file = _repo(
        tmp_path,
        candidate="import subprocess\n\n\ndef test_t1():\n    subprocess.run(['echo'])\n",
    )
    calls: list[dict] = []

    def fake_repair(**kwargs):
        calls.append(kwargs)
        raise AssertionError("patch gate must reject before repair")

    with pytest.raises(AgentToolError) as excinfo:
        run_authorized_repair_via_graph(
            repo_root=tmp_path,
            task_dir=task_dir,
            repaired_file=repair_file,
            authorized_by="web-tester",
            services={"apply_authorized_repair": fake_repair},
        )

    assert "patch gate rejected" in str(excinfo.value)
    assert calls == []
    assert not (task_dir / "repairs").exists()


def test_web_repair_runs_through_graph_and_persists_trace(tmp_path: Path):
    task_dir, repair_file = _repo(tmp_path)
    calls: list[dict] = []

    def fake_repair(**kwargs):
        calls.append(kwargs)
        return _VerifiedRepair(task_dir)

    payload = run_authorized_repair_via_graph(
        repo_root=tmp_path,
        task_dir=task_dir,
        repaired_file=repair_file,
        authorized_by="web-tester",
        authorization_note="approve in web",
        services={"apply_authorized_repair": fake_repair},
    )

    assert payload["status"] == "REPAIR_VERIFIED"
    assert payload["graph"]["final_status"] == GraphStatus.REPAIR_VERIFIED
    assert payload["graph"]["repair_applied"] is True
    assert len(calls) == 1
    assert calls[0]["authorized_by"] == "web-tester"

    spans = [
        json.loads(line)
        for line in (task_dir / "trace.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(span["name"] == "graph:apply_repair" for span in spans)
    events = [
        json.loads(line)
        for line in (task_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(item.get("type") == "graph_node_completed" and item["data"].get("node") == "apply_repair" for item in events)
    assert (task_dir / "graph_checkpoints.sqlite").is_file()


def test_pending_approval_for_other_hash_is_refused(tmp_path: Path):
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver

    task_dir, repair_file = _repo(tmp_path)
    conn = sqlite3.connect(task_dir / "graph_checkpoints.sqlite", check_same_thread=False)
    try:
        saver = SqliteSaver(conn)
        saver.setup()
        runtime = create_task_graph_runtime(repo_root=tmp_path, task_dir=task_dir, checkpointer=saver)
        config = {"configurable": {"thread_id": runtime.thread_id}}
        runtime.graph.update_state(
            config,
            {
                "approval_status": APPROVAL_PENDING,
                "repair_candidate": {"candidate_sha256": "other-hash"},
                "review_result": {"approved": True},
            },
        )
    finally:
        conn.close()

    calls: list[dict] = []

    def fake_repair(**kwargs):
        calls.append(kwargs)
        raise AssertionError("hash swap must not reach the repair service")

    with pytest.raises(AgentToolError) as excinfo:
        run_authorized_repair_via_graph(
            repo_root=tmp_path,
            task_dir=task_dir,
            repaired_file=repair_file,
            authorized_by="web-tester",
            services={"apply_authorized_repair": fake_repair},
        )

    assert "different candidate hash" in str(excinfo.value)
    assert calls == []
