# Reviewer-closure verification record

Date: 2026-12-01. This record concerns code/workflow verification, not paper acceptance
or successful research outcomes. No HPC connection or Slurm submission was made by
the assistant; the user executes the documented commands on the cluster.

## Real local execution

- `python -m pytest tests/test_reviewstudy.py -q -p no:cacheprovider`: 14 passed.
- Python compilation and `bash -n` checks for BatchReview and hpc/review/prepare.sh pass.
- Complete local smoke: `review-smoke-f69ad318f02975bc`, status COMPLETED.
- Stages: design 6 tasks; calibration 9; test 9; diagnostics 56; SUMO external 2;
  allocation 1. Total 83 completed task records. Smoke has two episodes per cell
  and a shortened 12-second horizon; it is not contract qualification or validation
  of the 15/20/30/40-second service budgets.
- Test-stage MPC numerical solves: 720, explicit fallback count 0. This does not
  imply a research-scale fallback rate or an embedded timing guarantee.
- Native Ploeg ideal identity residual approximately 4.44e-16; separate ODE maximum
  spacing error approximately 6.24e-13. A 0.3-second communication-delay frequency
  sweep has peak above one; the unfavorable delay response is retained.
- All 96 archived primary scientific source hashes remain unchanged.
- Final smoke includes external-outcome tables, calibration-selected strongest-local
  comparison exports and the explicitly uncertified qualification ablation.
- A separate 50-second implementation check exercised all four request-relative
  deadline endpoints, matched initial/leader hashes across local/coded/MPC modes,
  and noisy-sensing coded-radio SUMO replay. Six primary synthetic episodes and one
  external episode were used; these are not research performance estimates. Its
  MPC check used 1,000 QPs, 45 constrained-solver polishes and zero hold fallbacks.
- Archived coded-AWGN fit points were reused as the explicitly labeled local smoke
  fixture. No new physical channel measurements or NR-stack experiments occurred.
- The local SUMO test needs a localhost connection. The sandbox-restricted first
  attempt could not establish that connection; the full permitted local run passed.

## What this does not establish

HPC smoke/pilot/research, full-scale sample completion, expected cluster runtime,
statistical superiority, measured-device validity, a full NR sidelink, a nonlinear
string-stability result, faithful reproduction of a modern published MPC/slicing
system, author approval, and submission readiness remain unverified.

The research design enumerates 2,384 candidate groups (152,576 design episodes).
Actual selected-cell counts and calibration/test task counts are frozen only after
design selection; there are 4,096 calibration and 4,096 test episodes per selected
cell. No favorable result is required to complete a study. A completed same-source
HPC pilot is an infrastructure gate before the 480-CPU research submission.

The allocation case wall time includes running comparison methods, including the
uncertified diagnostic ablation. It must not be confused with a base-station cycle
or the radio packet deadline. Individual allocator times and placement columns
are also exported. No script proves a worst-case 10-ms admission deadline.

## Manuscript handling

Historical 29-dBm results are preserved. The new 23-dBm reference and isolated
sweeps are labeled pending in the reviewer revision. Do not overwrite figures or
write improved numerical claims before inspecting fresh HPC bundles. The updated
manuscript retains 12 pages, with protocol details in an expanded supplement.
