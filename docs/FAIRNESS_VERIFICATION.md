# Local verification of the baseline-diagnosis pilot

Actual local execution on 2026-11-30:

- Six fairness regression tests passed: common reference endpoints/derivatives,
  IDM physical-equilibrium mapping, legacy CBF preservation and separate-barrier
  slack, manifest serialization/fresh seed pairing, physical/packet metrics and
  the fixed 32-CPU entrypoint.
- Two mocked Slurm transaction checks passed: exactly 32 requested CPU ranks,
  receipt before release, and rejection before submission when the effective
  QoS CPU allowance is exceeded. These are not remote Slurm executions.
- Actual SUMO IDM, mapped IDM, CACC and custom hold simulations ran for a
  changing-reference maneuver. All four scoring-reference SHA-256 values were
  identical. Individual outcome differences were retained; the check does not
  assert that an adaptation improves every outcome.
- The complete smoke pipeline ran 38/38 tasks: 52 primary episodes in 26
  groups and 12 external SUMO episodes. Reports, 10 exact-policy paired radio
  contrasts, raw commits and both bundles were generated; bundle hashes match.
- Restart reused all 38 commits without fresh scientific simulations.
- A separate 8-episode actual coded-lookup replay ran successfully using the
  completed study's fitted points and the corrected primary simulator.
- Shared seed identities were checked across policy, tuning, reference, radio
  and sensor contexts for all 4,992 planned pilot tasks.
- Python compilation and both new shell script syntax checks passed.
- All 96 completed-study source/proof/launcher hashes remain identical to the
  archived job-3127742 protocol. Old data and old source were not rewritten.

The first local integration attempt exposed a model-dependent SUMO insertion
rejection at the requested initial gap. This was corrected using collision-only
insertion checks, explicitly recorded in the adapter and protocol; native
runtime safety safeguards remain enabled. The complete smoke and native
reference checks were then rerun successfully.

Local verification commands:

```bash
.venv-contract/bin/python -m pytest tests/test_fairness.py -q -p no:cacheprovider
.venv-contract/bin/python tests/fairness_launch_check.py
.venv-contract/bin/python tests/fairness_external_check.py
.venv-contract/bin/python -m contractcheck.campaign run --preset smoke --local
```

This package has not executed on Slurm yet. HPC/Linux duration and the full
32-rank launch/I/O probe remain to be verified by the user's pilot. All generated
plant/radio data are synthetic; this is design diagnosis, not final independent
confirmation, measured-data validation, contract qualification or a full-system
stability result. See FAIRNESS_PILOT.md for exact scope and recovery commands.
