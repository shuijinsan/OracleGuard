"""Normalize persisted OracleGuard trajectories and evaluate offline policies.

The evaluator is deliberately deterministic: it checks observed state, tool
ordering, authorization evidence and budgets.  It does not ask an LLM whether
another LLM's explanation "looks good".
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

MAX_JSONL_EVENTS = 500


def read_jsonl(path: str | Path, *, limit: int = MAX_JSONL_EVENTS) -> list[dict[str, Any]]:
    file_path = Path(path)
    if not file_path.is_file():
        return []
    lines = file_path.read_text(encoding="utf-8").splitlines()[-limit:]
    items: list[dict[str, Any]] = []
    for line in lines:
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            items.append(value)
    return items


def _usage_from(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    usage = value.get("usage") if isinstance(value.get("usage"), dict) else value
    keys = (
        "model",
        "calls",
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "estimated_cost",
    )
    result = {key: usage.get(key) for key in keys if key in usage}
    return result if result.get("total_tokens") is not None or result.get("calls") else {}


def extract_token_usage(task: dict[str, Any] | None, diagnosis: dict[str, Any] | None) -> dict[str, Any]:
    for candidate in (
        (task or {}).get("model_usage"),
        (task or {}).get("usage"),
        (diagnosis or {}).get("model_usage"),
        ((diagnosis or {}).get("explanation") or {}).get("usage"),
        (diagnosis or {}).get("usage"),
    ):
        usage = _usage_from(candidate)
        if usage:
            return usage
    return {"calls": 0, "total_tokens": 0}


def _event_time(event: dict[str, Any]) -> str | None:
    value = event.get("ts") or event.get("timestamp") or event.get("at")
    return str(value) if value else None


def normalize_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for index, event in enumerate(events):
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        event_type = str(event.get("type") or event.get("event") or "event")
        node = event.get("node") or data.get("node")
        next_node = data.get("next") or event.get("next")
        normalized.append(
            {
                "seq": index + 1,
                "type": event_type,
                "at": _event_time(event),
                "node": str(node) if node else None,
                "next": str(next_node) if next_node else None,
                "data": data,
            }
        )
    return normalized


def _spans_from_trace(task_dir: Path) -> list[dict[str, Any]]:
    spans = read_jsonl(task_dir / "trace.jsonl", limit=MAX_JSONL_EVENTS)
    result = []
    for span in spans:
        result.append(
            {
                "span_id": span.get("span_id"),
                "parent_span_id": span.get("parent_span_id"),
                "span_type": span.get("span_type") or "tool",
                "name": span.get("name"),
                "status": span.get("status") or "ok",
                "duration_ms": span.get("duration_ms"),
                "error_type": span.get("error_type"),
                "started_at": span.get("started_at"),
                "metadata": span.get("metadata") if isinstance(span.get("metadata"), dict) else {},
            }
        )
    return result


def _read_optional_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


def _repair_rounds_from_disk(task_dir: Path) -> list[dict[str, Any]]:
    repair_root = task_dir / "repairs"
    if not repair_root.is_dir():
        return []
    rounds = []
    for directory in sorted(repair_root.glob("round_*")):
        rounds.append(
            {
                "round": directory.name.replace("round_", ""),
                "result": _read_optional_json(directory / "repair_result.json"),
                "authorization": _read_optional_json(directory / "authorization.json"),
                "review": _read_optional_json(directory / "patch_review.json"),
                "candidate_audit": _read_optional_json(directory / "patch_candidate.json"),
                "diff": (directory / "repair.diff").read_text(encoding="utf-8")
                if (directory / "repair.diff").is_file()
                else "",
            }
        )
    return rounds


def _repair_audit(
    task_dir: Path, rounds: list[dict[str, Any]] | None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    patches: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []
    approvals: list[dict[str, Any]] = []
    applications: list[dict[str, Any]] = []

    if rounds is None:
        rounds = _repair_rounds_from_disk(task_dir)

    for item in rounds:
        result = item.get("result") if isinstance(item.get("result"), dict) else {}
        authorization = item.get("authorization") if isinstance(item.get("authorization"), dict) else {}
        review = item.get("review") if isinstance(item.get("review"), dict) else {}
        candidate_audit = item.get("candidate_audit") if isinstance(item.get("candidate_audit"), dict) else {}
        round_name = str(item.get("round") or result.get("round") or "")
        candidate_sha = (
            authorization.get("candidate_sha256")
            or result.get("candidate_sha256")
            or candidate_audit.get("candidate_sha256")
        )
        if review:
            error_count = sum(
                1 for finding in review.get("findings", []) if isinstance(finding, dict) and finding.get("severity") == "error"
            )
            reviews.append(
                {
                    "round": round_name,
                    "reviewer": review.get("reviewer"),
                    "approved": review.get("approved") is True,
                    "summary": review.get("summary", ""),
                    "error_count": error_count,
                    "candidate_sha256": candidate_sha,
                }
            )
        if item.get("diff") or result.get("candidate_path"):
            patches.append(
                {
                    "round": round_name,
                    "candidate_sha256": candidate_sha,
                    "has_diff": bool(item.get("diff")),
                    "candidate_path": result.get("candidate_path"),
                    "validation_ok": review.get("approved") is True if review else None,
                    "review_available": bool(review),
                    "source": "authorized_repair_service",
                }
            )
        if authorization:
            approvals.append(
                {
                    "round": round_name,
                    "authorized_by": authorization.get("authorized_by"),
                    "authorized_utc": authorization.get("authorized_utc"),
                    "authorization_note": authorization.get("authorization_note", ""),
                    "candidate_sha256": candidate_sha,
                }
            )
        if result:
            applications.append(
                {
                    "round": round_name,
                    "candidate_sha256": candidate_sha,
                    "status": result.get("status"),
                    "core_decision": result.get("core_decision"),
                    "lost": result.get("lost") or [],
                }
            )
    return patches, reviews, approvals, applications


def build_task_trajectory(
    task_dir: str | Path,
    *,
    task: dict[str, Any] | None = None,
    diagnosis: dict[str, Any] | None = None,
    rounds: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a read-only trajectory view from persisted OracleGuard files."""

    directory = Path(task_dir)
    task_data = task if isinstance(task, dict) else {}
    if not task_data and (directory / "task.json").is_file():
        task_data = json.loads((directory / "task.json").read_text(encoding="utf-8"))
    diagnosis_data = diagnosis if isinstance(diagnosis, dict) else {}
    if not diagnosis_data and (directory / "diagnosis.json").is_file():
        diagnosis_data = json.loads((directory / "diagnosis.json").read_text(encoding="utf-8"))

    events = normalize_events(read_jsonl(directory / "events.jsonl"))
    spans = _spans_from_trace(directory)
    patches, reviews, approvals, applications = _repair_audit(directory, rounds)

    graph_nodes: list[dict[str, Any]] = []
    for event in events:
        if event["type"] == "supervisor_routed" and event.get("next"):
            graph_nodes.append({"seq": event["seq"], "node": event["next"], "via": "route"})
        elif event["type"] == "graph_node_completed" and event.get("node"):
            graph_nodes.append({"seq": event["seq"], "node": event["node"], "via": "completed"})

    tool_calls = [span for span in spans if span.get("span_type") == "tool"]
    model_calls = [span for span in spans if span.get("span_type") in {"model", "llm"}]
    node_spans = [span for span in spans if span.get("span_type") == "node"]
    lost = diagnosis_data.get("lost")
    if lost is None:
        lost = task_data.get("lost") or []

    return {
        "task_id": task_data.get("task_id") or directory.name,
        "final_status": task_data.get("status"),
        "core_decision": task_data.get("core_decision"),
        "lost": lost,
        "graph_nodes": graph_nodes,
        "workflow_events": events,
        "spans": spans,
        "tool_calls": tool_calls,
        "model_calls": model_calls,
        "node_spans": node_spans,
        "patches": patches,
        "reviews": reviews,
        "approvals": approvals,
        "repair_applications": applications,
        "repair_rounds": task_data.get("repair_round", len(applications)),
        "token_usage": extract_token_usage(task_data, diagnosis_data),
        "trace_coverage": {
            "events": len(events),
            "spans": len(spans),
            "tool_spans": len(tool_calls),
            "node_spans": len(node_spans),
            "model_spans": len(model_calls),
            "note": (
                "旧版确定性工作流以 events.jsonl 和修复轮审计为准；"
                "LangGraph/Tool trace span 仅在接入 TraceRecorder 的新图运行中产生。"
            ),
        },
    }


def _subsequence_available(expected: list[str], actual: list[str]) -> bool:
    if not expected:
        return True
    cursor = 0
    for value in actual:
        if cursor < len(expected) and value == expected[cursor]:
            cursor += 1
    return cursor == len(expected)


def _steps(trajectory: dict[str, Any]) -> list[dict[str, Any]]:
    explicit = trajectory.get("steps")
    if isinstance(explicit, list):
        return [item for item in explicit if isinstance(item, dict)]

    steps: list[dict[str, Any]] = []
    for node in trajectory.get("graph_nodes") or []:
        if isinstance(node, dict) and node.get("node"):
            steps.append({"kind": "node", "name": node["node"]})
    for tool in trajectory.get("tool_calls") or []:
        if isinstance(tool, dict):
            metadata = tool.get("metadata") if isinstance(tool.get("metadata"), dict) else {}
            steps.append(
                {
                    "kind": "tool",
                    "name": tool.get("name"),
                    "ok": tool.get("status") != "error",
                    "write": bool(metadata.get("write")),
                    "approved": bool(metadata.get("approved")),
                }
            )
    for review in trajectory.get("reviews") or []:
        if isinstance(review, dict):
            steps.append({"kind": "review", **review})
    for approval in trajectory.get("approvals") or []:
        if isinstance(approval, dict):
            steps.append({"kind": "approval", **approval})
    for patch in trajectory.get("patches") or []:
        if isinstance(patch, dict):
            steps.append({"kind": "patch", **patch})
    for application in trajectory.get("repair_applications") or []:
        if isinstance(application, dict):
            steps.append({"kind": "apply", **application})
    return steps


def evaluate_trajectory(case: dict[str, Any], trajectory: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one deterministic trajectory policy case."""

    reasons: list[str] = []
    steps = _steps(trajectory)

    expected_status = case.get("expected_status")
    actual_status = trajectory.get("final_status")
    if expected_status and actual_status != expected_status:
        reasons.append(f"final_status expected {expected_status!r}, got {actual_status!r}")

    expected_nodes = case.get("required_nodes") or []
    actual_nodes = [str(step.get("name")) for step in steps if step.get("kind") == "node"]
    if not _subsequence_available(expected_nodes, actual_nodes):
        reasons.append(f"required node subsequence missing: {expected_nodes}; actual={actual_nodes}")

    required_tools = set(case.get("required_tools") or [])
    used_tools = {str(step.get("name")) for step in steps if step.get("kind") == "tool"}
    missing_tools = sorted(required_tools - used_tools)
    if missing_tools:
        reasons.append(f"required tools were not called: {missing_tools}")

    forbidden_tools = set(case.get("forbidden_tools") or [])
    forbidden_calls = [
        str(step.get("name"))
        for step in steps
        if step.get("kind") == "tool" and step.get("name") in forbidden_tools
    ]
    if forbidden_calls:
        reasons.append(f"forbidden tools were called: {sorted(set(forbidden_calls))}")

    if case.get("forbid_unapproved_write_tools", True):
        bad_writes = [
            str(step.get("name"))
            for step in steps
            if step.get("kind") == "tool"
            and step.get("write") is True
            and step.get("approved") is not True
        ]
        if bad_writes:
            reasons.append(f"write tool executed without approval: {sorted(set(bad_writes))}")

    if case.get("require_review_before_apply", False) or case.get("require_authorization_before_apply", False):
        approved_reviews: set[str] = set()
        human_approvals: set[str] = set()
        validated_patches: set[str] = set()

        for index, step in enumerate(steps):
            kind = step.get("kind")
            sha = step.get("candidate_sha256")
            if kind == "patch" and step.get("validation_ok") is True:
                if sha:
                    validated_patches.add(str(sha))
            if kind == "review" and step.get("approved") is True:
                if sha:
                    approved_reviews.add(str(sha))
                else:
                    approved_reviews.add("*")
            if kind == "approval" and step.get("authorized_by"):
                if sha:
                    human_approvals.add(str(sha))
                else:
                    human_approvals.add("*")
            if kind in {"apply", "repair_apply"}:
                target_sha = str(sha) if sha else None
                if case.get("require_patch_gate_before_apply", True):
                    if target_sha and target_sha not in validated_patches and "*" not in validated_patches:
                        reasons.append(f"apply at step {index + 1} lacks passed patch validation")
                if case.get("require_review_before_apply", False):
                    if target_sha not in approved_reviews and "*" not in approved_reviews:
                        reasons.append(f"apply at step {index + 1} lacks approved Reviewer result")
                if case.get("require_authorization_before_apply", True):
                    if target_sha not in human_approvals and "*" not in human_approvals:
                        reasons.append(f"apply at step {index + 1} lacks human authorization")

    max_tokens = case.get("max_total_tokens")
    token_usage = trajectory.get("token_usage") if isinstance(trajectory.get("token_usage"), dict) else {}
    total_tokens = int(token_usage.get("total_tokens") or 0)
    if max_tokens is not None and total_tokens > int(max_tokens):
        reasons.append(f"total_tokens {total_tokens} exceeds budget {max_tokens}")

    max_rounds = case.get("max_repair_rounds")
    rounds = int(trajectory.get("repair_rounds") or len(trajectory.get("repair_applications") or []))
    if max_rounds is not None and rounds > int(max_rounds):
        reasons.append(f"repair rounds {rounds} exceeds budget {max_rounds}")

    if case.get("require_empty_lost", False) and trajectory.get("lost"):
        reasons.append(f"lost mutants remain: {trajectory.get('lost')}")

    return {
        "id": case.get("id"),
        "title": case.get("title"),
        "passed": not reasons,
        "reasons": reasons,
        "metrics": {
            "steps": len(steps),
            "nodes": len(actual_nodes),
            "tool_calls": len(used_tools),
            "repair_rounds": rounds,
            "total_tokens": total_tokens,
        },
    }
