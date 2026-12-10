# Completed fresh-study results

Study `review-research-79b80b886eabe180`, analyzed 10 December 2026.

The 480-CPU research job 3134823 completed simulation, calibration, testing,
diagnostics and external replay. Job 3149191 recovered nine allocation cases on
32 CPUs, reused 963 committed cases and completed analysis. All 177,564 task
records, 353,720 indexed files and 124 archived source files passed the local
integrity audit. All 3,888 allocation witnesses were reconstructed and checked.

## Main findings

- The primary 30-second event qualifies 591 of 664 cells.
- Union fleet score is 4.050110 seconds versus 4.049217 for qualified local
  admission, an aggregate increase of 0.022055%. Admission counts are identical.
- Across 48 case-budget combinations, union admits 12 versus seven locally at
  15 seconds, and 42 versus 39 at 20 seconds.
- Several matched radio-input MPC comparisons deteriorate. Noisy SUMO target
  attainment is weak in some demanding uncertain-sensing cases.
- Union allocation has p95 wall time 28.227 seconds. Timings include nine recovered
  cases with a different concurrency/memory request.

These are completed synthetic experiments with stated controller adaptations and
model boundaries. Measured deployment calibration, full NR operation, nonlinear
string stability and embedded timing remain outside the established evidence.

## Files

`summary.json` is the study's machine-readable completion/results summary.
`paper_facts.json` contains the recomputed paper metrics and numerical-input hashes.
The three CSV files provide readable allocation, deadline-admission and matched
radio-comparison tables. `figures/` contains the vector figures.
`numerical_results.zip` contains the portable complete numerical exports used by
the article plots/tables, including calibration/test aggregates, allocation cases,
contracts, selected cells, paired comparisons, external outcomes and selected
first stored trajectory arrays. The ZIP passed its CRC check.

To regenerate plots from these exports using Python with NumPy/SciPy/Matplotlib

```bash
unzip numerical_results.zip
python reproduce_paper_figures.py
```

This writes figures under `source/figures/` and recomputes `paper_facts.json` and an
HTML assessment. It performs no new simulations. Calibration risk-tail and joint
Holm adjustment checks run as part of this script.

## Code and provenance

The frozen research code is revision `6e40bc2`, under `contractreview/`. Recovery
uses `scripts/resume_review_allocation.py` at revision `9987a68`. The current branch
also carries later artifact packaging. The stored source fingerprint is the
scientific identity, independent of later README/results-only commits.

The verification JSON files record original archive hashes, checks and recovery
provenance. The full approximately 1.4-GB raw evidence archive and original 32-MB
analysis archive remain locally retained and await a permanent public deposit.
They are not included in this Git folder or in `numerical_results.zip`.

This is an author-review research artifact. It does not state journal acceptance
or final submission readiness. Confidential reviews and private reviewer-response
materials are excluded from these public results.
