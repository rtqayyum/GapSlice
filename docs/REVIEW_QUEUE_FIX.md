# Queueing the reviewer study when the account is busy

The research request uses 480 CPUs. The observed account QoS allows 1,000 CPUs.
With 588 CPUs already occupied, Slurm can hold the new job pending until at least
68 CPUs become available, subject to node availability, priority and other limits.

The launcher now validates that the individual request fits the QoS CPU cap and
submits it held. It records the submission receipt before releasing the job.
Slurm enforces concurrent allocations. A scheduling forecast is omitted because
temporary CPU occupancy can prevent that forecast from accepting a valid queued job.

Pilot eligibility compares all scientific sources, runtime metadata and BatchReview.
Changes limited to contractreview/hpc.py are allowed after a completed pilot.
Each submitted job still records its complete exact source fingerprint, and the
batch and simulation workers enforce that fingerprint. The research study receives
a new source-derived identity after this launcher update.

Run on HPC after the completed pilot 3132300

```bash
module load slurm
cd /home/tariq.qayyum/hpc/GapSlice-OJCS &&
git pull --ff-only origin ojcs-revision-20261117 &&
.venv-contract/bin/python -m contractreview.hpc submit research
```

The request remains 15 nodes with 32 ranks each, 4G per CPU, and no GPU. The launcher
reads the current longq maximum time. A pending QOSMaxCpuPerUserLimit state is
expected while the other allocations occupy too many CPUs.

Local regression checks cover 588 active plus 480 requested CPUs, requests larger
than the cap, unverified QoS, scientific/runtime changes invalidating a pilot, and
the normal held-submission/receipt/release path. They use simulated scheduler
responses. Actual cluster acceptance and waiting time require the user's HPC run.
