# Reproduce OracleGuard 3.3

Use CPython 3.13.14 (the interpreter minor version affects AST digests). Start in a clean checkout. The PowerShell commands below use one local virtual environment. On Unix use .venv/bin/python. The offline experiments need pytest and coverage; plotting and legacy report dependencies are listed in requirements.txt.

```powershell
py -3.13 -m venv .venv
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py -VV
& $py -m pip install pytest==8.3.4 coverage==7.6.10
& $py -m oracle_guard self-check --out results/runs/first-check
& $py scripts/check_faults.py --out results/runs/contract-challenges
& $py scripts/run_all.py --run-id fixed-reproduction
& $py scripts/run_adaptive.py --run-id holdout-reproduction
& $py -m oracle_guard adaptive --provider replay --replay-file evidence/model_v3_replay_sequence.jsonl --baseline fixtures/baselines/ordinal_base.py --function ordinal --old-tests fixtures/t0/test_ordinal_t0.py --new-tests fixtures/cases/ordinal_weakened_llm.py --mutants mutants/manifest.json --out results/runs/c02-reproduction --max-candidates 3 --max-rounds 3 --max-executions 6 --search-mode experiment
& $py experiments/shipping/replay.py results/runs/shipping-reproduction
```

Use a new run name on each invocation. S01 and C02 return 1 when they verify regression, 2 for an inconclusive verification. self-check returns 0 on its expected contract. Compare the new matrices with research/fixed, research/holdout and research/shipping. F2–F4 consume the same previously recorded response rows; no live model is necessary. ShippingCalc reproduction uses the previously frozen 17 mutants, unchanged original tests, 34 independent pytest runs and native verify. Read the decisions and JUnit rather than comparing elapsed time or temporary paths.

The private delivery preserves full historical logs, raw JUnit, development requests and the original release archive. Each public comparison file is a reproducible input, an aggregate, or a privacy-reviewed extract. For the original v3.2 protocol consult audit-v32/audit_report.md in the private archive. The new contract challenges use their own protocol.
