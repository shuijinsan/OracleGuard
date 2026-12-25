"""Command line entry for OracleGuard Agent M1."""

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


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command != "diagnose":
        return 2

    repo_root = Path(args.repo).resolve()
    load_repo_dotenv(repo_root)

    try:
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
    except ProviderConfigurationError as exc:
        print(json.dumps({"status": "CONFIG_ERROR", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except (AgentToolError, OSError, ValueError) as exc:
        print(json.dumps({"status": "FAILED", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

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


if __name__ == "__main__":
    raise SystemExit(main())
