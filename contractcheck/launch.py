"""A fixed 32-CPU design pilot. No research submission endpoint is provided."""
import argparse,getpass,json,os,sys,time
from pathlib import Path
from contractlab.common import ROOT,atomic,immutable,sha,utc
from contractlab.hpc import HPC,command,quota,check as environment_check
from contractcheck.campaign import BASE,OLD_ID,source

def check(job=None):
    environment_check('pilot')
    old=ROOT/'outputs/contracts/studies'/OLD_ID
    from contractlab.common import fingerprint
    if read(old/'status.json').get('state')!='COMPLETED':raise RuntimeError('Named prior research study must be complete')
    if read(old/'protocol.json')['source']!=fingerprint():raise RuntimeError('Completed research code/runtime changed; preserve it before this pilot')
    if job and read(BASE/'submissions'/f'{job}.json')['source_sha256']!=sha(source()):raise RuntimeError('Pilot source changed after submission')
    if os.environ.get('SLURM_NTASKS') and int(os.environ['SLURM_NTASKS'])!=32:raise RuntimeError('This pilot requires exactly 32 ranks')

def read(p):return json.loads(Path(p).read_text())

def submit():
    if ROOT.resolve()!=HPC.resolve():raise RuntimeError('Run submission on the HPC checkout')
    check()
    active=command(['squeue','-h','-u',getpass.getuser(),'-o','%i|%j'])
    if any('|gs_fairness_' in row or '|gs_contract_' in row for row in active.splitlines()):raise RuntimeError('A fairness/contract job is already queued or active')
    if (ROOT/'outputs/ojcs/.campaign.guard').exists():raise RuntimeError('Existing owner guard requires inspection')
    used,limit=quota(command(['sacctmgr','-n','-P','show','qos','where','name=limit','format=Name,MaxTRESPerUser%120']),
        command(['squeue','-h','--array','-u',getpass.getuser(),'-t','RUNNING,COMPLETING,SUSPENDED','-o','%C']),32)
    fields=dict(x.split('=',1) for x in command(['scontrol','show','partition','shortq','-o']).split() if '=' in x)
    runtime=fields.get('MaxTime')
    if not runtime or runtime in {'INFINITE','UNLIMITED'}:raise RuntimeError('Cannot verify shortq maximum walltime')
    args=['--job-name=gs_fairness_pilot','--partition=shortq','--qos=limit','--nodes=1','--ntasks=32','--ntasks-per-node=32',
          '--cpus-per-task=1','--distribution=block:block','--mem-per-cpu=4G','--time='+runtime,'--exclude=cn164,cn171','--chdir='+str(ROOT)]
    command(['sbatch','--test-only',*args,str(ROOT/'BatchFairness')])
    job=command(['sbatch','--hold','--parsable',*args,str(ROOT/'BatchFairness')]).split(';')[0]
    if not job.isdigit():raise RuntimeError('Unexpected submission response; inspect queue: '+job)
    print('Accepted HELD fairness job',job,flush=True)
    immutable(BASE/'submissions'/f'{job}.json',dict(job=job,cpus=32,nodes=1,per_node=32,queue='shortq',time_limit=runtime,
        memory_per_cpu='4G',source_sha256=sha(source()),stage='DESIGN_DIAGNOSTIC_ONLY',utc=utc()))
    command(['scontrol','release',job])
    print(f'Submitted {job}: 32 CPUs, no GPU, max runtime {runtime}, user total {used+32}/{limit}.\nMonitor: {sys.executable} -m contractcheck.launch status --job {job}')

def recover(job):
    if ROOT.resolve()!=HPC.resolve() or not job.isdigit() or not (BASE/'submissions'/f'{job}.json').exists():raise RuntimeError('Numeric project-owned job receipt required')
    rows=[r.split('|')[:4] for r in command(['sacct','-X','-n','-P','-j',job,'--format=JobIDRaw,User%64,JobName%64,State%40']).splitlines() if r.split('|')[0].strip()==job]
    if len(rows)!=1:raise RuntimeError('Cannot verify job termination')
    _,user,name,state=[x.strip() for x in rows[0]]
    if user!=getpass.getuser() or name!='gs_fairness_pilot' or state.split()[0] not in {'COMPLETED','FAILED','CANCELLED','TIMEOUT','OUT_OF_MEMORY','NODE_FAIL','PREEMPTED'}:raise RuntimeError('Job is not confirmed terminal and owned')
    if job in command(['squeue','-h','--array','-u',getpass.getuser(),'-o','%i']).splitlines():raise RuntimeError('Job still in live queue')
    guard=ROOT/'outputs/ojcs/.campaign.guard'
    if guard.exists():
        if guard.is_symlink():raise RuntimeError('Symlinked guard preserved')
        owner=dict(x.split('=',1) for x in (guard/'owner').read_text().splitlines() if '=' in x)
        if owner.get('job_id')!=job:raise RuntimeError('Different guard owner; preserved')
        target=BASE/'guard-recovery'/f'{job}-{time.time_ns()}';target.parent.mkdir(parents=True,exist_ok=True);os.rename(guard,target)
        print('Archived terminal owner guard:',target)
    print('Committed shards preserved; rerun submit with unchanged code to resume.')

def status(job):
    print(command(['sacct','-n','-P','-j',job,'--format=JobID,State,ExitCode,Elapsed,AllocCPUS,MaxRSS']))
    path=BASE/'jobs'/f'{job}.json'
    if not path.exists():print('Pilot has not yet entered the campaign; inspect main/probe logs.');return
    study=Path(read(path)['study']);rows=[read(p) for p in (study/'workers'/job).glob('*.json')]
    m=read(study/'manifest.json')
    print('Study:',study,'\nWorkers:',len(rows),'/32; finished:',sum(r.get('finished',False) for r in rows))
    print('Current-attempt processed:',sum(r['processed'] for r in rows),'/',len(m['tasks']),'; fresh:',sum(r['fresh'] for r in rows),'; reused:',sum(r['reused'] for r in rows))
    if (study/'status.json').exists():print((study/'status.json').read_text())
    print('Report:',study/'report.html')

if __name__=='__main__':
 p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True);s.add_parser('submit');a=s.add_parser('check');a.add_argument('--job');a=s.add_parser('recover');a.add_argument('--job',required=True);a=s.add_parser('status');a.add_argument('--job',required=True)
 a=p.parse_args()
 if a.cmd=='submit':submit()
 elif a.cmd=='check':check(a.job)
 elif a.cmd=='recover':recover(a.job)
 else:status(a.job)
