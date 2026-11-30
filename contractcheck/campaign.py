"""Small, resumable DESIGN pilot only; no final-test or qualification endpoint."""
import argparse
from collections import Counter,defaultdict
from dataclasses import asdict
import hashlib,html,json,os,platform,resource,subprocess,sys,tarfile,time,uuid
from pathlib import Path
import numpy as np
from contractlab.common import ROOT,atomic,immutable,digest,sha,utc,optional
from contractlab.specs import CONTEXTS
from contractlab.ldpc import Lookup
from gapslice.certified.profiles import Profile
from gapslice.certified.safety import Bounds,Shield,ensure_tables
from gapslice.guard.simulator import ENVIRONMENTS
from contractcheck.controls import VARIANTS,policy_for,Model

BASE=ROOT/'outputs/fairness'
OLD_ID='contract-research-b3028473129ab446'

def read(p):return json.loads(Path(p).read_text())

def source():
    from contractlab.common import fingerprint
    old=fingerprint()
    files=[*sorted((ROOT/'contractcheck').glob('*.py')),*sorted((ROOT/'hpc/fairness').glob('*.sh')),ROOT/'BatchFairness',ROOT/'docs/FAIRNESS_PILOT.md',ROOT/'tests/test_fairness.py']
    return dict(frozen_framework=old,new_files={str(p.relative_to(ROOT)):digest(p) for p in files})


def protocol(preset):
    cfg=dict(preset=preset,stage='DESIGN_DIAGNOSTIC_ONLY',episodes=2 if preset=='smoke' else 256,batch=2 if preset=='smoke' else 64,
        horizon=16. if preset=='smoke' else 40.,contexts=['nominal'] if preset=='smoke' else ['nominal','sensor_uncertain'],
        cases=[(3,1.2)] if preset=='smoke' else [(3,.9),(3,1.2),(5,.9),(5,1.2)],
        tunes=[1] if preset=='smoke' else list(range(4)),references=['prescribed','governed'],
        external_seeds=1 if preset=='smoke' else 8,external_horizon=14. if preset=='smoke' else 40.,
        selection_rule='Design only: maximize successful reward among choices with empirical violation <=5%; if none, minimize violation then maximize reward. No qualification or significance claim after selecting on these same data.',
        channel=dict(environment='nominal',rician_k_db=3.,scope='Held fixed across sensor contexts; changing sensor bounds does not also change the channel'),
        hypothesis='At fixed policy, common reference, plant and sensor streams, changing absent radio to perfect or frozen-coded radio changes physical outcomes; measure direction and magnitude without presuming benefit.',
        decision_guide=dict(reward_relative_percent=1.,violation_absolute_percentage_points=1.,scope='Engineering diagnostic thresholds chosen before pilot; not a statistical test, acceptance guarantee or filter that hides negative results'),
        prohibited_claims=['independent confirmation','contract qualification','measured device bounds','universal radio upper bound','native-vs-custom matched plant'])
    cfg['source']=source();cfg['namespace']='fairness-design-v1-'+sha(cfg['source'])[:16]
    groups={};tasks=[]
    for n,target in cfg['cases']:
      for context in cfg['contexts']:
       for ref in cfg['references']:
        for name in VARIANTS:
         for tune in cfg['tunes']:
          for radio in (['absent'] if name in {'radar','idm_raw','idm_equilibrium'} else ['absent','perfect'] if preset=='smoke' else ['absent','perfect','coded_lookup']):
           p=Profile(n_trucks=n,h_target=target,prbs=20,copies=2,layout='parallel',pattern='hopped',cap=106)
           g=dict(kind='primary',name=name,context=context,reference=ref,radio=radio,tune=tune,
               profile=asdict(p),policy=asdict(policy_for(name,tune)),n=n,target=target)
           gid=sha(g)[:24];groups[gid]=g
           for offset in range(0,cfg['episodes'],cfg['batch']):
            seed=int(sha([cfg['namespace'],'primary',n,target,offset])[:12],16)
            t=dict(group=gid,offset=offset,seed=seed,episodes=min(cfg['batch'],cfg['episodes']-offset));t['id']=sha(t)[:24];tasks.append(t)
    for n,target in cfg['cases']:
     for name in ['SUMO_IDM','SUMO_IDM_equilibrium','SUMO_ACC','SUMO_CACC',*VARIANTS]:
      g=dict(kind='external',name=name,n=n,target=target,reference='prescribed',radio='perfect',tune=1)
      gid=sha(g)[:24];groups[gid]=g
      for offset in range(cfg['external_seeds']):
       seed=int(sha([cfg['namespace'],'external',n,target,offset])[:7],16)
       t=dict(group=gid,offset=offset,seed=seed,episodes=1);t['id']=sha(t)[:24];tasks.append(t)
    return json.loads(json.dumps(dict(config=cfg,groups=groups,tasks=tasks)))


def create(preset,previous):
    m=protocol(preset);study=BASE/'studies'/('fairness-'+preset+'-'+sha(m)[:16]);study.mkdir(parents=True,exist_ok=True)
    immutable(study/'manifest.json',m)
    inputs={}
    for context in m['config']['contexts']:
        bounds=Bounds(**{k:v for k,v in CONTEXTS[context].items() if k not in {'radio','k_db'}})
        tables=ensure_tables(study/'tables',bounds)
        with Shield(tables,verify_hashes=True):pass
        inputs[context]=dict(path=str(tables.resolve()),certificate_sha256=digest(tables/'certificate.json'))
    if preset=='pilot':
        previous=Path(previous).resolve()
        if previous.parent!= (ROOT/'outputs/contracts/studies').resolve() or previous.name!=OLD_ID:raise RuntimeError('Use the explicitly named completed prior study for frozen-PHY reuse')
        previous_status=read(previous/'status.json')
        if previous_status.get('state')!='COMPLETED':raise RuntimeError('Prior study is not complete')
        data=read(previous/'phy_lookup.json');immutable(study/'phy_lookup.json',data)
        inputs['coded_phy']=dict(previous_study=previous.name,sha256=digest(study/'phy_lookup.json'),scope='Reused already-inspected AWGN curve for diagnosis; not a new PHY validation')
    immutable(study/'inputs.json',inputs)
    snapshot=study/'source'
    for name,expected in {**m['config']['source']['frozen_framework']['files'],**m['config']['source']['new_files']}.items():
        target=snapshot/name;target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():target.write_bytes((ROOT/name).read_bytes())
        if digest(target)!=expected:raise RuntimeError('Archived source differs')
    from contractcheck.external import network
    network(study/'sumo')
    return study


def committed(study,t):
    path=study/'results'/f"{t['id']}.json"
    if not path.exists():return None
    r=read(path)
    if r['task']!=t:raise RuntimeError('Changed task identity')
    if r.get('raw') and digest(path.parent/r['raw'])!=r['raw_sha256']:raise RuntimeError('Corrupt raw shard')
    return r


def worker(study,rank,size):
    study=Path(study);m=read(study/'manifest.json');cfg=m['config'];inputs=read(study/'inputs.json')
    if source()!=cfg['source']:raise RuntimeError('Source or runtime changed')
    shields={};lookup=None
    for key,row in inputs.items():
        if key=='coded_phy':
            if digest(study/'phy_lookup.json')!=row['sha256']:raise RuntimeError('Frozen PHY changed')
            lookup=Lookup(read(study/'phy_lookup.json')['rows'])
        else:
            if digest(Path(row['path'])/'certificate.json')!=row['certificate_sha256']:raise RuntimeError('Proof metadata changed')
            shields[key]=Shield(row['path'],verify_hashes=False)
    job=os.environ.get('SLURM_JOB_ID','local');logs=ROOT/'logs/fairness'/study.name/job;logs.mkdir(parents=True,exist_ok=True)
    assigned=m['tasks'][rank::size];fresh=reused=0;start=time.perf_counter()
    try:
      with (logs/f'progress-{rank:04d}.log').open('a',buffering=1) as log:
       for t in assigned:
        if committed(study,t):reused+=1;state='RESUME'
        else:
         g=m['groups'][t['group']];wall=time.perf_counter();cpu=time.process_time()
         if g['kind']=='primary':
            from contractcheck.simulator import simulate
            from contractcheck.controls import Policy
            model=Model(horizon_s=cfg['horizon'],reference_mode=g['reference'],radio_mode=g['radio'],
                        rician_k_db=cfg['channel']['rician_k_db'],data_namespace=cfg['namespace'])
            r=simulate(Profile(**g['profile']),Policy(**g['policy']),ENVIRONMENTS[cfg['channel']['environment']],t['seed'],t['episodes'],
                       'design',shields[g['context']],model,decoder=lookup)
            arrays={k:np.asarray(v,dtype=float) for k,v in r.items() if isinstance(v,list) and len(v)==t['episodes']}
            dst=study/'results'/f"{t['id']}.npz";dst.parent.mkdir(parents=True,exist_ok=True);tmp=dst.with_name('.partial-'+uuid.uuid4().hex)
            with tmp.open('xb') as out:np.savez_compressed(out,**arrays);out.flush();os.fsync(out.fileno())
            os.replace(tmp,dst)
            result=dict(episodes=t['episodes'],failures=r['failures'],clearance=r['clearance_failures'],tracking=r['tracking_failures'],completion=r['completion_failures'],
                successful_reward_sum=float(sum(r['successful_gain_seconds'])),realized_reward_sum=float(sum(r['realized_gain_seconds'])),
                saturation_ticks=int(sum(r['nominal_saturation_ticks'])),shield_blocks=int(sum(r['shield_blocks'])))
            value=dict(result=result,raw=dst.name,raw_sha256=digest(dst))
         else:
            from contractcheck.external import episode
            r=episode(study/'work'/t['id'],g['name'],t['seed'],inputs['nominal']['path'],n=g['n'],target=g['target'],
                      horizon=cfg['external_horizon'],network_path=study/'sumo/road.net.xml',radio='perfect')
            value=dict(result=r)
         value.update(task=t,group=t['group'],source_sha256=sha(cfg['source']),wall_s=time.perf_counter()-wall,cpu_s=time.process_time()-cpu,
                rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1024**2 if sys.platform=='darwin' else 1024),utc=utc())
         atomic(study/'results'/f"{t['id']}.json",value);fresh+=1;state='COMPLETE'
        log.write(f"{state} task={t['id']} group={t['group']}\n")
        optional(study/'workers'/job/f'{rank:04d}.json',dict(rank=rank,assigned=len(assigned),fresh=fresh,reused=reused,processed=fresh+reused,wall_s=time.perf_counter()-start,finished=False))
      optional(study/'workers'/job/f'{rank:04d}.json',dict(rank=rank,assigned=len(assigned),fresh=fresh,reused=reused,processed=fresh+reused,wall_s=time.perf_counter()-start,finished=True))
    finally:
      for shield in shields.values():shield.close()


def report(study):
    study=Path(study);m=read(study/'manifest.json');agg={};bygroup=defaultdict(list);external=[];index=[]
    for t in m['tasks']:
        r=committed(study,t)
        if r is None:raise RuntimeError('Missing task '+t['id'])
        g=m['groups'][t['group']];index.append(dict(id=t['id'],sha256=digest(study/'results'/f"{t['id']}.json")))
        if g['kind']=='external':external.append(r['result']);continue
        bygroup[t['group']].append((t,r))
        if t['group'] not in agg:agg[t['group']]=dict(episodes=0,failures=0,clearance=0,tracking=0,completion=0,successful_reward_sum=0.,realized_reward_sum=0.,saturation_ticks=0,shield_blocks=0)
        for k,v in r['result'].items():agg[t['group']][k]+=v
    contrasts=[]
    for gid,rows in bygroup.items():
        g=m['groups'][gid]
        if g['radio']=='absent':continue
        base=[k for k,h in m['groups'].items() if h['kind']=='primary' and {q:v for q,v in h.items() if q!='radio'}=={q:v for q,v in g.items() if q!='radio'} and h['radio']=='absent']
        if len(base)!=1:raise RuntimeError('Missing exact fixed-policy no-radio counterfactual')
        baseline=base[0];rr={t['offset']:(t,r) for t,r in bygroup[baseline]};reward=[];violation=[]
        for t,r in sorted(rows,key=lambda x:x[0]['offset']):
            bt,br=rr[t['offset']]
            if (t['seed'],t['episodes'])!=(bt['seed'],bt['episodes']):raise RuntimeError('Unpaired counterfactual')
            with np.load(study/'results'/r['raw']) as z,np.load(study/'results'/br['raw']) as b:
                reward.extend((z['successful_gain_seconds']-b['successful_gain_seconds']).tolist())
                violation.extend((z['episode_violation']-b['episode_violation']).tolist())
        n=len(reward);span=1.5-g['target'];radius=2*span*np.sqrt(np.log(40*max(1,len(bygroup)))/(2*n))
        contrasts.append(dict(group=gid,baseline=baseline,name=g['name'],reference=g['reference'],context=g['context'],n_trucks=g['n'],target=g['target'],tune=g['tune'],radio=g['radio'],episodes=n,
            mean_paired_reward_difference=float(np.mean(reward)),bounded_difference_lower=float(np.mean(reward)-radius),bounded_difference_upper=float(np.mean(reward)+radius),
            paired_violation_difference=float(np.mean(violation)),scope='Design-only simultaneous bounded-difference interval; not final confirmation'))
    local_comparisons=[]
    for context,n,target,ref in sorted({(g['context'],g['n'],g['target'],g['reference']) for g in m['groups'].values() if g['kind']=='primary'}):
        pool=[k for k,g in m['groups'].items() if g['kind']=='primary' and (g['context'],g['n'],g['target'],g['reference'])==(context,n,target,ref)]
        def choose(ids):
            feasible=[k for k in ids if agg[k]['failures']/agg[k]['episodes']<=.05]
            candidates=feasible or ids
            return max(candidates,key=lambda k:((-agg[k]['failures']/agg[k]['episodes'] if not feasible else 0),agg[k]['successful_reward_sum']/agg[k]['episodes']))
        local=choose([k for k in pool if m['groups'][k]['radio']=='absent'])
        for radio in ['perfect','coded_lookup']:
            choices=[k for k in pool if m['groups'][k]['radio']==radio]
            if not choices:continue
            wire=choose(choices);a=agg[wire];b=agg[local];gain=a['successful_reward_sum']/a['episodes'];baseline=b['successful_reward_sum']/b['episodes']
            local_comparisons.append(dict(context=context,n=n,target=target,reference=ref,radio=radio,
                selected_local=dict(id=local,group=m['groups'][local]),selected_wireless=dict(id=wire,group=m['groups'][wire]),
                local_violation_rate=b['failures']/b['episodes'],wireless_violation_rate=a['failures']/a['episodes'],
                absolute_reward_difference=gain-baseline,relative_reward_percent=100*(gain/baseline-1) if baseline>0 else None,
                scope='Optimistic design-sample selection; all candidates retained, independent confirmation required'))
    summary=dict(best_local_design_comparisons=local_comparisons,scope='DESIGN DIAGNOSTIC ONLY; no qualification, no final test, no deployment inference',tasks=len(m['tasks']),groups=len(agg),external_episodes=len(external),
        primary_episodes=sum(x['episodes'] for x in agg.values()),aggregates=agg,contrasts=contrasts,external=external,protocol=m['config'])
    atomic(study/'summary.json',summary);atomic(study/'index.json',index)
    def table(rows,keys):return '<table><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in keys)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(str(x.get(k,'')))+'</td>' for k in keys)+'</tr>' for x in rows)+'</table>'
    rows=[]
    for key in sorted({(g['name'],g['reference'],g['radio']) for g in m['groups'].values() if g['kind']=='primary'}):
        vv=[agg[k] for k,g in m['groups'].items() if g['kind']=='primary' and (g['name'],g['reference'],g['radio'])==key];n=sum(x['episodes'] for x in vv)
        rows.append(dict(controller=key[0],reference=key[1],radio=key[2],episodes=n,violation_rate=sum(x['failures'] for x in vv)/n,clearance_rate=sum(x['clearance'] for x in vv)/n,
            mean_successful_gain=sum(x['successful_reward_sum'] for x in vv)/n,shield_blocks_per_episode=sum(x['shield_blocks'] for x in vv)/n))
    page='<meta charset="utf-8"><title>Fairness design diagnosis</title><style>body{font:15px system-ui;max-width:1200px;margin:40px auto}table{border-collapse:collapse;width:100%;font-size:12px}td,th{padding:7px;border:1px solid #ccd6df}</style><h1>Fairness and radio-value design pilot</h1><p>'+summary['scope']+'</p><p>Common primary plant, initial conditions, sensors, command limits and shield. Prescribed reference is identical for every policy; governed references remain explicitly policy-dependent diagnostics. Four tuning choices each. Native SUMO models are separate cross-model anchors with different safety/plant capabilities. No existing measured data are claimed.</p>'
    page+=table(rows,list(rows[0]))
    page+='<h2>Exploratory best local comparison</h2><p>'+html.escape(m['config']['selection_rule'])+'</p>'+table(local_comparisons,['context','n','target','reference','radio','absolute_reward_difference','relative_reward_percent','local_violation_rate','wireless_violation_rate'])
    page+='<h2>Fixed-policy matched radio contrasts</h2><p>Every contrast uses the same policy, geometry, sensor/plant seed and batch shape, changing only radio mode. Perfect delivery is an optimistic counterfactual, not a mathematical upper bound for a fixed nonlinear controller. Pooled rows above include all tuning choices; they must not be reported as a tuned final-method comparison.</p>'+table(contrasts[:500],['name','reference','context','n_trucks','target','tune','radio','mean_paired_reward_difference','paired_violation_difference','bounded_difference_lower','bounded_difference_upper'])
    page+='<p>All contrasts and external records are in summary.json. Native anchor tau follows the same prescribed reference. Native IDM has raw and equilibrium-mapped variants; custom legacy and separate-barrier CBF variants are both retained. The published kernels remain unchanged. Native tracking metrics now use the common reference rather than a fixed initial reference.</p>'
    (study/'report.html').write_text(page)
    for name,paths in [('analysis_bundle.tar.gz',[study/'manifest.json',study/'inputs.json',study/'summary.json',study/'index.json',study/'report.html',*sorted((study/'source').rglob('*'))]),('evidence_bundle.tar.gz',sorted((study/'results').glob('*')))]:
        with tarfile.open(study/name,'w:gz') as a:
            for p in paths:
                if p.is_file():a.add(p,arcname=str(Path(study.name)/p.relative_to(study)))
    atomic(study/'bundle_hashes.json',{name:digest(study/name) for name in ['analysis_bundle.tar.gz','evidence_bundle.tar.gz']})


def run(preset,local=False,previous=None):
    if local and preset!='smoke':raise RuntimeError('Only smoke may run locally')
    study=create(preset,previous);job=os.environ.get('SLURM_JOB_ID','local');atomic(BASE/'jobs'/f'{job}.json',dict(study=str(study)))
    print('STUDY',study,flush=True)
    try:
      if local:worker(study,0,1)
      else:
        logs=ROOT/'logs/fairness'/study.name/job;logs.mkdir(parents=True,exist_ok=True)
        subprocess.run(['srun','--ntasks='+os.environ['SLURM_NTASKS'],'--cpus-per-task=1','--distribution=block:block','--wait=0','--kill-on-bad-exit=1',
          '--output='+str(logs/'rank-%t.out'),'--error='+str(logs/'rank-%t.err'),sys.executable,'-m','contractcheck.campaign','worker','--study',str(study)],check=True,cwd=ROOT)
      report(study);atomic(study/'status.json',dict(state='COMPLETED',job=job,utc=utc()))
    except BaseException as error:
      atomic(study/'status.json',dict(state='FAILED',job=job,error=repr(error),partial_results_preserved=True,utc=utc()));raise
    print('REPORT',study/'report.html',flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True)
 r=s.add_parser('run');r.add_argument('--preset',choices=['smoke','pilot'],required=True);r.add_argument('--local',action='store_true');r.add_argument('--previous-study',default=str(ROOT/'outputs/contracts/studies'/OLD_ID))
 r=s.add_parser('worker');r.add_argument('--study',required=True)
 a=p.parse_args()
 if a.cmd=='run':run(a.preset,a.local,a.previous_study)
 else:worker(a.study,int(os.environ['SLURM_PROCID']),int(os.environ['SLURM_NTASKS']))
