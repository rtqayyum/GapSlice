#!/bin/bash -l
set -euo pipefail
PROJECT=/home/tariq.qayyum/hpc/GapSlice-OJCS
cd "$PROJECT"
export GS_OJCS_PROJECT="$PROJECT"
source "$PROJECT/hpc/environment.sh"
PY="$PROJECT/.venv-contract/bin/python"
# Reuse the already prepared environment; no installation or old-study mutation.
"$PY" -m contractlab.hpc check --preset pilot
"$PY" -m compileall -q "$PROJECT/contractcheck"
"$PY" -m pytest "$PROJECT/tests/test_fairness.py" -q -p no:cacheprovider
bash -n "$PROJECT/BatchFairness"
bash -n "$PROJECT/hpc/fairness/prepare.sh"
