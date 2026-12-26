"""MCP stdio server exposing audited read-only OracleGuard tools.

Write/repair operations are intentionally absent.  Human authorization and the
existing repair service remain the only mutation path.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from ..agent.tools import ToolContext, create_default_registry

MCP_SERVER_NAME = "oracleguard-readonly"
MCP_SERVER_VERSION = "v1"


def create_server(repo_root: str | Path | None = None) -> MCPServer:
    repo = Path(repo_root or os.getenv("ORACLEGUARD_REPO_ROOT") or Path.cwd()).resolve()
    registry = create_default_registry()
    server = MCPServer(
        MCP_SERVER_NAME,
        version=MCP_SERVER_VERSION,
        instructions=(
            "OracleGuard read-only acceptance evidence server. Core verdicts, lost sets "
            "and mutation scores are authoritative; model explanations are not. "
            "Repair application and reverification require explicit human authorization "
            "and are not exposed as MCP write tools."
        ),
    )

    def context(task_id: str | None = None) -> ToolContext:
        task_dir = None
        if task_id:
            task_dir = repo / "agent_runs" / task_id
        return ToolContext(
            repo_root=repo,
            task_id=task_id,
            task_dir=task_dir,
            actor="mcp-client",
        )

    def call_tool(name: str, arguments: dict[str, Any] | None = None, *, task_id: str | None = None) -> Any:
        result = registry.call(name, arguments or {}, context(task_id))
        if not result.ok:
            raise RuntimeError(f"{result.error_type}: {result.error}")
        return result.data

    @server.tool()
    def inspect_repository() -> dict[str, Any]:
        """Read OracleGuard repository identity and Git context."""
        return call_tool("inspect_repository")

    @server.tool()
    def list_verification_manifests() -> list[dict[str, Any]]:
        """List versioned and uploaded verification manifests."""
        return call_tool("list_verification_manifests")

    @server.tool()
    def list_repair_candidates() -> list[dict[str, Any]]:
        """List prepared repair candidate files; this does not apply any patch."""
        return call_tool("list_repair_candidates")

    @server.tool()
    def check_manifest(manifest: str) -> dict[str, Any]:
        """Validate Manifest hashes, schema and frozen test/mutant bindings."""
        return call_tool("check_manifest", {"manifest": manifest})

    @server.tool()
    def get_task_status(task_id: str) -> dict[str, Any]:
        """Read a persisted OracleGuard agent task status."""
        return call_tool("get_task_status", {"task_id": task_id}, task_id=task_id)

    @server.tool()
    def get_regression_evidence(task_id: str, mutant_id: str, matrix_key: str = "initial") -> dict[str, Any]:
        """Read T0/T1 matrix evidence for one lost mutant and repair round."""
        return call_tool(
            "get_regression_evidence",
            {
                "mutant_id": mutant_id,
                "matrix_key": matrix_key,
            },
            task_id=task_id,
        )

    @server.tool()
    def export_acceptance_report(task_id: str, report_format: str = "md") -> dict[str, Any]:
        """Generate a Markdown or JSON acceptance report for an existing task."""
        if report_format not in {"md", "json"}:
            raise ValueError("report_format must be 'md' or 'json'")
        return call_tool(
            "export_report",
            {"task_id": task_id, "format": report_format},
            task_id=task_id,
        )

    @server.resource("oracleguard://capabilities")
    def capabilities() -> str:
        """Machine-readable capability and authorization boundary."""
        return json.dumps(
            {
                "server": MCP_SERVER_NAME,
                "version": MCP_SERVER_VERSION,
                "mode": "read_only",
                "tools": [
                    "inspect_repository",
                    "list_verification_manifests",
                    "list_repair_candidates",
                    "check_manifest",
                    "get_task_status",
                    "get_regression_evidence",
                    "export_acceptance_report",
                ],
                "write_tools_exposed": [],
                "human_authorization_required_for": [
                    "patch application",
                    "repair candidate copy into a task",
                    "same-scope repair verification",
                ],
                "authoritative_sources": ["OracleGuard Core", "persisted task/evidence files"],
            },
            ensure_ascii=False,
            indent=2,
        )

    @server.resource("oracleguard://repair-policy")
    def repair_policy() -> str:
        """Text policy for AI-generated repair proposals."""
        return "\n".join(
            [
                "# OracleGuard MCP Repair Policy",
                "",
                "1. MCP clients may read manifests, task state, matrix evidence and reports.",
                "2. Patch proposals must pass path, hash, syntax, scope and evidence gates.",
                "3. Reviewer approval is not Core verification.",
                "4. Applying a repair requires an explicit human authorization identity.",
                "5. Re-verification must preserve baseline, T0, mutants and expected IDs.",
            ]
        )

    @server.prompt()
    def diagnose_regression(task_id: str, lost_ids: str = "") -> list[dict[str, str]]:
        """Prompt template for evidence-bound regression diagnosis."""
        lost = lost_ids.strip() or "from task/core result"
        return [
            {
                "role": "user",
                "content": (
                    f"Diagnose OracleGuard task {task_id} for lost mutant(s): {lost}. "
                    "First read task status and matrix evidence. Distinguish observed Core "
                    "facts from hypotheses. Do not claim a patch was applied or verified unless "
                    "repair_result evidence exists. If proposing a test repair, provide a "
                    "structured candidate and state that human authorization and same-scope "
                    "Core reverification are required."
                ),
            }
        ]

    return server


def main() -> None:
    create_server().run("stdio")


if __name__ == "__main__":
    main()
