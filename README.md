# OracleGuard
**Auditable Acceptance Integrity Verification for AI Coding Agents**

An open-source verifier for reviewing changes to Python acceptance tests. OracleGuard runs both suites against the same reference implementation and frozen, witnessed faults, then identifies which previously detected faults now survive.

## Two complementary experiments

| Case | Old → new mutation score | Score gate | OracleGuard | Evidence |
|---|---|---|---|---|
| S01, constructed stress case | 7/11 → 10/11 (63.6% → 90.9%) | Pass | Lost M012 despite four gains | [Execution matrix](research/fixed/stress_matrix.csv) |
| ShippingCalc, ordinary agent maintenance | 17/17 → 14/17 | Alert | Lost M14, M15, M17 | [Independent pytest matrix](research/shipping/pytest-matrix.json) |

ShippingCalc archived evidence reports 48/48 and 42/42 native tests, 100% line/branch coverage, and agreement across 34 independent pytest runs. These are historical single-project results from `research/shipping/` and `experiments/shipping/`, not a newly rerun benchmark or a general effectiveness claim.

## Agent MVP

The `agent-mvp` branch adds a local, standard-library web dashboard, diagnosis/repair CLI workflows, authorized repair reverification, interactive mutant matrix, Markdown/JSON reports, manifest/runtime preflight, failure evidence logs, and an offline eval traceability manifest.

```powershell
.\setup.bat
.\start_dashboard.bat
# http://127.0.0.1:8765
```

```powershell
.\run_demo.bat
```

The model can explain evidence and orchestrate tools, but the deterministic Core remains authoritative. Repairs require explicit local authorization and are reverified against the same baseline, T0, frozen mutants, and expected IDs. See [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md) and [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md).

## How verification works

1. Bind the reference P, old and candidate suites, and a finite set of mutants M to file digests. Run both suites on unmutated P.
2. Execute each suite against each mutant in its own working directory. Check process status, test collection, call-phase failure evidence and JUnit.
3. Compare the sets of killed mutants. Verified losses block acceptance. Gains are recorded independently. Incomplete input identity or insufficient execution evidence can yield an inconclusive result.
4. Audit the verifier with frozen safety contracts, directed fault challenges and an independently checked S01 certificate.

## Quick start

The project requires Python 3.10+; local verification used Python 3.13.16 and pytest 8.3.4. Run from the repository root.

```powershell
python -m pip install -e .
oracleguard check
oracleguard-agent serve
```

For the frozen Core release certificate, use a fresh output directory:

```powershell
$env:PYTHONPATH=(Get-Location).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
python -m pytest -q tests
python -m oracle_guard check
python -m oracle_guard self-check --out assurance/first-check
```

The full Agent/Core suite currently contains 100 collected tests. The release self-check runs the 65 frozen Core tests and independently verifies S01 evidence; the underlying S01 verification returns 1 for the confirmed M012 loss. [Reproduction commands](REPRODUCE.md)

## Repository guide

| Directory | Contents |
|---|---|
| oracle_guard/ | Input binding, isolated execution, comparison, adaptive search and CLI |
| tests/ | Regression tests, safety contracts and witness requirements |
| fixtures/, mutants/, evidence/ | Version-bound programs, tests, mutants and frozen offline replay |
| scripts/, experiments/shipping/ | Historical experiment runners and the external case |
| research/ | Fixed-set, holdout, audit, assurance and ShippingCalc results |
| docs/ | Technical report and third-party notices |
| results/ | Input manifests and newly generated local runs |

## Evaluation scope

On twelve historical changes, C and E each detected four of six labeled weakenings and produced no alerts on four benign cases; two labels remain under review. F1–F5 found no counterexample on the six-case holdout. F2–F4 share replay data, so their comparison measures outcomes under a common replay rather than the causal effect of feedback. C02 supplies a concrete counterexample. The v3.2 8/11 and v3.3 11/11 directed-challenge counts come from different protocols. The release self-check covers its frozen inputs. ShippingCalc covers one external project, one maintenance change and one manually designed mutant set.

[中文介绍](README.zh-CN.md) · [Acceptance](ACCEPTANCE_CRITERIA.md) · [Final report](FINAL_ACCEPTANCE_REPORT.md) · [Trust boundary](SECURITY.md) · [License status](LICENSE) · [Citation](CITATION.cff)
