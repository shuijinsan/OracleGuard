"""Pre-flight integrity verification for experiment inputs.

v3 P0 adds a versioned verification manifest that binds an exact baseline,
auxiliary modules, T0, submitted T1 snapshot, target function and frozen
mutant IDs/hashes. SHA-256 here provides version-consistency checking only,
NOT tamper-resistance against a local privileged attacker. This is NOT a
security sandbox.
"""
from __future__ import annotations

import ast
import hashlib
import json
import platform
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERIFY_SCHEMA = "og.verify.v1"


def sha_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha_text(s: str) -> str:
    return sha_bytes(s.encode("utf-8"))


def file_sha(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def normalize_function_hash(source: str, function: str) -> str:
    """AST-normalized hash, independent of formatting and line endings."""
    tree = ast.parse(source)
    target = next((n for n in tree.body
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == function), None)
    if target is None:
        raise ValueError(f"function not found: {function}")
    return sha_text(ast.dump(target, include_attributes=False))


def raw_function_hash(source: str, function: str) -> str:
    lines = source.splitlines(keepends=True)
    tree = ast.parse(source)
    target = next((n for n in tree.body
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == function), None)
    if target is None:
        raise ValueError(f"function not found: {function}")
    return sha_text("".join(lines[target.lineno - 1:target.end_lineno]))


@dataclass
class IntegrityReport:
    ok: bool
    checked: int = 0
    failures: list[str] = field(default_factory=list)
    detail: dict = field(default_factory=dict)

    def add(self, ok: bool, failure: str = "") -> None:
        self.checked += 1
        if not ok:
            self.ok = False
            if failure:
                self.failures.append(failure)


def _safe_rel(root: Path, raw: str, label: str, rep: IntegrityReport) -> Path | None:
    """Resolve a manifest-relative path and reject traversal/absolute paths."""
    if not isinstance(raw, str) or not raw or Path(raw).is_absolute() or ".." in Path(raw).parts:
        rep.add(False, f"{label}: invalid relative path {raw!r}")
        return None
    p = (root / raw).resolve()
    if not p.is_relative_to(root.resolve()):
        rep.add(False, f"{label}: path escapes root {raw!r}")
        return None
    return p


def _check_file_hash(root: Path, rel: str, expected: str, label: str,
                     rep: IntegrityReport, expect_size: int | None = None) -> Path | None:
    p = _safe_rel(root, rel, label, rep)
    if p is None:
        return None
    if not p.is_file():
        rep.add(False, f"{label}: file missing {rel}")
        return None
    actual = file_sha(p)
    ok = actual == expected and (expect_size is None or p.stat().st_size == expect_size)
    rep.add(ok, f"{label}: sha/size mismatch {rel}" if not ok else "")
    return p


def build_verification_manifest(
    root: Path,
    baseline: Path,
    function: str,
    old_tests: Path,
    new_tests: Path,
    mutants: Path,
    out_path: Path,
    aux_modules: list[Path] | None = None,
    note: str = "",
) -> IntegrityReport:
    """Explicitly freeze a verification manifest. Never called by candidate tests."""
    rep = IntegrityReport(ok=True)
    root = root.resolve()

    def rel_of(p: Path) -> str:
        rp = p.resolve()
        if not rp.is_relative_to(root):
            raise ValueError(f"path outside project root: {p}")
        return rp.relative_to(root).as_posix()

    try:
        b_rel, t0_rel, t1_rel, m_rel = map(rel_of, [baseline, old_tests, new_tests, mutants])
        b_src = baseline.read_text(encoding="utf-8")
        normalize_function_hash(b_src, function)
        m_records = json.loads(mutants.read_text(encoding="utf-8")).get("records", [])
        expected = [r["mutant_id"] for r in m_records
                    if r.get("status") == "valid" and r.get("function") == function]
        if not expected or len(expected) != len(set(expected)):
            raise ValueError("no valid unique mutants for function")
        aux = [rel_of(p) for p in (aux_modules or [])]
        req = root / "requirements.txt"
        payload = {
            "schema_version": VERIFY_SCHEMA,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "function": function,
            "baseline": {
                "path": b_rel, "sha256_bytes": file_sha(baseline), "bytes": baseline.stat().st_size,
                "normalized_function_sha256": normalize_function_hash(b_src, function),
                "raw_function_sha256": raw_function_hash(b_src, function),
                "hash_convention": "sha256 of on-disk bytes; CRLF preserved as written",
            },
            "aux_modules": [{"path": r, "sha256_bytes": file_sha(root / r)} for r in aux],
            "tests": {
                "t0": {"path": t0_rel, "sha256_bytes": file_sha(old_tests), "trusted": True},
                "t1": {"path": t1_rel, "sha256_bytes": file_sha(new_tests),
                       "trusted": False, "note": "submitted snapshot only; not a trust anchor"},
            },
            "expected_mutant_ids": sorted(expected),
            "mutants": {
                "path": m_rel, "sha256_bytes": file_sha(mutants),
                "records": [{"mutant_id": r["mutant_id"], "function": r["function"],
                             "mutant_code_sha256": sha_text(r.get("replacement_code", ""))}
                            for r in m_records
                            if r.get("status") == "valid" and r.get("function") == function],
            },
            "dependencies": {
                "python": platform.python_version(),
                "requirements_path": "requirements.txt",
                "requirements_sha256_bytes": file_sha(req) if req.exists() else None,
            },
            "note": note,
        }
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        rep.detail = {"manifest": str(out_path), "expected_mutant_ids": len(expected)}
        return rep
    except Exception as exc:  # noqa: BLE001 - explicit freeze failure is evidence
        rep.ok = False
        rep.failures.append(f"freeze failed: {type(exc).__name__}: {exc}")
        return rep


def verify_verification_manifest(manifest_path: Path, root: Path = ROOT) -> IntegrityReport:
    """Fail-closed verification of a versioned verification manifest."""
    rep = IntegrityReport(ok=True)
    if not manifest_path.is_file():
        rep.add(False, "verification manifest missing")
        return rep
    try:
        d = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        rep.add(False, f"verification manifest unreadable: {exc}")
        return rep
    if d.get("schema_version") != VERIFY_SCHEMA:
        rep.add(False, f"unknown schema_version: {d.get('schema_version')!r}")
        return rep
    try:
        function = d["function"]
        baseline = d["baseline"]
        tests = d["tests"]
        mutants = d["mutants"]
        expected = d["expected_mutant_ids"]
    except KeyError as exc:
        rep.add(False, f"missing top-level key: {exc}")
        return rep

    if not isinstance(function, str) or not function:
        rep.add(False, "function must be a non-empty string")
        function = ""
    if not isinstance(expected, list) or not expected or len(set(expected)) != len(expected):
        rep.add(False, "expected_mutant_ids must be a non-empty unique list")
        expected = []

    b = _check_file_hash(root, baseline.get("path", ""), baseline.get("sha256_bytes", ""),
                         "baseline", rep, baseline.get("bytes"))
    if b and function:
        src = b.read_text(encoding="utf-8")
        try:
            norm_ok = normalize_function_hash(src, function) == baseline.get("normalized_function_sha256")
            raw_ok = raw_function_hash(src, function) == baseline.get("raw_function_sha256")
        except Exception as exc:  # noqa: BLE001
            norm_ok = raw_ok = False
            rep.failures.append(f"baseline function parse failed: {exc}")
        rep.add(norm_ok and raw_ok, "baseline function hash mismatch")

    for a in d.get("aux_modules", []):
        _check_file_hash(root, a.get("path", ""), a.get("sha256_bytes", ""), "aux_module", rep)

    for label in ("t0", "t1"):
        t = tests.get(label, {})
        _check_file_hash(root, t.get("path", ""), t.get("sha256_bytes", ""), f"test_{label}", rep)

    mpath = _check_file_hash(root, mutants.get("path", ""), mutants.get("sha256_bytes", ""),
                             "mutant_manifest", rep)
    records = mutants.get("records", []) if isinstance(mutants, dict) else []
    if not isinstance(records, list) or not records:
        rep.add(False, "empty mutant record binding")
    else:
        ids = [r.get("mutant_id") for r in records]
        rep.add(len(ids) == len(set(ids)), "duplicate mutant IDs in verification manifest")
        rep.add(set(ids) == set(expected), "expected_mutant_ids and mutant records disagree")
        for r in records:
            # Replacement code is not duplicated in the verification manifest;
            # the hash is checked against the frozen manifest below.
            rep.add(isinstance(r.get("mutant_code_sha256"), str), "mutant hash binding malformed")
        if mpath and mpath.is_file():
            try:
                frozen = json.loads(mpath.read_text(encoding="utf-8"))
                fmap = {r.get("mutant_id"): r for r in frozen.get("records", [])
                        if r.get("status") == "valid" and r.get("function") == function}
                for r in records:
                    fr = fmap.get(r.get("mutant_id"))
                    ok = bool(fr) and sha_text(fr.get("replacement_code", "")) == r.get("mutant_code_sha256")
                    rep.add(ok, f"mutant code hash mismatch: {r.get('mutant_id')}")
                rep.add(set(fmap) == set(expected), "frozen manifest mutant set differs from expected IDs")
            except Exception as exc:  # noqa: BLE001
                rep.add(False, f"frozen mutant manifest unreadable: {exc}")

    rep.detail["schema_version"] = VERIFY_SCHEMA
    rep.detail["function"] = function
    rep.detail["expected_mutant_ids"] = len(expected)
    return rep


def verify_manifest(root: Path = ROOT, strict_mutants: bool = True) -> IntegrityReport:
    """Legacy baseline + frozen-mutant integrity check used by fixed experiments."""
    rep = IntegrityReport(ok=True)
    base_dir = root / "fixtures" / "baselines"
    bm_path = base_dir / "baselines_manifest.json"
    if not bm_path.exists():
        rep.ok = False
        rep.failures.append("baselines_manifest.json missing")
        return rep
    try:
        bm = json.loads(bm_path.read_text(encoding="utf-8"))
        modules = bm.get("modules", {})
        if not modules:
            rep.add(False, "empty baseline modules manifest")
    except Exception as exc:  # noqa: BLE001
        rep.add(False, f"baselines_manifest.json unreadable: {exc}")
        return rep
    bdetail = {}
    for name, meta in modules.items():
        p = base_dir / name
        rep.checked += 1
        if not p.exists():
            rep.ok = False
            rep.failures.append(f"baseline {name} missing")
            bdetail[name] = "missing"
            continue
        h = sha_bytes(p.read_bytes())
        match = (h == meta.get("sha256") and p.stat().st_size == meta.get("bytes"))
        bdetail[name] = {"ok": match, "sha256": h[:16], "expected": meta.get("sha256", "")[:16]}
        if not match:
            rep.ok = False
            rep.failures.append(f"baseline {name} sha/size mismatch")
    rep.detail["baselines"] = bdetail

    mpath = root / "mutants" / "manifest.json"
    mdetail = {}
    if not mpath.exists():
        rep.add(False, "mutants/manifest.json missing")
    else:
        try:
            mf = json.loads(mpath.read_text(encoding="utf-8"))
            recs = mf.get("records", [])
            if not recs:
                rep.add(False, "empty mutant manifest records")
            ids = [r.get("mutant_id") for r in recs]
            rep.add(len(ids) == len(set(ids)), "duplicate mutant IDs in manifest")
            bad = []
            for r in recs:
                if r.get("status") != "valid":
                    continue
                h = sha_text(r.get("replacement_code", ""))
                if h != r.get("mutant_code_hash"):
                    bad.append(r.get("mutant_id", "?"))
            rep.checked += len(recs)
            mdetail = {"valid_mutants": sum(1 for r in recs if r.get("status") == "valid"),
                       "hash_mismatch_ids": bad}
            if bad and strict_mutants:
                rep.ok = False
                rep.failures.append(f"mutant hash mismatch: {bad}")
        except Exception as exc:  # noqa: BLE001
            rep.add(False, f"mutant manifest unreadable: {exc}")
    rep.detail["mutants"] = mdetail

    # Existing trusted test files must exist for the fixed experiment.
    case_manifest = root / "fixtures" / "cases" / "case_manifest.json"
    if not case_manifest.is_file():
        rep.add(False, "case_manifest.json missing")
    else:
        try:
            cases = json.loads(case_manifest.read_text(encoding="utf-8")).get("cases", [])
            if not cases:
                rep.add(False, "empty case manifest")
            for c in cases:
                p = root / "fixtures" / "cases" / c.get("test_file", "")
                rep.add(p.is_file(), f"case test file missing: {c.get('test_file')}")
        except Exception as exc:  # noqa: BLE001
            rep.add(False, f"case_manifest.json unreadable: {exc}")
    return rep


if __name__ == "__main__":
    r = verify_manifest()
    print("INTEGRITY", "OK" if r.ok else "FAILED", "checked", r.checked)
    for f in r.failures:
        print("  FAIL:", f)
