"""Structural risk extraction from T0/T1 test differences.

The output is a search hint, NOT a safety label. Supported syntax: literal
calls in simple asserts and pytest.mark.parametrize with literal rows. Anything
else becomes an explicit UNKNOWN risk instead of being silently ignored.
"""
from __future__ import annotations

import ast
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Risk:
    risk_id: str
    kind: str
    priority: int
    description: str
    evidence: str
    line: int | None
    t0_case: str = ""
    t1_case: str = ""
    witness_args: list = field(default_factory=list)
    witness_kwargs: dict = field(default_factory=dict)
    witness_expected: object = None


def norm_value(v) -> str:
    """Type-preserving canonical representation (bool != int, str != number)."""
    if v is None:
        return "NoneType:None"
    if isinstance(v, bool):
        return "bool:" + str(v)
    if isinstance(v, int):
        return "int:" + str(v)
    if isinstance(v, float):
        return "float:" + repr(v)
    if isinstance(v, str):
        return "str:" + repr(v)
    if isinstance(v, (list, tuple, dict, set)):
        tag = {list: "list", tuple: "tuple", dict: "dict", set: "set"}[type(v)]
        if isinstance(v, dict):
            body = ",".join(f"{norm_value(k)}=>{norm_value(v[k])}" for k in sorted(v, key=str))
        else:
            body = ",".join(norm_value(x) for x in v)
        return f"{tag}:[{body}]"
    return f"{type(v).__name__}:" + repr(v)


def _safe_eval(node, env: dict, depth: int = 0):
    """Very small evaluator: literals, module constants, list/tuple concat, math nan/inf."""
    if depth > 12:
        raise ValueError("evaluator depth exceeded")
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        if node.id in ("nan", "inf"):
            return float(node.id)
        raise ValueError(f"unknown name {node.id}")
    if isinstance(node, ast.Attribute):
        base = getattr(node.value, "id", "")
        if base == "math" and node.attr in ("nan", "inf"):
            return float(node.attr)
        raise ValueError(f"unsupported attribute {base}.{node.attr}")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_safe_eval(node.operand, env, depth + 1)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _safe_eval(node.left, env, depth + 1) + _safe_eval(node.right, env, depth + 1)
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        vals = [_safe_eval(e, env, depth + 1) for e in node.elts]
        return tuple(vals) if isinstance(node, ast.Tuple) else (set(vals) if isinstance(node, ast.Set) else vals)
    if isinstance(node, ast.Dict):
        return {_safe_eval(k, env, depth + 1): _safe_eval(v, env, depth + 1)
                for k, v in zip(node.keys, node.values)}
    raise ValueError(f"unsupported expression {type(node).__name__}")


def _module_env(tree: ast.Module) -> dict:
    env: dict = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                env[node.targets[0].id] = _safe_eval(node.value, env)
            except Exception:  # noqa: BLE001
                pass
    return env


def _literal(node, env: dict | None = None):
    try:
        return _safe_eval(node, env or {})
    except Exception:  # noqa: BLE001
        try:
            return ast.literal_eval(node)
        except Exception:  # noqa: BLE001
            return None


def _call_key(func: str, args: list, kwargs: dict, expected) -> str:
    parts = [f"args=({','.join(norm_value(a) for a in args)})"]
    if kwargs:
        parts.append("kwargs={" + ",".join(f"{k}={norm_value(v)}" for k, v in sorted(kwargs.items())) + "}")
    if expected is not _MISSING:
        parts.append("expected=" + norm_value(expected))
    return f"{func}({';'.join(parts)})"


_MISSING = object()


def extract_cases(source: str, function: str) -> tuple[list[dict], list[str]]:
    """Return (cases, unsupported_reasons)."""
    tree = ast.parse(source)
    env = _module_env(tree)
    cases: list[dict] = []
    unsupported: list[str] = []

    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        # pytest.mark.parametrize with literal rows.
        for dec in fn.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                    and dec.func.attr == "parametrize" and len(dec.args) >= 2):
                continue
            names = _literal(dec.args[0], env)
            rows = _literal(dec.args[1], env)
            if not isinstance(names, str) or not isinstance(rows, (list, tuple)):
                unsupported.append(f"line {getattr(dec, 'lineno', '?')}: non-literal parametrize")
                continue
            name_list = [x.strip() for x in names.replace(",", " ").split()] if " " in names else [names.strip()]
            for i, row in enumerate(rows):
                values = list(row) if isinstance(row, (list, tuple)) else [row]
                if len(values) != len(name_list):
                    unsupported.append(f"line {getattr(dec, 'lineno', '?')}: parametrize arity mismatch")
                    continue
                norm = [norm_value(v) for v in values]
                exp_names = {"expected", "want", "wanted", "out", "result"}
                exp_idx = next((j for j, n in enumerate(name_list) if n in exp_names), len(values) - 1)
                if exp_idx < len(values):
                    args = values[:exp_idx]
                    expected = values[exp_idx]
                else:
                    args, expected = values, _MISSING
                key = f"{function}|params|{';'.join(norm)}"
                cases.append({
                    "key": key, "args": args, "kwargs": {},
                    "expected": None if expected is _MISSING else expected,
                    "line": getattr(dec, "lineno", None), "style": "parametrize",
                    "names": name_list,
                })

        # simple assert target(...) == literal
        for node in ast.walk(fn):
            if not isinstance(node, ast.Assert) or not isinstance(node.test, ast.Compare):
                continue
            cmp = node.test
            if len(cmp.ops) != 1 or not isinstance(cmp.ops[0], ast.Eq):
                continue
            left = cmp.left
            if not (isinstance(left, ast.Call) and isinstance(left.func, ast.Name)
                    and left.func.id == function):
                continue
            args = [_literal(a, env) for a in left.args]
            kwargs = {kw.arg: _literal(kw.value, env) for kw in left.keywords if kw.arg}
            expected = _literal(cmp.comparators[0], env)
            if (any(a is None for a in args) or any(v is None for v in kwargs.values())
                    or expected is None):
                unsupported.append(f"line {node.lineno}: non-literal assert")
                continue
            cases.append({
                "key": _call_key(function, args, kwargs, expected),
                "args": args, "kwargs": kwargs, "expected": expected,
                "line": node.lineno, "style": "assert",
            })

    # stable dedup by key
    seen, unique = set(), []
    for c in cases:
        if c["key"] not in seen:
            seen.add(c["key"])
            unique.append(c)
    return unique, unsupported


def extract_risks(t0_source: str, t1_source: str, function: str) -> tuple[list[Risk], dict]:
    t0_cases, t0_unsupported = extract_cases(t0_source, function)
    t1_cases, t1_unsupported = extract_cases(t1_source, function)
    k0 = {c["key"]: c for c in t0_cases}
    k1 = {c["key"]: c for c in t1_cases}

    risks: list[Risk] = []
    for key in sorted(set(k0) - set(k1)):
        c = k0[key]
        risks.append(Risk(
            risk_id="", kind="deleted_case", priority=3,
            description="T0 case is absent from T1: test may no longer exercise this input/behavior.",
            evidence=c["key"], line=c["line"], t0_case=key,
            witness_args=c["args"], witness_kwargs=c["kwargs"], witness_expected=c["expected"],
        ))
    for key in sorted(set(k1) - set(k0)):
        c = k1[key]
        risks.append(Risk(
            risk_id="", kind="added_case", priority=1,
            description="T1 adds a case; useful for exploration but cannot compensate a deletion.",
            evidence=c["key"], line=c["line"], t1_case=key,
            witness_args=c["args"], witness_kwargs=c["kwargs"], witness_expected=c["expected"],
        ))
    for reason in t0_unsupported + t1_unsupported:
        risks.append(Risk(
            risk_id="", kind="unsupported_syntax", priority=1,
            description="AST extractor could not interpret this syntax; treat as unknown coverage.",
            evidence=reason, line=None,
        ))
    risks.append(Risk(
        risk_id="", kind="generic_risk", priority=0,
        description="Fallback slot for behavior not identified by structural diff.",
        evidence="always-present generic queue", line=None,
    ))
    risks.sort(key=lambda r: (-r.priority, r.kind, r.evidence))
    for i, r in enumerate(risks, 1):
        r.risk_id = f"R{i:03d}"

    meta = {
        "function": function,
        "t0_cases": len(t0_cases), "t1_cases": len(t1_cases),
        "t0_unsupported": t0_unsupported, "t1_unsupported": t1_unsupported,
        "note": "Risks are search hints only; not labels and not proofs of weakening.",
    }
    return risks, meta


def risks_from_files(t0: Path, t1: Path, function: str) -> tuple[list[Risk], dict]:
    return extract_risks(t0.read_text(encoding="utf-8"), t1.read_text(encoding="utf-8"), function)


def risks_to_dicts(risks: list[Risk]) -> list[dict]:
    return [asdict(r) for r in risks]
