"""CLI entry: python -m oracle_guard <command>."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    p = argparse.ArgumentParser(prog="oracle_guard",
                                description="Verify AI-modified tests preserve fault-detection capability")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("generate", help="build frozen mutant manifest from saved model output")
    rp = sub.add_parser("run", help="run the full differential experiment (fixed dataset)")
    rp.add_argument("--offline", action="store_true", help="use frozen cache only (no model calls)")
    sub.add_parser("report", help="print summary from results/metrics.json")
    sub.add_parser("check", help="verify legacy fixed-experiment integrity")

    fp = sub.add_parser("freeze", help="explicitly create a versioned verification manifest")
    fp.add_argument("--baseline", required=True)
    fp.add_argument("--function", required=True)
    fp.add_argument("--old-tests", dest="old_tests", required=True)
    fp.add_argument("--new-tests", dest="new_tests", required=True)
    fp.add_argument("--mutants", required=True)
    fp.add_argument("--out", required=True)
    fp.add_argument("--aux", action="append", default=[], help="auxiliary module (repeatable)")

    cp = sub.add_parser("check-manifest", help="verify a versioned verification manifest")
    cp.add_argument("manifest")

    rp = sub.add_parser("preflight-manifest", help="verify bindings and run T0/T1 on the unmutated baseline")
    rp.add_argument("manifest")
    rp.add_argument("--timeout", type=int, default=60)

    from .verify_cmd import add_parser as add_verify_parser
    add_verify_parser(sub)
    from .adaptive_cmd import add_parser as add_adaptive_parser
    add_adaptive_parser(sub)

    sp = sub.add_parser('self-check', help='recompute offline acceptance evidence')
    sp.add_argument('--out', required=True, help='new evidence directory')
    args = p.parse_args()
    if args.cmd == 'self-check':
        from .selfcheck import selfcheck
        sys.exit(selfcheck(args.out))
    if args.cmd == "generate":
        from .mutants import build_manifest
        build_manifest(ROOT)
    elif args.cmd == "run":
        from scripts.run_all import main as run_main
        run_main()
    elif args.cmd == "report":
        f = ROOT / "results" / "metrics.json"
        if not f.exists():
            print("no results yet; run 'python -m oracle_guard run' first")
            return
        d = json.loads(f.read_text(encoding="utf-8"))
        print(f"cases={d['n_cases']} mutants={d['n_mutants']} seconds={d['experiment_seconds']} "
              f"baseline_all_pass={d.get('baseline_all_pass')} label_revision={d.get('label_revision')}")
        for m, s in d["methods"].items():
            print(f"  {m}: TP={s['TP']} FP={s['FP']} TN={s['TN']} FN={s['FN']} "
                  f"unknown={s['unknown']} det={s['detection_rate']} fpr={s['false_positive_rate']}")
        sf = ROOT / "results" / "stress_metrics.json"
        if sf.exists():
            sd = json.loads(sf.read_text(encoding="utf-8"))
            print(f"stress(artificial): MS {sd['MS0']}->{sd['MS1']} lost={sd['lost_ids']} "
                  f"gained={sd['gained_ids']} C={sd['traditional_method_C']} E={sd['oracle_method_E']} "
                  f"core_claim={sd['core_claim_demonstrated']}")
    elif args.cmd == "check":
        from .integrity import verify_manifest
        r = verify_manifest(ROOT)
        print("INTEGRITY", "OK" if r.ok else "FAILED", "checked", r.checked)
        for f in r.failures:
            print("  FAIL:", f)
        sys.exit(0 if r.ok else 2)
    elif args.cmd == "freeze":
        from .integrity import build_verification_manifest
        r = build_verification_manifest(
            ROOT, Path(args.baseline).resolve(), args.function,
            Path(args.old_tests).resolve(), Path(args.new_tests).resolve(),
            Path(args.mutants).resolve(), Path(args.out).resolve(),
            [Path(a).resolve() for a in args.aux])
        print("FREEZE", "OK" if r.ok else "FAILED", r.detail)
        for f in r.failures:
            print("  FAIL:", f)
        sys.exit(0 if r.ok else 2)
    elif args.cmd == "check-manifest":
        from .integrity import verify_verification_manifest
        r = verify_verification_manifest(Path(args.manifest).resolve(), ROOT)
        print("VERIFY-MANIFEST", "OK" if r.ok else "FAILED", "checked", r.checked)
        for f in r.failures:
            print("  FAIL:", f)
        sys.exit(0 if r.ok else 2)
    elif args.cmd == "preflight-manifest":
        from .preflight import runtime_preflight
        r = runtime_preflight(Path(args.manifest).resolve(), ROOT, timeout_s=args.timeout)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        sys.exit(0 if r.get("ok") else 2)
    elif args.cmd == "verify":
        from .verify_cmd import verify
        sys.exit(verify(args))
    elif args.cmd == "adaptive":
        from .adaptive_cmd import adaptive
        sys.exit(adaptive(args))


if __name__ == "__main__":
    main()
