"""Actual SUMO socket check; explicit standalone invocation in verification."""
from pathlib import Path
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from contractcheck.external import episode
from gapslice.certified.safety import ensure_tables
ROOT=Path(__file__).resolve().parents[1]
table=ensure_tables(ROOT/'outputs/fairness/unit-tables')
with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as td:
    rows=[episode(Path(td)/name,name,99173,table,n=3,target=1.2,horizon=14.) for name in ['SUMO_IDM','SUMO_IDM_equilibrium','SUMO_CACC','hold']]
    assert len({r['scoring_reference_sha256'] for r in rows})==1,'Native/custom scoring references differ'
    for r in rows:print({k:r[k] for k in ['backend','physical_target_attained','peak_moving_reference_error_m','realized_gain_s','scoring_reference_sha256']})
print('PASS native and custom SUMO share the same changing scoring reference')
