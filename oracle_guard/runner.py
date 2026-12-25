"""Independent test executor for P x {T0,T1} x mutant.

v3 P0 unification: one parameterized core used by fixed experiments, verify
and adaptive validation. Each run uses a fresh temporary directory, the current
Python interpreter, a minimal environment, disabled pytest plugin autoload,
AST-based import adaptation, strict KILL classification and preserved raw
stdout/stderr/JUnit/exit-code/runtime/module-hash evidence.

This is NOT a security sandbox. It only runs reviewed pure functions and tests.
"""
from __future__ import annotations

import ast
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .mutants import extract_function

ROOT = Path(__file__).resolve().parents[1]
BASE_DIR = ROOT / "fixtures" / "baselines"
T0_DIR = ROOT / "fixtures" / "t0"
CASES_DIR = ROOT / "fixtures" / "cases"

PY = Path(sys.executable)  # current interpreter, no hardcoded venv path

BASE_FILES = {
    "ordinal": "ordinal_base.py",
    "intcomma": "intcomma_base.py",
    "natural_list": "natural_list_base.py",
}
T0_FILES = {
    "ordinal": "test_ordinal_t0.py",
    "intcomma": "test_intcomma_t0.py",
    "natural_list": "test_natural_list_t0.py",
}

# v3.2 (independent audit 5.4): KILLED requires EXPLICIT assertion-failure
# evidence plus pytest's normal test-failure exit code (1). A bare keyword such
# as "unexpected" / "expected" inside an unrelated exception message is no
# longer sufficient. Rules:
#   * every recorded failure must come from a <failure> node (never <error>);
#   * its type/message must carry an explicit AssertionError / Failed / assert
#     expression marker;
#   * exit_code must equal 1 (pytest "tests failed"), errors must be 0.
# Unidentified failures fall back to ERROR / INCONCLUSIVE.
ASSERTION_TYPES = {"AssertionError", "Failed"}
ASSERTION_EVIDENCE_MARKERS = ("assertionerror", "failed:", "assert ")
FAILURE_NODE = "failure"


def _has_explicit_assertion_evidence(failure_evidence: list[str]) -> bool:
    """True iff every recorded failure is an explicit assertion failure.

    Entries are '<node>:<type>:<message>'. pytest reports a raised exception
    as an <error> node and an assert / pytest.fail as a <failure> node.
    """
    if not failure_evidence:
        return False
    for ev in failure_evidence:
        parts = ev.split(":", 2)
        node = parts[0].strip().lower() if parts else ""
        typ = parts[1].strip().lower() if len(parts) > 1 else ""
        msg = parts[2].strip().lower() if len(parts) > 2 else ""
        if node != FAILURE_NODE:
            return False
        if typ:
            is_assertion = typ in {"assertionerror", "builtins.assertionerror", "failed"}
        else:
            is_assertion = (msg == "assertionerror" or
                            msg.startswith(("assertionerror:", "assert ", "failed:")))
        if not is_assertion:
            return False
    return True


@dataclass
class RunSpec:
    baseline: Path
    function: str
    test_file: Path
    workdir: Path
    mutant_code: str | None = None
    aux_modules: list[Path] = field(default_factory=list)
    module_name: str = "baseline_under_test.py"
    timeout_s: int = 60


@dataclass
class RunResult:
    status: str
    exit_code: int
    tests: int
    failures: int
    errors: int
    skipped: int
    elapsed_ms: int
    log: str
    module_hash: str
    module_file: str
    stdout: str = ""
    stderr: str = ""
    node_ids: list[str] = field(default_factory=list)
    failure_evidence: list[str] = field(default_factory=list)
    junit_path: str = ""
    junit_bytes: bytes = b""
    junit_error: str = ""
    workdir: str = ""


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def apply_mutant_to_source(source: str, func_name: str, replacement_code: str) -> str:
    """Replace the single function definition with mutant code."""
    _prefix, _original = extract_function(source, func_name)
    lines = source.splitlines(keepends=True)
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == func_name:
            rest = "".join(lines[node.end_lineno:])
            return _prefix + replacement_code.rstrip() + "\n\n" + rest
    raise ValueError("function not found")


def _decode(x) -> str:
    if x is None:
        return ""
    return x.decode("utf-8", "replace") if isinstance(x, bytes) else str(x)


class _ImportRewriter(ast.NodeTransformer):
    def __init__(self, source_module: str, target_module: str):
        self.source_module = source_module
        self.target_module = target_module
        self.changed = 0

    def visit_ImportFrom(self, node: ast.ImportFrom):  # noqa: N802
        mod = node.module or ""
        if mod == self.source_module or mod.endswith("." + self.source_module):
            node.module = self.target_module
            node.level = 0
            self.changed += 1
        return node


def rewrite_test_imports(test_source: str, source_module: str,
                         target_module: str) -> tuple[str, int]:
    """AST-based import adaptation; no broad textual regex rewrite."""
    tree = ast.parse(test_source)
    rw = _ImportRewriter(source_module, target_module)
    tree = rw.visit(tree)
    ast.fix_missing_locations(tree)
    return ast.unparse(tree) + "\n", rw.changed


def _minimal_env(wd: Path) -> dict[str, str]:
    keys = ["PATH", "SYSTEMROOT", "COMSPEC", "TEMP", "TMP", "USERPROFILE", "HOME"]
    env = {k: os.environ[k] for k in keys if k in os.environ}
    env.update({
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONPATH": str(wd),
        "PYTHONIOENCODING": "utf-8",
        "LC_ALL": "C.UTF-8",
        "LANG": "C.UTF-8",
    })
    return env


def run_suite(spec: RunSpec) -> RunResult:
    """Run one (baseline, test-suite, mutant) combination in an isolated dir."""
    wd = Path(spec.workdir).resolve()
    wd.mkdir(parents=True, exist_ok=True)

    # Never read stale artifacts, even when a workdir is reused.
    for stale in list(wd.glob("junit*.xml")) + list(wd.glob("*_junit.xml")):
        stale.unlink(missing_ok=True)
    for p in list(wd.rglob("__pycache__")):
        shutil.rmtree(p, ignore_errors=True)
    for p in wd.glob("test_*.py"):
        p.unlink(missing_ok=True)
    for p in wd.glob("*.py"):
        if p.name != "conftest.py":
            p.unlink(missing_ok=True)

    base_src = spec.baseline.read_text(encoding="utf-8")
    if spec.mutant_code is not None:
        base_src = apply_mutant_to_source(base_src, spec.function, spec.mutant_code)
    module_path = wd / spec.module_name
    module_path.write_text(base_src, encoding="utf-8")

    for aux in spec.aux_modules:
        aux = Path(aux)
        if aux.exists() and aux.resolve() != module_path.resolve():
            (wd / aux.name).write_bytes(aux.read_bytes())

    source_module = spec.baseline.stem
    target_module = Path(spec.module_name).stem
    try:
        test_src = spec.test_file.read_text(encoding="utf-8")
        adapted, _changes = rewrite_test_imports(test_src, source_module, target_module)
        test_path = wd / "suite_under_test.py"
        test_path.write_text(adapted, encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 - test syntax/rewrite failure is evidence
        return RunResult("ERROR", -2, 0, 0, 0, 0, 0,
                         f"test rewrite failed: {type(exc).__name__}: {exc}",
                         sha_file(module_path), spec.module_name,
                         stderr=str(exc), workdir=str(wd))

    # Attach the observed call-phase exception class to pytest's JUnit testcase.
    shutil.copyfile(Path(__file__).with_name("pytest_evidence.py"), wd / "og_evidence.py")
    junit = wd / "junit.xml"
    cmd = [str(PY), "-m", "pytest", "-q", str(test_path),
           f"--junitxml={junit}", "-p", "no:cacheprovider", "-p", "og_evidence"]
    start = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(cmd, cwd=str(wd), capture_output=True, text=True,
                              timeout=spec.timeout_s, env=_minimal_env(wd))
        elapsed = int((time.monotonic() - start) * 1000)
        stdout, stderr = _decode(proc.stdout), _decode(proc.stderr)
        exit_code = proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        elapsed = int((time.monotonic() - start) * 1000)
        stdout, stderr = _decode(exc.stdout), _decode(exc.stderr) + "\nTIMEOUT"
        exit_code = -1

    tests = failures = errors = skipped = 0
    node_ids: list[str] = []
    failure_evidence: list[str] = []
    junit_ok = False
    junit_error = ""
    jbytes = b""
    if junit.exists():
        jbytes = junit.read_bytes()
        import xml.etree.ElementTree as ET
        try:
            root = ET.fromstring(jbytes)
            ts = root.find("testsuite") if root.tag == "testsuites" else root
            if ts is not None:
                tests = int(ts.get("tests", 0))
                failures = int(ts.get("failures", 0))
                errors = int(ts.get("errors", 0))
                skipped = int(ts.get("skipped", 0))
                for tc in ts.findall("testcase"):
                    node_ids.append(f"{tc.get('classname', '')}::{tc.get('name', '')}")
                    call_type = tc.find("./properties/property[@name='og_call_type']")
                    for node_name in ("failure", "error"):
                        for f in tc.findall(node_name):
                            failure_evidence.append(
                                f"{node_name}:{call_type.get('value') if call_type is not None else f.get('type', '')}:{(f.get('message') or '')[:200]}")
                junit_ok = tests > 0
        except Exception as exc:  # noqa: BLE001 - malformed XML must not become a KILL
            junit_ok = False
            junit_error = f"{type(exc).__name__}: {exc}"

    out_lower = (stdout + "\n" + stderr).lower()
    framework_error = any(marker in out_lower for marker in (
        "no module named", "importerror", "error collecting", "collection error",
        "syntaxerror", "usage error", "plugin", "internal error"))

    assertion_failure = _has_explicit_assertion_evidence(failure_evidence)
    # pytest's normal "tests collected, some failed" exit code is 1. Any other
    # exit code (usage error, internal error, interrupted) is not a clean KILL.
    normal_test_failure_exit = exit_code == 1

    if timed_out:
        status = "TIMEOUT"
    elif framework_error or errors > 0:
        status = "ERROR"
    elif not junit_ok or tests == 0:
        status = "INCONCLUSIVE"
    elif skipped == tests:
        status = "INCONCLUSIVE"
    elif failures > 0 and assertion_failure and normal_test_failure_exit:
        status = "KILLED"
    elif failures > 0:
        status = "ERROR"  # non-assertion / unexplained / abnormal-exit failure
    elif exit_code == 0:
        status = "SURVIVED"
    else:
        status = "ERROR"

    return RunResult(
        status, exit_code, tests, failures, errors, skipped, elapsed,
        (stdout + "\n" + stderr)[-8000:], sha_file(module_path), spec.module_name,
        stdout=stdout, stderr=stderr, node_ids=node_ids,
        failure_evidence=failure_evidence,
        junit_path=str(junit), junit_bytes=jbytes, junit_error=junit_error,
        workdir=str(wd),
    )


def run_one(workdir: Path, func: str, test_file: Path, mutant: dict | None,
            timeout_s: int = 60) -> RunResult:
    """Backward-compatible fixed-experiment adapter."""
    baseline = BASE_DIR / BASE_FILES[func]
    aux = [BASE_DIR / "_i18n_shim.py"] if (BASE_DIR / "_i18n_shim.py").exists() else []
    spec = RunSpec(
        baseline=baseline, function=func, test_file=test_file, workdir=workdir,
        mutant_code=mutant.get("replacement_code") if mutant else None,
        aux_modules=aux, module_name=baseline.name, timeout_s=timeout_s,
    )
    return run_suite(spec)


def baseline_check(func: str, test_file: Path | None = None,
                   baseline: Path | None = None) -> RunResult:
    """Run tests against the UNMUTATED baseline. Used for pre-flight checks."""
    tf = test_file if test_file is not None else (T0_DIR / T0_FILES[func])
    base = baseline if baseline is not None else (BASE_DIR / BASE_FILES[func])
    with tempfile.TemporaryDirectory(prefix="og_base_") as td:
        return run_suite(RunSpec(
            baseline=base, function=func, test_file=tf, workdir=Path(td),
            module_name=base.name, timeout_s=60,
            aux_modules=[BASE_DIR / "_i18n_shim.py"] if (BASE_DIR / "_i18n_shim.py").exists() else [],
        ))


if __name__ == "__main__":
    for f in BASE_FILES:
        r = baseline_check(f)
        print(f, r.status, "tests", r.tests, "exit", r.exit_code, "hash", r.module_hash[:12])
