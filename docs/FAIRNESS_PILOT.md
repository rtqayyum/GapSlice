# Post-study baseline correction and radio-value DESIGN pilot

This package preserves every file hashed by the completed study
`contract-research-b3028473129ab446` (job 3127742). New code lives in
`contractcheck/`, separate from the frozen `contractlab/`. There is no new
research/confirmation submission endpoint. The purpose is diagnosis, baseline
repair and hypothesis development. It does not guarantee better results.

## Diagnosis from the already-inspected study

Across 2,700 workload instances, median risk-budget use is 97.09%, its 95th
percentile is 99.91%, and 61.67% of instances use at least 95% of the budget.
Median spectrum occupancy is 2.353%, its 95th percentile is 6.226%, and its
maximum is 10%. The observed solutions are primarily risk-limited. This does
not prove that a different radio/control method cannot help.

There are 8,302 radio selections: 5,414 CCC, 2,568 hold and 320 fused. Of these,
886 use a different policy than the corresponding selected no-radio candidate.
Consequently, an aggregate radio/no-radio menu contrast does not completely
isolate communication. The new pilot changes radio while fixing policy,
geometry, initial conditions, sensor streams, reference and batch shape.
The script `python -m contractcheck.diagnose --review PATH --output PATH`
reproduces these post-hoc strata and identifies the beneficiary contracts from
the local review's `metadata.json` and `allocation.json`. Those input results
are not uploaded with the source.

## Baseline corrections and their boundaries

1. The SUMO scorer and all prescribed controllers now use the same external
   quintic headway trajectory, from 1.5 s to .9/1.2 s over t=2..12 seconds.
   Native desired tau changes on that same clock. A reference trace hash verifies
   that native/custom scoring actually uses identical changing references.
   The old metric incorrectly left the native scoring reference at 1.5 s.
   Collision-only insertion checks impose the declared initial positions/speeds
   without rejecting a model whose preferred equilibrium gap is larger. Native
   runtime safeguards stay enabled; insertion is not a safety proof.
2. All matched primary-plant controls use the same plant, desired free-flow
   speed 35 m/s, sensors, lag/jerk/command limits, backup mechanism, physical
   target, tolerance and horizon. A second, explicitly governed-reference suite
   diagnoses the effect of policy-dependent reference progression. It must not
   be described as a common prescribed-trajectory comparison.
3. IDM's acceleration equation is unchanged. At zero closing speed,
   `D_eq=(s0+v*T)/sqrt(1-(v/v0)^4)`, so the IDM time parameter T generally differs
   from the requested physical headway. Both raw T=h and an explicitly labelled
   equilibrium mapping `T=((s0+h*v)*sqrt(1-(v/v0)^4)-s0)/v` are retained. Native
   SUMO IDM likewise has raw and mapped-tau anchors. This mapping is our service
   interface adaptation, not a newly published law.
4. The legacy lagged CBF adaptation uses the desired gap as the safety boundary.
   At equilibrium that margin is near zero; a negative conservative predecessor
   acceleration lower bound therefore commands braking. Braking can freeze the
   old reference governor. Retain that comparator and add a separately labelled
   fixed-boundary adaptation: safe headway .6 s, standstill boundary 1 m, with
   tracking goals .9/1.2 s and standstill target 2 m. These are declared synthetic
   engineering settings, not measured requirements. The shared 2-m clearance
   backup remains active. No original-paper theorem is transferred through lag,
   clipping, jerk limits or the new barrier adaptation.
5. Four predeclared parameter choices are provided to each primary controller
   family, with no final test data used for tuning. All choices and failures are
   retained. Native SUMO models use documented/default algorithms and declared
   common parameters as cross-model anchors, not identical-plant competitors.
   Native safety overrides, ideal CACC information and integration differences
   remain explicit. A common reference alone does not remove those differences.

Primary sources: [IDM author explanation](https://traffic-simulation.de/info/info_IDM.html),
[CCC/CBF equations](https://arxiv.org/abs/2309.00074),
[SUMO state changes](https://sumo.dlr.de/docs/TraCI/Change_Vehicle_State.html).

## Predeclared pilot hypothesis

At fixed policy and reference, does absent versus perfect versus frozen-coded
radio change physical outcome violations and successful headway reduction?
Perfect delivery is an optimistic counterfactual, not a mathematical upper bound
for every fixed nonlinear controller. Separate the effect of reference
progression, nominal saturation, backup interventions and the equilibrium
mismatch before proposing a new controller or spending another full campaign.

Hold the radio environment at nominal and Rician K=3 dB across both sensor
contexts. Share plant/channel/sensor RNG draws across contexts, scaling only
sensor noise bounds and the associated backup conservatism. This removes the
old bundled change of sensor uncertainty and channel model. Absent delivery
keeps profile geometry only to pair simulation clocks; this pilot does not
assign it a paid reservation or infer a fleet admission gain.

Use only the existing nominal/sensor-uncertain synthetic sensor bounds; do not add a
favorable occlusion/delay distribution without evidence. The prior AWGN lookup
is reused as a labelled diagnostic input. It is not independent new radio data.
Matched plant/sensor streams use a fresh design namespace. No independent-test
or qualification claim is made from the pilot.

The pilot contains 4 cases (N=3/5, target=.9/1.2), 2 existing sensor contexts,
2 reference modes, 8 controller variants, 4 tuning choices and the applicable
radio alternatives. There are 4,608 primary shards, each with 64 episodes
(294,912 primary episodes). Another 384 native/custom SUMO episodes use a common
prescribed reference. Total: 4,992 tasks. Raw vectors and all outcomes are saved.
A smoke preset uses much smaller counts and a shorter horizon.

The report exports fixed-policy paired reward and violation differences. It
also describes an optimistic best-local comparison chosen on these same design
data: maximize successful reward among choices with empirical violation <=5%;
otherwise minimize violation then maximize reward. This is not qualification.
Engineering discussion thresholds are a 1% relative reward difference or a
one-percentage-point violation difference, set before the pilot. They are not
significance tests, journal criteria or a filter that discards negative scenes.
Fresh independent confirmation is required for any selected final method.

## HPC execution: 32 CPUs only

The current environment is reused without installing or changing dependencies.
The launcher checks that the completed study's source/dependency fingerprint is
still identical, the original job is complete, effective QoS quota, active jobs,
project guard and shortq MaxTime. It submits HELD, records a receipt, then
releases the named job. Every srun has `--wait=0 --kill-on-bad-exit=1`.

```bash
module load slurm
cd /home/tariq.qayyum/hpc/GapSlice-OJCS &&
git pull --ff-only origin ojcs-revision-20261117 &&
bash -l hpc/fairness/prepare.sh &&
.venv-contract/bin/python -m contractcheck.launch submit
```

Allocation: one node, 32 ranks, one CPU/rank, 4G/CPU (128 GiB total), shortq's
queried maximum time (currently 2 days), no GPU. The finite pilot is much smaller
than the prior study; actual Linux duration remains unverified until execution.
There is no automatic escalation to a 480-CPU study.

Effective entrypoint is `BatchFairness`; the launcher supplies checked arguments
for `sbatch --job-name=gs_fairness_pilot --partition=shortq --nodes=1 --ntasks=32
--ntasks-per-node=32 --cpus-per-task=1 --mem-per-cpu=4G --time=<queried MaxTime>`.
All outputs, caches, dependencies and temporary files remain inside the project.
A 32-rank uneven-exit probe runs before simulations. It uses the unchanged probe
helper, which writes operational probe records to `outputs/contracts/probes/JOB`;
it never modifies the completed research study.

Monitor using the numeric ID printed by submit:

```bash
JOB_ID=REPLACE_WITH_ID
cd /home/tariq.qayyum/hpc/GapSlice-OJCS
.venv-contract/bin/python -m contractcheck.launch status --job "$JOB_ID"
sacct -j "$JOB_ID" --format=JobID,JobName%24,State,ExitCode,Elapsed,TotalCPU,MaxRSS
sstat -j "$JOB_ID.batch" --format=JobID,AveCPU,MaxRSS,MaxVMSize
tail -n 60 "logs/gs_fairness_pilot_${JOB_ID}.out" "logs/gs_fairness_pilot_${JOB_ID}.err"
```

Job mapping: `outputs/fairness/jobs/JOB.json`. Partial/final study:
`outputs/fairness/studies/fairness-pilot-FINGERPRINT/`. Each task has a required
JSON commit and (for primary episodes) SHA-256-checked NPZ. Worker counts and
fresh/reused progress are in the status command. Per-rank logs:
`logs/fairness/STUDY/JOB/rank-N.out/.err` and `progress-N.log`.

After failure, first inspect main/rank logs and accounting. Only after the named
job is terminal, run:

```bash
.venv-contract/bin/python -m contractcheck.launch recover --job FAILED_JOB_ID
.venv-contract/bin/python -m contractcheck.launch submit
```

Recovery verifies receipt, user/project identity, terminal state and exact guard
owner before archiving that owner's guard. It never cancels jobs. Committed
shards resume only with unchanged source/runtime. Report: `report.html`, full
numbers: `summary.json`, archives: `analysis_bundle.tar.gz` and
`evidence_bundle.tar.gz`, hashes: `bundle_hashes.json` in the study directory.
Full source snapshots, all negative groups and input-curve provenance are kept.

Local executable verification is recorded separately in FAIRNESS_VERIFICATION.md.
No measured vehicle/radio data, new conditional reliability guarantee, full
NR implementation or complete stability theorem is supplied by this pilot.
