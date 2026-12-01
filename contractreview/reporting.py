"""Calibration-only strongest-local selection and complete backend readout."""
from collections import defaultdict
import html,json
from pathlib import Path
import numpy as np
from contractlab.common import atomic
from contractreview.analysis import paired,holm


def choose(candidates,budget):
    eligible=[c for c in candidates if c['qualified'] and c['risk_units']<=budget]
    return min(eligible,key=lambda c:(-c['benefit_microseconds'],c['id'])) if eligible else None


def extra_evidence(study,selected,labels,test,joined):
    study=Path(study);read=lambda p:json.loads(Path(p).read_text())
    comparisons=[];cell_choices=[]
    keys=sorted({(c['n'],c['target'],c['context'],c['reference'],c['event']) for c in labels.values() if c['target'] in {.9,1.2}})
    for n,target,ctx,ref,event in keys:
      pool=[c for c in labels.values() if (c['n'],c['target'],c['context'],c['reference'],c['event'])==(n,target,ctx,ref,event) and c['radio']!='perfect']
      for budget in [10000,20000,50000]:
        local=choose([c for c in pool if c['radio']=='absent'],budget)
        wire=choose([c for c in pool if c['radio']=='coded_lookup'],budget)
        union=choose(pool,budget)
        row=dict(n=n,target=target,context=ctx,reference=ref,event=event,risk_budget=budget/1e6,
            selection='Frozen calibration lower benefit only, with qualified risk <= budget; no test selection',choices={})
        for name,c in [('best_local',local),('best_radio',wire),('union',union)]:
            if c is None:row['choices'][name]=dict(admitted=False,test_reward=0.,test_rate=None);continue
            a=test[c['group']];r=a['events'][event]
            row['choices'][name]=dict(admitted=True,id=c['id'],group=c['group'],controller=c['name'],tune=selected[c['group']]['tune'],
                calibration_reward_lower=c['benefit_lower_s'],calibration_risk_upper=c['risk_upper'],test_reward=r['reward_sum']/a['episodes'],test_rate=r['failures']/a['episodes'])
        for name,c in [('best_radio',wire),('union',union)]:
            if c is None or local is None:continue
            z=joined(study,'test',c['group']);b=joined(study,'test',local['group'])
            r=paired(z,b,event,max(1,len(selected)*15),1.5-target)
            r.update(comparison=name+'_versus_best_local',n=n,target=target,context=ctx,reference=ref,event=event,risk_budget=budget/1e6,
                group=c['group'],baseline=local['group'],selection_scope='Both choices frozen using calibration only')
            comparisons.append(r)
        cell_choices.append(row)
    # Joint adjustment across fixed-policy and calibration-selected heldout tests.
    fixed=read(study/'paired_contrasts.json');alltests=fixed+comparisons
    for row,p in zip(alltests,holm([r['exact_two_sided_p'] for r in alltests])):row['holm_adjusted_p']=p
    atomic(study/'paired_contrasts.json',fixed);atomic(study/'strongest_local_contrasts.json',comparisons);atomic(study/'strongest_local_choices.json',cell_choices)
    em=read(study/'external/manifest.json');external=[]
    for t in em['tasks']:
        r=read(study/'external/results'/f"{t['id']}.json")['external'];external.append(r)
    atomic(study/'external_results.json',external)
    grouped=defaultdict(list)
    for row in external:grouped[(row['backend'],row['radio'],row['sensor_context'],row['reference_mode'],row['target'],row['tune'])].append(row)
    ext_summary=[]
    for key,rows in sorted(grouped.items()):
        ext_summary.append(dict(backend=key[0],radio=key[1],context=key[2],reference=key[3],target=key[4],tune=key[5],episodes=len(rows),
            clearance_failures=sum(r['clearance_violation'] for r in rows),collisions=sum(r['collision_events'] for r in rows),
            attainment=sum(r['physical_target_attained'] for r in rows)/len(rows),mean_realized_headway_reduction=float(np.mean([r['realized_gain_s'] for r in rows])),
            scope='Noisy custom backend or separate native anchor; no transferred certificate'))
    atomic(study/'external_summary.json',ext_summary)
    allocation=read(study/'allocation_scaling.json');ablation=[]
    for method in ['no_radio','greedy','union','uncertified_point_ablation']:
        rr=[r for r in allocation if method in r['methods']]
        ablation.append(dict(method=method,instances=len(rr),mean_test_sum_reward=float(np.mean([r['methods'][method]['heldout_sum_cell_mean_successful_reward'] for r in rr])) if rr else 0,
            sum_test_point_risks_above_budget=sum(r['methods'][method]['sum_test_marginal_risks']>r['scenario']['budget']/1e6 for r in rr),
            scope='Reused test-cell point estimates; exceeding a budget here is not a statistical rejection of its risk label or a joint fleet observation',
            guarantee='UNCERTIFIED DIAGNOSTIC' if method=='uncertified_point_ablation' else 'Conditional qualified-catalog accounting'))
    atomic(study/'qualification_ablation.json',ablation)
    def table(rows,keys):return '<table><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in keys)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(str(r.get(k,'')))+'</td>' for k in keys)+'</tr>' for r in rows)+'</table>'
    text='<h2>Strongest-local comparisons</h2><p>Selection uses only qualified calibration labels, before inspecting test outcomes. All budgets and outcome definitions are retained. No admission is a valid outcome.</p>'+table(cell_choices,['n','target','context','reference','event','risk_budget','choices'])
    text+='<h2>Independent vehicle-backend outcomes</h2>'+table(ext_summary,['backend','radio','context','reference','target','tune','episodes','clearance_failures','collisions','attainment','mean_realized_headway_reduction','scope'])
    text+='<h2>Qualification ablation</h2>'+table(ablation,['method','instances','mean_test_sum_reward','sum_test_point_risks_above_budget','guarantee','scope'])
    return text
