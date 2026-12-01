"""Predeclared reviewer-closure splits and one-factor sensitivities."""
from dataclasses import asdict,replace
from itertools import product
import numpy as np
from contractlab.common import sha
from contractlab.specs import CONTEXTS
from contractreview.controls import METHODS,Model,policy_for
from gapslice.certified.profiles import Profile

EVENTS=('tracking50','deadline15','deadline20','deadline30','deadline40')
MENUS={'coarse':[.9,1.2],'medium':[.9,1.,1.1,1.2],'fine':[.9,.95,1.,1.05,1.1,1.15,1.2]}

def settings(preset):
    args={'smoke':dict(design_n=2,calibration_n=2,test_n=2,diagnostic_n=2,batch=2,horizon_s=12.,external_n=1),
          'pilot':dict(design_n=8,calibration_n=16,test_n=16,diagnostic_n=8,batch=8,horizon_s=50.,external_n=2),
          'research':dict(design_n=64,calibration_n=4096,test_n=4096,diagnostic_n=256,batch=32,horizon_s=50.,external_n=32)}
    if preset not in args:raise ValueError(preset)
    return dict(preset=preset,namespace='review-closure-fresh-v1',primary_event='deadline30',events=list(EVENTS),
        tx_power_dbm=23.,interferer_power_dbm=23.,risk_family_alpha=.025,benefit_family_alpha=.025,
        sample_size_scope='Fixed precision study, not guaranteed power for the old 0.062% effect',
        deadline_scope='Declared service budgets, not mandatory deadlines from literature',
        selection='Freeze design-selected local and radio tunings, retaining exact absent/coded/perfect counterfactuals; no test-driven tuning',
        **args[preset])

def group(name,n,target,context,ref,tune,radio,prbs=20):
    p=Profile(n_trucks=n,h_target=target,prbs=prbs if radio!='absent' else 0,copies=2 if radio!='absent' else 0,
        layout='parallel' if radio!='absent' else 'none',pattern='spread' if radio!='absent' else 'none',cap=106)
    p.check()
    return dict(name=name,n=n,target=target,context=context,reference=ref,tune=tune,radio=radio,
                profile=asdict(p),policy=asdict(policy_for(name,tune)),family='main',changes={})

def identify(g):return dict(id=sha(g)[:24],**g)

def design_groups(cfg):
    result={};smoke=cfg['preset']=='smoke'
    targets=[1.2] if smoke else MENUS['fine']
    for n,target,context,ref in product([3] if smoke else [3,5],targets,['nominal'] if smoke else ['nominal','sensor_uncertain'],['prescribed'] if smoke else ['prescribed','governed']):
        fine=target not in MENUS['coarse']
        if fine and ref!='governed':continue
        methods=['hold','ploeg','mpc'] if smoke else ['hold','radar','ploeg'] if fine else METHODS
        for name in methods:
            tunes=[1] if smoke else range(4)
            for tune in tunes:
                modes=['absent'] if name in {'radar','idm_equilibrium'} else ['absent','coded_lookup']
                for radio in modes:
                    for prbs in ([20] if smoke or radio=='absent' else [10,20,40]):
                        g=identify(group(name,n,target,context,ref,tune,radio,prbs));result[g['id']]=g
    return result

def select(groups,aggregates):
    result={}
    keys=sorted({tuple(g[k] for k in ['name','n','target','context','reference']) for g in groups.values()})
    for key in keys:
        pool=[g for g in groups.values() if tuple(g[k] for k in ['name','n','target','context','reference'])==key]
        def merit(g):
            a=aggregates[g['id']];ev=a['events'].get('deadline30',dict(failures=a['failures'],reward_sum=a['successful_sum']));return (ev['failures']/a['episodes'],-ev['reward_sum']/a['episodes'],g['tune'],g['profile']['prbs'])
        local=min([g for g in pool if g['radio']=='absent'],key=merit)
        radio=[g for g in pool if g['radio']=='coded_lookup']
        best=min(radio,key=merit) if radio else None
        for g in [local]+([best] if best else []):
            for mode in ['absent']+(['coded_lookup','perfect'] if best else []):
                gg=identify(group(g['name'],g['n'],g['target'],g['context'],g['reference'],g['tune'],mode,best['profile']['prbs'] if best else 20))
                result[gg['id']]=gg
    return result

def diagnostic_groups(selected,cfg):
    out={}
    anchors=[g for g in selected.values() if g['n']==(3 if cfg['preset']=='smoke' else 5) and g['target']==(1.2 if cfg['preset']=='smoke' else .9)
             and g['context']==('nominal' if cfg['preset']=='smoke' else 'sensor_uncertain') and g['reference']=='prescribed' and g['name'] in {'hold','ploeg'}]
    for g in anchors:
        # Explicit matching anchor is included in every diagnostic namespace.
        changes=[('anchor',{}),('no_shield',{'shield':False})]
        if g['radio']=='coded_lookup':
            changes += [('power',{'tx_power_dbm':p}) for p in [20.,23.,26.,29.]]
            changes += [('legacy_power',{'tx_power_dbm':29.,'interferer_power_dbm':29.})]
            changes += [('k_fixed',{'rician_k_db':k}) for k in [0.,3.,6.,9.]]
            changes += [('k_varying',{'k_mode':'varying','k_std_db':s}) for s in [1.5,3.,6.]]
            changes += [('coherence_time',{'coherence_s':v}) for v in [.0005,.002,.02]]
            changes += [('coherence_bandwidth',{'coherence_prbs':v}) for v in [1.,8.,40.]]
            changes += [('period_correlation',{'period_correlation':v}) for v in [0.,.3,.95]]
        for family,change in changes:
            gg={**g};gg.pop('id',None);gg.update(family=family,changes=change)
            gg=identify(gg);out[gg['id']]=gg
    # Fixed-target wave tests: finite-horizon disturbance response, not a nonlinear theorem.
    for name in (['hold'] if cfg['preset']=='smoke' else ['hold','ploeg','mpc']):
      for freq in ([.1] if cfg['preset']=='smoke' else [.05,.1,.2,.5]):
        for radio in ['absent','perfect']:
            gg=group(name,3,1.2,'nominal','governed',1,radio)
            gg['profile']['h_initial']=1.2
            gg.update(family='fixed_gap_sine',changes=dict(brake_mode='sine',sine_frequency=freq,horizon_s=12. if cfg['preset']=='smoke' else 90.))
            gg=identify(gg);out[gg['id']]=gg
    return out

def manifest(stage,groups,cfg):
    n=cfg[stage+'_n'] if stage in {'design','calibration','test'} else cfg['diagnostic_n']
    rows=[]
    for gid,g in sorted(groups.items()):
        for offset in range(0,n,cfg['batch']):
            # No method/radio/power/K/shield in physical seed. Same shard shape is essential.
            seed=int(sha([cfg['namespace'],stage,g['n'],g['target'],g['context'],offset])[:12],16)
            r=dict(group=gid,offset=offset,seed=seed,episodes=min(cfg['batch'],n-offset));r['id']=sha([stage,r])[:24];rows.append(r)
    return dict(stage=stage,config=cfg,groups=groups,tasks=rows)
