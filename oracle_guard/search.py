"""Budgeted adaptive counterexample search with explicit execution feedback.

v3.2 independent-audit fixes (2026-11-25):

  * OVERALL safety decision keeps a confirmed fixed-set REGRESSION even when
    dynamic search finds no counterexample. The dynamic-only verdict is exposed
    separately as ``dynamic_decision``. (audit 5.3)
  * metrics record ``valid_executions``, ``execution_anomalies`` and
    ``evidence_state``. A case where no candidate reached the T0/T1 comparison
    is reported as an explicit evidence state rather than a clean verdict.
    Unexplained ERROR / TIMEOUT / INCONCLUSIVE execution pairs yield an
    INCONCLUSIVE dynamic verdict. (audit 5.5)
  * ``stop_on_first`` breaks the outer round loop in deploy mode. (audit 5.6)
  * ``max_model_calls`` is enforced inside the search loop. (audit 4.2)
  * early returns carry a complete metrics dict so experiment scripts that
    index ``metrics[...]`` keep working. (audit 5.6)
"""
from __future__ import annotations

import hashlib
import json
import tempfile
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .compare import compare_kill_sets
from .generator import Candidate, candidate_hash
from .risk_diff import risks_from_files, risks_to_dicts
from .runner import RunSpec, baseline_check, run_suite
from .validation import validate_candidate

ROOT = Path(__file__).resolve().parents[1]

DECIDABLE = {"KILLED", "SURVIVED"}


@dataclass
class SearchConfig:
    max_candidates: int = 8
    max_rounds: int = 4
    max_executions: int = 16
    max_model_calls: int = 8
    time_budget_s: float = 180.0
    stop_on_first: bool = True
    mode: str = "experiment"       # experiment | deploy
    skip_fixed: bool = False       # F2-F5: F1 already reports the fixed-set baseline


@dataclass
class SearchResult:
    decision: str                  # OVERALL safety decision (fixed OR dynamic)
    reason: str
    fixed_decision: str
    counterexamples: list[dict] = field(default_factory=list)
    first_hit: dict | None = None
    metrics: dict = field(default_factory=dict)
    events: dict = field(default_factory=dict)
    dynamic_decision: str = ""     # dynamic-search-only verdict (v3.2)


class AdaptiveSearch:
    def __init__(self, baseline: Path, function: str, t0: Path, t1: Path,
                 mutants_manifest: Path, provider, out_dir: Path, config: SearchConfig | None = None):
        self.baseline = Path(baseline).resolve()
        self.function = function
        self.t0 = Path(t0).resolve()
        self.t1 = Path(t1).resolve()
        self.mutants_manifest = Path(mutants_manifest).resolve()
        self.provider = provider
        self.out_dir = Path(out_dir).resolve()
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.config = config or SearchConfig()
        self.feedback: list[dict] = []
        self.attempts: dict[str, int] = {}
        self.seen_hashes: set[str] = set()
        self.candidates = 0
        self.executions = 0
        self.model_calls = 0
        self.generator_requests = 0
        self.replayed_candidates = 0
        self.valid_executions = 0        # candidates that reached the T0/T1 pair
        self.execution_anomalies = 0     # pairs containing ERROR/TIMEOUT/INCONCLUSIVE
        self.started = time.monotonic()
        self.started_utc = datetime.now(timezone.utc).isoformat()

    def _log(self, name: str, row: dict) -> None:
        with (self.out_dir / name).open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    def _aux(self) -> list[Path]:
        p = ROOT / "fixtures" / "baselines" / "_i18n_shim.py"
        return [p] if p.exists() else []

    def _context(self, round_no: int) -> dict:
        return {
            "function": self.function,
            "baseline_source": self.baseline.read_text(encoding="utf-8"),
            "t0_source": self.t0.read_text(encoding="utf-8"),
            "t1_source": self.t1.read_text(encoding="utf-8"),
            "round": round_no,
            "witness_hints": {"args": [], "kwargs": {}},
        }

    def _preflight(self) -> bool:
        for label, tf in (("t0", self.t0), ("t1", self.t1)):
            r = baseline_check(self.function, tf, self.baseline)
            ok = (r.status == "SURVIVED" and r.tests > 0 and r.failures == 0
                  and r.errors == 0 and r.skipped == 0 and r.exit_code == 0)
            self._log("risk_events.jsonl", {"event": "preflight", "suite": label,
                                           "status": r.status, "tests": r.tests, "ok": ok})
            if not ok:
                return False
        return True

    def _fixed(self) -> str:
        mf = json.loads(self.mutants_manifest.read_text(encoding="utf-8"))
        recs = [r for r in mf.get("records", [])
                if r.get("status") == "valid" and r.get("function") == self.function]
        if not recs:
            return "INCONCLUSIVE"
        s0: dict[str, str] = {}
        s1: dict[str, str] = {}
        for r in recs:
            mid = r["mutant_id"]
            for label, tf, out in (("t0", self.t0, s0), ("t1", self.t1, s1)):
                with tempfile.TemporaryDirectory(prefix=f"og_fixed_{mid}_{label}_") as td:
                    res = run_suite(RunSpec(
                        baseline=self.baseline, function=self.function, test_file=tf,
                        workdir=Path(td), mutant_code=r["replacement_code"],
                        aux_modules=self._aux(), module_name="baseline_under_test.py"))
                out[mid] = res.status
        d = compare_kill_sets(s0, s1, expected_ids=[r["mutant_id"] for r in recs])
        self._log("risk_events.jsonl", {"event": "fixed_set", "decision": d.decision,
                                       "lost": d.lost, "gained": d.gained})
        return d.decision

    def _select_risk(self, risks: list[dict]) -> dict:
        def score(risk):
            rid = risk["risk_id"]
            attempts = self.attempts.get(rid, 0)
            fb = 0
            for f in self.feedback[-6:]:
                if f.get("risk_id") == rid:
                    fb += {"invalid": -3, "duplicate": -3, "both_killed": -3,
                           "both_survived": -2, "gained": -2, "uncertain": 1}.get(f.get("kind", ""), 0)
            return (int(risk.get("priority", 0)) * 10 - attempts * 5 + fb,
                    risk["risk_id"])
        return sorted(risks, key=score, reverse=True)[0]

    def _run_pair(self, replacement_code: str, round_no: int = 0) -> dict:
        statuses = {}
        evidence = {}
        for label, tf in (("t0", self.t0), ("t1", self.t1)):
            with tempfile.TemporaryDirectory(prefix=f"og_adapt_{label}_") as td:
                r = run_suite(RunSpec(
                    baseline=self.baseline, function=self.function, test_file=tf,
                    workdir=Path(td), mutant_code=replacement_code,
                    aux_modules=self._aux(), module_name="baseline_under_test.py"))
            statuses[label] = r.status
            evidence[label] = {"status": r.status, "tests": r.tests, "failures": r.failures,
                               "exit_code": r.exit_code, "elapsed_ms": r.elapsed_ms,
                               "module_hash": r.module_hash,
                               "failure_evidence": r.failure_evidence,
                               "stdout": r.stdout, "stderr": r.stderr,
                               "junit_sha256": hashlib.sha256(r.junit_bytes).hexdigest()}
            evdir = self.out_dir / "executions" / f"r{round_no:02d}_{label}"
            evdir.mkdir(parents=True, exist_ok=True)
            (evdir / "stdout.txt").write_text(r.stdout, encoding="utf-8")
            (evdir / "stderr.txt").write_text(r.stderr, encoding="utf-8")
            if r.junit_bytes:
                (evdir / "junit.xml").write_bytes(r.junit_bytes)
            (evdir / "result.json").write_text(
                json.dumps(evidence[label], ensure_ascii=False, indent=2), encoding="utf-8")
            self.executions += 1
        if any(s not in DECIDABLE for s in statuses.values()):
            self.execution_anomalies += 1
        else:
            self.valid_executions += 1
        return statuses, evidence

    def _write(self, result: SearchResult, elapsed: float, round_no: int) -> None:
        (self.out_dir / "search_result.json").write_text(
            json.dumps(asdict(result), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        (self.out_dir / "run_manifest.json").write_text(json.dumps({
            "run_id": self.out_dir.name, "started_utc": self.started_utc,
            "ended_utc": datetime.now(timezone.utc).isoformat(),
            "elapsed_s": elapsed, "function": self.function,
            "baseline_sha256": hashlib.sha256(self.baseline.read_bytes()).hexdigest(),
            "t0_sha256": hashlib.sha256(self.t0.read_bytes()).hexdigest(),
            "t1_sha256": hashlib.sha256(self.t1.read_bytes()).hexdigest(),
            "provider": type(self.provider).__name__, "provider_mode": getattr(self.provider, "mode", "rule"),
            "config": asdict(self.config), "model": getattr(self.provider, "model", "N/A"),
            "metrics": result.metrics,
            "overall_decision": result.decision, "dynamic_decision": result.dynamic_decision,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    def _early(self, decision: str, reason: str, fixed: str, dynamic: str,
               evidence_state: str) -> SearchResult:
        """Early return with a COMPLETE metrics dict (audit 5.6)."""
        elapsed = round(time.monotonic() - self.started, 3)
        metrics = {
            "candidates": self.candidates, "executions": self.executions,
            "rounds": 0, "model_calls": self.model_calls, "elapsed_s": elapsed,
            "generator_requests": self.generator_requests, "replayed_candidates": self.replayed_candidates,
            "valid_candidates": 0, "counterexamples": 0, "first_hit": None,
            "feedback_rows": len(self.feedback),
            "valid_executions": self.valid_executions,
            "execution_anomalies": self.execution_anomalies,
            "evidence_state": evidence_state,
        }
        result = SearchResult(decision, reason, fixed, [], None, metrics,
                              {"out_dir": str(self.out_dir)}, dynamic)
        self._write(result, elapsed, 0)
        return result

    def run(self) -> SearchResult:
        risks_raw, meta = risks_from_files(self.t0, self.t1, self.function)
        risks = risks_to_dicts(risks_raw)
        known_ids = {r["risk_id"] for r in risks} | {"GENERIC"}
        (self.out_dir / "risk_events.jsonl").write_text("", encoding="utf-8")
        (self.out_dir / "candidate_events.jsonl").write_text("", encoding="utf-8")
        (self.out_dir / "execution_events.jsonl").write_text("", encoding="utf-8")
        (self.out_dir / "risk_profile.json").write_text(
            json.dumps({"risks": risks, "meta": meta}, ensure_ascii=False, indent=2), encoding="utf-8")

        if not self._preflight():
            return self._early("INCONCLUSIVE", "baseline preflight failed", "NOT_RUN",
                               "INCONCLUSIVE", "preflight_failed")
        fixed = "SKIPPED" if self.config.skip_fixed else self._fixed()
        if fixed == "REGRESSION" and self.config.mode == "deploy":
            return self._early("REGRESSION", "verified lost in frozen fixed set", fixed,
                               "NOT_RUN", "fixed_set_regression")

        counterexamples = []
        first_hit = None
        round_no = 0
        stop = False
        for round_no in range(1, self.config.max_rounds + 1):
            if self.candidates >= self.config.max_candidates or self.executions >= self.config.max_executions:
                break
            if self.model_calls >= self.config.max_model_calls:
                break
            if time.monotonic() - self.started > self.config.time_budget_s:
                break
            risk = self._select_risk(risks)
            self.attempts[risk["risk_id"]] = self.attempts.get(risk["risk_id"], 0) + 1
            self._log("risk_events.jsonl", {
                "event": "select", "round": round_no, "risk_id": risk["risk_id"],
                "kind": risk["kind"], "priority": risk["priority"],
                "attempts": self.attempts[risk["risk_id"]],
                "selection_note": "priority*10 - attempts*3 + recent feedback",
            })
            self.generator_requests += 1
            cands = self.provider.generate(self._context(round_no), risk, self.feedback,
                                           mode=getattr(self.provider, "mode", "rule"), n=1)
            self.replayed_candidates += sum(bool(c.replay) for c in cands)
            self.model_calls += 1 if getattr(self.provider, "mode", "rule") != "rule" else 0
            for cand in cands:
                self.candidates += 1
                ch = candidate_hash(cand)
                if ch in self.seen_hashes:
                    self.feedback.append({"risk_id": risk["risk_id"], "kind": "duplicate",
                                          "round": round_no})
                    self._log("candidate_events.jsonl", {"event": "duplicate", "hash": ch,
                                                        "round": round_no, "risk_id": risk["risk_id"]})
                    continue
                self.seen_hashes.add(ch)
                ok, reason, vrec = validate_candidate(
                    cand, self.baseline, self.function, known_ids, self.out_dir)
                self._log("candidate_events.jsonl", {"event": "candidate", "round": round_no,
                                                     "hash": ch, "valid": ok,
                                                     "reason": reason, "record": vrec})
                if not ok:
                    self.feedback.append({"risk_id": risk["risk_id"], "kind": "invalid",
                                          "reason": reason, "round": round_no})
                    continue
                if self.executions + 2 > self.config.max_executions:
                    break
                statuses, evidence = self._run_pair(vrec["replacement_code"], round_no)
                anomalous = any(s not in DECIDABLE for s in statuses.values())
                kind = ("counterexample" if statuses["t0"] == "KILLED" and statuses["t1"] == "SURVIVED"
                        else "uncertain" if anomalous
                        else f"{statuses['t0'].lower()}_{statuses['t1'].lower()}")
                if kind in ("killed_killed", "survived_survived", "survived_killed"):
                    kind = {"killed_killed": "both_killed", "survived_survived": "both_survived",
                            "survived_killed": "gained"}[kind]
                self.feedback.append({"risk_id": risk["risk_id"], "kind": kind,
                                      "t0": statuses["t0"], "t1": statuses["t1"],
                                      "round": round_no, "provided_to_next_round": True})
                exec_rec = {"round": round_no, "risk_id": risk["risk_id"], "hash": ch,
                            "statuses": statuses, "evidence": evidence,
                            "replacement_code": vrec["replacement_code"]}
                self._log("execution_events.jsonl", exec_rec)
                if kind == "counterexample":
                    ce = dict(exec_rec)
                    ce.update({"witness": vrec["witness"],
                               "original_output": vrec["original_output"],
                               "mutant_output": vrec["mutant_output"],
                               "fault_description": cand.fault_description,
                               "source": cand.source, "replay": cand.replay})
                    counterexamples.append(ce)
                    if first_hit is None:
                        first_hit = {"round": round_no, "candidates": self.candidates,
                                     "executions": self.executions,
                                     "elapsed_s": round(time.monotonic() - self.started, 3)}
                    if self.config.stop_on_first and self.config.mode == "deploy":
                        stop = True
                        break
            if stop:
                break
        elapsed = round(time.monotonic() - self.started, 3)

        if counterexamples:
            evidence_state = "counterexample_found"
        elif self.execution_anomalies:
            evidence_state = "execution_anomalies"
        elif self.valid_executions:
            evidence_state = "executed_no_counterexample"
        else:
            evidence_state = "no_valid_candidate"

        # ---- dynamic dimension (audit 5.5) --------------------------------
        if counterexamples:
            dynamic_decision = "REGRESSION"
        elif self.execution_anomalies or fixed == "INCONCLUSIVE":
            dynamic_decision = "INCONCLUSIVE"
        else:
            dynamic_decision = "NO_COUNTEREXAMPLE_WITHIN_BUDGET"

        # ---- overall dimension (audit 5.3): a confirmed fixed-set REGRESSION
        #      is preserved even when the dynamic search finds no counterexample.
        if counterexamples:
            decision, reason = "REGRESSION", "adaptive search found verified counterexample"
        elif fixed == "REGRESSION":
            decision, reason = "REGRESSION", "verified lost in frozen fixed set; dynamic search added none"
        elif dynamic_decision == "INCONCLUSIVE":
            decision, reason = "INCONCLUSIVE", "unexplained execution outcome; conservative"
        else:
            decision, reason = dynamic_decision, "budget exhausted; not a safety proof"

        metrics = {
            "candidates": self.candidates, "executions": self.executions,
            "rounds": min(round_no, self.config.max_rounds) if risks else 0,
            "model_calls": self.model_calls, "elapsed_s": elapsed,
            "generator_requests": self.generator_requests, "replayed_candidates": self.replayed_candidates,
            "valid_candidates": sum(1 for l in (self.out_dir / "candidate_events.jsonl").read_text(encoding="utf-8").splitlines() if '"valid": true' in l),
            "counterexamples": len(counterexamples), "first_hit": first_hit,
            "feedback_rows": len(self.feedback),
            "valid_executions": self.valid_executions,
            "execution_anomalies": self.execution_anomalies,
            "evidence_state": evidence_state,
        }
        result = SearchResult(decision, reason, fixed, counterexamples, first_hit, metrics,
                              {"out_dir": str(self.out_dir)}, dynamic_decision)
        self._write(result, elapsed, round_no)
        return result
