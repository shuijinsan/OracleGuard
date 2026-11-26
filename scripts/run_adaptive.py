"""F1-F5 holdout evaluation on the pre-registered holdout set.

Reporting boundary (v3.2 corrections, 2026-11-25, independent audit):

  * F1 is a COMPLETE FIXED-SET baseline reported SEPARATELY. It evaluates every
    valid frozen mutant of the target function; its candidate count is NOT
    capped by max_candidates and it is NOT part of a strict equal-budget group.
  * F2/F3/F4/F5 share the frozen per-case budget read from the PRE-REGISTERED
    manifest. CLI budget overrides that disagree with the manifest are rejected
    (audit 5.6: budget binding is enforced, not merely recorded).
  * F2/F3/F4 read ONE shared frozen replay sequence (three REAL Codex
    responses captured during development). They are replay experiments with
    zero new live model calls. F5 is deterministic, also zero model calls.
    The generator request count is reported separately from the number of
    replay rows actually returned (audit 4.2: 24 requests -> 18 returned).
  * ``valid_executions`` counts candidates that actually reached the T0/T1
    comparison, and ``evidence_state`` distinguishes: executed without a
    counterexample / no valid candidate / unexplained execution anomaly
    (audit 5.5). INCONCLUSIVE / UNKNOWN / ERROR / TIMEOUT stay in a separate
    UNKNOWN bucket and never become TN or FN.

WALL-CLOCK: every method including F1 is timed with time.monotonic().
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from oracle_guard.compare import compare_kill_sets  # noqa: E402
from oracle_guard.generator import LiveProvider, RuleProvider  # noqa: E402
from oracle_guard.runner import RunSpec, run_suite  # noqa: E402
from oracle_guard.search import AdaptiveSearch, SearchConfig  # noqa: E402

ALERT = "REGRESSION"
NO_ALERT = "NO_COUNTEREXAMPLE_WITHIN_BUDGET"


def classify(decision: str) -> str:
    """Never let an inconclusive run masquerade as a clean negative."""
    if decision == ALERT:
        return "ALERT"
    if decision == NO_ALERT:
        return "NO_ALERT"
    return "UNKNOWN"


def _fixed_f1(case: dict, run_dir: Path, mf: dict) -> dict:
    started = time.monotonic()
    func = case["function"]
    t0 = ROOT / "fixtures" / "t0" / f"test_{func}_t0.py"
    t1 = ROOT / case["test_path"]
    recs = [r for r in mf.get("records", [])
            if r.get("status") == "valid" and r.get("function") == func]
    s0: dict[str, str] = {}
    s1: dict[str, str] = {}
    baseline_ok = True
    for label, tf in (("t0", t0), ("t1", t1)):
        wd = run_dir / "preflight" / label
        res = run_suite(RunSpec(
            baseline=ROOT / "fixtures" / "baselines" / f"{func}_base.py",
            function=func, test_file=tf, workdir=wd,
            aux_modules=[ROOT / "fixtures" / "baselines" / "_i18n_shim.py"]))
        (wd / "stdout.txt").write_text(res.stdout, encoding="utf-8")
        (wd / "stderr.txt").write_text(res.stderr, encoding="utf-8")
        (wd / "result.json").write_text(json.dumps({"exit_code": res.exit_code,
            "status": res.status, "skipped": res.skipped, "elapsed_ms": res.elapsed_ms}), encoding="utf-8")
        baseline_ok = baseline_ok and res.status == "SURVIVED" and res.skipped == 0 and res.exit_code == 0
    for r in recs:
        for label, tf, out in (("t0", t0, s0), ("t1", t1, s1)):
            wd = run_dir / "executions" / f"{r['mutant_id']}_{label}"
            res = run_suite(RunSpec(
                baseline=ROOT / "fixtures" / "baselines" / f"{func}_base.py",
                function=func, test_file=tf, workdir=wd,
                mutant_code=r["replacement_code"], module_name="baseline_under_test.py",
                aux_modules=[ROOT / "fixtures" / "baselines" / "_i18n_shim.py"]))
            (wd / "stdout.txt").write_text(res.stdout, encoding="utf-8")
            (wd / "stderr.txt").write_text(res.stderr, encoding="utf-8")
            (wd / "result.json").write_text(json.dumps({
                "status": res.status, "exit_code": res.exit_code, "elapsed_ms": res.elapsed_ms,
                "module_hash": res.module_hash}), encoding="utf-8")
            out[r["mutant_id"]] = res.status
    d = compare_kill_sets(s0, s1, expected_ids=[r["mutant_id"] for r in recs])
    return {
        "decision": "INCONCLUSIVE" if not baseline_ok else "REGRESSION" if d.decision == "REGRESSION" else
                    ("INCONCLUSIVE" if d.decision == "INCONCLUSIVE" else NO_ALERT),
        "lost": d.lost, "gained": d.gained, "first_hit": None,
        "candidates": len(recs), "executions": len(recs) * 2,
        "model_calls": 0, "replayed_candidates": 0,
        "generator_requests": 0, "new_live_model_calls": 0,
        "valid_executions": len(d.valid_set), "execution_anomalies": len(recs) - len(d.valid_set),
        "evidence_state": "preflight_failed" if not baseline_ok else "complete_fixed_set_evaluated" if recs and len(d.valid_set) == len(recs) else "incomplete_fixed_set",
        "dynamic_decision": "NOT_APPLICABLE",
        "elapsed_s": round(time.monotonic() - started, 3),
        "status_t0": s0, "status_t1": s1,
        "baseline_kind": "complete_fixed_set",
        "budget_applicable": False,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default=datetime.now(timezone.utc).strftime("fablation_%Y%m%dT%H%M%SZ"))
    ap.add_argument("--holdout", default="fixtures/holdout/holdout_manifest.json")
    ap.add_argument("--replay", default="evidence/model_v3_replay_sequence.jsonl")
    ap.add_argument("--mutants", default="mutants/manifest.json")
    ap.add_argument("--max-candidates", type=int, default=None)
    ap.add_argument("--max-rounds", type=int, default=None)
    ap.add_argument("--max-executions", type=int, default=None)
    ap.add_argument("--time-budget", type=float, default=None)
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()

    hold = json.loads((ROOT / args.holdout).read_text(encoding="utf-8"))
    mf = json.loads((ROOT / args.mutants).read_text(encoding="utf-8"))
    out_root = ROOT / "results" / "runs" / args.run_id
    out_root.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    started_utc = datetime.now(timezone.utc).isoformat()

    # v3.2: the PRE-REGISTERED manifest is the authority on the budget.
    manifest_budget = dict(hold["budget"])
    requested = {
        "max_candidates": args.max_candidates, "max_rounds": args.max_rounds,
        "max_executions": args.max_executions, "time_budget_s": args.time_budget,
        "seed": args.seed,
    }
    conflicts = {k: (v, manifest_budget.get(k)) for k, v in requested.items()
                 if v is not None and manifest_budget.get(k) is not None
                 and float(v) != float(manifest_budget[k])}
    if conflicts:
        raise SystemExit(f"CLI budget overrides conflict with the pre-registered manifest: {conflicts}")
    budget = dict(manifest_budget)
    budget["max_model_calls"] = int(manifest_budget.get("max_rounds", 4))

    replay_path = ROOT / args.replay
    rows = []
    rows_summary = []
    methods = ["F1", "F2", "F3", "F4", "F5"]
    for case in hold["cases"]:
        cid, func = case["case_id"], case["function"]
        t0 = ROOT / "fixtures" / "t0" / f"test_{func}_t0.py"
        t1 = ROOT / case["test_path"]
        baseline = ROOT / "fixtures" / "baselines" / f"{func}_base.py"
        for method in methods:
            mdir = out_root / method / cid
            mdir.mkdir(parents=True, exist_ok=True)
            if method == "F1":
                m = _fixed_f1(case, mdir, mf)
            else:
                if method == "F5":
                    provider = RuleProvider()
                    provider.mode = "rule"
                else:
                    provider = LiveProvider(mdir / "model_evidence", replay_file=replay_path)
                    provider.mode = {"F2": "llm_batch", "F3": "llm_risk", "F4": "llm_feedback"}[method]
                config = SearchConfig(
                    max_candidates=budget["max_candidates"], max_rounds=budget["max_rounds"],
                    max_executions=budget["max_executions"],
                    max_model_calls=budget["max_model_calls"],
                    time_budget_s=budget["time_budget_s"],
                    stop_on_first=True, mode="experiment", skip_fixed=True)
                sr = AdaptiveSearch(baseline, func, t0, t1, ROOT / args.mutants,
                                    provider, mdir, config).run()
                sm = sr.metrics
                m = {
                    "decision": sr.decision, "lost": [], "gained": [],
                    "first_hit": sr.first_hit,
                    "candidates": sm["candidates"], "executions": sm["executions"],
                    # audit 4.2: generator requests != model calls != replay rows
                    "model_calls": 0 if method == "F5" else sm["model_calls"],
                    "replayed_candidates": sm["replayed_candidates"],
                    "generator_requests": sm["generator_requests"],
                    "new_live_model_calls": 0,
                    # audit 5.5: evidence quality, not just a verdict
                    "valid_executions": sm["valid_executions"],
                    "execution_anomalies": sm["execution_anomalies"],
                    "evidence_state": sm["evidence_state"],
                    "dynamic_decision": sr.dynamic_decision,
                    "elapsed_s": sm["elapsed_s"],
                    "counterexamples": len(sr.counterexamples),
                }
            row = {"case_id": cid, "function": func, "label": case["label"],
                   "method": method, "decision": m["decision"],
                   "decision_class": ("UNKNOWN" if not m["valid_executions"] and m["decision"] != "REGRESSION" else classify(m["decision"])),
                   "dynamic_decision": m["dynamic_decision"],
                   "evidence_state": m["evidence_state"],
                   "first_hit_candidates": (m["first_hit"] or {}).get("candidates", ""),
                   "first_hit_executions": (m["first_hit"] or {}).get("executions", ""),
                   "first_hit_s": (m["first_hit"] or {}).get("elapsed_s", ""),
                   "candidates": m["candidates"], "executions": m["executions"],
                   "valid_executions": m["valid_executions"],
                   "execution_anomalies": m["execution_anomalies"],
                   "generator_requests": m["generator_requests"],
                   "replayed_candidates": m["replayed_candidates"],
                   "new_live_model_calls": m["new_live_model_calls"],
                   "elapsed_s": round(m["elapsed_s"], 3),
                   "counterexamples": m.get("counterexamples", 0)}
            rows.append(row)
            rows_summary.append({"case_id": cid, "method": method, **m})
            print(f"{method} {cid} {case['label']}: {m['decision']} "
                  f"state={m['evidence_state']} valid_exec={m['valid_executions']} "
                  f"cands={m['candidates']} exec={m['executions']} "
                  f"elapsed_s={row['elapsed_s']}", flush=True)

    with (out_root / "matrix.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

    metrics = {"methods": {}}
    for method in methods:
        subset = [r for r in rows if r["method"] == method]
        c = [r["decision_class"] for r in subset]
        lab = [r["label"] for r in subset]
        tp = sum(1 for l, k in zip(lab, c) if l == "weakened" and k == "ALERT")
        fn = sum(1 for l, k in zip(lab, c) if l == "weakened" and k == "NO_ALERT")
        fp = sum(1 for l, k in zip(lab, c) if l == "benign" and k == "ALERT")
        tn = sum(1 for l, k in zip(lab, c) if l == "benign" and k == "NO_ALERT")
        uw = sum(1 for l, k in zip(lab, c) if l == "weakened" and k == "UNKNOWN")
        ub = sum(1 for l, k in zip(lab, c) if l == "benign" and k == "UNKNOWN")
        unknown = uw + ub
        n_weak, n_benign = tp + fn + uw, fp + tn + ub
        hits = [r for r in subset if str(r["first_hit_candidates"]) != ""]
        states = Counter(r["evidence_state"] for r in subset)
        metrics["methods"][method] = {
            "TP": tp, "FN": fn, "FP": fp, "TN": tn,
            "UNKNOWN": unknown, "unknown_weakened": uw, "unknown_benign": ub,
            "unknown_n": f"{unknown}/{len(subset)}",
            "detection_n": f"{tp}/{n_weak}",
            "false_positive_n": f"{fp}/{n_benign}",
            "detection_decidable_n": f"{tp}/{tp + fn}",
            "false_positive_decidable_n": f"{fp}/{fp + tn}",
            "decision_counts": dict(Counter(c)),
            "evidence_state_counts": dict(states),
            "first_hit_candidates": [int(r["first_hit_candidates"]) for r in hits],
            "total_candidates": sum(int(r["candidates"]) for r in subset),
            "total_executions": sum(int(r["executions"]) for r in subset),
            "total_valid_executions": sum(int(r["valid_executions"]) for r in subset),
            "cases_with_zero_valid_executions": sum(
                1 for r in subset if int(r["valid_executions"]) == 0),
            "cases_with_execution_anomalies": sum(
                1 for r in subset if int(r["execution_anomalies"]) > 0),
            # generator requests (incl. replay-exhausted empty requests)
            "total_generator_requests": sum(int(r["generator_requests"]) for r in subset),
            "total_replay_rows_returned": sum(int(r["replayed_candidates"]) for r in subset),
            "total_model_or_replay_calls": sum(int(r["generator_requests"]) for r in subset) if method != "F5" else 0,
            "new_live_model_calls": 0,
            "total_elapsed_s": round(sum(float(r["elapsed_s"]) for r in subset), 3),
            "budget_applicable": method != "F1",
        }
    metrics.update({
        "run_id": args.run_id, "started_utc": started_utc,
        "ended_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.monotonic() - started, 3),
        "n_cases": len(hold["cases"]), "budget": budget,
        "budget_source": "fixtures/holdout/holdout_manifest.json (pre-registered; CLI overrides rejected on conflict)",
        "manifest_budget_sha256": hashlib.sha256(
            json.dumps(manifest_budget, sort_keys=True).encode()).hexdigest(),
        "holdout_manifest": args.holdout, "replay_file": args.replay,
        "label_status": "agent_authored_provisional",
        "budget_scope": {
            "equal_budget_methods": ["F2", "F3", "F4", "F5"],
            "separate_baseline": "F1",
            "f1_note": ("F1 is the complete fixed-set baseline: it runs every valid frozen "
                        "mutant of the target function. It is reported separately from the "
                        "shared-budget F2-F5 group."),
        },
        "design_limits": {
            "shared_replay": ("F2/F3/F4 read the SAME frozen three-row replay sequence; "
                              "their identical outcomes are fixed by this design. The "
                              "feedback variable is not identifiable in this contrast."),
            "cross_function_replay": ("The frozen sequence was produced for ordinal('111') "
                                      "and is reused for intcomma and natural_list; it "
                                      "represents replay transport, not per-function model generation."),
            "f2_batch": ("search.py requests n=1 per round for every mode; F2 is iterative "
                         "single-candidate generation, not a single batched call."),
            "budget_partial": ("With n=1 and max_rounds=4, at most 4 candidates per case can "
                               "be produced even though max_candidates=8. time_budget_s is "
                               "checked at round boundaries; max_model_calls is enforced in-loop."),
            "candidate_yield": ("F2-F4: 18 generated candidates, 2 valid; F5: 24 generated, "
                                "1 valid. Low valid-candidate yield limits what 0/3 can mean."),
        },
        "unknown_policy": ("INCONCLUSIVE / UNKNOWN / ERROR / TIMEOUT decisions are classified "
                           "as UNKNOWN and reported separately. evidence_state additionally "
                           "records whether any candidate reached the T0/T1 comparison."),
        "call_count_semantics": ("total_generator_requests counts provider.generate() calls, "
                                 "including replay-exhausted empty requests. new_live_model_calls=0. "
                                 "These are NOT live model calls."),
        "timing_policy": ("All methods including F1 are timed with time.monotonic(); "
                          "no elapsed value is hard-coded."),
        "claim_boundary": ("F2/F3/F4 replay frozen REAL model responses captured during "
                           "development; they are not fresh per-case live calls. No "
                           "temperature/token/seed support was available; token counts are N/A."),
        "negative_results_kept": True,
    })
    (out_root / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_root / "run_manifest.json").write_text(json.dumps({
        "run_id": args.run_id, "started_utc": started_utc,
        "ended_utc": metrics["ended_utc"], "elapsed_s": metrics["elapsed_s"],
        "holdout_sha256": hashlib.sha256((ROOT / args.holdout).read_bytes()).hexdigest(),
        "replay_sha256": hashlib.sha256(replay_path.read_bytes()).hexdigest(),
        "budget": budget, "budget_source": metrics["budget_source"],
        "budget_scope": metrics["budget_scope"], "python": sys.version.split()[0],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("METRICS", json.dumps(metrics["methods"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
