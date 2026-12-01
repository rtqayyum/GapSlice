#!/bin/bash -l
set -euo pipefail
PROJECT=/home/tariq.qayyum/hpc/GapSlice-OJCS
cd "$PROJECT"
export GS_OJCS_PROJECT="$PROJECT"
source "$PROJECT/hpc/environment.sh"
PY="$PROJECT/.venv-contract/bin/python"
# No installation and no shared Conda modifications.
"$PY" -m contractreview.hpc check --preset pilot
"$PY" -m compileall -q "$PROJECT/contractreview"
"$PY" -m pytest "$PROJECT/tests/test_reviewstudy.py" -q -p no:cacheprovider
bash -n "$PROJECT/BatchReview"
bash -n "$PROJECT/hpc/review/prepare.sh"
