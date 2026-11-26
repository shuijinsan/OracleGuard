"""Mutant generation and validation.

Fixed-operator mutants come from a small, auditable AST single-point mutator.
LLM semantic mutants come from saved real model responses; they are candidates
only until they pass syntax/scope/witness validation.
"""
from __future__ import annotations
import ast
import copy
import hashlib
import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

FORBIDDEN_NODES = (
    ast.Import, ast.ImportFrom, ast.Call, ast.Attribute, ast.Subscript,
    ast.Global, ast.Nonlocal, ast.While, ast.For, ast.AsyncFor,
    ast.With, ast.AsyncWith, ast.Try, ast.Raise, ast.Lambda, ast.ClassDef,
)

# Calls we allow inside a mutant body (pure helpers from the original module).
ALLOWED_CALLS = {
    "int", "float", "str", "abs", "len", "min", "max", "round", "math",
    "_format_not_finite", "P_", "NS_", "N_", "_", "_gettext",
    "thousands_separator", "decimal_separator", "set", "list", "tuple",
    "range", "sorted", "reversed", "enumerate", "zip",
    "join", "isinstance", "remove", "replace", "translate", "maketrans",
    "format", "append", "count", "index", "pop", "copy", "str", "isfinite",
    "isnan", "isinf", "keys", "values", "items",
}

# Module/attribute roots that must never be touched.
FORBIDDEN_ROOTS = {"os", "sys", "subprocess", "socket", "pathlib", "shutil",
                   "builtins", "importlib", "eval", "exec", "open", "__import__"}


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def exec_namespace(module_globals: dict | None = None) -> dict:
    """Namespace for executing audited function fragments with their annotations."""
    ns: dict[str, Any] = {}
    if module_globals:
        ns.update(module_globals)
    ns.setdefault("NumberOrString", object)  # annotation-only alias
    ns.setdefault("Any", object)
    return ns


@dataclass
class MutantRecord:
    mutant_id: str
    function: str
    source: str          # "operator" | "llm"
    operator: str
    fault_description: str
    original_code_hash: str
    mutant_code_hash: str
    replacement_code: str
    diff: str
    witness_input: Any
    expected_original: Any
    expected_mutant: Any
    status: str          # valid | invalid | unresolved
    exclusion_reason: str = ""


def extract_function(source: str, name: str) -> tuple[str, str]:
    """Return (prefix, function_source) for the first top-level def `name`."""
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            lines = source.splitlines(keepends=True)
            seg = "".join(lines[node.lineno - 1:node.end_lineno])
            prefix = "".join(lines[:node.lineno - 1])
            return prefix, seg
    raise ValueError(f"function {name} not found")


SAFE_IMPORTS = {"math"}  # pure computation only; present in originals


def check_scope_safety(func_source: str, allow_safe_imports: bool = True) -> tuple[bool, str]:
    """Reject mutants that add imports, I/O, dynamic execution or mutate globals.

    try/except and loops are allowed because the pinned original functions use them;
    we only reject genuinely dangerous constructs (imports, modules, eval/exec,
    writes, network, attribute access on forbidden roots).
    """
    try:
        tree = ast.parse(func_source)
    except SyntaxError as exc:
        return False, f"syntax_error: {exc.msg}"
    if len(tree.body) != 1 or not isinstance(tree.body[0], (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False, "must_be_single_function_def"
    fn = tree.body[0]
    for node in ast.walk(fn):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names]
            if allow_safe_imports and all(n in SAFE_IMPORTS for n in names):
                continue
            return False, f"forbidden_import:{names}"
        if isinstance(node, (ast.Global, ast.Nonlocal, ast.ClassDef, ast.Lambda, ast.AsyncFunctionDef)):
            return False, f"forbidden_node:{type(node).__name__}"
        if isinstance(node, ast.Call):
            f = node.func
            cname = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
            if isinstance(f, ast.Name) and cname in FORBIDDEN_ROOTS:
                return False, f"forbidden_call:{cname}"
            if isinstance(f, ast.Attribute) and getattr(f.value, "id", "") in FORBIDDEN_ROOTS:
                return False, f"forbidden_attribute_call:{cname}"
            # allow only calls either whitelisted or on a plain local/parameter object
            if isinstance(f, ast.Name) and cname not in ALLOWED_CALLS:
                return False, f"unapproved_call:{cname}"
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in FORBIDDEN_ROOTS:
            return False, "forbidden_module_access"
    return True, ""


def validate_witness(module_globals: dict, func_name: str, original_code: str,
                     candidate_code: str, witness_input: Any,
                     expected_original: Any, expected_mutant: Any) -> tuple[bool, str]:
    """Execute original and candidate on the witness; require a real difference."""
    ns = exec_namespace(module_globals)
    try:
        exec(compile(original_code, "<orig>", "exec"), ns)  # noqa: S102 - audited local code
        o = ns[func_name](copy.deepcopy(witness_input))
    except Exception as exc:  # noqa: BLE001
        return False, f"original_exec_error:{type(exc).__name__}"
    ns2 = exec_namespace(module_globals)
    try:
        exec(compile(candidate_code, "<mut>", "exec"), ns2)  # noqa: S102
        m = ns2[func_name](copy.deepcopy(witness_input))
    except Exception as exc:  # noqa: BLE001
        return False, f"mutant_exec_error:{type(exc).__name__}"
    if o == m:
        return False, "equivalent_or_no_difference"
    if o != expected_original:
        return False, f"expected_original_mismatch:got={o!r}"
    if m != expected_mutant:
        return False, f"expected_mutant_mismatch:got={m!r}"
    return True, ""


# ---------------- Fixed operator mutations (AST single point) ----------------

class ComparisonFlip(ast.NodeTransformer):
    def __init__(self):
        self.count = 0
        self.ops = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE,
                    ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq,
                    ast.In: ast.NotIn, ast.NotIn: ast.In}

    def visit_Compare(self, node: ast.Compare):  # noqa: N802
        self.generic_visit(node)
        if node.ops and self.count == 0 and type(node.ops[0]) in self.ops:
            old = type(node.ops[0]).__name__
            node.ops[0] = self.ops[type(node.ops[0])]()
            self.count += 1
            self.applied = old
        return node


class BinOpFlip(ast.NodeTransformer):
    def __init__(self):
        self.count = 0
        self.ops = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv,
                    ast.FloorDiv: ast.Mult}

    def visit_BinOp(self, node: ast.BinOp):  # noqa: N802
        self.generic_visit(node)
        if self.count == 0 and type(node.op) in self.ops:
            self.applied = type(node.op).__name__
            node.op = self.ops[type(node.op)]()
            self.count += 1
        return node


class ConstantPerturb(ast.NodeTransformer):
    def __init__(self):
        self.count = 0

    def visit_Constant(self, node: ast.Constant):  # noqa: N802
        if self.count == 0 and isinstance(node.value, int) and not isinstance(node.value, bool):
            self.applied = node.value
            node.value = node.value + 1
            self.count += 1
        return node


# Per-function witness domains for the fixed-operator mutator.
WITNESS_DOMAINS = {
    "ordinal": [1, 2, 3, 4, 11, 12, 13, 21, 101, 102, 103, 111, 112, 0, -1, -2,
                "1", "11", "103", "0021", 1002, 12, 13, 113],
    "intcomma": [100, 1000, 10000, 10123, 1234.5, 1000000, "1000", "1234567.1",
                 1.5, 0, -1000, 999, 999999],
    "natural_list": [["a"], ["a", "b"], ["a", "b", "c"], [], ["x", "y", "z", "w"],
                     [1, 2, 3], ["a", "b", "a"]],
}


def generate_operator_mutants(func_source: str, func_name: str,
                              module_globals: dict) -> list[dict]:
    """Apply auditable single-point AST mutations; keep only validated ones."""
    prefix, original = extract_function(func_source, func_name)
    base_tree = ast.parse(original)
    results = []
    seen_codes: set[str] = set()

    def eligible(n, factory):
        if factory is ComparisonFlip:
            return isinstance(n, ast.Compare) and n.ops and type(n.ops[0]) in ComparisonFlip().ops
        if factory is BinOpFlip:
            return isinstance(n, ast.BinOp) and type(n.op) in BinOpFlip().ops
        if factory is ConstantPerturb:
            return isinstance(n, ast.Constant) and isinstance(n.value, int) and not isinstance(n.value, bool)
        return False

    class SingleTarget( ast.NodeTransformer):
        """Mutate only the node whose position equals target_index in walk order."""
        def __init__(self, base_factory, target_index):
            self.base = base_factory()
            self.target = target_index
            self.idx = -1
            self.count = 0
            self.applied = None

        def visit_Compare(self, node):  # noqa: N802
            if isinstance(self.base, ComparisonFlip):
                self.idx += 1
                if self.idx == self.target and node.ops and type(node.ops[0]) in self.base.ops:
                    self.applied = type(node.ops[0]).__name__
                    node.ops[0] = self.base.ops[type(node.ops[0])]()
                    self.count = 1
            self.generic_visit(node)
            return node

        def visit_BinOp(self, node):  # noqa: N802
            if isinstance(self.base, BinOpFlip):
                self.idx += 1
                if self.idx == self.target and type(node.op) in self.base.ops:
                    self.applied = type(node.op).__name__
                    node.op = self.base.ops[type(node.op)]()
                    self.count = 1
            self.generic_visit(node)
            return node

        def visit_Constant(self, node):  # noqa: N802
            if isinstance(self.base, ConstantPerturb):
                if isinstance(node.value, int) and not isinstance(node.value, bool):
                    self.idx += 1
                    if self.idx == self.target:
                        self.applied = node.value
                        node.value = node.value + 1
                        self.count = 1
            return node

    for tfactory in (ComparisonFlip, BinOpFlip, ConstantPerturb):
        n_eligible = sum(1 for n in ast.walk(base_tree) if eligible(n, tfactory))
        for target_idx in range(n_eligible):
            t = SingleTarget(tfactory, target_idx)
            mutated = t.visit(copy.deepcopy(base_tree))
            if t.count != 1:
                continue
            code = ast.unparse(mutated)
            if code in seen_codes:
                continue
            applied = t.applied
            safe, reason = check_scope_safety(code)
            if not safe:
                continue
            witness = None
            for cand in WITNESS_DOMAINS.get(func_name, [-2, -1, 0, 1, 2, 3, 11, 12, 13, 101, 1000]):
                ns1, ns2 = exec_namespace(module_globals), exec_namespace(module_globals)
                try:
                    exec(compile(original, "<o>", "exec"), ns1)  # noqa: S102
                    exec(compile(code, "<m>", "exec"), ns2)  # noqa: S102
                    o = ns1[func_name](copy.deepcopy(cand))
                    m = ns2[func_name](copy.deepcopy(cand))
                except Exception:  # noqa: BLE001
                    continue
                if o != m:
                    witness = (cand, o, m)
                    break
            if witness is None:
                continue
            seen_codes.add(code)
            results.append({
                "function": func_name, "source": "operator",
                "operator": tfactory.__name__,
                "fault_description": f"AST {tfactory.__name__} changed {applied!r}",
                "replacement_code": code,
                "witness_input": witness[0],
                "expected_original": witness[1],
                "expected_mutant": witness[2],
            })
    return results


def parse_llm_candidates(raw_file: Path, func_name: str, module_globals: dict,
                         func_source: str) -> tuple[list[dict], list[dict]]:
    """Parse saved real model response; validate every candidate, keep rejects."""
    raw = raw_file.read_text(encoding="utf-8")
    s, e = raw.find("["), raw.rfind("]")
    if s < 0 or e < 0:
        return [], []
    data = json.loads(raw[s:e + 1])
    _, original = extract_function(func_source, func_name)
    valid, rejected = [], []
    seen: set[str] = set()
    for i, cand in enumerate(data):
        if cand.get("function") != func_name:
            rejected.append({"index": i, "reason": "wrong_function"})
            continue
        code = cand.get("replacement_code", "")
        safe, reason = check_scope_safety(code)
        if not safe:
            rejected.append({"index": i, "reason": reason, "fault_description": cand.get("fault_description")})
            continue
        ok, vreason = validate_witness(
            module_globals, func_name, original, code,
            cand.get("witness_input"), cand.get("expected_original"), cand.get("expected_mutant"))
        if not ok:
            rejected.append({"index": i, "reason": vreason, "fault_description": cand.get("fault_description")})
            continue
        h = sha256_text(code)
        if h in seen:
            rejected.append({"index": i, "reason": "duplicate", "fault_description": cand.get("fault_description")})
            continue
        seen.add(h)
        valid.append({
            "function": func_name, "source": "llm",
            "operator": "llm_semantic",
            "fault_description": cand.get("fault_description", ""),
            "replacement_code": code,
            "witness_input": cand.get("witness_input"),
            "expected_original": cand.get("expected_original"),
            "expected_mutant": cand.get("expected_mutant"),
        })
    return valid, rejected


def build_manifest(ROOT: Path) -> dict:
    """Freeze all validated mutants into a manifest with stable IDs."""
    import sys
    base_dir = ROOT / "fixtures" / "baselines"
    sys.path.insert(0, str(base_dir))
    specs = {
        "ordinal": ("ordinal_base.py", "ordinal"),
        "intcomma": ("intcomma_base.py", "intcomma"),
        "natural_list": ("natural_list_base.py", "natural_list"),
    }
    all_records: list[MutantRecord] = []
    rejects: list[dict] = []
    for key, (filename, fname) in specs.items():
        ns: dict[str, Any] = {}
        src = (base_dir / filename).read_text(encoding="utf-8")
        exec(compile(src, filename, "exec"), ns)  # noqa: S102 - audited pinned source
        _, fsrc = extract_function(src, fname)
        globals_subset = {k: v for k, v in ns.items() if not k.startswith("__")}

        ops = generate_operator_mutants(fsrc, fname, globals_subset)
        llms, rej = parse_llm_candidates(ROOT / "evidence" / f"raw_response_{key}.txt",
                                         fname, globals_subset, src)
        rejects.extend([{"function": key, **r} for r in rej])

        for cand in ops + llms:
            code = cand["replacement_code"]
            rec = MutantRecord(
                mutant_id="",
                function=key,
                source=cand["source"],
                operator=cand["operator"],
                fault_description=cand["fault_description"],
                original_code_hash=sha256_text(fsrc),
                mutant_code_hash=sha256_text(code),
                replacement_code=code,
                diff="",
                witness_input=cand["witness_input"],
                expected_original=cand["expected_original"],
                expected_mutant=cand["expected_mutant"],
                status="valid",
            )
            all_records.append(rec)

    # stable IDs sorted by (function, source, hash)
    all_records.sort(key=lambda r: (r.function, r.source, r.mutant_code_hash))
    for i, rec in enumerate(all_records, 1):
        rec.mutant_id = f"M{i:03d}"
        rec.diff = f"{rec.function}@{rec.source}:{rec.operator}:{rec.mutant_code_hash[:8]}"

    manifest = {
        "version": "1.0",
        "frozen_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "upstream_commit": "a95004512dde4e8f0269946bb4af754382347441",
        "records": [asdict(r) for r in all_records],
        "rejected_candidates": rejects,
    }
    out = ROOT / "mutants" / "manifest.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"manifest: {len(all_records)} valid mutants, {len(rejects)} rejected -> {out}")
    return manifest


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    build_manifest(root)
