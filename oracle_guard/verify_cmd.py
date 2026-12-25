"""General verification CLI with a versioned input-binding manifest.

Usage:
  python -m oracle_guard verify --manifest path/to/verification_manifest.json
  python -m oracle_guard verify --baseline original.py --function f \
      --old-tests tests_old.py --new-tests tests_new.py --mutants manifest.json \
      [--out results/runs/<run_id>]

Exit codes:
  0 = NO_OBSERVED_REGRESSION (accepted within the declared finite scope)
  1 = REGRESSION (acceptance blocked)
  2 = INCONCLUSIVE / invalid input (cannot decide)

When no --manifest is supplied, an ephemeral manifest is frozen from the exact
user-supplied paths into --out. This is an explicit user action, never performed
by a candidate test.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from .compare import compare_kill_sets, method_C
from .integrity import build_verification_manifest, verify_verification_manifest
from .runner import RunSpec, baseline_check, run_suite

ROOT = Path(__file__).resolve().parents[1]


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_run_dir(out: str | None) -> Path:
    if out:
        p = Path(out).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + str(int(time.time() * 1000) % 100000)
    p = ROOT / "results" / "runs" / f"verify_{run_id}"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _save_run(run_dir: Path, payload: dict) -> None:
    (run_dir / "run_manifest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _preflight(name: str, result, out: Path) -> tuple[bool, dict]:
    ok = (result.status == "SURVIVED" and result.tests > 0
          and result.failures == 0 and result.errors == 0 and result.skipped == 0
          and result.exit_code == 0)
    detail = {
        "status": result.status, "tests": result.tests, "failures": result.failures,
        "errors": result.errors, "skipped": result.skipped, "exit_code": result.exit_code,
        "node_ids": result.node_ids,
    }
    (out / f"preflight_{name}.json").write_text(
        json.dumps(detail, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / f"preflight_{name}_stdout.txt").write_text(result.stdout, encoding="utf-8")
    (out / f"preflight_{name}_stderr.txt").write_text(result.stderr, encoding="utf-8")
    if result.junit_bytes:
        (out / f"preflight_{name}_junit.xml").write_bytes(result.junit_bytes)
    return ok, detail


def verify(args: argparse.Namespace) -> int:
    started = time.monotonic()
    started_utc = _utc()
    run_dir = _new_run_dir(args.out)

    # 1. Bind exact inputs to a versioned verification manifest.
    if args.manifest:
        vm_path = Path(args.manifest).resolve()
        integ = verify_verification_manifest(vm_path, ROOT)
        source = "explicit_manifest"
    else:
        required = [args.baseline, args.function, args.old_tests, args.new_tests, args.mutants]
        if any(not x for x in required):
            print("ERROR: provide --manifest or all of --baseline --function --old-tests --new-tests --mutants",
                  file=sys.stderr)
            return 2
        vm_path = run_dir / "verification_manifest.json"
        integ = build_verification_manifest(
            ROOT, Path(args.baseline).resolve(), args.function,
            Path(args.old_tests).resolve(), Path(args.new_tests).resolve(),
            Path(args.mutants).resolve(), vm_path, note="ephemeral manifest from explicit verify inputs")
        source = "ephemeral_manifest"
    if not integ.ok:
        print("INTEGRITY FAILED; refusing to compare:", integ.failures, file=sys.stderr)
        _save_run(run_dir, {"run_id": run_dir.name, "decision": "INCONCLUSIVE",
                            "reason": "integrity", "failures": integ.failures,
                            "started_utc": started_utc, "ended_utc": _utc(),
                            "elapsed_s": round(time.monotonic() - started, 3)})
        return 2

    vm = json.loads(vm_path.read_text(encoding="utf-8"))
    function = vm["function"]
    baseline = (ROOT / vm["baseline"]["path"]).resolve()
    t0 = (ROOT / vm["tests"]["t0"]["path"]).resolve()
    t1 = (ROOT / vm["tests"]["t1"]["path"]).resolve()
    mutant_manifest = (ROOT / vm["mutants"]["path"]).resolve()
    aux = [(ROOT / a["path"]).resolve() for a in vm.get("aux_modules", [])]
    expected_ids = sorted(vm["expected_mutant_ids"])

    # 2. Real pre-flight on the UNMUTATED program.
    p0 = baseline_check(function, t0, baseline)
    p1 = baseline_check(function, t1, baseline)
    ok0, d0 = _preflight("t0", p0, run_dir)
    ok1, d1 = _preflight("t1", p1, run_dir)
    if not (ok0 and ok1):
        print("PREFLIGHT FAILED on unmutated baseline:", {"t0": d0, "t1": d1}, file=sys.stderr)
        _save_run(run_dir, {"run_id": run_dir.name, "decision": "INCONCLUSIVE",
                            "reason": "baseline_preflight", "preflight": {"t0": d0, "t1": d1},
                            "started_utc": started_utc, "ended_utc": _utc(),
                            "elapsed_s": round(time.monotonic() - started, 3)})
        return 2

    frozen = json.loads(mutant_manifest.read_text(encoding="utf-8"))
    recs = {r["mutant_id"]: r for r in frozen.get("records", [])
            if r.get("status") == "valid" and r.get("function") == function}
    missing = [m for m in expected_ids if m not in recs]
    if missing:
        print("INCONCLUSIVE: frozen mutant records missing:", missing, file=sys.stderr)
        return 2

    # 3. Same mutant, two suites, one unified executor.
    status0: dict[str, str] = {}
    status1: dict[str, str] = {}
    events = []
    for mid in expected_ids:
        code = recs[mid]["replacement_code"]
        statuses = {}
        for label, test_file in (("t0", t0), ("t1", t1)):
            with tempfile.TemporaryDirectory(prefix=f"og_verify_{mid}_{label}_") as td:
                result = run_suite(RunSpec(
                    baseline=baseline, function=function, test_file=test_file,
                    workdir=Path(td), mutant_code=code, aux_modules=aux,
                    module_name="baseline_under_test.py", timeout_s=60))
            statuses[label] = result.status
            ev = run_dir / "evidence" / f"{mid}_{label}"
            ev.mkdir(parents=True, exist_ok=True)
            (ev / "stdout.txt").write_text(result.stdout, encoding="utf-8")
            (ev / "stderr.txt").write_text(result.stderr, encoding="utf-8")
            if result.junit_bytes:
                (ev / "junit.xml").write_bytes(result.junit_bytes)
            (ev / "result.json").write_text(json.dumps({
                "status": result.status, "exit_code": result.exit_code,
                "tests": result.tests, "failures": result.failures,
                "errors": result.errors, "skipped": result.skipped,
                "elapsed_ms": result.elapsed_ms, "module_hash": result.module_hash,
                "module_file": result.module_file, "node_ids": result.node_ids,
                "failure_evidence": result.failure_evidence,
                "junit_error": result.junit_error,
                "junit_path": result.junit_path,
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        status0[mid], status1[mid] = statuses["t0"], statuses["t1"]
        events.append({"mutant_id": mid, "t0": statuses["t0"], "t1": statuses["t1"]})

    diff = compare_kill_sets(status0, status1, expected_ids=expected_ids)
    trad = method_C(status0, status1, expected_ids=expected_ids)
    exit_code = 1 if diff.decision == "REGRESSION" else (2 if diff.decision == "INCONCLUSIVE" else 0)
    payload = {
        "run_id": run_dir.name, "command": "verify", "manifest_source": source,
        "verification_manifest": str(vm_path), "function": function,
        "expected_mutant_ids": expected_ids,
        "mutation_score": {"t0": diff.ms0, "t1": diff.ms1},
        "lost": diff.lost, "gained": diff.gained, "retained": diff.retained,
        "excluded": diff.excluded, "missing_from_runs": diff.missing_from_runs,
        "extra_ids": diff.extra_ids, "input_integrity_failed": diff.input_integrity_failed,
        "traditional_method_C": trad, "decision": diff.decision,
        "reason": diff.reason, "events": events,
        "started_utc": started_utc, "ended_utc": _utc(),
        "elapsed_s": round(time.monotonic() - started, 3),
        "exit_code": exit_code,
        "model": "N/A (offline verification)",
    }
    _save_run(run_dir, payload)
    (run_dir / "verify_result.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"OracleGuard v3 verify — function={function} run_id={run_dir.name}")
    print(f"Manifest: {source} | expected mutants: {len(expected_ids)}")
    print(f"Mutation score: {_fmt(diff.ms0)} -> {_fmt(diff.ms1)}")
    print(f"Retained: {len(diff.retained)} | Lost: {len(diff.lost)} {diff.lost} | Gained: {len(diff.gained)} {diff.gained}")
    print(f"Traditional score gate (C): {trad}")
    print(f"OracleGuard decision: {diff.decision} (exit {exit_code})")
    print(f"Evidence: {run_dir}")
    return exit_code


def _fmt(x) -> str:
    return "N/A" if x is None else f"{x:.1%}"


def add_parser(subparsers) -> None:
    p = subparsers.add_parser("verify", help="verify old/new tests against a bound frozen mutant set")
    p.add_argument("--manifest", help="versioned verification_manifest.json (preferred)")
    p.add_argument("--baseline", help="original function module (explicit-input mode)")
    p.add_argument("--function", help="target function name (explicit-input mode)")
    p.add_argument("--old-tests", dest="old_tests", help="trusted T0 test file")
    p.add_argument("--new-tests", dest="new_tests", help="candidate T1 test file")
    p.add_argument("--mutants", help="frozen mutant manifest.json")
    p.add_argument("--out", help="output run directory (default: results/runs/verify_<run_id>)")
