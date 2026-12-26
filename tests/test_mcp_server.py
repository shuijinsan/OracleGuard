from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

from oracle_guard.mcp_server import create_server

REPO_ROOT = Path(__file__).resolve().parents[1]


def _text(result) -> str:
    assert result.content
    return result.content[0].text


def test_mcp_discovers_readonly_tools_resources_and_prompt(tmp_path: Path):
    task_dir = tmp_path / "agent_runs" / "mcp_task"
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps(
            {
                "task_id": "mcp_task",
                "status": "AWAITING_REPAIR_AUTHORIZATION",
                "core_decision": "REGRESSION",
                "repair_round": 0,
            }
        ),
        encoding="utf-8",
    )

    async def scenario():
        server = create_server(tmp_path)
        from mcp.client import Client

        async with Client(server) as client:
            tools_result = await client.list_tools()
            tool_names = [tool.name for tool in tools_result.tools]

            assert tool_names == [
                "inspect_repository",
                "list_verification_manifests",
                "list_repair_candidates",
                "check_manifest",
                "get_task_status",
                "get_regression_evidence",
                "export_acceptance_report",
            ]
            assert not any(
                any(word in name for word in ("apply", "repair_write", "upload", "delete", "execute_patch"))
                for name in tool_names
            )

            status_result = await client.call_tool("get_task_status", {"task_id": "mcp_task"})
            assert status_result.is_error is False
            status = json.loads(_text(status_result))
            assert status["status"] == "AWAITING_REPAIR_AUTHORIZATION"
            assert status["core_decision"] == "REGRESSION"

            missing = await client.call_tool("check_manifest", {"manifest": "missing.json"})
            assert missing.is_error is False
            missing_report = json.loads(_text(missing))
            assert missing_report["ok"] is False
            assert any("missing" in item.lower() for item in missing_report["failures"])

            manifests = await client.call_tool("list_verification_manifests", {})
            assert json.loads(_text(manifests)) == []

            resource = await client.read_resource("oracleguard://capabilities")
            capabilities = json.loads(resource.contents[0].text)
            assert capabilities["mode"] == "read_only"
            assert capabilities["write_tools_exposed"] == []

            prompt = await client.get_prompt(
                "diagnose_regression",
                {"task_id": "mcp_task", "lost_ids": "M012"},
            )
            prompt_text = prompt.messages[0].content.text
            assert "M012" in prompt_text
            assert "human authorization" in prompt_text

    asyncio.run(scenario())


def test_stdio_mcp_server_accepts_real_client_session(tmp_path: Path):
    from mcp.client import Client
    from mcp.client.stdio import StdioServerParameters

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "oracle_guard.mcp_server"],
        cwd=str(REPO_ROOT),
        env={
            **os.environ,
            "ORACLEGUARD_REPO_ROOT": str(tmp_path),
            "PYTHONIOENCODING": "utf-8",
        },
    )

    async def scenario():
        async with Client(params) as client:
            result = await client.call_tool("list_repair_candidates", {})
            assert result.is_error is False
            assert json.loads(_text(result)) == []

            tools = await client.list_tools()
            assert "check_manifest" in [tool.name for tool in tools.tools]

    try:
        asyncio.run(scenario())
    except Exception as exc:  # noqa: BLE001 - explicit integration boundary
        pytest.fail(f"real MCP stdio client/server session failed: {exc}")
