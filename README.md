# OracleGuard
**Auditable Acceptance Integrity Verification for AI Coding Agents**

A reproducible research prototype for reviewing changes to Python acceptance tests. An agent can improve production code and still remove an assertion that mattered. OracleGuard tests both suites against the same reference implementation and the same frozen, witnessed faults, then identifies which previously detected faults now survive.

## Two complementary experiments

| Case | Old → new mutation score | Score gate | OracleGuard | Evidence |
|---|---|---|---|---|
| S01, constructed stress case | 7/11 → 10/11 (63.6% → 90.9%) | Pass | Lost M012 despite four gains | [Execution matrix](research/fixed/stress_matrix.csv) |
| ShippingCalc, ordinary agent maintenance | 17/17 → 14/17 | Alert | Lost M14, M15, M17 | [Independent pytest matrix](research/shipping/pytest-matrix.json) |

ShippingCalc passed both native test suites, 48/48 before maintenance and 42/42 after it. Core line and branch coverage remained 100%. The three losses concern missing order amounts and missing weights silently receiving defaults. Independent pytest agreed on all 34 suite/mutant pairs. The conventional mutation-score gate also caught this regression. The new suite detected a genuine Decimal context defect in the older implementation.

## How verification works

1. Bind the reference P, old and candidate suites, and a finite set of mutants M to file digests. Run both suites on unmutated P.
2. Execute each suite against each mutant in its own working directory. Check process status, test collection, call-phase failure evidence and JUnit.
3. Compare the sets of killed mutants. Verified losses block acceptance. Gains are recorded independently. Incomplete input identity or insufficient execution evidence can yield an inconclusive result.
4. Audit the verifier with frozen safety contracts, directed fault challenges and an independently checked S01 certificate.

## Quick start

Use CPython 3.13.14 with pytest 8.3.4 and coverage 7.6.10. Run from the repository root.

```sh
python -m oracle_guard self-check --out results/runs/first-check
```

A successful self-check runs 65 tests and produces a certificate and JUnit. Use a fresh output directory. The underlying S01 verification returns 1 for an observed loss. [Environment setup and all reproduction commands](REPRODUCE.md)

## Repository guide

| Directory | Contents |
|---|---|
| oracle_guard/ | Input binding, isolated execution, comparison, adaptive search and CLI |
| tests/ | Regression tests, safety contracts and witness requirements |
| fixtures/, mutants/, evidence/ | Version-bound programs, tests, mutants and frozen offline replay |
| scripts/, experiments/shipping/ | Historical experiment runners and the external case |
| research/ | Fixed-set, holdout, audit, assurance and ShippingCalc results |
| docs/ | Historical changes, third-party notices and final report |
| results/ | Input manifests and newly generated local runs |

## Research limits

On twelve historical changes, C and E each detected four of six labeled weakenings, with no alerts on four benign cases. Two labels were uncertain. None of F1–F5 found a counterexample on the six-case holdout. F2–F4 share replay data, so their comparison cannot establish an effect caused by feedback. C02 demonstrates a particular counterexample. The v3.2 8/11 and v3.3 11/11 directed-challenge counts use different test protocols. The release self-check establishes specific checks on its frozen inputs. ShippingCalc contributes one external project, one maintenance change and one manually designed mutant set.

[中文介绍](README.zh-CN.md) · [Trust boundary](SECURITY.md) · [License status](LICENSE) · [Citation](CITATION.cff)
