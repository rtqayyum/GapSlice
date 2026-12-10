"""Recompute paper facts and figures from the completed frozen research exports."""
from pathlib import Path
from collections import Counter,defaultdict
import hashlib,html,json,math,os
os.environ["MPLCONFIGDIR"]=str(Path(__file__).resolve().parent/".cache/matplotlib")
os.environ["XDG_CACHE_HOME"]=str(Path(__file__).resolve().parent/".cache")
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.stats import binom
P=Path(__file__).resolve().parent
D=P/'evidence_inputs';F=P/'source/figures';F.mkdir(parents=True,exist_ok=True)
read=lambda name:json.loads((D/name).read_text())
summary=read('summary.json');cells=read('cell_results.json');selected=read('selected.json');labels=read('contracts.json')
contrasts=read('paired_contrasts.json');strong=read('strongest_local_contrasts.json');choices=read('strongest_local_choices.json')
alloc=read('allocation_scaling.json');diag=read('diagnostic_summary.json');pairs=read('paired_diagnostics.json');waves=read('wave_response.json');ext=read('external_summary.json')
methods=['hold','radar','fused','idm_equilibrium','ccc','cbf_separate','ploeg','mpc']
names=['Hold','Radar','Fused','IDM eq.','CCC','Separate CBF','Ploeg','Linear MPC']
colors=['#167d9a','#ca7048','#727b85','#786da7']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,'axes.spines.right':False,'axes.labelsize':11,'legend.fontsize':9,'pdf.fonttype':42})
def save(name,fig):
 fig.savefig(F/(name+'.pdf'),bbox_inches='tight');fig.savefig(F/(name+'.png'),dpi=180,bbox_inches='tight');plt.close(fig)
def table(rows,columns):
 return '<table><thead><tr>'+''.join('<th>'+html.escape(c)+'</th>' for c in columns)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(str(r.get(c,'')))+'</td>' for c in columns)+'</tr>' for r in rows)+'</tbody></table>'
def holm(p):
 order=np.argsort(p);out=np.zeros(len(p));last=0
 for rank,i in enumerate(order):last=max(last,min(1.,p[i]*(len(p)-rank)));out[i]=last
 return out
joint=contrasts+strong
assert np.allclose(holm([x['exact_two_sided_p'] for x in joint]),[x['holm_adjusted_p'] for x in joint])
cal=read('calibration_aggregate.json');test=read('test_aggregate.json');family=len(selected)*5
for label in labels.values():
 a=cal[label['group']];r=a['events'][label['event']];risk=label['risk_units']/1e6
 if r['failures']<a['episodes']:
  assert binom.logcdf(r['failures'],a['episodes'],risk)<=math.log(.025/family)+1e-7
 else:assert risk==1
 radius=(1.5-label['target'])*math.sqrt(math.log(40*family)/(2*a['episodes']))
 assert math.isclose(label['benefit_lower_s'],max(0.,r['reward_sum']/a['episodes']-radius),abs_tol=1e-12)
for row in cells:
 a=test[row['id'].split('/')[0]];e=a['events'][row['event']]
 assert row['test_rate']==e['failures']/a['episodes']
 assert math.isclose(row['test_successful_reward'],e['reward_sum']/a['episodes'],abs_tol=1e-12)
facts={'study':summary['study'],'bundle_verification':read('bundle_verification.json'),'summary':summary,'qualification':{},'deadline_choices':[], 'matched_effects':[], 'allocation_methods':[], 'sensitivity':[], 'sumo':ext}
for event in ['tracking50','deadline15','deadline20','deadline30','deadline40']:
 z=[r for r in cells if r['event']==event];assert sum(x['qualified'] for x in z)==summary['qualified_by_event'][event]
 facts['qualification'][event]={'qualified':sum(x['qualified'] for x in z),'point_label_exceedances':sum(x['qualified'] and x['test_rate']>x['calibration_risk_upper'] for x in z),'independent_bound_inconclusive':sum(x['qualified'] and x['test_risk_confirmation']=='inconclusive' for x in z)}
 for mode in ['best_local','best_radio','union']:
  rr=[x['choices'][mode] for x in choices if x['event']==event]
  facts['deadline_choices'].append(dict(event=event,mode=mode,case_budget_combinations=len(rr),admitted=sum(x['admitted'] for x in rr),mean_test_reward=float(np.mean([x['test_reward'] for x in rr]))))
for event in ['tracking50','deadline15','deadline20','deadline30','deadline40']:
 for method in methods:
  z=[r for r in contrasts if r['event']==event and r['name']==method and r['radio']=='coded_lookup']
  if z:facts['matched_effects'].append(dict(event=event,method=method,comparisons=len(z),significant_risk_better=sum(x['holm_adjusted_p']<.05 and x['paired_risk_difference']<0 for x in z),significant_risk_worse=sum(x['holm_adjusted_p']<.05 and x['paired_risk_difference']>0 for x in z),mean_reward_difference=float(np.mean([x['mean_successful_reward_difference'] for x in z]))))
for method in ['no_radio','greedy','union','uncertified_point_ablation']:
 z=[r['methods'][method] for r in alloc]
 facts['allocation_methods'].append(dict(method=method,instances=len(z),mean_admitted=float(np.mean([x['admitted'] for x in z])),mean_score=float(np.mean([x['heldout_sum_cell_mean_successful_reward'] for x in z])),median_wall_s=float(np.median([x['wall_s'] for x in z])),p95_wall_s=float(np.quantile([x['wall_s'] for x in z],.95)),maximum_wall_s=max(x['wall_s'] for x in z),over_10s=sum(x['wall_s']>10 for x in z),min_bound_ratio=min(x['bound_ratio'] for x in z)))
dif=np.array([r['methods']['union']['heldout_sum_cell_mean_successful_reward']-r['methods']['no_radio']['heldout_sum_cell_mean_successful_reward'] for r in alloc])
facts['fleet_gain_percent']=100*float(dif.sum())/sum(r['methods']['no_radio']['heldout_sum_cell_mean_successful_reward'] for r in alloc)
facts['fleet_workload_wins']=int(sum(dif>1e-10));facts['fleet_workload_ties']=int(sum(abs(dif)<=1e-10))
facts['menus']=[dict(menu=menu,mean_score=float(np.mean([r['methods']['union']['heldout_sum_cell_mean_successful_reward'] for r in alloc if r['scenario']['menu']==menu])),median_wall_s=float(np.median([r['methods']['union']['wall_s'] for r in alloc if r['scenario']['menu']==menu]))) for menu in ['coarse','medium','fine']]
facts['no_shield']={'episodes':sum(r['episodes'] for r in diag if r['group']['family']=='no_shield'),'clearance_failures':sum(r['clearance'] for r in diag if r['group']['family']=='no_shield')}
facts['shielded_test_clearance_failures']=sum(r['clearance'] for r in test.values())
facts['mpc_fallback_percent']=100*summary['mpc_test_fallbacks']/summary['mpc_test_qp_calls']
facts['source_hashes']={n:hashlib.sha256((D/n).read_bytes()).hexdigest() for n in sorted(p.name for p in D.glob('*.json'))}
# Qualification per controller and independent risk estimates.
fig,ax=plt.subplots(1,2,figsize=(10,3.1),layout='constrained');x=np.arange(len(methods));qualrows=[]
for i,mode in enumerate(['absent','coded_lookup','perfect']):
 q=[];total=[]
 for m in methods:
  rr=[r for r in cells if r['controller']==m and r['event']=='deadline30' and r['radio']==mode];q.append(sum(r['qualified'] for r in rr));total.append(len(rr))
 ax[0].bar(x+(i-1)*.25,q,.24,label=['Local','Coded','Perfect'][i],color=colors[i])
 for xx,yy,nn in zip(x+(i-1)*.25,q,total):
  if nn:ax[0].text(xx,yy+.7,f'{yy}/{nn}',ha='center',rotation=90,fontsize=8)
ax[0].set(xticks=x,xticklabels=names,ylabel='Qualified / evaluated cells',ylim=(0,87));ax[0].tick_params(axis='x',labelrotation=35);ax[0].legend(ncol=3,loc='upper right')
z=[r for r in cells if r['event']=='deadline30'];ax[1].scatter([r['calibration_risk_upper'] for r in z],[r['test_rate'] for r in z],s=11,c=[colors[0] if r['qualified'] else '#999999' for r in z],alpha=.55);ax[1].plot([0,1],[0,1],color='black',lw=.7);ax[1].set(xlabel='Calibration risk upper label',ylabel='Held-out event frequency',xlim=(-.02,1.02),ylim=(-.02,1.02));save('research_qualification',fig)
# Deadline-conditioned selection, identical cases and declared risk budgets.
fig,ax=plt.subplots(1,2,figsize=(10,2.8),layout='constrained');events=['deadline15','deadline20','deadline30','deadline40'];xx=np.arange(4)
for i,mode in enumerate(['best_local','best_radio','union']):
 rr=[next(r for r in facts['deadline_choices'] if r['event']==e and r['mode']==mode) for e in events]
 ax[0].bar(xx+(i-1)*.25,[r['admitted'] for r in rr],.24,color=colors[i],label=['Best local','Best coded','Union'][i]);ax[1].plot([15,20,30,40],[r['mean_test_reward'] for r in rr],marker='o',color=colors[i],label=['Best local','Best coded','Union'][i])
ax[0].set(xticks=xx,xticklabels=['15','20','30','40'],xlabel='Request-relative deadline (s)',ylabel='Admitted case-budget combinations / 48',ylim=(0,53));ax[0].legend(ncol=3,fontsize=9);ax[1].set(xlabel='Request-relative deadline (s)',ylabel='Mean held-out successful reward (s)');ax[1].legend();save('research_deadlines',fig)
# Matched effects use joint Holm adjustment over 2,398 contrasts.
fig,ax=plt.subplots(1,2,figsize=(10,2.8),layout='constrained')
for a,e in zip(ax,['deadline15','deadline30']):
 rr=[next(r for r in facts['matched_effects'] if r['event']==e and r['method']==m) for m in ['hold','fused','ccc','cbf_separate','ploeg','mpc']];yy=np.arange(len(rr))
 a.barh(yy,[r['significant_risk_better'] for r in rr],color=colors[0],label='Lower event risk');a.barh(yy,[-r['significant_risk_worse'] for r in rr],color=colors[1],label='Higher event risk');a.axvline(0,color='black',lw=.7);a.set(yticks=yy,yticklabels=['Hold','Fused','CCC','Separate CBF','Ploeg','Linear MPC'],xlabel='Significant matched contrasts',title=e.replace('deadline','Deadline ' )+' s');a.legend(fontsize=9)
save('research_paired',fig)
# Fleet value and finite-catalog quality.
fig,ax=plt.subplots(1,3,figsize=(10,2.8),layout='constrained')
for mode,col in [('no_radio',colors[1]),('union',colors[0])]:
 vals=[np.mean([r['methods'][mode]['heldout_sum_cell_mean_successful_reward'] for r in alloc if r['scenario']['load']==load]) for load in [8,16,32,64,128,256]]
 ax[0].plot([8,16,32,64,128,256],vals,marker='o',label=mode.replace('_',' '),color=col)
ax[0].set(xlabel='Offered tenants',ylabel='Mean held-out fleet score (s)');ax[0].legend()
y=np.sort(dif);ax[1].plot(y,np.arange(1,len(y)+1)/len(y),color=colors[0]);ax[1].set(xlabel='Union minus local fleet score (s)',ylabel='Workload cumulative fraction')
for mode,col in [('no_radio',colors[1]),('union',colors[0])]:
 y=np.sort([r['methods'][mode]['bound_ratio'] for r in alloc]);ax[2].plot(y,np.arange(1,len(y)+1)/len(y),label=mode.replace('_',' '),color=col)
ax[2].set(xlabel='Feasible value / relaxed upper bound',ylabel='Workload cumulative fraction');ax[2].legend();save('research_fleet',fig)
# Runtime and menu granularity.
fig,ax=plt.subplots(1,2,figsize=(10,2.8),layout='constrained')
for menu,col in zip(['coarse','medium','fine'],colors):
 loads=[8,16,32,64,128,256];times=[np.median([r['methods']['union']['wall_s'] for r in alloc if r['scenario']['load']==load and r['scenario']['menu']==menu]) for load in loads]
 ax[0].plot(loads,times,marker='o',label={'coarse':'2 targets','medium':'4 targets','fine':'7 targets'}[menu],color=col)
ax[0].axhline(10,color='black',ls=':',lw=.8,label='Illustrative 10 s');ax[0].set(xlabel='Offered tenants',ylabel='Median union allocation time (s)');ax[0].legend()
for mode,col in [('no_radio',colors[1]),('greedy',colors[2]),('union',colors[0])]:
 y=np.sort([r['methods'][mode]['wall_s'] for r in alloc]);ax[1].plot(y,np.arange(1,len(y)+1)/len(y),label=mode.replace('_',' '),color=col)
ax[1].set(xlabel='Full method wall time (s)',ylabel='Workload cumulative fraction');ax[1].legend();save('research_runtime',fig)
# Paired shield ablation and radio sensitivities.
fig,ax=plt.subplots(1,2,figsize=(10,2.8),layout='constrained')
zz=sorted([r for r in diag if r['group']['family']=='no_shield'],key=lambda r:(r['group']['name'],r['group']['radio']));xx=np.arange(len(zz));ax[0].bar(xx,[100*r['clearance']/r['episodes'] for r in zz],color=colors[1]);ax[0].set(xticks=xx,xticklabels=[r['group']['name']+'\n'+r['group']['radio'].replace('coded_lookup','coded') for r in zz],ylabel='Unshielded clearance failures (%)');ax[0].tick_params(axis='x',labelsize=9)
for m,col in [('hold',colors[0]),('ploeg',colors[1])]:
 zz=sorted([r for r in pairs if r['event']=='tracking50' and r['family']=='power' and next(d['group']['name'] for d in diag if d['group']['id']==r['group'])==m],key=lambda r:r['changes']['tx_power_dbm'])
 ax[1].plot([r['changes']['tx_power_dbm'] for r in zz],[100*r['paired_risk_difference'] for r in zz],marker='o',label=m,color=col)
ax[1].axhline(0,color='black',lw=.7);ax[1].set(xlabel='Desired TX power (dBm), interferers fixed 23',ylabel='Tracking-event risk change (percentage points)');ax[1].legend();save('research_sensitivity',fig)
# Fixed-gap disturbance response keeps unfavorable maxima.
fig,ax=plt.subplots(1,2,figsize=(10,2.8),layout='constrained')
for method,col in [('hold',colors[0]),('ploeg',colors[1]),('mpc',colors[3])]:
 for mode,style in [('absent','-'),('perfect','--')]:
  zz=sorted([r for r in waves if r['group']['name']==method and r['group']['radio']==mode],key=lambda r:r['group']['changes']['sine_frequency'])
  for a,key in zip(ax,['median_link_gain','maximum_link_gain']):a.plot([r['group']['changes']['sine_frequency'] for r in zz],[max(r[key]) for r in zz],style,marker='o',color=col,label=method+' '+mode)
for a in ax:a.axhline(1,color='black',lw=.7,ls=':');a.set(xlabel='Leader sine frequency (Hz)',xscale='log')
ax[0].set_ylabel('Largest adjacent-link median L2 ratio');ax[1].set_ylabel('Largest sampled adjacent-link L2 ratio');ax[0].legend(ncol=2,fontsize=8);save('research_waves',fig)
# Independent vehicle integrator, matched custom modes and separate native anchors.
fig,ax=plt.subplots(1,2,figsize=(10,2.8),layout='constrained')
for a,ctx in zip(ax,['nominal','sensor_uncertain']):
 for mode,col,offset in [('absent',colors[1],-.16),('coded_lookup',colors[0],.16)]:
  vals=[]
  for method in ['hold','radar','ploeg','mpc']:
   rr=[r for r in ext if r['context']==ctx and r['target']==.9 and r['backend']==method and r['radio']==mode];vals.append(np.mean([r['attainment'] for r in rr]) if rr else np.nan)
  a.bar(np.arange(4)+offset,vals,.3,color=col,label=mode.replace('_lookup',''))
 a.set(xticks=np.arange(4),xticklabels=['Hold','Radar','Ploeg','Linear MPC'],ylim=(0,1.12),title=ctx.replace('_',' '),ylabel='Physical target attainment fraction');a.legend(fontsize=9)
save('research_sumo',fig)
# Qualification ablation: reward and finite-test marginal risk accounting.
fig,ax=plt.subplots(1,2,figsize=(10,2.6),layout='constrained');ab=read('qualification_ablation.json');xx=np.arange(4)
ax[0].bar(xx,[r['mean_test_sum_reward'] for r in ab],color=[colors[1],colors[2],colors[0],colors[3]]);ax[0].set(ylabel='Mean held-out fleet score (s)',xticks=xx,xticklabels=['Local','Greedy','Union','Uncertified'])
ax[1].bar(xx,[r['sum_test_point_risks_above_budget'] for r in ab],color=[colors[1],colors[2],colors[0],colors[3]]);ax[1].set(ylabel='Workloads with empirical risk sum > budget',xticks=xx,xticklabels=['Local','Greedy','Union','Uncertified']);save('research_ablation',fig)
# First episode of a predeclared matched case, no trajectory-outcome selection.
fig,ax=plt.subplots(1,3,figsize=(10,2.5),layout='constrained')
for mode,col in [('absent',colors[1]),('coded_lookup',colors[0])]:
 row=read('trace_selection.json')[mode]
 with np.load(D/row['trace']) as trace:
  t=trace['time_s']
  values=[np.min(trace['clearance_m'][:,0,:],axis=1),np.max(np.abs(trace['tracking_error_m'][:,0,:]),axis=1),trace['acceleration_mps2'][:,0,-1]]
  for a,v in zip(ax,values):a.plot(t,v,label=mode.replace('_lookup',''),color=col,lw=.9)
for a,label in zip(ax,['Minimum link clearance (m)','Maximum absolute tracking error (m)','Last-truck acceleration (m/s²)']):a.set(xlabel='Time from simulation start (s)',ylabel=label)
ax[0].axhline(2,color='black',ls=':',lw=.7);ax[1].axhline(5,color='black',ls=':',lw=.7);ax[0].legend();save('research_trajectories',fig)
# A full reviewer-point record accompanies the article.
(P/'paper_facts.json').write_text(json.dumps(facts,indent=2))
sections=[('Scope and integrity', '<p>Completed synthetic study '+summary['study']+'. All indexed source, record, raw and trace hashes verified. Episode aggregates and runtime recomputed. Metrics remain conditional on the declared simulator.</p>'),('Qualified contracts by event',table([dict(event=e,**v) for e,v in facts['qualification'].items()],['event','qualified','point_label_exceedances','independent_bound_inconclusive'])),('Frozen strongest-local selection',table(facts['deadline_choices'],['event','mode','case_budget_combinations','admitted','mean_test_reward'])),('Matched coded-versus-local contrasts',table(facts['matched_effects'],['event','method','comparisons','significant_risk_better','significant_risk_worse','mean_reward_difference'])),('Allocation performance',table(facts['allocation_methods'],['method','instances','mean_admitted','mean_score','median_wall_s','p95_wall_s','maximum_wall_s','over_10s','min_bound_ratio'])),('Menu granularity',table(facts['menus'],['menu','mean_score','median_wall_s'])),('Qualification ablation',table(ab,['method','mean_test_sum_reward','sum_test_point_risks_above_budget','guarantee'])),('SUMO outcomes',table(ext,['backend','radio','context','target','tune','episodes','attainment','clearance_failures','collisions','mean_realized_headway_reduction']))]
page='<!doctype html><meta charset="utf-8"><title>GapSlice completed research assessment</title><style>body{font:16px system-ui;max-width:1400px;margin:40px auto;padding:0 24px;color:#17232b}table{border-collapse:collapse;font-size:12px;width:100%;margin-bottom:30px}th,td{padding:7px;border-bottom:1px solid #ccd4d9;text-align:left}th{background:#e6eff2}h2{margin-top:40px}img{max-width:100%}</style><h1>Completed GapSlice research assessment</h1><p>10 December 2026. Primary contribution supported by these results is auditable conditional contract admission. Broad cooperative-control superiority and operational readiness remain unsupported.</p>'
for title,body in sections:page+='<h2>'+title+'</h2>'+body
page+='<h2>Interpretation and outstanding evidence</h2><p>The union fleet gain is '+f"{facts['fleet_gain_percent']:.5f}"+'% over the qualified local menu. Extra 15/20-second admissions show a deadline-dependent niche. Identical sample sizes and explicit counterfactuals strengthen internal comparisons, while calibrated baselines change the conclusion about radio value. MPC degradation, external-model discrepancy, risk-budget conservatism and allocator preprocessing costs must stay visible.</p><p>Next evidence required for a stronger journal submission includes a defensible application requirement, a faithful modern published systems comparator, measured calibration or more independent validation, full radio implementation if standards claims are retained, and a durable artifact deposit. Author review, affiliations, funding and disclosure need confirmation. Acceptance and quartile status are separate from execution correctness.</p>'
(P/'research_assessment.html').write_text(page)
print('Recomputed facts, 10 result figures and HTML assessment. Fleet gain',facts['fleet_gain_percent'])
