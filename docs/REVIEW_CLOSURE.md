# Fresh reviewer-closure study

Status: new executable research protocol. Only local checks/smoke results explicitly
recorded in verification reports are executed; HPC pilot/research results are pending.
Existing contractlab/contractcheck/gapslice sources and all earlier studies stay frozen.

## Scientific changes

- 23 dBm desired and external-interferer total powers are the reference. Desired-power
  sensitivity uses 20/23/26/29 dBm with fixed 23-dBm interferers; a separate all-29-dBm
  legacy case exposes the old coupled change. This declares a scenario, not a device
  or regulatory power authorization. No claim of measured representativeness.
- Isolated fixed K=0/3/6/9 dB, varying clipped K (declared standard deviations),
  coherence time/bandwidth and inter-period correlation sweeps hold other axes fixed.
- Fresh namespace and design/calibration/test splits. Candidate selection uses design
  outcomes only. Calibration labels use the complete frozen family and each declared
  event; test is untouched during selection. Counterfactuals share physical/sensor
  streams, shard shapes, reference and tuning; initial/leader hashes are checked.
- 50-second horizon, request at 2 seconds, physical target 1-m tolerance/2-second dwell.
  Report 15/20/30/40-second recovery budgets separately from 5-m moving-reference
  tracking. The primary service is deadline30. These are declared research service
  budgets; observed field recovery times do not impose universal mandatory deadlines.
- Four tuning settings per main controller family, including four declared MPC spacing-error weights;
  local/coded tunings chosen on design data are frozen with absent/coded/perfect
  counterfactuals. Radio profiles may use 10/20/40 PRBs and two copies. All valid
  negative results stay in reports. Perfect communication is not an offered deployment
  contract and is not assumed to upper-bound every nonlinear controller.
- Corrected IDM equilibrium mapping and separate CBF boundary retained. Ploeg et al.
  (ITSC 2011, DOI 10.1109/ITSC.2011.6082981), Eq.(8), kdd=0, adds a field-experimented
  published CACC kernel. Native ideal Eq.(17) and ODE identities are independently
  checked. Its noisy/lag-varying/clipped/moving-target use is explicitly an adaptation.
- A fully stated constrained linear MPC reference uses exact ZOH prediction, known prescribed-reference preview or current governed
  headway over a 2-second horizon, command/jerk bounds and ADMM residual checks plus constrained-solver polishing.
  It is OUR reference QP, not an exact reproduction of Zhang et al. or robust MPC.
  Failed QPs hold the previous command and are counted; common backup remains separate.
- An explicitly uncertified point-estimate allocation ablation drops simultaneous
  qualification while retaining the grid and arithmetic budget constraints. Its
  apparent risk labels are empirical estimates, not deployment guarantees, and its
  held-out marginal risks and reward are exported separately. It never becomes an
  incumbent of the qualified union.
- Paired shield-on/off diagnostics use identical prescribed references and exogenous
  streams. No false claim of a paired governed-reference trajectory is made.
- Predeclared first-episode traces provide clearance/error/speed/acceleration histories.
  Fixed-gap sine tests report finite-horizon acceleration energy ratios with initial
  backup validity. These observations do NOT establish nonlinear string stability.
- Corrected noisy-sensor custom controls are replayed in SUMO with explicit packet
  arrivals, plus separate native CACC/IDM anchors. The independent vehicle integrator
  is a cross-model check; native/custom information and safeguards are not identical.
  Shared radio/control components are disclosed, not called independent researcher
  replication or a complete independent radio implementation.
- Nested target menus have 2/4/7 entries over 0.9--1.2 s. Convergence/scaling compares
  the COMMON hold/radar/Ploeg family, not an unequal changing controller pool. Workload
  loads 8--256, pool capacities 51/106/212 and 1/2/5% risk budgets are benchmarked.
  A pool-capacity transfer is restricted to spread layouts with identical relative
  geometry under the declared stationary full-overlap channel. It is not valid for
  arbitrary frequency-selective measured deployments. Full schedule witnesses remain
  independently checked. The 1s MILP cap excludes preparation/bounding/checking;
  complete allocation wall time is reported against an illustrative 10s planning
  budget, with overruns counted. There is no worst-case real-time guarantee.

## Resources and commands (user executes these on HPC)

All paths are rooted at /home/tariq.qayyum/hpc/GapSlice-OJCS/.
Python: .venv-contract/bin/python; no new dependencies or shared Conda changes.
Smoke: 4 CPUs on 1 node; pilot: 32 CPUs on 1 node; research: 480 CPUs on 15 nodes
with 32 ranks/node and 4G/CPU. No GPU. Submitter queries queue maximum time
(shortq or longq) and the current QOS CPU cap, rather than assuming 1600 CPUs.
The previously observed maximums were shortq=2 days and longq=20 days; rechecked
at submission. Runtime of research is unverified until the pilot is measured.
Only a completed same-source pilot is required for research; positive results are
not a condition for launch. Do not launch full research before inspecting pilot
runtime and MPC fallback diagnostics. A study that cannot fit the queue must be
sharded/resumed rather than promised to finish.

    module load slurm
    cd /home/tariq.qayyum/hpc/GapSlice-OJCS
    git pull --ff-only origin ojcs-revision-20261117
    bash -l hpc/review/prepare.sh
    .venv-contract/bin/python -m contractreview.hpc submit smoke

After smoke completes:

    .venv-contract/bin/python -m contractreview.hpc submit pilot

After pilot completes and runtime/fallbacks are checked:

    .venv-contract/bin/python -m contractreview.hpc submit research

Monitor:

    .venv-contract/bin/python -m contractreview.hpc status --job JOB_ID
    squeue -u tariq.qayyum
    sacct -j JOB_ID --format=JobID,JobName%24,State,ExitCode,Elapsed,TotalCPU,MaxRSS,AllocTRES%30
    sstat -j JOB_ID.batch --format=JobID,AveCPU,MaxRSS,MaxVMSize
    tail -f /home/tariq.qayyum/hpc/GapSlice-OJCS/logs/gs_revfix_research_JOB_ID.out
    tail -f /home/tariq.qayyum/hpc/GapSlice-OJCS/logs/gs_revfix_research_JOB_ID.err
    grep -RniE 'error|fatal|failed|traceback|oom|killed|timeout' /home/tariq.qayyum/hpc/GapSlice-OJCS/logs/reviewerfix/

Status shows committed experiments, worker records, finished workers, fresh and
reused tasks per stage. Per-rank stdout/stderr/progress files are under
logs/reviewerfix/STUDY/JOB_ID/STAGE/. Node/task CPU utilization can also be read
from sstat -j JOB_ID --allsteps --format=JobID,NTasks,AveCPU,AveRSS,MaxRSS.
Raw records, traces, machine summary, report.html, figures and both result bundles
are under outputs/reviewerfix/studies/review-PRESET-HASH/.

Recovery (only after this project's job is confirmed terminal):

    .venv-contract/bin/python -m contractreview.hpc recover --job JOB_ID
    .venv-contract/bin/python -m contractreview.hpc submit research

No jobs are cancelled by this module. A guard is archived only after verifying
terminal accounting, ownership, job name and matching project receipt. Committed
shards are hash-verified and reused. Do not edit scientific sources while a study
is running or try to resume a different source as the same experiment.

## Remaining boundaries

This study can test the reviewer gaps; it cannot predetermine a positive outcome.
Full NR operation, measured hardware/sensor/channel evidence, nonlinear string
stability, a faithful modern published systems-level MPC/slicing reproduction,
and author signoff remain absent. The manuscript must keep those claims withdrawn
or conditional. The 12-page layout and feature ticks do not close these gaps.
