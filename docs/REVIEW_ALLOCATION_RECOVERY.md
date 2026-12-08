# Finish allocation after a terminated worker step

Job 3134823 completed design, calibration, test, diagnostics and external replay.
The provided worker snapshot showed 887 of 972 allocation tasks processed before
the allocation step returned 143, corresponding to SIGTERM. The cause requires
Slurm accounting and the first error lines. Worker telemetry may lag committed files.

Run these diagnostics on HPC and retain the output

```bash
cd /home/tariq.qayyum/hpc/GapSlice-OJCS
sacct -j 3134823 --format=JobID,State,ExitCode,Elapsed,Timelimit,Reason%50,MaxRSS
head -n 60 logs/gs_revfix_research_3134823.err
grep -RniE 'error|traceback|oom|killed|fatal|timeout' \
  logs/reviewerfix/review-research-79b80b886eabe180/3134823/allocation/ | head -n 60
```

Recovery uses 32 CPU ranks on one node, 8G per CPU, no GPU, and the live longq
maximum time. Saved allocation records are reused through the original worker.
Only missing allocation tasks execute, followed by full verification, analysis,
figures, reports and bundles through the original report function. Compute times
must retain their original/recovery job and concurrency context for interpretation.

The helper is outside the frozen source set. It verifies that the exact source and
runtime match the original study, checks completed earlier-stage inventories, and
records hashes of manifests and frozen aggregate inputs before held submission.
The prior failed study status is retained in the new receipt. The scheduler must
confirm the original job is terminal and owned by this user. Any surviving guard
is archived only when owned by that confirmed job. No jobs are cancelled.

```bash
module load slurm
cd /home/tariq.qayyum/hpc/GapSlice-OJCS &&
git pull --ff-only origin ojcs-revision-20261117 &&
.venv-contract/bin/python scripts/resume_review_allocation.py submit --from-job 3134823
```

Use the numeric monitoring command printed by the submitter. Logs are
logs/gs_revfix_finish_JOB_ID.out and .err. The existing study directory and outputs
remain outputs/reviewerfix/studies/review-research-79b80b886eabe180/.
Expected final files are summary.json, report.html, analysis_bundle.tar.gz and
evidence_bundle.tar.gz. Recovery can be retried with the terminal recovery job ID
using the same helper. Successful completion and runtime require actual HPC execution.

Local checks use synthetic file inventories and simulated scheduler responses.
They exercise source mismatch, incomplete prior stages, active-job rejection,
held submission before release, allocation-only dispatch and preservation of
earlier-stage records. The generated batch passes bash -n.
