"""Resumable fresh design/calibration/test and reviewer diagnostics."""
import argparse
from collections import defaultdict
from dataclasses import asdict,replace
import hashlib,html,json,os,resource,subprocess,sys,tarfile,time,uuid
from pathlib import Path
import numpy as np
from scipy.stats import beta,binom
from contractlab.common import ROOT,atomic,immutable,digest,sha,utc,optional
from contractlab.ldpc import Lookup
from contractlab.specs import CONTEXTS
from contractreview.controls import Model,Policy
from contractreview.protocol import settings,design_groups,select,diagnostic_groups,manifest,MENUS
from contractreview.analysis import summary,contracts,paired,holm
from gapslice.certified.profiles import Profile
from gapslice.certified.safety import Bounds,Shield,ensure_tables
from gapslice.guard.simulator import ENVIRONMENTS

BASE=ROOT/'outputs/reviewerfix';OLD='contract-research-b3028473129ab446'
def read(p):return json.loads(Path(p).read_text())
def source():
    from contractcheck.campaign import source as previous
    files=[*sorted((ROOT/'contractreview').glob('*.py')),*sorted((ROOT/'hpc/review').glob('*.sh')),ROOT/'BatchReview',ROOT/'docs/REVIEW_CLOSURE.md',ROOT/'tests/test_reviewstudy.py']
    return dict(previous=previous(),review_files={str(p.relative_to(ROOT)):digest(p) for p in files})

def initialize(preset,phy_input=None):
    cfg=settings(preset);cfg['source']=source();cfg['namespace']+='-'+sha(cfg['source'])[:16]
    study=BASE/'studies'/('review-'+preset+'-'+sha(cfg)[:16]);study.mkdir(parents=True,exist_ok=True)
    immutable(study/'protocol.json',cfg)
    old=ROOT/'outputs/contracts/studies'/OLD
    if phy_input:
        if preset!='smoke':raise RuntimeError('An external fixture is allowed for smoke only')
        data=read(phy_input);data={'rows':[r for r in data if r['stage']=='phy_fit']} if isinstance(data,list) else data
        provenance=dict(path=str(Path(phy_input).resolve()),sha256=digest(phy_input),scope='Archived fit-curve fixture for local smoke only')
    else:
        if read(old/'status.json').get('state')!='COMPLETED':raise RuntimeError('Named prior PHY study must be complete')
        from contractlab.common import fingerprint
        if read(old/'protocol.json')['source']!=fingerprint():raise RuntimeError('Archived primary source/runtime changed')
        data=read(old/'phy_lookup.json');provenance=dict(previous_study=OLD,sha256=digest(old/'phy_lookup.json'),scope='Frozen coded-AWGN curve reused; not a new PHY validation')
    immutable(study/'phy_lookup.json',data);tables={}
    for ctx in ['nominal','sensor_uncertain']:
        b=Bounds(**{k:v for k,v in CONTEXTS[ctx].items() if k not in {'radio','k_db'}})
        folder=ensure_tables(study/'tables',b)
        with Shield(folder,verify_hashes=True):pass
        tables[ctx]=dict(path=str(folder.resolve()),certificate_sha256=digest(folder/'certificate.json'))
    immutable(study/'inputs.json',dict(tables=tables,phy=provenance,lookup_sha256=digest(study/'phy_lookup.json')))
    files={**cfg['source']['previous']['frozen_framework']['files'],**cfg['source']['previous']['new_files'],**cfg['source']['review_files']}
    for name,h in files.items():
        p=study/'source'/name;p.parent.mkdir(parents=True,exist_ok=True)
        if not p.exists():p.write_bytes((ROOT/name).read_bytes())
        if digest(p)!=h:raise RuntimeError('Snapshot source differs')
    from contractreview.external import network
    network(study/'sumo')
    from contractreview.native import validate
    immutable(study/'native_ploeg.json',validate())
    return study

def commit(study,stage,t):
    p=study/stage/'results'/f"{t['id']}.json"
    if not p.exists():return None
    r=read(p)
    if r['task']!=t:raise RuntimeError('Task identity mismatch')
    for name in ['raw','trace']:
        if r.get(name) and digest(p.parent/r[name])!=r[name+'_sha256']:raise RuntimeError('Corrupt '+name)
    return r

def save_npz(path,arrays):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_name('.partial-'+uuid.uuid4().hex)
    with tmp.open('xb') as f:np.savez_compressed(f,**arrays);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

def worker(study,stage,rank,size):
    study=Path(study);cfg=read(study/'protocol.json');m=read(study/stage/'manifest.json');inputs=read(study/'inputs.json')
    if source()!=cfg['source']:raise RuntimeError('Review source/runtime differs')
    if digest(study/'phy_lookup.json')!=inputs['lookup_sha256']:raise RuntimeError('Frozen PHY changed')
    lookup=Lookup(read(study/'phy_lookup.json')['rows']);shields={}
    for ctx,row in inputs['tables'].items():
        if digest(Path(row['path'])/'certificate.json')!=row['certificate_sha256']:raise RuntimeError('Table metadata changed')
        shields[ctx]=Shield(row['path'],verify_hashes=False)
    job=os.environ.get('SLURM_JOB_ID','local');logs=ROOT/'logs/reviewerfix'/study.name/job/stage;logs.mkdir(parents=True,exist_ok=True)
    tasks=m['tasks'][rank::size];start=time.perf_counter();fresh=reused=0
    try:
      with (logs/f'progress-{rank:04d}.log').open('a',buffering=1) as log:
       for t in tasks:
        if commit(study,stage,t):reused+=1;state='RESUME'
        else:
            g=m['groups'][t['group']];wall=time.perf_counter();cpu=time.process_time()
            traces=[]
            if stage=='allocation':
                from contractreview.scaling import solve_scenario
                value=dict(allocation=solve_scenario(read(study/'contracts.json'),g,read(study/'test/aggregate.json')))
            elif stage=='external':
                from contractreview.external import episode
                r=episode(study/'work'/t['id'],g['name'],t['seed'],inputs['tables'][g['context']]['path'],n=g['n'],target=g['target'],
                    horizon=cfg['horizon_s'],network_path=study/'sumo/road.net.xml',reference_mode=g['reference'],tune=g['tune'],
                    radio=g['radio'],context=g['context'],decoder=lookup,tx_power_dbm=23.,trace=t['offset']==0)
                traces=r.pop('trace',[]);value=dict(external=r)
            else:
                from contractreview.simulator import simulate
                changes=g.get('changes',{});policy=Policy(**g['policy'])
                if 'shield' in changes:policy=replace(policy,shield=changes['shield'])
                opts={k:v for k,v in changes.items() if k in Model.__dataclass_fields__}
                defaults=dict(horizon_s=cfg['horizon_s'],reference_mode=g['reference'],radio_mode=g['radio'],
                    rician_k_db=3.,data_namespace=cfg['namespace'],trace_episodes=0)
                if t['offset']==0 and stage in {'test','diagnostics'}:defaults['trace_episodes']=min(2,t['episodes'])
                defaults.update(opts);model=Model(**defaults)
                env=replace(ENVIRONMENTS['nominal'],**{k:v for k,v in changes.items() if k in ENVIRONMENTS['nominal'].__dataclass_fields__})
                r=simulate(Profile(**g['profile']),policy,env,t['seed'],t['episodes'],stage if stage in {'design','calibration','test'} else 'verification',shields[g['context']],model,decoder=lookup)
                traces=r.pop('trace');value=dict(result=summary(r),initial_state_sha256=r['initial_state_sha256'],
                    model=asdict(model),policy=asdict(policy),environment=asdict(env),radio_last_diagnostic=r['radio_last_diagnostic'])
                arrays={k:np.asarray(r[k],float) for k in ['initial_uncertified_episode','episode_violation','realized_gain_seconds','successful_gain_seconds','completion_time_s','minimum_clearance_m','peak_error_m','acceleration_energy','velocity_deviation_energy','acceleration_l2_link_gain','tracking_error_l2','peak_error_per_link_m','shield_blocks','nominal_saturation_ticks']}
                for k,row in r['deadline_outcomes'].items():
                    if row['observed']:arrays['event_deadline'+k]=np.asarray(row['episode_violation'],int)
                arrays['event_tracking50']=arrays['episode_violation'].astype(int)
                arrays['initial_digest_bytes']=np.frombuffer(bytes.fromhex(r['initial_state_sha256']),dtype=np.uint8)
                path=study/stage/'results'/f"{t['id']}.npz";save_npz(path,arrays);value.update(raw=path.name,raw_sha256=digest(path))
            if traces:
                arrays={key:np.asarray([row[key] for row in traces],float) for key in traces[0]}
                path=study/stage/'results'/f"{t['id']}.trace.npz";save_npz(path,arrays);value.update(trace=path.name,trace_sha256=digest(path))
            value.update(task=t,group=t['group'],source_sha256=sha(cfg['source']),cpu_s=time.process_time()-cpu,wall_s=time.perf_counter()-wall,
                rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1024**2 if sys.platform=='darwin' else 1024),utc=utc())
            atomic(study/stage/'results'/f"{t['id']}.json",value);fresh+=1;state='COMPLETE'
        log.write(f"{state} task={t['id']} progress={fresh+reused}/{len(tasks)}\n")
        optional(study/stage/'workers'/job/f'{rank:04d}.json',dict(assigned=len(tasks),processed=fresh+reused,fresh=fresh,reused=reused,finished=False,wall_s=time.perf_counter()-start))
      optional(study/stage/'workers'/job/f'{rank:04d}.json',dict(assigned=len(tasks),processed=fresh+reused,fresh=fresh,reused=reused,finished=True,wall_s=time.perf_counter()-start))
    finally:
      for s in shields.values():s.close()

def aggregate(study,stage):
    m=read(study/stage/'manifest.json');out={}
    if stage in {'external','allocation'}:return None
    for t in m['tasks']:
        c=commit(study,stage,t)
        if c is None:raise RuntimeError('Incomplete '+stage+' task '+t['id'])
        r=c['result'];g=out.setdefault(t['group'],dict(episodes=0,failures=0,successful_sum=0.,realized_sum=0.,clearance=0,events={},mpc_qp_calls=0,mpc_fallbacks=0))
        for k in ['episodes','failures','successful_sum','realized_sum','clearance']:g[k]+=r[k]
        for name,row in r['events'].items():
            z=g['events'].setdefault(name,dict(failures=0,reward_sum=0.));z['failures']+=row['failures'];z['reward_sum']+=row['reward_sum']
        if r['mpc']:g['mpc_qp_calls']+=r['mpc']['qp_calls'];g['mpc_fallbacks']+=r['mpc']['fallbacks']
    immutable(study/stage/'aggregate.json',out)
    return out

def stage_run(study,stage,groups,cfg,local):
    if stage=='external':m=external_manifest(groups,cfg)
    elif stage=='allocation':
        from contractreview.scaling import manifest as allocation_manifest
        m=allocation_manifest(cfg)
    else:m=manifest(stage,groups,cfg)
    immutable(study/stage/'manifest.json',m);print(f'STAGE {stage} groups={len(m['groups'])} tasks={len(m["tasks"])}',flush=True)
    if local:worker(study,stage,0,1)
    else:
        logs=ROOT/'logs/reviewerfix'/study.name/os.environ['SLURM_JOB_ID']/stage;logs.mkdir(parents=True,exist_ok=True)
        subprocess.run(['srun','--ntasks='+os.environ['SLURM_NTASKS'],'--cpus-per-task=1','--distribution=block:block','--wait=0','--kill-on-bad-exit=1',
            '--output='+str(logs/'rank-%t.out'),'--error='+str(logs/'rank-%t.err'),sys.executable,'-m','contractreview.campaign','worker','--study',str(study),'--stage',stage],check=True,cwd=ROOT)
    for t in m['tasks']:
        if commit(study,stage,t) is None:raise RuntimeError('Worker stage left incomplete results')
    return aggregate(study,stage)

def external_manifest(selected,cfg):
    out={}
    # Matched custom sensor/radio conditions, plus clearly separate ideal native anchors.
    for g in selected.values():
        if g['target'] not in {.9,1.2} or g['n']!=(3 if cfg['preset']=='smoke' else 5) or g['reference']!='prescribed':continue
        if g['name'] not in {'hold','radar','ploeg','mpc'} or g['radio']=='perfect':continue
        if cfg['preset']=='smoke' and g['name']!='hold':continue
        gg={k:g[k] for k in ['name','n','target','context','reference','tune','radio']};gid=sha(gg)[:24];out[gid]=dict(id=gid,**gg)
    if cfg['preset']!='smoke':
      for name in ['SUMO_CACC','SUMO_IDM_equilibrium']:
       for target in [.9,1.2]:
        gg=dict(name=name,n=5,target=target,context='nominal',reference='prescribed',tune=1,radio='perfect');gid=sha(gg)[:24];out[gid]=dict(id=gid,**gg)
    tasks=[]
    for gid,g in sorted(out.items()):
      for i in range(cfg['external_n']):
        row=dict(group=gid,offset=i,episodes=1,seed=int(sha([cfg['namespace'],'external',g['n'],g['target'],g['context'],i])[:7],16));row['id']=sha(row)[:24];tasks.append(row)
    return dict(stage='external',config=cfg,groups=out,tasks=tasks)

def joined(study,stage,gid):
    m=read(study/stage/'manifest.json');arrays=defaultdict(list);digests=[]
    for t in sorted([t for t in m['tasks'] if t['group']==gid],key=lambda t:t['offset']):
        c=commit(study,stage,t)
        with np.load(study/stage/'results'/c['raw']) as z:
            for name in z.files:
                if name=='initial_digest_bytes':digests.append(z[name]);continue
                arrays[name].append(z[name])
    result={k:np.concatenate(v) for k,v in arrays.items()};result['initial_digest_bytes']=np.concatenate(digests)
    return result

def report(study,selected,labels):
    cfg=read(study/'protocol.json');test=read(study/'test/aggregate.json');rows=[];contrasts=[]
    for key,c in labels.items():
        a=test[c['group']];r=a['events'][c['event']];n=a['episodes'];k=r['failures']
        upper=1. if k==n else float(beta.ppf(1-.025/(len(selected)*5),k+1,n-k))
        rows.append(dict(id=key,controller=c['name'],radio=c['radio'],context=c['context'],reference=c['reference'],n=c['n'],target=c['target'],event=c['event'],
            qualified=c['qualified'],calibration_risk_upper=c['risk_upper'],test_rate=k/n,test_upper=upper,
            test_risk_confirmation='inconclusive' if upper>c['risk_upper'] else 'upper_bound_not_exceeded',test_successful_reward=r['reward_sum']/n,
            mpc_fallback_fraction=a['mpc_fallbacks']/max(1,a['mpc_qp_calls'])))
    # All fixed-policy held-out radio contrasts are exported; none selected by significance.
    for gid,g in selected.items():
        if g['radio']=='absent':continue
        candidates=[k for k,b in selected.items() if b['radio']=='absent' and all(b[q]==g[q] for q in ['name','n','target','context','reference','tune'])]
        if len(candidates)!=1:raise RuntimeError('Missing unique paired local reference')
        baseline=candidates[0];z=joined(study,'test',gid);b=joined(study,'test',baseline)
        for event in [e for e in cfg['events'] if 'event_'+e in z]:
            r=paired(z,b,event,len(selected)*5,1.5-g['target']);r.update(group=gid,baseline=baseline,event=event,name=g['name'],radio=g['radio'],context=g['context'],target=g['target'],reference=g['reference']);contrasts.append(r)
    for row,p in zip(contrasts,holm([r['exact_two_sided_p'] for r in contrasts])):row['holm_adjusted_p']=p
    atomic(study/'cell_results.json',rows);atomic(study/'paired_contrasts.json',contrasts)
    dm=read(study/'diagnostics/manifest.json');diagnostic_pairs=[]
    for gid,g in dm['groups'].items():
        if g['family'] in {'anchor','fixed_gap_sine'}:continue
        candidates=[k for k,b in dm['groups'].items() if b['family']=='anchor' and all(b[q]==g[q] for q in ['name','n','target','context','reference','tune','radio','profile'])]
        if len(candidates)!=1:raise RuntimeError('Missing unique diagnostic anchor')
        z=joined(study,'diagnostics',gid);b=joined(study,'diagnostics',candidates[0])
        for event in ['tracking50','deadline30']:
            if 'event_'+event not in z:continue
            r=paired(z,b,event,2*len(dm['groups']),1.5-g['target']);r.update(family=g['family'],changes=g['changes'],group=gid,baseline=candidates[0],event=event,scope='Paired sensitivity/ablation diagnostic; not confirmation of a deployment contract');diagnostic_pairs.append(r)
    for r,p in zip(diagnostic_pairs,holm([r['exact_two_sided_p'] for r in diagnostic_pairs])):r['holm_adjusted_p']=p
    atomic(study/'paired_diagnostics.json',diagnostic_pairs)
    from contractreview.scaling import run as scaling_run
    scaling=scaling_run(study,labels,cfg)
    from contractreview.plots import generate
    generate(study,rows,contrasts)
    summary=dict(study=study.name,preset=cfg['preset'],state='COMPLETED',qualified_by_event={e:sum(c['qualified'] for c in labels.values() if c['event']==e) for e in cfg['events']},
        cell_count=len(selected),paired_contrasts=len(contrasts),scaling=scaling,
        limitations=['Entirely synthetic distributions; no measured channel/sensor/device reliability','Not a full NR sidelink implementation','No nonlinear string-stability theorem','Ploeg native kernel checked; noisy lagged use is an adaptation','MPC is an explicit reference formulation, not a reproduction of a cited modern systems paper','Deadline budgets are declared research service requests, not universal literature requirements'])
    runtime={};index=[]
    for stage in ['design','calibration','test','diagnostics','external','allocation']:
        mm=read(study/stage/'manifest.json');cpu=wall=0.;episodes=0
        for task in mm['tasks']:
            path=study/stage/'results'/f"{task['id']}.json";rr=commit(study,stage,task)
            cpu+=rr['cpu_s'];wall+=rr['wall_s'];episodes+=task['episodes']
            index.append(dict(stage=stage,id=task['id'],sha256=digest(path),raw=rr.get('raw'),raw_sha256=rr.get('raw_sha256'),trace=rr.get('trace'),trace_sha256=rr.get('trace_sha256')))
        runtime[stage]=dict(tasks=len(mm['tasks']),episodes=episodes,cpu_s=cpu,sum_task_wall_s=wall)
    summary['runtime']=runtime
    summary['mpc_test_fallbacks']=sum(v['mpc_fallbacks'] for v in test.values())
    summary['mpc_test_qp_calls']=sum(v['mpc_qp_calls'] for v in test.values())
    summary['research_hpc_execution']='NOT_ESTABLISHED_BY_LOCAL_SMOKE' if cfg['preset']=='smoke' else 'CURRENT_PRESET_ONLY'
    atomic(study/'index.json',index);atomic(study/'runtime_summary.json',runtime)
    atomic(study/'summary.json',summary)
    from contractreview.reporting import extra_evidence
    extras=extra_evidence(study,selected,labels,test,joined)
    contrasts=read(study/'paired_contrasts.json')
    def table(items,keys):return '<table><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in keys)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(str(r.get(k,'')))+'</td>' for k in keys)+'</tr>' for r in items)+'</table>'
    page='<meta charset="utf-8"><title>Reviewer-closure study</title><style>body{font:15px system-ui;max-width:1250px;margin:40px auto}table{border-collapse:collapse;font-size:11px}td,th{padding:6px;border:1px solid #ccd6df}</style><h1>Fresh reviewer-closure study</h1><p>No favorable outcome is presumed. Calibration, test and diagnostics are separate. 23 dBm is the reference; higher powers are sensitivity conditions. All corrected models are new experiments, never overwritten old results.</p>'
    page+='<p>'+html.escape('; '.join(summary['limitations']))+'</p>'+table(rows,['controller','radio','context','reference','n','target','event','qualified','calibration_risk_upper','test_rate','test_upper','test_risk_confirmation','test_successful_reward','mpc_fallback_fraction'])
    page+='<h2>Paired contrasts</h2>'+table(contrasts,['name','radio','context','target','reference','event','episodes','improved','worsened','mean_successful_reward_difference','reward_difference_interval','holm_adjusted_p'])
    page+='<h2>Paired diagnostics (not fresh primary-test confirmation)</h2>'+table(diagnostic_pairs,['family','changes','event','episodes','improved','worsened','paired_risk_difference','holm_adjusted_p'])
    page+=extras
    page+='<h2>Figures</h2>'+''.join(f'<p><img src="figures/{p.name}" style="max-width:100%"></p>' for p in sorted((study/'figures').glob('*.png')))
    (study/'report.html').write_text(page)
    # Full source/protocol/traces and task records are retained; compact analysis is separate.
    for name,paths in [('analysis_bundle.tar.gz',[study/'strongest_local_choices.json',study/'strongest_local_contrasts.json',study/'external_results.json',study/'external_summary.json',study/'qualification_ablation.json',study/'index.json',study/'runtime_summary.json',study/'protocol.json',study/'inputs.json',study/'selected.json',study/'contracts.json',study/'cell_results.json',study/'paired_contrasts.json',study/'paired_diagnostics.json',study/'diagnostic_summary.json',study/'wave_response.json',study/'allocation_scaling.json',study/'summary.json',study/'native_ploeg.json',study/'report.html',*sorted((study/'figures').glob('*')),*sorted((study/'source').rglob('*'))]),
                       ('evidence_bundle.tar.gz',[*sorted(study.glob('*/manifest.json')),*sorted(study.glob('*/aggregate.json')),*sorted(study.glob('*/results/*'))])]:
      with tarfile.open(study/name,'w:gz') as archive:
        for p in paths:
            if p.is_file():archive.add(p,arcname=str(Path(study.name)/p.relative_to(study)))
    atomic(study/'bundle_hashes.json',{name:digest(study/name) for name in ['analysis_bundle.tar.gz','evidence_bundle.tar.gz']})
    return summary

def run(preset,local=False,phy_input=None):
    if local and preset!='smoke':raise RuntimeError('Only smoke is authorized on a login/local node')
    study=initialize(preset,phy_input);cfg=read(study/'protocol.json');job=os.environ.get('SLURM_JOB_ID','local');atomic(BASE/'jobs'/f'{job}.json',dict(study=str(study)))
    print('STUDY',study,flush=True)
    try:
        dg=design_groups(cfg);d=stage_run(study,'design',dg,cfg,local);selected=select(dg,d);immutable(study/'selected.json',selected)
        cal=stage_run(study,'calibration',selected,cfg,local);labels=contracts(selected,cal);immutable(study/'contracts.json',labels)
        stage_run(study,'test',selected,cfg,local)
        stage_run(study,'diagnostics',diagnostic_groups(selected,cfg),cfg,local)
        stage_run(study,'external',selected,cfg,local)
        stage_run(study,'allocation',selected,cfg,local)
        report(study,selected,labels);atomic(study/'status.json',dict(state='COMPLETED',job=job,utc=utc()))
    except BaseException as error:
        atomic(study/'status.json',dict(state='FAILED',job=job,error=repr(error),partial_results_preserved=True,utc=utc()));raise
    print('REPORT',study/'report.html',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True)
    r=s.add_parser('run');r.add_argument('--preset',choices=['smoke','pilot','research'],required=True);r.add_argument('--local',action='store_true');r.add_argument('--phy-input')
    r=s.add_parser('worker');r.add_argument('--study',required=True);r.add_argument('--stage',required=True)
    a=p.parse_args()
    if a.cmd=='run':run(a.preset,a.local,a.phy_input)
    else:worker(a.study,a.stage,int(os.environ['SLURM_PROCID']),int(os.environ['SLURM_NTASKS']))
