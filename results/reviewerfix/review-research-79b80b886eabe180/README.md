# GapSlice study results

These files support **GapSlice: Outcome Contracts for Truck Platoon Admission**.
The study tests which controller and radio plans allow trucks to reach a target
gap by a deadline, then uses the resulting risk bounds in fleet admission.

## Main findings

- At the 30-second deadline, 591 of 664 tested configurations met the
  qualification criteria: 212 local, 190 coded and 189 ideal-delivery
  configurations. The planner offers the local and coded options.
- Across 972 workloads, the menu that allows radio and local sensing scored
  4.050110 seconds of mean fleet benefit. The qualified local menu scored
  4.049217 seconds. The difference is 0.022055%, and the admission counts match.
- Across 48 combinations of scenario and risk budget, allowing radio increased
  admissions from seven to 12 at 15 seconds and from 39 to 42 at 20 seconds.
- Radio hurt performance in some matched tests of model predictive control.
  Trucks in some SUMO scenarios with uncertain sensing missed the target.
- For the allocation method that allows local and radio plans, the 95th
  percentile of wall time is 28.227 seconds across the workloads.

The experiments use simulated vehicles, sensors and channels. The SUMO
comparison checks vehicle dynamics in a separate simulator.

## Download and reproduce the figures

Download [numerical_results.zip](numerical_results.zip) and
[reproduce_paper_figures.py](reproduce_paper_figures.py) to the same directory.
With NumPy, SciPy and Matplotlib installed, run the following from that directory.

```bash
unzip numerical_results.zip
python reproduce_paper_figures.py
```

The script reads the exported numerical results, recreates ten plots in
`source/figures/` and writes the main metrics to `paper_facts.json`. It checks
risk bounds and corrections for multiple comparisons using the stored data.

| File | Contents |
| --- | --- |
| [Headline metrics](paper_facts.json) | Paper metrics and hashes of the numerical inputs |
| [Study summary](summary.json) | Configuration counts and results by deadline |
| [Allocation CSV](allocation_summary.csv) | Fleet benefit, admission and runtime by method |
| [Deadline CSV](deadline_admissions.csv) | Admissions across scenarios and risk budgets |
| [Radio comparison CSV](matched_radio_effects.csv) | Matched comparisons by controller and outcome |
| [Figures](figures/) | Vector figures from the study |

The ZIP includes calibration and test summaries, contract choices, allocation
cases, matched comparisons, SUMO outcomes and selected trajectories. The full
raw simulation archive is stored separately.

## Reproduction details

Study `review-research-79b80b886eabe180` uses
[`contractreview/`](https://github.com/rtqayyum/GapSlice/tree/6e40bc2/contractreview)
at commit `6e40bc2`. Job `3134823` used 480 CPUs. Job `3149191` reused 963
allocation cases and recovered nine on 32 CPUs with
[`scripts/resume_review_allocation.py`](https://github.com/rtqayyum/GapSlice/blob/9987a68/scripts/resume_review_allocation.py).
Allocation times include both CPU configurations. The checks cover 177,564 task
records, 353,720 indexed files, 124 archived source files and 3,888 allocation
witnesses. See the [file manifest](manifest.json), [archive checks](bundle_verification.json)
and [allocation checks](allocation_verification.json).
