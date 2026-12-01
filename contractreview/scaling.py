"""Nested menus, workload/resource scaling, conditional capacity transfer."""
from dataclasses import replace,asdict
import time
from contractlab.common import sha
from contractlab.allocation import allocate
from gapslice.certified.profiles import Profile
from contractreview.protocol import MENUS

def capacity_transfer(contract,cap):
    p=Profile(**contract['profile'])
    # Under the declared frequency-stationary full-overlap surrogate, translating
    # a fixed spread geometry and changing only pool edges preserves its law.
    # No transfer of hopped(cap)-dependent profiles or measured-channel claims.
    if p.copies and p.pattern!='spread':raise ValueError('Only cap-invariant spread geometry transfers')
    q=replace(p,cap=cap)
    if p.relative()!=q.relative():raise ValueError('Changed copy covariance geometry')
    q.check()
    return dict(**{k:v for k,v in contract.items() if k not in {'profile','id'}},profile=asdict(q),id=contract['id']+f'/cap{cap}',
        capacity_transfer='Declared stationary-surrogate equivalence only; relative schedule/PRBs/copies and noise bandwidth unchanged')

def manifest(cfg):
    groups={};tasks=[]
    caps=[106] if cfg['preset']=='smoke' else [51,106,212]
    loads=[8] if cfg['preset']=='smoke' else [8,16,32,64,128,256]
    contexts=['nominal'] if cfg['preset']=='smoke' else ['nominal','sensor_uncertain']
    repeats=1 if cfg['preset']=='smoke' else 2 if cfg['preset']=='pilot' else 3
    for cap in caps:
     for load in loads:
      for ctx in contexts:
       for menu in (['coarse'] if cfg['preset']=='smoke' else MENUS):
        for budget in ([.05] if cfg['preset']=='smoke' else [.01,.02,.05]):
         for seed in range(repeats):
          g=dict(cap=cap,load=load,context=ctx,menu=menu,budget=round(budget*1e6),seed=seed,event='deadline30',reference='governed',methods=['hold','radar','ploeg'])
          gid=sha(g)[:24];groups[gid]=g;r=dict(group=gid,offset=seed,episodes=0,seed=seed,id=sha(['allocation',g])[:24]);tasks.append(r)
    return dict(stage='allocation',config=cfg,groups=groups,tasks=tasks)

def solve_scenario(labels,g,test=None):
    import numpy as np
    start=time.perf_counter();rng=np.random.default_rng(g['seed']);n_values=rng.choice([3,5],g['load'])
    pool=[];point_pool=[]
    for c in labels.values():
        if c['event']!=g['event'] or c['context']!=g['context'] or c['reference']!=g['reference'] or c['target'] not in MENUS[g['menu']] or c['name'] not in g['methods'] or c['radio']=='perfect':continue
        try:c=capacity_transfer(c,g['cap'])
        except ValueError:continue
        if c['qualified']:pool.append(c)
        point_pool.append(dict(**{k:v for k,v in c.items() if k not in {'id','risk_units','benefit_microseconds'}},id=c['id']+'/uncertified-point',
            risk_units=max(1,int(np.ceil(c['empirical_failure_rate']*1e6))),benefit_microseconds=int(np.floor(c['empirical_reward_mean']*1e6)),
            diagnostic_only='No simultaneous qualification; empirical risk is not a conservative risk guarantee'))
    menus={f'p{i}':[c for c in pool if c['n']==int(n)] for i,n in enumerate(n_values)}
    local={i:[c for c in menu if c['radio']=='absent'] for i,menu in menus.items()}
    no_radio=allocate(local,g['budget'],g['cap'],time_limit=1.)
    greedy=allocate(menus,g['budget'],g['cap'],method='greedy')
    union=allocate(menus,g['budget'],g['cap'],time_limit=1.,incumbents=[no_radio['allocation'],greedy['allocation']])
    point_menus={f'p{i}':[c for c in point_pool if c['n']==int(n)] for i,n in enumerate(n_values)}
    point=allocate(point_menus,g['budget'],g['cap'],time_limit=1.)
    result={}
    for name,row in [('no_radio',no_radio),('greedy',greedy),('union',union),('uncertified_point_ablation',point)]:
        chosen=row.pop('allocation');row['chosen']=[dict(tenant=x['tenant'],contract_id=x['contract']['id'],source_group=x['contract']['group'],event=x['contract']['event'],offset=x['offset']) for x in chosen]
        if test is not None:
            row['heldout_sum_cell_mean_successful_reward']=sum(test[x['contract']['group']]['events'][g['event']]['reward_sum']/test[x['contract']['group']]['episodes'] for x in chosen)
            row['sum_test_marginal_risks']=sum(test[x['contract']['group']]['events'][g['event']]['failures']/test[x['contract']['group']]['episodes'] for x in chosen)
            row['heldout_scope']='Reused held-out cell estimates; not a joint fleet replay or confidence bound on its risk'
        row['qualification_guarantee_claimed']=name!='uncertified_point_ablation'
        result[name]=row
    return dict(scenario=g,methods=result,wall_s=time.perf_counter()-start,
        timing_scope='Measured software admission work; 1s MILP budget excludes preprocessing/bound/checking; no hard real-time promise',
        comparison_scope='Menu discretization on the common hold/radar/Ploeg catalog; not continuous-menu optimality')

def run(study,labels,cfg):
    import json
    from pathlib import Path
    from contractlab.common import atomic
    study=Path(study);m=json.loads((study/'allocation/manifest.json').read_text());rows=[]
    for t in m['tasks']:rows.append(json.loads((study/'allocation/results'/f"{t['id']}.json").read_text())['allocation'])
    atomic(study/'allocation_scaling.json',rows)
    return dict(instances=len(rows),universal_optimality=False,maximum_total_s=max((r['wall_s'] for r in rows),default=0.),
        admission_work_over_10s=sum(r['wall_s']>10 for r in rows),ten_second_scope='Illustrative planning budget, not a proven worst-case bound')
