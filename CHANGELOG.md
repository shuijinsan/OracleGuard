# Changes

## 3.3

Bound release checks to frozen inputs and actual test collection. Added safety contracts, directed-fault evidence, pytest call-phase exception evidence and independent S01 certificate verification. The archived release passed 65 tests and its directed suite detected 11/11 challenges. The v3.2 independent audit found 8/11 under a different test protocol. Documented the ShippingCalc external replication and its negative and positive findings. This final packaging keeps the shipped algorithm intact.

## 3.2 and earlier

The independent v3.2 audit reproduced a non-assertion failure counted as a kill, and uncovered gaps involving preflight and anomaly handling. Earlier revisions introduced version-bound manifests, comparison on a common fixed program, offline search replay, label review and S01. [Contemporaneous change record](docs/historical-changelog.md)
