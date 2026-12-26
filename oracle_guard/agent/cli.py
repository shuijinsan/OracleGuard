"""Command line entry for OracleGuard Agent."""

from __future__ import annotations

import argparse
import json
import os
import sys
import webbrowser
from pathlib import Path

from .agent_service import run_diagnosis
from .contracts import ExecutionBudget, ModelProvider, TaskStatus
from .demo_service import run_s01_demo
from .diagnosis_agent import ProviderConfigurationError
from .guard_tools import AgentToolError
from .repair_service import apply_authorized_repair
from .repair_stages import PROVIDERS as PATCH_PROVIDERS
from .repair_stages import approve_stage, propose_stage
from .sandbox import status_payload as sandbox_status
from .web import serve as serve_dashboard


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m oracle_guard.agent")
    sub = parser.add_subparsers(dest="command", required=True)

    diagnose = sub.add_parser("diagnose", help="run OracleGuard verification and diagnosis")
    diagnose.add_argument("--repo", default=".", help="OracleGuard repository root")
    diagnose.add_argument("--manifest", required=True, help="verification manifest JSON path")
    diagnose.add_argument("--out", default=None, help="agent runs root; defaults to <repo>/agent_runs")
    diagnose.add_argument("--request", default="", help="original maintenance request")
    diagnose.add_argument(
        "--provider",
        choices=[p.value for p in ModelProvider],
        default=ModelProvider.DETERMINISTIC.value,
        help="explanation provider; Core verdict is always deterministic",
    )
    diagnose.add_argument("--timeout", type=int, default=300, help="Core verify timeout seconds")
    diagnose.add_argument("--max-model-calls", type=int, default=4)
    diagnose.add_argument("--max-tool-calls", type=int, default=12)
    diagnose.add_argument(
        "--propagate-core-exit",
        action="store_true",
        help="exit with Core code 0/1/2 after a successful Agent diagnosis; default keeps Agent CLI success separate",
    )

    repair = sub.add_parser("repair", help="apply an authorized repaired test candidate and reverify")
    repair.add_argument("--repo", default=".", help="OracleGuard repository root")
    repair.add_argument("--task-dir", required=True, help="existing agent task directory")
    repair.add_argument("--repaired-file", required=True, help="complete repaired T1 candidate file")
    repair.add_argument("--authorized-by", required=True, help="human or approved local integration")
    repair.add_argument("--authorization-note", default="", help="business/change authorization reference")
    repair.add_argument("--round", type=int, default=None, help="repair round; defaults to next round")
    repair.add_argument("--timeout", type=int, default=300, help="Core verify timeout seconds")
    repair.add_argument(
        "--authorize-repair",
        action="store_true",
        help="explicitly authorize this repair round; required for audit record",
    )

    propose = sub.add_parser(
        "propose-repair",
        help="stage 1: generate + review a candidate and stop for human approval",
    )
    propose.add_argument("--repo", default=".", help="OracleGuard repository root")
    propose.add_argument("--task-id", required=True, help="existing agent task id")
    propose.add_argument("--provider", choices=list(PATCH_PROVIDERS), default="deepseek")
    propose.add_argument("--request", default="", help="maintenance request shown to the generator")
    propose.add_argument("--timeout", type=int, default=300)
    propose.add_argument("--out", default=None, help="optional proposal JSON path to write")

    approve = sub.add_parser(
        "approve-repair",
        help="stage 2: bind an approval token to that proposal and execute it",
    )
    approve.add_argument("--repo", default=".", help="OracleGuard repository root")
    approve.add_argument("--task-id", required=True, help="existing agent task id")
    approve.add_argument("--round", type=int, required=True, help="proposal round to approve")
    approve.add_argument("--authorized-by", required=True, help="human approving this candidate")
    approve.add_argument("--note", default="", help="why this candidate is approved")
    approve.add_argument("--ttl", type=int, default=900, help="approval validity in seconds")
    approve.add_argument("--timeout", type=int, default=300)
    approve.add_argument(
        "--authorize-repair",
        action="store_true",
        help="explicitly authorize execution; required",
    )

    demo = sub.add_parser("demo", help="run the built-in S01 diagnosis, authorized repair and reverification")
    demo.add_argument("--repo", default=".", help="OracleGuard repository root")
    demo.add_argument("--provider", choices=[p.value for p in ModelProvider], default="deterministic")
    demo.add_argument("--authorized-by", default="demo-local-user")
    demo.add_argument("--authorization-note", default="OracleGuard Agent 一键演示授权")
    demo.add_argument("--timeout", type=int, default=300)
    demo.add_argument("--authorize-repair", action="store_true", help="authorize the built-in M012 repair")

    sandbox = sub.add_parser("sandbox-check", help="report container isolation availability")
    sandbox.add_argument("--repo", default=".", help="OracleGuard repository root")
    sandbox.add_argument("--json", action="store_true", help="print the raw JSON status")

    serve = sub.add_parser("serve", help="start the local browser dashboard")
    serve.add_argument("--repo", default=".", help="OracleGuard repository root")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--no-open", action="store_true", help="do not open a browser automatically")
    return parser


def load_repo_dotenv(repo_root: Path) -> None:
    """Load simple KEY=VALUE pairs from repo-local .env without overriding env."""

    env_path = repo_root / ".env"
    if not env_path.is_file():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def _run_diagnose(args: argparse.Namespace, repo_root: Path) -> int:
    state = run_diagnosis(
        repo_root=repo_root,
        manifest_path=args.manifest,
        output_root=args.out,
        request=args.request,
        provider=args.provider,
        budget=ExecutionBudget(
            verify_timeout_s=args.timeout,
            max_model_calls=args.max_model_calls,
            max_tool_calls=args.max_tool_calls,
        ),
    )

    output = {
        "task_id": state.task_id,
        "status": state.status.value,
        "core_exit_code": state.core_exit_code,
        "core_decision": state.core_decision,
        "task_dir": state.task_dir,
        "diagnosis_path": state.diagnosis_path,
        "repair_task_path": state.repair_task_path,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))

    if state.status == TaskStatus.FAILED:
        return 1
    if args.propagate_core_exit and state.core_exit_code in (0, 1, 2):
        return state.core_exit_code
    return 0


def _run_repair(args: argparse.Namespace, repo_root: Path) -> int:
    result = apply_authorized_repair(
        repo_root=repo_root,
        task_dir=args.task_dir,
        repaired_file=args.repaired_file,
        authorized_by=args.authorized_by,
        authorization_note=args.authorization_note,
        authorize=args.authorize_repair,
        round_no=args.round,
        timeout_s=args.timeout,
    )
    print(
        json.dumps(
            {
                "task_id": result.task_id,
                "round": result.round,
                "status": result.status.value,
                "core_exit_code": result.core_exit_code,
                "core_decision": result.core_decision,
                "lost": result.lost,
                "repair_dir": str(Path(result.candidate_path).parent),
                "repair_manifest_path": result.repair_manifest_path,
                "verify_dir": result.verify_dir,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if result.status in (TaskStatus.FAILED, TaskStatus.NEEDS_HUMAN, TaskStatus.REPAIR_BUDGET_EXHAUSTED):
        return 1
    return 0


def _run_propose(args: argparse.Namespace, repo_root: Path) -> int:
    payload = propose_stage(
        repo_root=repo_root,
        task_id=args.task_id,
        provider=args.provider,
        maintenance_request=args.request,
        timeout_s=args.timeout,
    )
    if args.out:
        target = Path(args.out)
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        payload = {**payload, "written_to": str(target)}
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return 0 if payload.get("approval_required") else 1


def _run_approve(args: argparse.Namespace, repo_root: Path) -> int:
    if not args.authorize_repair:
        print(
            json.dumps(
                {"status": "DENIED", "error": "--authorize-repair is required to execute a candidate"},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1
    payload = approve_stage(
        repo_root=repo_root,
        task_id=args.task_id,
        repair_round=args.round,
        authorized_by=args.authorized_by,
        note=args.note,
        ttl_seconds=args.ttl,
        timeout_s=args.timeout,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return 0 if payload.get("final_status") == "REPAIR_VERIFIED" else 1


def _run_demo(args: argparse.Namespace, repo_root: Path) -> int:
    result = run_s01_demo(
        repo_root=repo_root,
        provider=args.provider,
        authorized_by=args.authorized_by,
        authorization_note=args.authorization_note,
        authorize_repair=args.authorize_repair,
        timeout_s=args.timeout,
    )
    diagnosis = result["diagnosis"]
    repair = result.get("repair")
    print(
        json.dumps(
            {
                "demo_outcome": result["demo_outcome"],
                "message": result["message"],
                "task_id": diagnosis["task_id"],
                "task_dir": diagnosis["task_dir"],
                "diagnosis_status": diagnosis["status"],
                "repair_status": repair["status"] if repair else None,
                "lost": repair["lost"] if repair else None,
                "repair_dir": str(Path(repair["candidate_path"]).parent) if repair else None,
            },
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )
    if result["demo_outcome"] in (
        TaskStatus.FAILED.value,
        TaskStatus.NEEDS_HUMAN.value,
        TaskStatus.REPAIR_BUDGET_EXHAUSTED.value,
    ):
        return 1
    return 0


def _run_sandbox(args: argparse.Namespace, repo_root: Path) -> int:
    payload = sandbox_status()
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif payload["status"] == "READY":
        print(f"容器隔离可用：{payload['runtime']} {payload.get('server_version', '')}".strip())
        print("注意：可用不等于已验证；需实际跑一次沙箱任务才能声称隔离生效。")
    else:
        print(f"容器隔离不可用：{payload['reason']}")
        print("执行器不会降级为无隔离运行；候选执行仍走本地子进程，边界见文档。")
    return 0 if payload["status"] == "READY" else 1


def _run_serve(args: argparse.Namespace, repo_root: Path) -> int:
    httpd = serve_dashboard(repo_root, host=args.host, port=args.port)
    url = f"http://{args.host}:{args.port}"
    print(f"OracleGuard Agent 控制台已启动：{url}")
    print("按 Ctrl+C 停止服务。")
    if not args.no_open:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo_root = Path(args.repo).resolve()
    load_repo_dotenv(repo_root)

    try:
        if args.command == "diagnose":
            return _run_diagnose(args, repo_root)
        if args.command == "repair":
            return _run_repair(args, repo_root)
        if args.command == "propose-repair":
            return _run_propose(args, repo_root)
        if args.command == "approve-repair":
            return _run_approve(args, repo_root)
        if args.command == "demo":
            return _run_demo(args, repo_root)
        if args.command == "serve":
            return _run_serve(args, repo_root)
        if args.command == "sandbox-check":
            return _run_sandbox(args, repo_root)
        return 2
    except ProviderConfigurationError as exc:
        print(json.dumps({"status": "CONFIG_ERROR", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except (AgentToolError, OSError, ValueError) as exc:
        print(json.dumps({"status": "FAILED", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
