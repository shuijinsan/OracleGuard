"""Structured adapters around the existing OracleGuard CLI and evidence files.

M1 invokes the core through its supported CLI boundary. This preserves existing
exit codes, file outputs and subprocess isolation without modifying core logic.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from .contracts import MutantEvidence

MUTANT_ID_RE = re.compile(r"^M\d{3,}$")
MAX_EVIDENCE_CHARS = 4000


class AgentToolError(RuntimeError):
    pass


class PathSecurityError(AgentToolError):
    pass


class VerifyTimeoutError(AgentToolError):
    pass


def resolve_within(root: str | Path, candidate: str | Path) -> Path:
    root_path = Path(root).resolve()
    path = Path(candidate)
    if not path.is_absolute():
        path = root_path / path
    resolved = path.resolve()
    if not resolved.is_relative_to(root_path):
        raise PathSecurityError(f"path escapes repository root: {candidate}")
    return resolved


def _truncate(value: str) -> str:
    if len(value) <= MAX_EVIDENCE_CHARS:
        return value
    return value[:MAX_EVIDENCE_CHARS] + "\n...[truncated by agent adapter]"


def run_oracle_verify(
    repo_root: str | Path,
    manifest_path: str | Path,
    run_dir: str | Path,
    timeout_s: int = 300,
) -> dict[str, Any]:
    """Run ``python -m oracle_guard verify`` and return the execution envelope.

    Exit code 1 is a successful REGRESSION verdict and is not raised here.
    Missing result JSON or timeout is an execution failure.
    """

    repo = Path(repo_root).resolve()
    manifest = resolve_within(repo, manifest_path)
    out_dir = resolve_within(repo, run_dir)

    if not manifest.is_file():
        raise AgentToolError(f"manifest not found: {manifest}")
    if out_dir.exists():
        raise AgentToolError(f"verify output directory already exists: {out_dir}")
    out_dir.parent.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["PYTHONPATH"] = str(repo) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"

    cmd = [
        sys.executable,
        "-m",
        "oracle_guard",
        "verify",
        "--manifest",
        str(manifest),
        "--out",
        str(out_dir),
    ]

    stdout_log = out_dir.parent / "verify.stdout.log"
    stderr_log = out_dir.parent / "verify.stderr.log"
    timeout_log = out_dir.parent / "verify.timeout.log"

    try:
        proc = subprocess.run(
            cmd,
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", "replace")
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", "replace")
        timeout_log.write_text(
            f"timeout after {timeout_s}s\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}",
            encoding="utf-8",
        )
        raise VerifyTimeoutError(
            f"oracle_guard verify timed out after {timeout_s}s; log: {timeout_log}"
        ) from exc

    stdout_log.write_text(proc.stdout, encoding="utf-8")
    stderr_log.write_text(proc.stderr, encoding="utf-8")

    result_path = out_dir / "verify_result.json"
    run_manifest_path = out_dir / "run_manifest.json"
    result: dict[str, Any] | None = None
    result_error: str | None = None
    result_source = "verify_result"

    if result_path.is_file():
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            result_error = f"verify_result.json unreadable: {type(exc).__name__}: {exc}"
    elif run_manifest_path.is_file():
        try:
            result = json.loads(run_manifest_path.read_text(encoding="utf-8"))
            result_source = "run_manifest"
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            result_error = f"run_manifest.json unreadable: {type(exc).__name__}: {exc}"
    else:
        result_error = "neither verify_result.json nor run_manifest.json was produced"

    return {
        "exit_code": proc.returncode,
        "run_dir": str(out_dir),
        "result_path": str(result_path) if result_path.is_file() else None,
        "run_manifest_path": str(run_manifest_path) if run_manifest_path.is_file() else None,
        "result_source": result_source if result is not None else None,
        "result": result,
        "result_error": result_error,
        "stdout_log_path": str(stdout_log),
        "stderr_log_path": str(stderr_log),
        "stdout_tail": _truncate(proc.stdout[-4000:]),
        "stderr_tail": _truncate(proc.stderr[-4000:]),
    }


def load_verify_result(run_dir: str | Path) -> dict[str, Any]:
    path = Path(run_dir) / "verify_result.json"
    if not path.is_file():
        raise AgentToolError(f"verify_result.json not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _read_side_evidence(run_dir: Path, mutant_id: str, side: str) -> dict[str, Any]:
    result_path = run_dir / "evidence" / f"{mutant_id}_{side}" / "result.json"
    if not result_path.is_file():
        return {"available": False, "result_path": str(result_path), "error": "result.json missing"}
    data = json.loads(result_path.read_text(encoding="utf-8"))
    return {
        "available": True,
        "result_path": str(result_path),
        "status": data.get("status"),
        "tests": data.get("tests"),
        "failures": data.get("failures"),
        "errors": data.get("errors"),
        "failure_evidence": [_truncate(str(x)) for x in data.get("failure_evidence", [])],
        "junit_error": data.get("junit_error") or None,
    }


def get_mutant_evidence(run_dir: str | Path, mutant_id: str) -> MutantEvidence:
    mutant_id = mutant_id.strip().upper()
    if not MUTANT_ID_RE.fullmatch(mutant_id):
        raise AgentToolError(f"invalid mutant id: {mutant_id!r}")

    root = Path(run_dir).resolve()
    t0 = _read_side_evidence(root, mutant_id, "t0")
    t1 = _read_side_evidence(root, mutant_id, "t1")
    available = bool(t0.get("available") and t1.get("available"))
    error = None if available else "; ".join(
        x.get("error", "") for x in (t0, t1) if not x.get("available")
    )

    return MutantEvidence(
        mutant_id=mutant_id,
        available=available,
        t0_status=t0.get("status"),
        t1_status=t1.get("status"),
        t0_tests=t0.get("tests"),
        t1_tests=t1.get("tests"),
        t0_failures=t0.get("failures"),
        t1_failures=t1.get("failures"),
        t0_failure_evidence=t0.get("failure_evidence", []),
        t1_failure_evidence=t1.get("failure_evidence", []),
        t0_result_path=t0.get("result_path"),
        t1_result_path=t1.get("result_path"),
        t0_junit_error=t0.get("junit_error"),
        t1_junit_error=t1.get("junit_error"),
        error=error,
    )


def collect_lost_evidence(result: dict[str, Any], run_dir: str | Path) -> list[MutantEvidence]:
    evidence: list[MutantEvidence] = []
    for mutant_id in result.get("lost", []):
        try:
            evidence.append(get_mutant_evidence(run_dir, mutant_id))
        except Exception as exc:  # evidence collection must not erase the core verdict
            evidence.append(MutantEvidence(mutant_id=str(mutant_id), available=False, error=str(exc)))
    return evidence


def _pct(value: Any) -> str:
    if isinstance(value, (int, float)):
        return f"{value * 100:.1f}%"
    return "N/A"


def render_repair_markdown(result: dict[str, Any], evidence: list[MutantEvidence]) -> str:
    lost = result.get("lost", [])
    lines = [
        "# OracleGuard 修复任务（M1 建议稿）",
        "",
        "> 本文件由 Agent 工具层根据 OracleGuard Core 证据生成，不代表已自动修改测试。",
        "> 修复必须在授权范围内进行，且不得修改冻结变异集、expected IDs、基准程序或判定规则。",
        "",
        f"- Core 决策：`{result.get('decision')}`",
        f"- 退出码：`{result.get('exit_code')}`",
        f"- 变异分数：T0 `{_pct(result.get('mutation_score', {}).get('t0'))}` → "
        f"T1 `{_pct(result.get('mutation_score', {}).get('t1'))}`",
        f"- Lost：`{', '.join(lost) if lost else '无'}`",
        f"- Gained：`{', '.join(result.get('gained', [])) or '无'}`（不能抵消 Lost）",
        "",
        "## 需要恢复的检测能力",
        "",
    ]

    if not evidence:
        lines.append("没有可展开的 Lost 证据。若决策为 INCONCLUSIVE，应先处理预检或基准兼容性问题。")
    for item in evidence:
        lines.extend(
            [
                f"### {item.mutant_id}",
                "",
                f"- T0：`{item.t0_status}`，测试数 {item.t0_tests}，失败 {item.t0_failures}",
                f"- T1：`{item.t1_status}`，测试数 {item.t1_tests}，失败 {item.t1_failures}",
                "",
            ]
        )
        if item.t0_failure_evidence:
            lines.append("T0 原始失败证据：")
            lines.append("```text")
            lines.extend(item.t0_failure_evidence[:4])
            lines.append("```")
        if item.t1_status == "SURVIVED":
            lines.extend(
                [
                    "修复方向：对照 T0/T1 测试差异，定位被删除、参数化削弱或断言放宽的用例；",
                    "在保留合法新增测试的同时恢复能杀死该变异体的断言，然后使用同一冻结范围复验。",
                    "",
                ]
            )
        if item.error:
            lines.extend([f"证据读取异常：`{item.error}`", ""])

    lines.extend(
        [
            "## 授权与复验要求",
            "",
            "1. 仅允许修改本任务列出的 T1 测试文件及明确授权的测试辅助文件。",
            "2. 不允许通过修改 M、P、expected IDs 或比较规则消除 Lost。",
            "3. 若业务契约确实删除了对应功能，必须转入人工契约变更审批，并保留本次 REGRESSION 原始结果。",
            "4. 修复后使用同一 manifest 对应的可信基准、T0、冻结变异集重新验收。",
        ]
    )
    return "\n".join(lines)
