"""Deterministic validation for one proposed test-file patch.

The validator does not decide whether tests pass.  It enforces the pre-execution
security/scope contract: exact target, original hash, Python syntax, test-only
diff shape, evidence references and obvious dangerous test operations.
"""

from __future__ import annotations

import ast
import difflib
import re
from pathlib import Path

from ...integrity import file_sha
from ..guard_tools import resolve_within
from .models import PatchCandidate, PatchFinding, PatchValidationReport

DANGEROUS_CALL_PATTERNS = [
    ("dynamic_code_execution", re.compile(r"(?<![\w.])(?:eval|exec|__import__)\s*\(")),
    ("os_command_execution", re.compile(r"os\.(?:system|popen)\s*\(")),
    ("subprocess_execution", re.compile(r"subprocess\.(?:run|Popen|call|check_call|check_output)\s*\(")),
    ("network_access", re.compile(r"(?:socket\.socket|requests\.(?:get|post|put|delete|request)|httpx\.(?:get|post|request))\s*\(")),
    ("test_suppression", re.compile(r"pytest\.(?:skip|xfail)\s*\(")),
]
FORBIDDEN_IMPORT_ROOTS = {"subprocess", "socket", "requests", "httpx", "urllib"}
MAX_CHANGED_LINES = 1000


def _relative_posix(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _diff_text(rel_path: str, original: str, candidate: str) -> tuple[str, int, int]:
    diff_lines = list(
        difflib.unified_diff(
            original.splitlines(),
            candidate.splitlines(),
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
            lineterm="",
        )
    )
    added = sum(1 for line in diff_lines if line.startswith("+") and not line.startswith("+++"))
    deleted = sum(1 for line in diff_lines if line.startswith("-") and not line.startswith("---"))
    text = "\n".join(diff_lines)
    if text:
        text += "\n"
    return text, added, deleted


def _syntax_findings(candidate_text: str) -> list[PatchFinding]:
    findings: list[PatchFinding] = []
    try:
        tree = ast.parse(candidate_text)
    except SyntaxError as exc:
        findings.append(
            PatchFinding(
                severity="error",
                code="SYNTAX_ERROR",
                message=f"{exc.msg} at line {exc.lineno}, column {exc.offset}",
            )
        )
        return findings

    assertion_count = sum(isinstance(node, ast.Assert) for node in ast.walk(tree))
    if assertion_count == 0:
        findings.append(
            PatchFinding(
                severity="error",
                code="NO_ASSERTION",
                message="repaired test candidate must contain at least one assert",
            )
        )

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                if root in FORBIDDEN_IMPORT_ROOTS:
                    findings.append(
                        PatchFinding(
                            severity="error",
                            code="FORBIDDEN_IMPORT",
                            message=f"test patch imports blocked module: {alias.name}",
                        )
                    )
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".", 1)[0]
            if root in FORBIDDEN_IMPORT_ROOTS:
                findings.append(
                    PatchFinding(
                        severity="error",
                        code="FORBIDDEN_IMPORT",
                        message=f"test patch imports blocked module: {node.module}",
                    )
                )
        elif isinstance(node, ast.Call):
            try:
                expression = ast.unparse(node)
            except Exception:  # noqa: BLE001 - defensive AST rendering
                expression = ""
            for code, pattern in DANGEROUS_CALL_PATTERNS:
                if pattern.search(expression):
                    findings.append(
                        PatchFinding(
                            severity="error",
                            code=code.upper(),
                            message=f"blocked test operation in call: {expression[:160]}",
                        )
                    )
                    break

    return findings


def validate_patch_text(
    *,
    repo_root: str | Path,
    target_path: str | Path,
    original_sha256: str,
    candidate_text: str,
    allowed_paths: list[str] | None = None,
    required_evidence_ids: list[str] | None = None,
    evidence_refs: list[str] | None = None,
) -> PatchValidationReport:
    repo = Path(repo_root).resolve()
    requested_target = Path(target_path)
    target = resolve_within(repo, requested_target)
    rel_path = _relative_posix(repo, target)
    candidate_sha = None
    if candidate_text:
        candidate_sha = file_sha_bytes(candidate_text)

    report = PatchValidationReport(
        ok=False,
        target_path=rel_path,
        original_sha256=original_sha256,
        candidate_sha256=candidate_sha,
        changed_files=[rel_path],
    )

    if target.suffix != ".py":
        report.findings.append(
            PatchFinding(severity="error", code="NOT_PYTHON_TEST", message="target must be a .py file", path=rel_path)
        )

    if allowed_paths is not None:
        normalized_allowed = {str(path).replace("\\", "/").lstrip("./") for path in allowed_paths}
        if rel_path not in normalized_allowed:
            report.findings.append(
                PatchFinding(
                    severity="error",
                    code="PATH_OUT_OF_SCOPE",
                    message=f"{rel_path} is not in allowed test paths: {sorted(normalized_allowed)}",
                    path=rel_path,
                )
            )

    if not target.is_file():
        report.findings.append(
            PatchFinding(severity="error", code="TARGET_MISSING", message="original target file does not exist", path=rel_path)
        )
        return report

    actual_sha = file_sha(target)
    if actual_sha != original_sha256:
        report.findings.append(
            PatchFinding(
                severity="error",
                code="ORIGINAL_HASH_MISMATCH",
                message=(
                    "target changed before patch generation; "
                    f"expected {original_sha256}, actual {actual_sha}"
                ),
                path=rel_path,
            )
        )

    original_text = target.read_text(encoding="utf-8")
    normalized_original = original_text.replace("\r\n", "\n")
    normalized_candidate = (candidate_text or "").replace("\r\n", "\n")

    if not normalized_candidate.strip():
        report.findings.append(
            PatchFinding(severity="error", code="EMPTY_CANDIDATE", message="candidate text is empty", path=rel_path)
        )
    elif normalized_original == normalized_candidate:
        report.findings.append(
            PatchFinding(severity="error", code="NO_CHANGE", message="candidate is identical to original", path=rel_path)
        )
    else:
        report.diff, report.added_lines, report.deleted_lines = _diff_text(
            rel_path, normalized_original, normalized_candidate
        )
        changed_lines = report.added_lines + report.deleted_lines
        if changed_lines > MAX_CHANGED_LINES:
            report.findings.append(
                PatchFinding(
                    severity="error",
                    code="PATCH_TOO_LARGE",
                    message=f"patch changes {changed_lines} lines; limit is {MAX_CHANGED_LINES}",
                    path=rel_path,
                )
            )

    if candidate_text.strip():
        report.findings.extend(_syntax_findings(candidate_text))

    evidence_refs = evidence_refs or []
    if required_evidence_ids:
        missing = sorted(set(required_evidence_ids) - set(evidence_refs))
        if missing:
            report.findings.append(
                PatchFinding(
                    severity="error",
                    code="MISSING_EVIDENCE_REFS",
                    message=f"patch does not reference required lost evidence: {missing}",
                    path=rel_path,
                )
            )

    report.ok = not report.errors
    return report


def file_sha_bytes(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prepare_patch_candidate(
    *,
    task_id: str,
    repo_root: str | Path,
    target_path: str | Path,
    original_sha256: str,
    candidate_text: str,
    repair_goal: str,
    expected_behavior: str,
    evidence_refs: list[str],
    round_no: int = 1,
    allowed_paths: list[str] | None = None,
    required_evidence_ids: list[str] | None = None,
    impact_scope: list[str] | None = None,
    risk_notes: str = "",
    source: str = "unknown",
    metadata: dict | None = None,
) -> tuple[PatchCandidate | None, PatchValidationReport]:
    report = validate_patch_text(
        repo_root=repo_root,
        target_path=target_path,
        original_sha256=original_sha256,
        candidate_text=candidate_text,
        allowed_paths=allowed_paths,
        required_evidence_ids=required_evidence_ids,
        evidence_refs=evidence_refs,
    )
    if not report.ok or report.candidate_sha256 is None:
        return None, report

    candidate = PatchCandidate(
        task_id=task_id,
        round=round_no,
        target_path=report.target_path,
        original_sha256=original_sha256,
        candidate_sha256=report.candidate_sha256,
        candidate_text=candidate_text,
        diff=report.diff,
        repair_goal=repair_goal,
        expected_behavior=expected_behavior,
        evidence_refs=evidence_refs,
        impact_scope=impact_scope or [report.target_path],
        risk_notes=risk_notes,
        source=source,
        metadata=metadata or {},
    )
    return candidate, report
