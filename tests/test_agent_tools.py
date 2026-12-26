from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from oracle_guard.agent.tools import (
    ToolContext,
    ToolDefinition,
    ToolPermission,
    ToolRegistry,
    create_default_registry,
)
from oracle_guard.agent.tracing import TraceRecorder


def test_default_registry_exposes_structured_schemas():
    registry = create_default_registry()

    assert registry.names() == [
        "check_manifest",
        "export_report",
        "get_regression_evidence",
        "get_task_status",
        "inspect_changes",
        "inspect_repository",
        "list_repair_candidates",
        "list_verification_manifests",
        "run_preflight",
        "verify_acceptance",
    ]
    schemas = registry.schemas()
    assert all(item["type"] == "function" for item in schemas)
    manifest_schema = next(
        item for item in schemas if item["function"]["name"] == "check_manifest"
    )
    assert "manifest" in manifest_schema["function"]["parameters"]["properties"]


def test_unknown_tool_returns_structured_error(tmp_path: Path):
    registry = ToolRegistry()
    result = registry.call("missing", {}, ToolContext(repo_root=tmp_path))

    assert result.ok is False
    assert result.error_type == "ToolNotFound"


def test_invalid_arguments_do_not_invoke_handler(tmp_path: Path):
    calls = []

    class Args(BaseModel):
        count: int

    def handler(args, ctx):
        calls.append(args.count)
        return args.count

    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="needs_int",
            description="test",
            args_model=Args,
            handler=handler,
        )
    )

    result = registry.call("needs_int", {"count": "not-int"}, ToolContext(repo_root=tmp_path))

    assert result.ok is False
    assert result.error_type == "ArgumentValidationError"
    assert calls == []
    assert result.data["issues"]


def test_write_tool_requires_approval_before_handler(tmp_path: Path):
    calls = []

    class Args(BaseModel):
        path: str

    def handler(args, ctx):
        calls.append(args.path)
        return {"written": args.path}

    registry = ToolRegistry()
    with pytest.raises(ValueError, match="must require approval"):
        ToolDefinition(
            name="unsafe_write",
            description="test",
            args_model=Args,
            handler=handler,
            write=True,
            requires_approval=False,
        )

    tool = ToolDefinition(
        name="approved_write",
        description="test",
        args_model=Args,
        handler=handler,
        permission=ToolPermission.HUMAN_APPROVAL,
        write=True,
        requires_approval=True,
    )
    registry.register(tool)
    ctx = ToolContext(repo_root=tmp_path)

    denied = registry.call("approved_write", {"path": "x.py"}, ctx)
    assert denied.ok is False
    assert denied.error_type == "ApprovalRequired"
    assert calls == []

    ctx.approved = True
    allowed = registry.call("approved_write", {"path": "x.py"}, ctx)
    assert allowed.ok is True
    assert allowed.data == {"written": "x.py"}
    assert calls == ["x.py"]


def test_trace_records_tool_call_and_redacts_secrets(tmp_path: Path):
    trace_path = tmp_path / "trace.jsonl"
    trace = TraceRecorder(trace_id="trace_test", path=trace_path)

    class Args(BaseModel):
        api_key: str
        manifest: str

    def handler(args, ctx):
        return {"api_key": args.api_key, "manifest": args.manifest}

    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="secret_tool",
            description="test",
            args_model=Args,
            handler=handler,
        )
    )

    result = registry.call(
        "secret_tool",
        {"api_key": "sk-super-secret", "manifest": "m.json"},
        ToolContext(repo_root=tmp_path, trace=trace),
    )

    assert result.ok is True
    assert result.span_id
    lines = trace_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    span = json.loads(lines[0])
    assert span["trace_id"] == "trace_test"
    assert span["name"] == "tool:secret_tool"
    assert span["status"] == "ok"
    assert span["duration_ms"] is not None
    serialized = json.dumps(span, ensure_ascii=False)
    assert "sk-super-secret" not in serialized
    assert "***REDACTED***" in serialized


def test_inspect_repository_works_without_git(tmp_path: Path):
    registry = create_default_registry()
    result = registry.call("inspect_repository", {}, ToolContext(repo_root=tmp_path))

    assert result.ok is True
    assert result.data["exists"] is True
    assert result.data["git"]["available"] is False


def test_check_missing_manifest_returns_core_failure(tmp_path: Path):
    registry = create_default_registry()
    result = registry.call(
        "check_manifest",
        {"manifest": "missing.json"},
        ToolContext(repo_root=tmp_path),
    )

    assert result.ok is True
    assert result.data["ok"] is False
    assert any("missing" in item for item in result.data["failures"])


def test_manifest_path_traversal_is_blocked(tmp_path: Path):
    registry = create_default_registry()
    result = registry.call(
        "check_manifest",
        {"manifest": "../outside.json"},
        ToolContext(repo_root=tmp_path),
    )

    assert result.ok is False
    assert result.error_type == "PathSecurityError"


def test_task_status_reads_persisted_state(tmp_path: Path):
    task_dir = tmp_path / "agent_runs" / "task_1"
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps(
            {
                "task_id": "task_1",
                "status": "AWAITING_REPAIR_AUTHORIZATION",
                "core_decision": "REGRESSION",
                "core_exit_code": 2,
                "repair_round": 0,
            }
        ),
        encoding="utf-8",
    )

    registry = create_default_registry()
    result = registry.call(
        "get_task_status",
        {"task_id": "task_1"},
        ToolContext(repo_root=tmp_path),
    )

    assert result.ok is True
    assert result.data["status"] == "AWAITING_REPAIR_AUTHORIZATION"
    assert result.data["core_decision"] == "REGRESSION"


def test_preflight_tool_delegates_to_existing_service(tmp_path: Path, monkeypatch):
    manifest = tmp_path / "m.json"
    manifest.write_text("{}", encoding="utf-8")

    calls = {}

    def fake_preflight(path, root, *, timeout_s):
        calls.update(path=path, root=root, timeout_s=timeout_s)
        return {"ok": True, "stage": "done"}

    monkeypatch.setattr(
        "oracle_guard.agent.tools.catalog.runtime_preflight", fake_preflight
    )

    registry = create_default_registry()
    result = registry.call(
        "run_preflight",
        {"manifest": "m.json", "timeout_s": 12},
        ToolContext(repo_root=tmp_path),
    )

    assert result.ok is True
    assert result.data == {"ok": True, "stage": "done"}
    assert calls["path"] == manifest
    assert calls["root"] == tmp_path
    assert calls["timeout_s"] == 12
