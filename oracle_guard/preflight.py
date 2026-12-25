"""Fast execution preflight for a versioned verification manifest.

The static integrity check proves that bound files/hashes agree.  This module
adds the next fail-closed check: T0 and T1 must collect and pass against the
UNMUTATED baseline.  It deliberately uses the same ``run_suite`` executor as
full verification and never runs the mutant matrix.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from .integrity import verify_verification_manifest
from .runner import RunSpec, run_suite


def _resolve_manifest_path(root: Path, rel: str) -> Path:
    path = (root / rel).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"path escapes repository root: {rel}")
    return path


def _result_detail(result: Any) -> dict[str, Any]:
    ok = (
        result.status == "SURVIVED"
        and result.tests > 0
        and result.failures == 0
        and result.errors == 0
        and result.skipped == 0
        and result.exit_code == 0
    )
    return {
        "ok": ok,
        "status": result.status,
        "exit_code": result.exit_code,
        "tests": result.tests,
        "failures": result.failures,
        "errors": result.errors,
        "skipped": result.skipped,
        "elapsed_ms": result.elapsed_ms,
        "junit_error": getattr(result, "junit_error", ""),
        "failure_evidence": list(result.failure_evidence[:8]),
        "stderr_tail": (result.stderr or "")[-4000:],
    }


def runtime_preflight(
    manifest_path: str | Path,
    root: str | Path | None = None,
    *,
    timeout_s: int = 60,
) -> dict[str, Any]:
    """Validate bindings and run T0/T1 against the unmutated baseline."""

    manifest = Path(manifest_path).resolve()
    repo = Path(root).resolve() if root else manifest.parents[1]

    integrity = verify_verification_manifest(manifest, repo)
    if not integrity.ok:
        return {
            "ok": False,
            "stage": "integrity",
            "checked": integrity.checked,
            "failures": integrity.failures,
            "checks": {},
        }

    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        function = data["function"]
        baseline = _resolve_manifest_path(repo, data["baseline"]["path"])
        t0 = _resolve_manifest_path(repo, data["tests"]["t0"]["path"])
        t1 = _resolve_manifest_path(repo, data["tests"]["t1"]["path"])
        aux = [_resolve_manifest_path(repo, item["path"]) for item in data.get("aux_modules", [])]
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {
            "ok": False,
            "stage": "manifest",
            "checked": integrity.checked,
            "failures": [f"manifest paths invalid: {type(exc).__name__}: {exc}"],
            "checks": {},
        }

    checks: dict[str, dict[str, Any]] = {}
    for label, test_file in (("t0", t0), ("t1", t1)):
        with tempfile.TemporaryDirectory(prefix=f"og_preflight_{label}_") as td:
            result = run_suite(
                RunSpec(
                    baseline=baseline,
                    function=function,
                    test_file=test_file,
                    workdir=Path(td),
                    aux_modules=aux,
                    module_name="baseline_under_test.py",
                    timeout_s=timeout_s,
                )
            )
        checks[label] = _result_detail(result)

    ok = all(item["ok"] for item in checks.values())
    failures: list[str] = []
    if not ok:
        for label, item in checks.items():
            if not item["ok"]:
                reason = item.get("junit_error") or item.get("stderr_tail") or item.get("status")
                failures.append(f"{label} baseline run not clean: {reason}")

    return {
        "ok": ok,
        "stage": "runtime",
        "checked": integrity.checked,
        "function": function,
        "failures": failures,
        "checks": checks,
    }
