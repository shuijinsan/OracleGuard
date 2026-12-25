"""Command line entry for OracleGuard Agent."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .agent_service import run_diagnosis
from .contracts import ExecutionBudget, ModelProvider, TaskStatus
from .diagnosis_agent import ProviderConfigurationError
from .guard_tools import AgentToolError
from .repair_service import apply_authorized_repair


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
    repair.add_argument("--authorized-by", required=True, help="human, Codex integration or approval source")
    repair.add_argument("--authorization-note", default="", help="business/change authorization reference")
    repair.add_argument("--round", type=int, default=None, help="repair round; defaults to next round")
    repair.add_argument("--timeout", type=int, default=300, help="Core verify timeout seconds")
    repair.add_argument(
        "--authorize-repair",
        action="store_true",
        help="explicitly authorize this repair round; required for audit record",
    )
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


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo_root = Path(args.repo).resolve()
    load_repo_dotenv(repo_root)

    try:
        if args.command == "diagnose":
            return _run_diagnose(args, repo_root)
        if args.command == "repair":
            return _run_repair(args, repo_root)
        return 2
    except ProviderConfigurationError as exc:
        print(json.dumps({"status": "CONFIG_ERROR", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except (AgentToolError, OSError, ValueError) as exc:
        print(json.dumps({"status": "FAILED", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
