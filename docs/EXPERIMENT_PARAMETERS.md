# GapSlice experimental parameters

This guide records the simulated conditions for study `review-research-79b80b886eabe180`. All sensor and channel settings are model assumptions. The results do not establish on-road reliability.

The [study archive](https://github.com/rtqayyum/GapSlice/tree/d4c77b0cdcef6543ba3939893f4d3c9846d714fe/results/reviewerfix/review-research-79b80b886eabe180) contains `numerical_results.zip`. Inside the ZIP, start with `evidence_inputs/protocol.json` for the run configuration and `evidence_inputs/selected.json` for every retained controller, tuning index and radio profile. Use the `research` preset and the recorded namespace `review-closure-fresh-v1-c5b0c343a9cb95dc`. The SHA-256 digest of the numerical ZIP is `8c1581994596df640e4af316b99c02e86d6e58fe8484d687ed970267eed82760`.

## Primary simulation

| Quantity | Setting |
|---|---|
| Platoon | 3 or 5 trucks, each 16.5 m long |
| Episode | 50 s, request at 2 s, initial time gap 1.5 s |
| Fixed target | 0.9 or 1.2 s |
| Recovery deadlines | 15, 20, 30 and 40 s after the request, with 30 s primary |
| Integration and control | 2 ms plant step, 10 ms command update, zero-order hold, nonnegative speed |
| Initial speed | Common speed uniform on [16.7, 30] m/s plus a uniform perturbation of ±0.15 m/s per truck |
| Initial clearance | 2 m plus 1.5 s times the follower's initial speed, perturbed uniformly by ±0.25 m |
| Initial acceleration and command | Acceleration uniform on [−0.05, 0.05] m/s², command zero |
| Actuator lag | Nominal 0.35 s. Four equiprobable cases use independent uniform lags on [0.25, 0.45] s, all 0.25 s, all 0.45 s, or alternating 0.25 and 0.45 s starting with the leader |
| Command limits | [−6, 2] m/s², nominal follower jerk limit 2.5 m/s³, emergency and leader command jerk limit 8 m/s³ |
| Braking backup | 40 ms command prefix checked every 40 ms, 20 ms envelope spacing, 12 s envelope horizon with stopping tail, 9 m/s³ one-sided jerk bound, 0.15 s velocity history |

For recovery, all followers must remain within 1 m of their target clearances during the same 2 s window. The target clearance in meters is $2+h^\star v_i$ for follower $i$. Deadline failure includes late or incomplete recovery, an infeasible initial braking plan or sampled clearance below 2 m anywhere in the episode. The separate tracking event fails if absolute moving-reference error exceeds 5 m and allows the full 50 s for completion. It retains the same clearance and initial-plan checks. A failure earns zero for the corresponding event.

### Leader braking and sensing

Each braking case has probability one third. Intervals indicate uniform draws. The command ramps toward the selected target subject to the jerk limit.

| Case | Target (m/s²) | Start (s) | Duration (s) |
|---|---:|---:|---:|
| Random | [−6, −3] | [3, 8] | [1.5, 2.5] |
| Hard | −6 | [3, 8] | [1.5, 2.5] |
| Early sustained | [−6, −3] | 2.5 | 4 |

At each control update the simulator samples uniform errors between the negative and positive limits below. Both contexts use the same primary radio model.

| Context | Range (m) | Own speed (m/s) | Relative speed (m/s) | Own acceleration (m/s²) |
|---|---:|---:|---:|---:|
| Nominal | 0.10 | 0.01 | 0.04 | 0.02 |
| Uncertain | 0.30 | 0.05 | 0.15 | 0.10 |

**Prescribed reference.** Set $s=\operatorname{clip}((t-2)/10,0,1)$ and interpolate from the initial gap to the target using $10s^3-15s^4+6s^5$. The active transition lasts 10 s. The experiment uses `reference_duration_s`, even though the stored profile also has a separate `ramp_s` field of 6 s.

**Governed reference.** The desired closing rate is at most 0.15 s/s. The rate controller uses a 0.25 s time constant and limits its rate of change to 0.08 s/s². It targets zero closure before the request or whenever any of these conditions holds.

- Absolute measured tracking error reaches 1 m.
- Predecessor speed minus follower speed is at most −1.5 m/s.
- Measured follower acceleration or estimated predecessor acceleration is at most −0.75 m/s².
- Measured follower speed reaches the initial common speed plus 2 m/s.
- The braking backup intervenes.

## Controller tuning

Read down **one column** for a given tuning index. The design stage tests four coordinated settings per family. It does not combine rows independently.

| Controller and parameter | 0 | 1 | 2 | 3 |
|---|---:|---:|---:|---:|
| Hold, Radar, Fused proportional gain | 0.4 | 0.8 | 1.2 | 1.6 |
| Hold, Radar, Fused derivative gain | 1.4 | 1.8 | 2.2 | 2.6 |
| Observer bandwidth | 4 | 6 | 8 | 10 |
| IDM acceleration (m/s²) | 1 | 1.5 | 2 | 2.5 |
| IDM deceleration magnitude (m/s²) | 1.5 | 2 | 2.5 | 3 |
| CCC and CBF gap gain | 0.3 | 0.4 | 0.6 | 0.8 |
| CCC and CBF speed gain | 0.4 | 0.6 | 0.9 | 1.2 |
| CCC and CBF acceleration gain | 0.5 | 0.5 | 0.5 | 0.5 |
| CBF rate | 0.5 | 0.75 | 1 | 1.25 |
| Ploeg CACC proportional gain | 0.15 | 0.2 | 0.3 | 0.4 |
| Ploeg CACC derivative gain | 0.55 | 0.7 | 0.9 | 1.1 |
| MPC gap weight | 1 | 4 | 9 | 16 |

- **Hold** uses the latest predecessor acceleration for up to 5/30 s, then uses zero feedforward. **Radar** estimates acceleration from local observations of predecessor speed. **Fused** extrapolates the packet using estimated jerk for at most 0.15 s and weights the extrapolation by $\exp(-a_m/0.06)$ for packet age $a_m$ in seconds. The primary simulator clips the acceleration estimate to its admissible range.

  The three controllers share a tracking law. For clearance error $e=d-2-hv$ and relative speed $\Delta v=v_p-v$, the controller uses $\dot e=\Delta v-ha-\dot h v$. With nominal lag $\eta_0=0.35$ s and estimated predecessor acceleration $\hat a_p$, it requests

  $$u=a+\frac{\eta_0}{h}\left[\hat a_p-(1+2\dot h)a-\ddot h v+k_d\dot e+k_p e\right].$$

- **IDM** uses a 35 m/s desired speed and a nonnegative time parameter chosen to match the requested equilibrium clearance where feasible. At common speed $v$ and standstill gap 2 m, the equilibrium clearance is $(2+v\tau)/\sqrt{1-(v/35)^4}$, where $\tau$ is the IDM time parameter. **CCC** combines a gap-dependent desired speed, relative speed and predecessor acceleration. **CBF** limits that command using the separate barrier $d-1-0.6v$. The common braking backup remains active in the main comparison.
- **Ploeg CACC** uses the predecessor command when its age is at most 5/30 s, and zero otherwise. The adaptation holds the current reference fixed over each 10 ms control step. With $u_f$ equal to the available predecessor command plus $k_p e + k_d\dot e$, the nominal update is $u^+ = u_f + (u^- - u_f)\exp(-\Delta_c/h)$. The archive includes a separate differential-equation check in `evidence_inputs/native_ploeg.json`.
- **MPC** replans every 0.2 s over ten 0.2 s steps. It predicts clearance, own speed, predecessor speed and own acceleration with a 0.35 s lag and constant estimated predecessor acceleration. It previews the prescribed gap or holds the current governed gap. The stage cost is $w_e e^2+(v_p-v)^2+0.05u^2+0.2(\Delta u)^2$. The solver enforces command and nominal jerk limits. If the residual check fails, a constrained optimizer retries once. A second failure retains the previous command. Batch stopping can couple numerical errors, so MPC comparisons are diagnostic.

## Radio model

| Quantity | Setting |
|---|---|
| Local, coded, ideal | No messages, coded lookup, or guaranteed decoding on the same schedule. Radar and IDM are local only. Ideal delivery is a diagnostic reference |
| Radio period | 100 ms, 200 slots of 0.5 ms each, packet releases at slots 0, 80 and 140 |
| Packet | 300 bytes, two scheduled copies, 10, 20 or 40 physical resource blocks (PRBs) per copy |
| Placement | For zero-based link $\ell$, relative slots $\ell\bmod 2$ and $16+(\ell\bmod 2)$, same relative PRB offset $\lfloor\ell/2\rfloor w$ for width $w$ |
| Timing | Transmission ends within 9 ms, processing takes 1 ms. The next controller update uses the first available successful copy |
| Channel | 5.9 GHz, 23 dBm desired power, two fully overlapping 23 dBm interferers at 300 m each, 9 dB noise figure |
| Fading | Rician factor 3 dB, shadowing standard deviation 2.5 dB, coherence time 2 ms, coherence bandwidth 8 PRBs, inter-release correlation 0.3, cross-link parameter 0.2 |
| Decoder | Frozen coded AWGN lookup using py3gpp, 54 fitting and 54 held-out points, 256 blocks per point, one-sided 99.9% binomial upper limits |

## Selection and evaluation

| Stage | Configurations | Episodes per configuration | Total episodes |
|---|---:|---:|---:|
| Design | 2,384 | 64 | 152,576 |
| Calibration | 664 | 4,096 | 2,719,744 |
| Held-out test | 664 | 4,096 | 2,719,744 |
| Diagnostics | 78 | 256 | 19,968 |
| SUMO transfer | 38 | 32 | 1,216 |

Design, calibration and testing use separate random streams. The primary simulation uses batches of 32. The research preset sets a 50 s episode horizon. The 40 s generic simulator default does not apply to this run. Both sensing contexts use a primary Rician factor of 3 dB. Matched comparisons share physical conditions within each split. The design stage minimizes the 30 s failure rate separately for local and coded operation, breaking ties by higher mean reward, then lower tuning index and smaller PRB width. It retains matched input modes where applicable and removes duplicates.

Calibration covers 664 configurations and five events, giving 3,320 contracts. Failure and benefit bounds each receive a family error allowance of 0.025. The implementation rounds the one-sided binomial risk bound upward on a grid of one million units, adds one unit up to a maximum probability of one and verifies the tail inequality. It rounds the Hoeffding lower benefit bound down to integer microseconds. Qualification requires a risk bound of at most 5% and positive integer benefit. The analysis applies a joint Holm adjustment to 2,040 fixed-policy and 358 selected-policy paired tests at 0.05. The 96 diagnostic tests form a separate family.

**Fixed targets.** Two platoon sizes, two target gaps, two sensing contexts and two reference rules yield 16 physical scenarios. Risk budgets of 1%, 2% and 5% give 48 equally weighted decisions per deadline. Each menu maximizes qualified integer benefit within budget, breaking ties by contract identifier. Rejection earns zero.

**Flexible fleet targets.** The original 30 s comparison uses Hold, Radar and Ploeg with governed references. The nested menus contain 0.9 and 1.2 s, then add 1.0 and 1.1 s, then use every 0.05 s from 0.9 to 1.2 s. Pool widths of 51, 106 and 212 PRBs, six loads of 8 to 256 platoons in powers of two, two sensing contexts, three menus, three budgets and seeds 0, 1 and 2 yield 972 workloads. Each request has equal probability of three or five trucks.

The original integer solver uses a 1 s search limit that excludes setup and checking. This is the placement-based implementation whose runtime is reported in the paper. Greedy selection ranks benefit relative to the sum of normalized risk and normalized PRB-slot use. The point-estimate variant replaces simultaneous bounds with empirical estimates. The later exact allocation analysis reuses the calibrated options and held-out means across all four deadlines. Its independent check uses a mixed-integer model solved with HiGHS, with one demand limit per platoon size, a risk limit and a bandwidth limit. Fleet scores sum selected test means and do not measure joint fleet failures.

## Diagnostics and transfer

- Backup and channel tests use five trucks, a 0.9 s prescribed target and uncertain sensing. The channel sweeps vary desired power over 20, 23, 26 and 29 dBm, plus a case with all transmitters at 29 dBm. Other sweeps use fixed Rician factors of 0, 3, 6 or 9 dB, varying-factor standard deviations of 1.5, 3 or 6 dB, coherence times of 0.5, 2 or 20 ms, coherence bandwidths of 1, 8 or 40 PRBs and inter-release correlations of 0, 0.3 or 0.95.
- Disturbance tests use three trucks, a fixed 1.2 s gap and 90 s episodes. Sinusoidal leader commands have amplitude 0.3 m/s² at 0.05, 0.1, 0.2 or 0.5 Hz. Hold, Ploeg and MPC use tuning 1 with local or ideal inputs.
- SUMO uses five trucks, 50 s episodes, 10 ms ballistic steps and a prescribed target of 0.9 or 1.2 s. The leader brakes from 4 to 6.5 s. Custom radio runs use 20 PRBs and zero shadowing. Custom Hold and Radar use fixed tracking gains 0.8 and 1.8. Native CACC and IDM keep their own sensing and safeguards. The transfer endpoint is attainment by episode end. The primary calibration does not transfer to SUMO.

## Source and timing provenance

The [campaign source](https://github.com/rtqayyum/GapSlice/tree/d4c77b0cdcef6543ba3939893f4d3c9846d714fe/contractreview) defines the active settings. In particular, `protocol.py` and `campaign.py` override inherited defaults. The controller implementations also use [`contractcheck/controls.py`](https://github.com/rtqayyum/GapSlice/blob/d4c77b0cdcef6543ba3939893f4d3c9846d714fe/contractcheck/controls.py), [`contractlab/baselines.py`](https://github.com/rtqayyum/GapSlice/blob/d4c77b0cdcef6543ba3939893f4d3c9846d714fe/contractlab/baselines.py) and [`gapslice/certified/observer.py`](https://github.com/rtqayyum/GapSlice/blob/d4c77b0cdcef6543ba3939893f4d3c9846d714fe/gapslice/certified/observer.py).

The archived run used commit `6e40bc2` and job `3134823` on 480 CPUs. Job `3149191` reused 963 allocation cases and recovered the remaining nine on 32 CPUs with the [allocation recovery script](https://github.com/rtqayyum/GapSlice/blob/d4c77b0cdcef6543ba3939893f4d3c9846d714fe/scripts/resume_review_allocation.py) from commit `9987a68`. Reported allocation times include both CPU configurations.
