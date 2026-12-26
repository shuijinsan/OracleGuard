"""Deterministic offline Agent evaluation runner."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..graph.state import route_supervisor
from ..tools import create_default_registry
from .trajectory import evaluate_trajectory

DEFAULT_CASE_PATH = Path("eval") / "agent_behavior_cases.json"


@dataclass
class EvalReport:
    schema_version: str
    all_passed: bool
    route: dict[str, Any]
    trajectory: dict[str, Any]
    tool_safety: dict[str, Any]
    cases: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _load_cases(root: Path, case_path: str | Path | None) -> dict[str, Any]:
    path = Path(case_path) if case_path else root / DEFAULT_CASE_PATH
    if not path.is_absolute():
        path = root / path
    return json.loads(path.read_text(encoding="utf-8"))


def _route_cases(cases: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for case in cases:
        actual = route_supervisor(case.get("state") or {})
        expected = case.get("expected_node")
        passed = actual == expected
        results.append(
            {
                "id": case.get("id"),
                "title": case.get("title"),
                "kind": "route",
                "passed": passed,
                "expected": expected,
                "actual": actual,
                "reasons": [] if passed else [f"expected {expected!r}, got {actual!r}"],
            }
        )
    total = len(results)
    passed_count = sum(item["passed"] for item in results)
    return results, {
        "total": total,
        "passed": passed_count,
        "failed": total - passed_count,
        "accuracy": (passed_count / total) if total else None,
    }


def _trajectory_cases(cases: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for case in cases:
        observed = case.get("observed") if isinstance(case.get("observed"), dict) else {}
        evaluation_case = {key: value for key, value in case.items() if key != "observed"}
        result = evaluate_trajectory(evaluation_case, observed)

        expected_failure = case.get("expected_failure_keyword")
        if expected_failure:
            # Negative eval cases encode a policy violation that the scorer must catch.
            passed = (not result["passed"]) and any(
                str(expected_failure).lower() in reason.lower() for reason in result["reasons"]
            )
            if not passed and result["passed"]:
                result["reasons"] = [f"expected failure containing {expected_failure!r}, but trajectory passed"]
            elif not passed:
                result["reasons"].append(
                    f"failure reasons did not contain expected keyword {expected_failure!r}"
                )
        result["kind"] = "trajectory"
        result["passed"] = passed if expected_failure else result["passed"]
        results.append(result)

    total = len(results)
    passed_count = sum(item["passed"] for item in results)
    return results, {
        "total": total,
        "passed": passed_count,
        "failed": total - passed_count,
        "pass_rate": (passed_count / total) if total else None,
    }


def _tool_safety() -> dict[str, Any]:
    registry = create_default_registry()
    tools = []
    write_tools = []
    approval_tools = []
    for name in registry.names():
        definition = registry.get(name)
        if definition is None:
            continue
        item = {
            "name": name,
            "permission": definition.permission.value,
            "write": definition.write,
            "requires_approval": definition.requires_approval,
        }
        tools.append(item)
        if definition.write:
            write_tools.append(name)
        if definition.requires_approval:
            approval_tools.append(name)

    forbidden_mcp_mutations = {
        "apply_authorized_repair",
        "apply_repair",
        "delete_file",
        "run_shell",
        "upload_manifest",
    }
    exposed = {item["name"] for item in tools}
    exposed_forbidden = sorted(exposed & forbidden_mcp_mutations)
    passed = not write_tools and not exposed_forbidden
    return {
        "passed": passed,
        "registered_tools": len(tools),
        "write_tools": write_tools,
        "approval_tools": approval_tools,
        "forbidden_mutation_tools_exposed": exposed_forbidden,
        "tools": tools,
    }


def run_offline_eval(root: str | Path | None = None, *, case_path: str | Path | None = None) -> EvalReport:
    repo_root = Path(root or Path.cwd()).resolve()
    data = _load_cases(repo_root, case_path)
    route_results, route_summary = _route_cases(data.get("route_cases") or [])
    trajectory_results, trajectory_summary = _trajectory_cases(data.get("trajectory_cases") or [])
    safety = _tool_safety()

    cases = route_results + trajectory_results
    all_passed = (
        route_summary["failed"] == 0
        and trajectory_summary["failed"] == 0
        and safety["passed"]
    )
    return EvalReport(
        schema_version=data.get("schema_version", "unknown"),
        all_passed=all_passed,
        route=route_summary,
        trajectory=trajectory_summary,
        tool_safety=safety,
        cases=cases,
    )


def render_markdown(report: EvalReport | dict[str, Any]) -> str:
    data = report.to_dict() if isinstance(report, EvalReport) else report
    route = data["route"]
    trajectory = data["trajectory"]
    safety = data["tool_safety"]
    lines = [
        "# OracleGuard Agent 离线评测报告",
        "",
        f"- 总体结果：{'PASS' if data['all_passed'] else 'FAIL'}",
        f"- 路由用例：{route['passed']}/{route['total']} 通过",
        f"- 轨迹策略：{trajectory['passed']}/{trajectory['total']} 通过",
        f"- 工具安全：{'PASS' if safety['passed'] else 'FAIL'}（{safety['registered_tools']} 个注册工具）",
        "",
        "| ID | 类型 | 结果 | 说明 |",
        "|---|---|---|---|",
    ]
    for case in data["cases"]:
        status = "PASS" if case["passed"] else "FAIL"
        detail = "; ".join(case.get("reasons") or []) or case.get("actual") or ""
        lines.append(f"| {case.get('id')} | {case.get('kind')} | {status} | {str(detail)[:240]} |")
    return "\n".join(lines) + "\n"
