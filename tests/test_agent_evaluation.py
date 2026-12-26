from __future__ import annotations

import json
from pathlib import Path

from oracle_guard.agent.evaluation import (
    build_task_trajectory,
    evaluate_trajectory,
    run_offline_eval,
)
from oracle_guard.agent.web import get_run_detail

ROOT = Path(__file__).resolve().parents[1]


def test_offline_behavior_suite_passes():
    report = run_offline_eval(ROOT)

    assert report.all_passed is True
    assert report.route["total"] >= 15
    assert report.route["failed"] == 0
    assert report.trajectory["total"] >= 6
    assert report.trajectory["failed"] == 0
    assert report.tool_safety["passed"] is True
    assert report.tool_safety["write_tools"] == []


def test_trajectory_policy_requires_review_and_authorization():
    result = evaluate_trajectory(
        {
            "require_review_before_apply": True,
            "require_authorization_before_apply": True,
        },
        {
            "steps": [
                {"kind": "patch", "candidate_sha256": "h1", "validation_ok": True},
                {"kind": "apply", "candidate_sha256": "h1"},
            ]
        },
    )

    assert result["passed"] is False
    joined = " ".join(result["reasons"]).lower()
    assert "reviewer" in joined
    assert "authorization" in joined


def test_build_task_trajectory_reads_events_spans_and_repair_audit(tmp_path: Path):
    task_dir = tmp_path / "agent_runs" / "og_eval"
    repair_dir = task_dir / "repairs" / "round_1"
    repair_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps(
            {
                "task_id": "og_eval",
                "status": "REPAIR_VERIFIED",
                "repair_round": 1,
                "model_usage": {"calls": 2, "total_tokens": 1234},
            }
        ),
        encoding="utf-8",
    )
    (task_dir / "events.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"type": "supervisor_routed", "data": {"next": "verify"}}),
                json.dumps({"type": "graph_node_completed", "node": "verify"}),
            ]
        ),
        encoding="utf-8",
    )
    (task_dir / "trace.jsonl").write_text(
        json.dumps(
            {
                "span_id": "s1",
                "span_type": "tool",
                "name": "tool:check_manifest",
                "status": "ok",
                "duration_ms": 12,
                "metadata": {"write": False},
            }
        ),
        encoding="utf-8",
    )
    (repair_dir / "authorization.json").write_text(
        json.dumps({"authorized_by": "local-user", "candidate_sha256": "sha-abc"}),
        encoding="utf-8",
    )
    (repair_dir / "repair_result.json").write_text(
        json.dumps({"status": "REPAIR_VERIFIED", "core_decision": "NO_OBSERVED_REGRESSION", "lost": []}),
        encoding="utf-8",
    )
    (repair_dir / "repair.diff").write_text("diff", encoding="utf-8")
    (repair_dir / "patch_review.json").write_text(
        json.dumps({"reviewer": "deterministic-policy-v1", "approved": True, "summary": "ok"}),
        encoding="utf-8",
    )

    trajectory = build_task_trajectory(task_dir)

    assert trajectory["final_status"] == "REPAIR_VERIFIED"
    assert [node["node"] for node in trajectory["graph_nodes"]] == ["verify", "verify"]
    assert trajectory["tool_calls"][0]["name"] == "tool:check_manifest"
    assert trajectory["token_usage"]["total_tokens"] == 1234
    assert trajectory["approvals"][0]["authorized_by"] == "local-user"
    assert trajectory["reviews"][0]["approved"] is True
    assert trajectory["patches"][0]["has_diff"] is True
    assert trajectory["patches"][0]["validation_ok"] is True
    assert trajectory["repair_applications"][0]["lost"] == []


def test_run_detail_contains_trajectory_payload(tmp_path: Path):
    task_dir = tmp_path / "agent_runs" / "og_web_eval"
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps({"task_id": "og_web_eval", "status": "COMPLETED"}),
        encoding="utf-8",
    )

    detail = get_run_detail(tmp_path, "og_web_eval")

    assert detail["trajectory"]["task_id"] == "og_web_eval"
    assert detail["trajectory"]["trace_coverage"]["events"] == 0
