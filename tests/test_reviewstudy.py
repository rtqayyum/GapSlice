"""Reviewer-critical checks: physics pairing, QP feasibility, splits and safety scope."""
from dataclasses import replace
import numpy as np
import pytest
from contractreview.controls import Model,policy_for,ploeg_command,MPC
from contractreview.protocol import settings,design_groups,select,manifest,diagnostic_groups
from contractreview.native import validate
from contractreview.scaling import capacity_transfer
from contractreview.analysis import holm,paired
from gapslice.certified.profiles import Profile


def test_published_native_ploeg_identity():
    r=validate()
    assert r['ideal_frequency_identity_residual']<1e-12
    assert r['native_max_spacing_error_m']<1e-6
    assert r['sampled_frequency_maxima']['0.3']>1 # Delay degradation is retained.


def test_ploeg_update_matches_constant_input_ode():
    from scipy.integrate import solve_ivp
    exact=solve_ivp(lambda t,u:(.3+.2*1.2+.7*(-.1)-u)/.9,[0,.01],[.1],rtol=1e-11,atol=1e-12).y[0,-1]
    assert float(ploeg_command(.1,.3,1.2,-.1,.9,.01))==pytest.approx(exact,abs=1e-10)


def test_channel_model_rejects_invalid_correlation():
    with pytest.raises(ValueError):Model(k_period_correlation=1.)
    assert Model().tx_power_dbm==23 and Model().interferer_power_dbm==23


def test_fresh_stage_stream_ids_and_counterfactuals():
    cfg=settings('smoke');gs=design_groups(cfg)
    a=manifest('design',gs,cfg);b=manifest('test',gs,cfg)
    assert {t['seed'] for t in a['tasks']}.isdisjoint(t['seed'] for t in b['tasks'])
    assert len({t['seed'] for t in a['tasks']})==1


def test_nested_menus_are_strict_supersets():
    from contractreview.protocol import MENUS
    assert set(MENUS['coarse'])<set(MENUS['medium'])<set(MENUS['fine'])


def test_capacity_transfer_preserves_relative_geometry():
    from dataclasses import asdict
    p=Profile(prbs=20,copies=2,pattern='spread',cap=106)
    c=dict(id='x',profile=asdict(p))
    q=Profile(**capacity_transfer(c,212)['profile'])
    assert p.relative()==q.relative()
    with pytest.raises(ValueError):capacity_transfer(dict(id='x',profile=asdict(replace(p,pattern='hopped'))),212)


def test_mpc_equilibrium_and_command_jerk_feasibility():
    p=policy_for('mpc',1);q=MPC((1,1),p)
    z=np.zeros((1,1));v=np.full((1,1),20.);h=np.full((1,1),1.2)
    u=q.command(2+h*v,v,v,z,z,h,z)
    assert abs(u[0,0])<1e-8 and q.fallbacks==0
    u=q.command(2+h*v+2,v,v,z,z,h,z)
    assert -p.comfort_jerk*p.mpc_dt-1e-8<=u[0,0]<=p.comfort_jerk*p.mpc_dt+1e-8


def test_holm_monotonic_family_adjustment():
    assert holm([.01,.04,.2])==pytest.approx([.03,.08,.2])


def test_pairing_rejects_different_initial_conditions():
    a=dict(event_deadline30=np.zeros(2),realized_gain_seconds=np.ones(2),initial_digest_bytes=np.array([1]))
    b={**a,'initial_digest_bytes':np.array([2])}
    with pytest.raises(RuntimeError):paired(a,b,'deadline30',1,.6)


def test_resource_presets_and_no_gpu_submission_script():
    from contractreview.hpc import resources
    from contractlab.common import ROOT
    assert resources('research')==(480,32,'longq')
    text=(ROOT/'BatchReview').read_text()
    assert '--gres' not in text and '--ntasks=480' in text and '--wait=0' in text


def test_power_sweep_holds_interferers_and_random_channel_fixed():
    from contractreview.radio import Channel
    from gapslice.guard.simulator import ENVIRONMENTS
    p=Profile(n_trucks=3,h_target=1.2,prbs=20,copies=2,pattern='spread',layout='parallel',cap=106)
    def generator(name):return np.random.default_rng(sum(name.encode())+1847)
    records=[]
    for power in [23.,29.]:
        c=Channel(p,ENVIRONMENTS['nominal'],Model(tx_power_dbm=power),4,generator)
        _,r=c.step(np.full((4,2),40.),np.zeros((4,2)),{},lambda s,g:np.zeros_like(s))
        records.append(r)
    assert records[1]['sinr_db_mean']-records[0]['sinr_db_mean']==pytest.approx(6,abs=1e-10)


def test_zero_variance_k_process_matches_fixed_k():
    from contractreview.radio import Channel
    from gapslice.guard.simulator import ENVIRONMENTS
    p=Profile(n_trucks=3,h_target=1.2,prbs=20,copies=2,pattern='spread',layout='parallel',cap=106)
    def generator(name):return np.random.default_rng(sum(name.encode())+2947)
    fixed=Channel(p,ENVIRONMENTS['nominal'],Model(),3,generator)
    varying=Channel(p,ENVIRONMENTS['nominal'],Model(k_mode='varying',k_std_db=0),3,generator)
    for _ in range(4):
        a,ar=fixed.step(np.full((3,2),40.),np.zeros((3,2)),{},lambda s,g:1/(1+s))
        b,br=varying.step(np.full((3,2),40.),np.zeros((3,2)),{},lambda s,g:1/(1+s))
        assert np.array_equal(a,b) and ar==br


def test_large_error_qp_uses_feasible_polished_solution():
    p=policy_for('mpc',1);q=MPC((1,1),p)
    z=np.zeros((1,1));v=np.full((1,1),20.);h=np.full((1,1),1.2)
    command=q.command(2+h*v+5,v,v,z,z,h,z)
    assert command[0,0]==pytest.approx(.5,abs=1e-6) and q.fallbacks==0


def test_qualified_allocation_and_uncertified_ablation_stay_separate():
    from dataclasses import asdict
    from contractreview.scaling import solve_scenario
    labels={};test={}
    for n in [3,5]:
        key=f'g{n}'
        profile=Profile(n_trucks=n,h_target=.9,prbs=0,copies=0,layout='none',pattern='none',cap=106)
        labels[key]=dict(id=key,group=key,event='deadline30',context='nominal',reference='governed',target=.9,name='hold',n=n,radio='absent',
            profile=asdict(profile),qualified=True,risk_units=1000,benefit_microseconds=300000,empirical_failure_rate=0.,empirical_reward_mean=.31)
        test[key]=dict(episodes=100,events={'deadline30':dict(failures=1,reward_sum=29.)})
    g=dict(cap=51,load=8,context='nominal',menu='coarse',budget=10000,seed=1,event='deadline30',reference='governed',methods=['hold'])
    r=solve_scenario(labels,g,test)
    assert r['methods']['union']['admitted']==8
    assert r['methods']['union']['qualification_guarantee_claimed']
    assert not r['methods']['uncertified_point_ablation']['qualification_guarantee_claimed']
    assert r['methods']['union']['sum_test_marginal_risks']==pytest.approx(.08)
