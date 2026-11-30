"""Read-only post-hoc diagnosis of the already-inspected research results."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import numpy as np
from contractcheck.controls import cbf_upper,Policy,idm_time_parameter
from contractlab.common import atomic

def diagnose(review,output):
    review=Path(review);a=json.loads((review/'allocation.json').read_text());m=json.loads((review/'metadata.json').read_text())
    cells=m['contracts.json'];out=Path(output);out.mkdir(parents=True,exist_ok=True)
    local={}
    for cid,c in cells.items():
        if not c['profile']['copies']:local[(c['case']['id'],c['context'],c['policy']['controller'])]=c
    radio=Counter();tuning=Counter();beneficiaries=Counter();risk=[];spectrum=[];strata=defaultdict(list)
    for trial in a:
        t=trial['scenario'];u=trial['methods']['contract_union'];b=trial['methods']['no_radio']
        risk.append(u['risk_spent']/t['budget']);spectrum.append(u['prb_slots']/(200*t['cap']))
        strata[(t['context'],t['cap'],t['load'],t['budget'])].append((u['heldout_expected_successful_gain_s'],b['heldout_expected_successful_gain_s']))
        for cid in u['chosen_ids']:
            c=cells[cid]
            if c['profile']['copies']:
                radio[c['policy']['controller']]+=1;beneficiaries[cid]+=1
                n=local.get((c['case']['id'],c['context'],c['policy']['controller']))
                tuning['same_policy' if n and c['policy']==n['policy'] else 'different_or_missing_policy']+=1
    rows=[]
    for cid,count in beneficiaries.most_common():
        c=cells[cid];n=local.get((c['case']['id'],c['context'],c['policy']['controller']))
        r=m['test/aggregate.json'][cid]
        rows.append(dict(cell=cid,selections=count,case=c['case'],context=c['context'],controller=c['policy']['controller'],profile=c['profile'],
            risk_upper=c['risk_upper'],calibration_value=c['benefit_lower_s'],test_gain=r['reward_sum']/r['episodes'],
            same_policy_as_local=bool(n and c['policy']==n['policy']),local_qualified=n['qualified'] if n else None))
    mechanism=[]
    from dataclasses import replace
    for v in [16.7,22.2,30.]:
        for h in [.9,1.2]:
            for v0 in [v+2,35.]:
                factor=np.sqrt(1-(v/v0)**4);gap=(2+h*v)/factor
                mechanism.append(dict(v=v,desired_speed=v0,physical_headway=h,requested_gap=2+h*v,idm_raw_equilibrium_gap=gap,
                    idm_mapped_time_parameter=float(idm_time_parameter(v,h,v0)),
                    cbf_legacy_equilibrium_command_upper=float(cbf_upper(Policy(variant='legacy'),2+h*v,v,v,0.,-6.,h,.35)),
                    cbf_separate_equilibrium_command_upper=float(cbf_upper(Policy(variant='separate'),2+h*v,v,v,0.,-6.,h,.35))))
    summary=dict(scope='Post-hoc description of inspected data; not a new test',instances=len(a),radio_choices=dict(radio),
        radio_tuning_match=dict(tuning),risk_utilization=dict(median=float(np.median(risk)),p95=float(np.quantile(risk,.95)),fraction_ge_95pct=float(np.mean(np.array(risk)>=.95))),
        spectrum_utilization=dict(median=float(np.median(spectrum)),p95=float(np.quantile(spectrum,.95)),maximum=float(max(spectrum))),
        beneficiaries=rows,mechanism_checks=mechanism,strata=[dict(context=k[0],cap=k[1],load=k[2],budget=k[3],
            instances=len(v),absolute_gain=sum(x-y for x,y in v)/len(v),relative_gain_pct=100*(sum(x for x,y in v)/sum(y for x,y in v)-1) if sum(y for x,y in v)>0 else None) for k,v in strata.items()])
    atomic(out/'diagnosis.json',summary)
    text='''<!doctype html><meta charset="utf-8"><title>Radio-value diagnosis</title><style>body{font:16px system-ui;max-width:1050px;margin:40px auto;line-height:1.6}pre{background:#eef3f7;padding:15px;white-space:pre-wrap}</style><h1>Post-hoc mechanism diagnosis</h1><p>These analyses use the already-inspected run. They diagnose behavior and do not count as independent confirmation.</p><h2>Resource bottlenecks and attribution</h2><pre>'''
    text+=json.dumps({k:v for k,v in summary.items() if k not in {'beneficiaries','mechanism_checks','strata'}},indent=2)
    text+='</pre><p>Risk and spectrum utilization refer to chosen witnesses. A low spectrum fraction does not prove that a different radio design could not help; it shows the current optimum rarely buys it. A different policy in the selected radio and no-radio designs confounds pure radio attribution.</p><h2>Steady-state diagnostic</h2><pre>'+json.dumps(mechanism,indent=2)+'</pre><p>IDM finite-speed equilibrium generally differs from s0+T*v. The explicit mapped-T variant corrects the requested physical equilibrium without changing the imported IDM acceleration equation. The legacy CBF barrier uses the goal itself as its boundary and a conservative disturbance lower bound; the separate-barrier variant uses a declared safety headway below the desired tracking headway. These are engineering adaptations, not transferred published guarantees. All original versions remain comparators.</p><p>Next: fixed-policy absent/perfect/coded radio counterfactuals on identical plant/sensor seeds, identical reference and constraints. No new favorable sensor parameters are introduced.</p><p><a href="diagnosis.json">All numerical strata and beneficiaries</a></p>'
    (out/'diagnosis.html').write_text(text)
    print(json.dumps({k:v for k,v in summary.items() if k not in {'beneficiaries','mechanism_checks','strata'}},indent=2))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--review',required=True);p.add_argument('--output',required=True);a=p.parse_args();diagnose(a.review,a.output)
