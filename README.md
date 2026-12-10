# GapSlice

Code and data for **GapSlice: Outcome Contracts for Truck Platoon Admission**.

GapSlice helps admit truck platoons that must reach a target spacing by a
deadline. A radio plan can meet a packet deadline and still fail to help
trucks reach the requested gap. GapSlice uses the maneuver itself to compare
services that use radio with services that rely on local sensing.

A service contract specifies a controller, a target spacing, a deadline and,
when used, a radio schedule. Simulation gives each contract a bound on its
chance of failure and a lower estimate of its benefit. The planner uses these
values to choose contracts within the shared risk and radio budgets. A
separate check verifies the selected schedules.

## What we found

For the 30-second deadline, 591 of 664 tested configurations met the
qualification criteria, including 402 local or coded service options.
Across 972 workloads, allowing radio as an option
increased the fleet score by 0.0221% over the qualified local menu, with
the same number of admitted platoons. Radio enabled more admissions in some
15- and 20-second cases. These results apply to the simulated operating
conditions. The package includes a cross-check in SUMO.

## Code and results

| Resource | Where to find it |
| --- | --- |
| Experiment design, simulator and analysis | [`contractreview/`](contractreview/) |
| Risk bounds, radio models and allocation code | [`contractlab/`](contractlab/) |
| Numerical data, figures and plot script | [Study results](results/reviewerfix/review-research-79b80b886eabe180/) |
| Study configuration and cluster commands | [Experiment protocol](docs/REVIEW_CLOSURE.md) and [allocation recovery](docs/REVIEW_ALLOCATION_RECOVERY.md) |

Start with the [study results](results/reviewerfix/review-research-79b80b886eabe180/README.md)
to download the numerical archive and regenerate the plots with Python, NumPy,
SciPy and Matplotlib. The results page records the study identifiers, code
commits and checks needed for reproduction.

The [archived workflows](docs/ARCHIVED_WORKFLOWS.md) document the additional
code and data in this repository.

Please use [CITATION.cff](CITATION.cff) when citing the software. The code is
available under the [MIT license](LICENSE).
