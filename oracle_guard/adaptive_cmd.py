"""CLI for adaptive counterexample search."""
from __future__ import annotations

import argparse
from pathlib import Path

from .generator import LiveProvider, RuleProvider
from .search import AdaptiveSearch, SearchConfig


def adaptive(args: argparse.Namespace) -> int:
    root = Path(__file__).resolve().parents[1]
    baseline = Path(args.baseline).resolve()
    t0 = Path(args.old_tests).resolve()
    t1 = Path(args.new_tests).resolve()
    mf = Path(args.mutants).resolve()
    out = Path(args.out).resolve() if args.out else root / "results" / "runs" / "adaptive_default"
    out.mkdir(parents=True, exist_ok=True)

    if args.provider == "replay" and not args.replay_file:
        print("Replay requires --replay-file")
        return 2
    if args.replay_file and not Path(args.replay_file).is_file():
        print("Replay file not found")
        return 2
    if args.provider == "rule":
        provider = RuleProvider()
        provider.mode = "rule"
    else:
        provider = LiveProvider(
            out / "model_evidence", model=args.model,
            replay_file=Path(args.replay_file).resolve() if args.replay_file else None)
        provider.mode = args.provider

    config = SearchConfig(
        max_candidates=args.max_candidates, max_rounds=args.max_rounds,
        max_executions=args.max_executions, max_model_calls=args.max_model_calls,
        time_budget_s=args.time_budget, stop_on_first=not args.explore_all,
        mode=args.search_mode)
    result = AdaptiveSearch(baseline, args.function, t0, t1, mf, provider, out, config).run()

    print(f"Adaptive run: {out.name}")
    print(f"Provider={args.provider} mode={provider.mode} seed={args.seed} (model seed support: N/A)")
    print(f"Fixed-set decision : {result.fixed_decision}")
    print(f"Dynamic decision   : {result.dynamic_decision}")
    print(f"OVERALL decision   : {result.decision} — {result.reason}")
    print(f"Evidence state     : {result.metrics.get('evidence_state')}")
    print(f"Valid executions   : {result.metrics.get('valid_executions')} "
          f"(anomalies={result.metrics.get('execution_anomalies')})")
    print(f"Metrics: {result.metrics}")
    print(f"Counterexamples: {len(result.counterexamples)}")
    if result.first_hit:
        print(f"First hit: {result.first_hit}")
    # v3.2 (audit 5.3): a confirmed fixed-set REGRESSION is preserved in the
    # OVERALL decision, so the CLI returns the alert exit code even when the
    # dynamic search produced no counterexample.
    if result.decision == "REGRESSION":
        return 1
    # Budget exhaustion / inconclusive are deliberately conservative: not a pass.
    return 2


def add_parser(subparsers) -> None:
    p = subparsers.add_parser("adaptive", help="adaptive counterexample-guided acceptance search")
    p.add_argument("--baseline", required=True)
    p.add_argument("--function", required=True)
    p.add_argument("--old-tests", dest="old_tests", required=True)
    p.add_argument("--new-tests", dest="new_tests", required=True)
    p.add_argument("--mutants", required=True)
    p.add_argument("--out")
    p.add_argument("--provider", choices=["rule", "llm_batch", "llm_risk", "llm_feedback", "replay"],
                   default="rule")
    p.add_argument("--replay-file", help="JSONL of frozen REAL model candidates")
    p.add_argument("--model", default="gpt-6.2-astra")
    p.add_argument("--max-candidates", type=int, default=8)
    p.add_argument("--max-rounds", type=int, default=4)
    p.add_argument("--max-executions", type=int, default=16)
    p.add_argument("--max-model-calls", type=int, default=8)
    p.add_argument("--time-budget", type=float, default=180.0)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--search-mode", choices=["experiment", "deploy"], default="experiment")
    p.add_argument("--explore-all", action="store_true", help="continue after first counterexample")
