"""Candidate validation for bounded counterexample search.

Candidates propose a restricted AST edit and a witness. The validator applies
the edit, checks scope, computes original/mutant outputs in an isolated child
process, and confirms witness behavior through the unified pytest executor.
Model output is never executed as arbitrary controller code.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from .generator import Candidate
from .mutants import check_scope_safety, exec_namespace, extract_function
from .runner import RunSpec, _minimal_env, run_suite

ROOT = Path(__file__).resolve().parents[1]
COMPARE_FLIP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE,
                ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq,
                ast.In: ast.NotIn, ast.NotIn: ast.In}
BINOPS = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult}


class _Edit(ast.NodeTransformer):
    def __init__(self, op: str, index: int, value=None):
        self.op, self.index, self.value = op, index, value
        self.seen = 0
        self.applied = False

    def _take(self) -> bool:
        if self.seen == self.index and not self.applied:
            self.seen += 1
            self.applied = True
            return True
        self.seen += 1
        return False

    def visit_Compare(self, node):  # noqa: N802
        self.generic_visit(node)
        if self.op == "flip_compare" and node.ops and type(node.ops[0]) in COMPARE_FLIP and self._take():
            node.ops[0] = COMPARE_FLIP[type(node.ops[0])]()
        return node

    def visit_BinOp(self, node):  # noqa: N802
        self.generic_visit(node)
        if self.op == "flip_binop" and type(node.op) in BINOPS and self._take():
            node.op = BINOPS[type(node.op)]()
        return node

    def visit_Constant(self, node):  # noqa: N802
        wanted = ((self.op == "replace_constant" and isinstance(node.value, int)
                   and not isinstance(node.value, bool))
                  or (self.op == "replace_string" and isinstance(node.value, str)))
        if wanted and self._take():
            node.value = self.value
        return node


def apply_edit(source: str, function: str, edit: dict) -> tuple[str, str]:
    op = edit.get("op")
    if op not in ("flip_compare", "flip_binop", "replace_constant", "replace_string"):
        raise ValueError(f"unsupported edit op: {op}")
    if not isinstance(edit.get("index", 0), int) or edit["index"] < 0:
        raise ValueError("edit index must be a non-negative integer")
    _prefix, original = extract_function(source, function)
    tree = ast.parse(original)
    transformer = _Edit(op, edit["index"], edit.get("value"))
    tree = transformer.visit(tree)
    ast.fix_missing_locations(tree)
    if not transformer.applied:
        raise ValueError(f"edit {op} at index {edit['index']} did not apply")
    return ast.unparse(tree) + "\n", f"{op}#{edit['index']}"


def _json_default(o):
    return str(o)


def compute_output(baseline: Path, function: str, args: list, kwargs: dict,
                   mutant_code: str | None = None, aux_modules: list[Path] | None = None) -> dict:
    """Execute a reviewed function fragment in a child process and return its output."""
    src = baseline.read_text(encoding="utf-8")
    if mutant_code is not None:
        from .runner import apply_mutant_to_source
        src = apply_mutant_to_source(src, function, mutant_code)
    script = f'''
import json, math, sys
ns = {{"__name__": "og_witness"}}
exec(compile({src!r}, "<reviewed_function>", "exec"), ns)
args = json.loads({json.dumps(args, default=_json_default)!r})
kwargs = json.loads({json.dumps(kwargs, default=_json_default)!r})
try:
    out = ns[{function!r}](*args, **kwargs)
    print("OG_RESULT=" + json.dumps({{"ok": True, "value": out}}, default=str))
except Exception as exc:
    print("OG_RESULT=" + json.dumps({{"ok": False, "error": type(exc).__name__}}))
'''
    with tempfile.TemporaryDirectory(prefix="og_wit_") as td:
        wd = Path(td)
        for aux in aux_modules or []:
            if aux.exists():
                (wd / aux.name).write_bytes(aux.read_bytes())
        proc = subprocess.run([str(__import__("sys").executable), "-c", script],
                              cwd=str(wd), capture_output=True, text=True, timeout=30,
                              env=_minimal_env(wd))
    line = next((l for l in proc.stdout.splitlines() if l.startswith("OG_RESULT=")), "")
    if not line:
        return {"ok": False, "error": "no_result", "stderr": proc.stderr[-500:]}
    return json.loads(line[len("OG_RESULT="):])


def _witness_test(function: str, args: list, kwargs: dict, expected) -> str:
    call_args = ", ".join(repr(a) for a in args)
    if kwargs:
        call_args += ", " + ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
    return (f"from baseline_under_test import {function}\n"
            f"def test_witness():\n"
            f"    assert {function}({call_args}) == {expected!r}\n")


def validate_candidate(candidate: Candidate, baseline: Path, function: str,
                       known_risk_ids: set[str], out_dir: Path | None = None) -> tuple[bool, str, dict]:
    record = {"candidate_hash": hashlib.sha256(json.dumps(
        candidate.__dict__, sort_keys=True, default=str).encode()).hexdigest(),
        "source": candidate.source, "round": candidate.round,
        "risk_id": candidate.risk_id, "replay": candidate.replay}
    try:
        if candidate.risk_id not in known_risk_ids and candidate.risk_id != "GENERIC":
            raise ValueError("unknown risk_id")
        witness = candidate.witness
        args, kwargs = witness.get("args", []), witness.get("kwargs", {})
        if not isinstance(args, list) or not isinstance(kwargs, dict):
            raise ValueError("witness args/kwargs malformed")
        source = baseline.read_text(encoding="utf-8")
        replacement, summary = apply_edit(source, function, candidate.edit)
        safe, reason = check_scope_safety(replacement)
        if not safe:
            raise ValueError(f"scope rejected: {reason}")
        aux = [ROOT / "fixtures" / "baselines" / "_i18n_shim.py"]
        aux = [a for a in aux if a.exists()]
        o = compute_output(baseline, function, args, kwargs, None, aux)
        m = compute_output(baseline, function, args, kwargs, replacement, aux)
        if not o.get("ok") or not m.get("ok"):
            raise ValueError(f"witness execution failed: {o} | {m}")
        if o["value"] == m["value"]:
            raise ValueError("equivalent or no witness difference")
        if candidate.expected_original is not None and candidate.expected_original != o["value"]:
            raise ValueError("expected_original mismatch")
        if candidate.expected_mutant is not None and candidate.expected_mutant != m["value"]:
            raise ValueError("expected_mutant mismatch")

        with tempfile.TemporaryDirectory(prefix="og_vw_") as td:
            wd = Path(td)
            for label, code, expected in (("orig", None, o["value"]), ("mut", replacement, m["value"])):
                tf = wd / f"test_{label}.py"
                tf.write_text(_witness_test(function, args, kwargs, expected), encoding="utf-8")
                r = run_suite(RunSpec(
                    baseline=baseline, function=function, test_file=tf, workdir=wd / label,
                    mutant_code=code, aux_modules=aux, module_name="baseline_under_test.py"))
                record[f"witness_{label}"] = {
                    "status": r.status, "tests": r.tests, "exit_code": r.exit_code,
                    "failure_evidence": r.failure_evidence,
                }
                if r.status != "SURVIVED" or r.tests != 1:
                    raise ValueError(f"witness confirmation failed for {label}: {r.status}")
        record.update({
            "valid": True, "edit": candidate.edit, "summary": summary,
            "replacement_code_sha256": hashlib.sha256(replacement.encode()).hexdigest(),
            "replacement_code": replacement,
            "witness": {"args": args, "kwargs": kwargs},
            "original_output": o["value"], "mutant_output": m["value"],
            "expected_original": candidate.expected_original,
            "expected_mutant": candidate.expected_mutant,
        })
        return True, "valid", record
    except Exception as exc:  # noqa: BLE001
        record.update({"valid": False, "reason": f"{type(exc).__name__}: {exc}"})
        return False, record["reason"], record
