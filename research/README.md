# Evidence guide

| Question | Primary evidence | Unit of observation |
|---|---|---|
| Does a scalar score lose information? | [S01 matrix](fixed/stress_matrix.csv) | One frozen mutant under two suites |
| What did methods A–E detect? | [Fixed cases](fixed/cases.csv) | One labeled test change |
| Did search work on the holdout? | [Holdout matrix](holdout/matrix.csv) | One method on one preregistered case |
| Which verifier defects escaped old tests? | [v3.2 audit matrix](audit/self_mutation_matrix.csv) | One witnessed fault under the original test protocol |
| What did the revised protocol check? | [Directed challenges](assurance/challenges.json) · [Certificate](assurance/certificate.json) | A designated failing contract or the S01 certificate |
| Did ordinary maintenance weaken tests? | [Native pytest matrix](shipping/pytest-matrix.json) · [Coverage](shipping/coverage-summary.json) | One ShippingCalc mutant under one original suite |

Raw execution artifacts may identify the local environment. The private archive preserves them unchanged. Relative historical log paths in the CSVs refer to the corresponding original run directory there. [Final research report](../docs/OracleGuard_Final_Research_Report.pdf)
