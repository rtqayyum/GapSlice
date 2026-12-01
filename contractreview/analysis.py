"""Declared event summaries, exact paired tests and illustrative trace plots."""
import math
import numpy as np
from scipy.stats import beta,binomtest
from contractlab.risk import qualify
from contractreview.protocol import EVENTS

def event_vectors(result):
    real=np.asarray(result['realized_gain_seconds'],float)
    events={'tracking50':np.asarray(result['episode_violation'],int)}
    for k,row in result['deadline_outcomes'].items():
        if row['observed']:events['deadline'+k]=np.asarray(row['episode_violation'],int)
    return real,events

def summary(result):
    real,events=event_vectors(result)
    return dict(episodes=len(real),failures=result['failures'],successful_sum=float(sum(result['successful_gain_seconds'])),
        realized_sum=float(real.sum()),clearance=result['clearance_failures'],initial_uncertified=result['initial_uncertified'],
        events={k:dict(failures=int(v.sum()),reward_sum=float((real*(1-v)).sum())) for k,v in events.items()},
        mpc=result.get('mpc_metrics'))

def contracts(selected,aggregate):
    family=len(selected)*len(EVENTS);out={}
    for gid,g in selected.items():
      for event,r in aggregate[gid]['events'].items():
        q=qualify(r['failures'],aggregate[gid]['episodes'],r['reward_sum'],1.5-g['target'],family)
        key=gid+'/'+event
        out[key]=dict(id=key,group=gid,event=event,profile=g['profile'],name=g['name'],context=g['context'],reference=g['reference'],
            n=g['n'],target=g['target'],radio=g['radio'],empirical_reward_mean=r['reward_sum']/aggregate[gid]['episodes'],empirical_failure_rate=r['failures']/aggregate[gid]['episodes'],**q,
            qualified=q['risk_upper']<=.05 and q['benefit_microseconds']>0,
            scope='Conditional on declared synthetic law; source/manifest identity carried by study, not a measured guarantee')
    return out

def holm(pvalues):
    order=sorted(range(len(pvalues)),key=lambda i:pvalues[i]);out=[0.]*len(order);last=0.
    for rank,i in enumerate(order):last=max(last,min(1.,(len(order)-rank)*pvalues[i]));out[i]=last
    return out

def paired(z,b,event,family,span):
    f=z['event_'+event].astype(int);g=b['event_'+event].astype(int)
    if not np.array_equal(z['initial_digest_bytes'],b['initial_digest_bytes']):raise RuntimeError('Physical initial/leader mismatch in paired comparison')
    dy=z['realized_gain_seconds']*(1-f)-b['realized_gain_seconds']*(1-g)
    improved=int(((f==0)&(g==1)).sum());worse=int(((f==1)&(g==0)).sum());n=len(f)
    p=binomtest(min(improved,worse),improved+worse,.5).pvalue if improved+worse else 1.
    radius=2*span*math.sqrt(math.log(2*max(1,family)/.05)/(2*n))
    return dict(episodes=n,improved=improved,worsened=worse,paired_risk_difference=float(np.mean(f-g)),
        mean_successful_reward_difference=float(dy.mean()),reward_difference_interval=[float(dy.mean()-radius),float(dy.mean()+radius)],
        exact_two_sided_p=float(p),scope='Predeclared paired held-out contrast; family-adjustment applied over exported contrasts; no universal benefit assumed')
