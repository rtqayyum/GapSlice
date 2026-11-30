"""Explicit baseline adaptations; unchanged published kernels are imported."""
from dataclasses import dataclass
import numpy as np
from contractlab.baselines import idm,ccc
from contractlab.specs import Policy as OriginalPolicy,Model as OriginalModel

@dataclass(frozen=True)
class Policy(OriginalPolicy):
    variant: str = 'standard'
    cbf_headway: float = .6
    cbf_distance: float = 1.
    cbf_rate: float = 1.

@dataclass(frozen=True)
class Model(OriginalModel):
    reference_mode: str = 'prescribed'
    reference_duration_s: float = 10.
    desired_speed_mps: float = 35.
    data_namespace: str = 'fairness-design-v1'


def reference(t,initial,target,start=2.,duration=10.):
    if duration<=0:raise ValueError('Positive reference duration required')
    x=np.clip((t-start)/duration,0.,1.);change=target-initial
    h=initial+change*(10*x**3-15*x**4+6*x**5)
    rate=change*(30*x*x-60*x**3+30*x**4)/duration
    acceleration=change*(60*x-180*x*x+120*x**3)/duration**2
    return h,rate,acceleration


def idm_time_parameter(v,physical_headway,desired_speed,standstill=2.):
    """Map a physical equilibrium gap to the IDM time parameter.

    At delta-v=0, D_eq=(s0+v*T)/sqrt(1-(v/v0)^4).
    This is our explicit parameter mapping, not a change to the IDM equation.
    A nonpositive mapping is infeasible; this pilot stays below desired speed.
    """
    v=np.asarray(v);factor=np.sqrt(np.maximum(0.,1-(v/desired_speed)**4))
    return np.maximum(0.,((standstill+physical_headway*v)*factor-standstill)/np.maximum(v,1e-8))


def cbf_upper(policy,distance,velocity,leader_velocity,own_a,lower_a,headway,eta,rate=0.,hdd=0.):
    legacy=policy.variant=='legacy'
    hs=headway if legacy else policy.cbf_headway
    s0=2. if legacy else policy.cbf_distance
    hr=rate if legacy else 0.;ha=hdd if legacy else 0.
    h=distance-s0-hs*velocity
    hd=leader_velocity-velocity-hs*own_a-hr*velocity
    w=1. if legacy else policy.cbf_rate
    return own_a+eta/hs*(lower_a-(1+2*hr)*own_a-ha*velocity+2*w*hd+w*w*h)


def adapted_nominal(policy,distance,velocity,leader_velocity,own_a,estimate,
                    lower_a,headway,desired_speed,standstill,eta,headway_rate=0.,headway_acceleration=0.):
    if policy.controller=='idm':
        tau=idm_time_parameter(velocity,headway,desired_speed,standstill) if policy.variant=='equilibrium' else headway
        return idm(distance,velocity,leader_velocity,tau,desired_speed,policy.idm_a,policy.idm_b,standstill)
    desired=ccc(distance,velocity,leader_velocity,estimate,1/headway,policy.ccc_A,policy.ccc_B,
                policy.ccc_C,standstill,speed_limit=desired_speed)
    if policy.controller=='ccc_cbf':
        desired=np.minimum(desired,cbf_upper(policy,distance,velocity,leader_velocity,own_a,lower_a,
                          headway,eta,headway_rate,headway_acceleration))
    return desired

VARIANTS={'hold':('hold','standard'),'radar':('radar','standard'),'fused':('fused','standard'),
          'idm_raw':('idm','raw'),'idm_equilibrium':('idm','equilibrium'),
          'ccc':('ccc','standard'),'cbf_legacy':('ccc_cbf','legacy'),'cbf_separate':('ccc_cbf','separate')}


def policy_for(name,tune):
    controller,variant=VARIANTS[name]
    return Policy(controller=controller,variant=variant,kp=[.4,.8,1.2,1.6][tune],
        kd=[1.4,1.8,2.2,2.6][tune],observer_bandwidth=[4.,6.,8.,10.][tune],
        idm_a=[1.,1.5,2.,2.5][tune],idm_b=[1.5,2.,2.5,3.][tune],
        ccc_A=[.3,.4,.6,.8][tune],ccc_B=[.4,.6,.9,1.2][tune],
        cbf_rate=[.5,.75,1.,1.25][tune])
