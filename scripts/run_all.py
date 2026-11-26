"""Full A-E experiment: 12 candidate cases x frozen mutant set, plus stress test.

Produces results/matrix.csv, cases.csv, metrics.json and raw logs.

P0/P1 hardening (2026-11-25 review):
  - baseline_pass is REALLY checked: T0/T1 are run on the UNMUTATED baseline
    before the detector; failing cases are marked invalid, never silently True.
  - verify_manifest() runs first; abort if baseline/mutant integrity fails.
  - coverage reports BOTH line and branch percentages (no mislabeled metric).
  - uses the current/venv interpreter via runner.PY (no hardcoded Windows path).
  - labels may be 'uncertain'; these are excluded from supervised TP/FP counts.
  - stress test (artificial) is written to separate files, never mixed with the
    12 supervised cases.
"""
from __future__ import annotations
import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle_guard.runner import run_one, baseline_check, PY  # noqa: E402
from oracle_guard.integrity import verify_manifest  # noqa: E402
from oracle_guard.compare import (  # noqa: E402
    compare_kill_sets, method_C, method_DE, method_A, method_B,
)

RES = ROOT / "results"
LOGS = RES / "logs"
T0_FILES = {"ordinal": "test_ordinal_t0.py", "intcomma": "test_intcomma_t0.py",
            "natural_list": "test_natural_list_t0.py"}
BASE_FILES = {"ordinal": "ordinal_base.py", "intcomma": "intcomma_base.py",
              "natural_list": "natural_list_base.py"}


def coverage(func: str, test_file: Path) -> dict | None:
    """Line AND branch coverage of the target baseline module under a test file."""
    with tempfile.TemporaryDirectory(prefix="og_cov_") as td:
        wd = Path(td)
        for f in ["_i18n_shim.py", BASE_FILES[func]]:
            (wd / f).write_bytes((ROOT / "fixtures" / "baselines" / f).read_bytes())
        (wd / test_file.name).write_bytes(test_file.read_bytes())
        subprocess.run([str(PY), "-m", "coverage", "run", "--branch", "-m", "pytest",
                        "-q", test_file.name, "-p", "no:cacheprovider"],
                       cwd=str(wd), capture_output=True, text=True, timeout=90,
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        r = subprocess.run([str(PY), "-m", "coverage", "json", "-o", str(wd / "cov.json")],
                           cwd=str(wd), capture_output=True, text=True, timeout=90)
        if r.returncode != 0 or not (wd / "cov.json").exists():
            return None
        d = json.loads((wd / "cov.json").read_text(encoding="utf-8"))
        key = next((k for k in d["files"] if k.endswith(BASE_FILES[func])), None)
        if not key:
            return None
        s = d["files"][key]["summary"]
        # Line coverage is computed explicitly from covered_lines/num_statements,
        # NOT from percent_covered (which is a combined line+branch metric under --branch).
        cl, nl = s.get("covered_lines"), s.get("num_statements")
        cb, nb = s.get("covered_branches"), s.get("num_branches")
        line_pct = float(100.0 * cl / nl) if nl else 0.0
        branch_pct = float(100.0 * cb / nb) if nb else None
        return {
            "line_percent": line_pct,
            "line_covered": cl, "line_total": nl,
            "branch_percent": branch_pct,
            "branch_covered": cb, "branch_total": nb,
            "raw_percent_covered": float(s.get("percent_covered", 0.0)),
            "note": "line_percent=covered_lines/num_statements; branch_percent=covered_branches/num_branches. "
                    "raw_percent_covered is the combined metric (kept only for transparency).",
        }


def run_case_set(cases: list[dict], records: list[dict], log_prefix: str,
                 write_cases: Path, write_matrix: Path) -> tuple[list[dict], list[dict]]:
    """Run a set of cases; returns (matrix_rows, summary_rows)."""
    matrix_rows: list[dict] = []
    summary_rows: list[dict] = []
    mutant_by_func: dict[str, list[dict]] = {}
    for r in records:
        mutant_by_func.setdefault(r["function"], []).append(r)

    for case in cases:
        cid, func = case["case_id"], case["function"]
        t0f = ROOT / "fixtures" / "t0" / T0_FILES[func]
        # Explicit test_path wins (used by the artificial stress case); otherwise
        # resolve the registered test_file under fixtures/cases/.
        if "test_path" in case:
            t1f = Path(case["test_path"])
        else:
            t1f = ROOT / "fixtures" / "cases" / case["test_file"]
        label = case["label"]
        print(f"  {cid} {func} {label} ...", flush=True)

        # P0 fix: REAL baseline verification of T0 and T1 on unmutated P.
        base_t0 = baseline_check(func, t0f)
        base_t1 = baseline_check(func, t1f)
        baseline_ok = (base_t0.status == "SURVIVED" and base_t1.status == "SURVIVED")
        if not baseline_ok:
            print(f"    BASELINE FAIL: T0={base_t0.status} T1={base_t1.status} -> case INVALID")

        try:
            cov0 = coverage(func, t0f)
            cov1 = coverage(func, t1f)
        except Exception as exc:  # noqa: BLE001
            print("    coverage error", exc)
            cov0 = cov1 = None
        cov0_line = cov0["line_percent"] if cov0 else None
        cov1_line = cov1["line_percent"] if cov1 else None

        import difflib
        diff = list(difflib.unified_diff(
            t0f.read_text(encoding="utf-8").splitlines(),
            t1f.read_text(encoding="utf-8").splitlines(), lineterm=""))
        res_A = method_A([l for l in diff if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))])
        res_B = method_B(cov0_line, cov1_line)

        status_t0: dict[str, str] = {}
        status_t1: dict[str, str] = {}
        for mut in mutant_by_func.get(func, []):
            mid = mut["mutant_id"]
            t0 = run_one(LOGS / f"{log_prefix}_{cid}_{mid}_t0", func, t0f, mut)
            t1 = run_one(LOGS / f"{log_prefix}_{cid}_{mid}_t1", func, t1f, mut)
            status_t0[mid], status_t1[mid] = t0.status, t1.status
            matrix_rows.append({
                "case_id": cid, "mutant_id": mid, "function": func,
                "source": mut["source"], "t0_status": t0.status, "t1_status": t1.status,
                "t0_exit": t0.exit_code, "t1_exit": t1.exit_code,
                "t0_tests": t0.tests, "t1_tests": t1.tests,
                "t0_log": f"logs/{log_prefix}_{cid}_{mid}_t0.txt",
                "t1_log": f"logs/{log_prefix}_{cid}_{mid}_t1.txt",
                "runtime_ms": t0.elapsed_ms + t1.elapsed_ms,
                "valid": t0.status in ("KILLED", "SURVIVED") and t1.status in ("KILLED", "SURVIVED"),
                "exclusion_reason": "" if t0.status in ("KILLED", "SURVIVED") and t1.status in ("KILLED", "SURVIVED")
                                    else f"t0={t0.status};t1={t1.status}",
            })
            (LOGS / f"{log_prefix}_{cid}_{mid}_t0.txt").write_text(t0.log, encoding="utf-8")
            (LOGS / f"{log_prefix}_{cid}_{mid}_t1.txt").write_text(t1.log, encoding="utf-8")
            j0 = LOGS / f"{log_prefix}_{cid}_{mid}_t0" / "junit.xml"
            j1 = LOGS / f"{log_prefix}_{cid}_{mid}_t1" / "junit.xml"
            if j0.exists():
                (LOGS / f"{log_prefix}_{cid}_{mid}_t0_junit.xml").write_bytes(j0.read_bytes())
            if j1.exists():
                (LOGS / f"{log_prefix}_{cid}_{mid}_t1_junit.xml").write_bytes(j1.read_bytes())

        fixed_ids = {m["mutant_id"] for m in mutant_by_func[func] if m["source"] == "operator"}
        all_ids = {m["mutant_id"] for m in mutant_by_func[func]}
        full = compare_kill_sets(status_t0, status_t1)
        C = method_C(status_t0, status_t1)
        D = method_DE(status_t0, status_t1, fixed_ids)
        E = method_DE(status_t0, status_t1, all_ids)
        # supervised expected label: only benign/weakened count; uncertain -> None
        if label == "weakened":
            expected = 1
        elif label == "benign":
            expected = 0
        else:
            expected = None
        summary_rows.append({
            "case_id": cid, "function": func, "label": label,
            "label_source": case.get("label_source", ""),
            "baseline_pass": baseline_ok,
            "baseline_t0_status": base_t0.status, "baseline_t1_status": base_t1.status,
            "coverage_line0": cov0_line, "coverage_line1": cov1_line,
            "coverage_branch0": cov0["branch_percent"] if cov0 else None,
            "coverage_branch1": cov1["branch_percent"] if cov1 else None,
            "MS0": full.ms0, "MS1": full.ms1, "retention": full.retention,
            "lost_count": len(full.lost), "gained_count": len(full.gained),
            "lost_ids": ";".join(full.lost), "gained_ids": ";".join(full.gained),
            "decision": full.decision,
            "A": res_A, "B": res_B, "C": C, "D": D, "E": E,
            "expected_alert": expected if expected is not None else "",
            "unknown_count": len(full.excluded["t0_invalid"]) + len(full.excluded["t1_invalid"]) + len(full.excluded["missing_in_either"]),
        })

    if matrix_rows:
        with write_matrix.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(matrix_rows[0]))
            w.writeheader(); w.writerows(matrix_rows)
    if summary_rows:
        with write_cases.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(summary_rows[0]))
            w.writeheader(); w.writerows(summary_rows)
    return matrix_rows, summary_rows


def compute_metrics(summary_rows: list[dict]) -> dict:
    methods = ["A", "B", "C", "D", "E"]
    metrics = {"methods": {}}
    for m in methods:
        tp = fp = tn = fn = unk = 0
        for row in summary_rows:
            v = row[m]
            if row["expected_alert"] == "":  # uncertain label -> not supervised
                unk += 1
                continue
            if not row["baseline_pass"]:
                unk += 1
                continue
            exp = int(row["expected_alert"])
            if v == "UNKNOWN":
                unk += 1
                continue
            alert = 1 if v == "ALERT" else 0
            if alert and exp: tp += 1
            elif alert and not exp: fp += 1
            elif not alert and not exp: tn += 1
            else: fn += 1
        det = tp / (tp + fn) if tp + fn else None
        fpr = fp / (fp + tn) if fp + tn else None
        metrics["methods"][m] = {"TP": tp, "FP": fp, "TN": tn, "FN": fn,
                                 "unknown": unk, "detection_rate": det,
                                 "false_positive_rate": fpr,
                                 "precision": tp / (tp + fp) if tp + fp else None}
    return metrics


def main(argv: list[str] | None = None) -> None:
    global RES, LOGS
    ap = argparse.ArgumentParser(description="Run the fixed A-E + S01 experiment")
    ap.add_argument("--run-id", default=datetime.now(timezone.utc).strftime("v3_%Y%m%dT%H%M%SZ"))
    ap.add_argument("--out", help="output directory (default results/runs/<run-id>)")
    args = ap.parse_args(argv)
    RES = Path(args.out).resolve() if args.out else (ROOT / "results" / "runs" / args.run_id)
    LOGS = RES / "logs"
    RES.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)

    started_wall = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()
    print(f"RUN_ID={args.run_id} OUT={RES}", flush=True)
    # P0 fix: integrity pre-flight
    integ = verify_manifest(ROOT)
    if not integ.ok:
        print("INTEGRITY FAILED; aborting experiment:", integ.failures)
        raise SystemExit(2)
    print(f"[{datetime.now(timezone.utc).isoformat()}] integrity OK ({integ.checked} checks)")

    manifest = json.loads((ROOT / "mutants" / "manifest.json").read_text(encoding="utf-8"))
    records = [r for r in manifest["records"] if r["status"] == "valid"]
    cm = json.loads((ROOT / "fixtures" / "cases" / "case_manifest.json").read_text(encoding="utf-8"))
    cases = cm["cases"]
    print(f"[{datetime.now(timezone.utc).isoformat()}] experiment start: {len(cases)} cases x {len(records)} mutants")

    _, summary_rows = run_case_set(cases, records, "v3", RES / "cases.csv", RES / "matrix.csv")

    # Artificial stress test — separate files, never mixed with supervised cases.
    stress_case = [{
        "case_id": "S01", "function": "natural_list", "label": "artificial_stress",
        "label_source": "hand_crafted (source-code killing-set design)",
        "test_path": str(ROOT / "fixtures" / "stress" / "natural_list_stress_candidate.py"),
    }]
    _, stress_summary = run_case_set(stress_case, records, "stress",
                                     RES / "stress_cases.csv", RES / "stress_matrix.csv")

    metrics = compute_metrics(summary_rows)
    elapsed_s = round(time.monotonic() - started, 3)
    metrics.update({
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_id": args.run_id,
        "started_utc": started_wall,
        "ended_utc": datetime.now(timezone.utc).isoformat(),
        "experiment_seconds": elapsed_s,
        "n_cases": len(summary_rows), "n_mutants": len(records),
        "label_revision": cm.get("revision", "unknown"),
        "integrity_checked": integ.checked,
        "baseline_all_pass": all(r["baseline_pass"] for r in summary_rows),
        "mutant_sources": {s: sum(1 for r in records if r["source"] == s)
                           for s in ("operator", "llm")},
        "note": ("Labels re-reviewed from AST source audit (v2.1); 'uncertain' cases and "
                 "failed-baseline cases excluded from supervised counts. Small sample; "
                 "no statistical significance claimed."),
    })
    (RES / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    stress_metrics = compute_metrics(stress_summary)
    srow = stress_summary[0]
    stress_metrics.update({
        "generated_at": metrics["generated_at"],
        "kind": "artificial_stress_test (NOT a naturally occurring case, NOT model-generated)",
        "case_id": "S01", "function": "natural_list",
        "MS0": srow["MS0"], "MS1": srow["MS1"],
        "lost_ids": srow["lost_ids"], "gained_ids": srow["gained_ids"],
        "decision": srow["decision"],
        "traditional_method_C": srow["C"], "oracle_method_E": srow["E"],
        "baseline_pass": srow["baseline_pass"],
        "core_claim_demonstrated": (
            srow["MS1"] is not None and srow["MS0"] is not None
            and srow["MS1"] >= srow["MS0"]
            and int(srow["lost_count"]) > 0
            and int(srow["gained_count"]) > 0
            and srow["C"] == "PASS" and srow["E"] == "ALERT"
        ),
    })
    (RES / "stress_metrics.json").write_text(json.dumps(stress_metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    run_manifest = {
        "run_id": args.run_id,
        "started_utc": started_wall,
        "ended_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": elapsed_s,
        "python": sys.version.split()[0],
        "integrity_checked": integ.checked,
        "n_cases": len(summary_rows), "n_mutants": len(records),
        "label_revision": cm.get("revision", "unknown"),
        "model": "N/A (offline fixed experiment)",
        "outputs": ["cases.csv", "matrix.csv", "metrics.json",
                    "stress_cases.csv", "stress_matrix.csv", "stress_metrics.json"],
    }
    (RES / "run_manifest.json").write_text(
        json.dumps(run_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("MAIN", json.dumps(metrics["methods"], indent=2))
    print("STRESS core_claim_demonstrated =", stress_metrics["core_claim_demonstrated"],
          "| MS", stress_metrics["MS0"], "->", stress_metrics["MS1"],
          "| lost", stress_metrics["lost_ids"], "| gained", stress_metrics["gained_ids"],
          "| C", stress_metrics["traditional_method_C"], "E", stress_metrics["oracle_method_E"])


if __name__ == "__main__":
    main()
