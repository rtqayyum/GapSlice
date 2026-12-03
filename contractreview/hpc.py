"""Project-owned Slurm launches: 4/32/480 CPUs; no GPU or SSH automation."""
import argparse,getpass,json,os,sys,time
from pathlib import Path
from contractlab.common import ROOT,atomic,immutable,sha,utc
from contractlab.hpc import HPC,command,quota,check as environment_check
from contractreview.campaign import BASE,source

def read(p):return json.loads(Path(p).read_text())
def resources(preset):return dict(smoke=(4,4,'shortq'),pilot=(32,32,'shortq'),research=(480,32,'longq'))[preset]

def pilot_source_matches(pilot, current):
    """Allow launcher-only updates after a completed scientific/runtime pilot."""
    launcher = 'contractreview/hpc.py'
    if launcher not in pilot.get('review_files', {}) or launcher not in current.get('review_files', {}):
        return False
    def without_launcher(value):
        return {**value, 'review_files': {
            name: digest for name, digest in value['review_files'].items()
            if name != launcher
        }}
    return without_launcher(pilot) == without_launcher(current)


def queue_allowance(qos, running, cpus):
    """Check the request itself against QoS and let Slurm queue busy capacity."""
    _, limit = quota(qos, '', cpus)
    used = sum(int(line) for line in running.splitlines() if line.strip())
    return used, limit


def check(preset,job=None):
    environment_check(preset)
    command(['bash','-n',str(ROOT/'BatchReview')]);command(['bash','-n',str(ROOT/'hpc/review/prepare.sh')])
    if job and read(BASE/'submissions'/f'{job}.json')['source_sha256']!=sha(source()):raise RuntimeError('Source changed after submission')
    if os.environ.get('SLURM_NTASKS') and int(os.environ['SLURM_NTASKS'])!=resources(preset)[0]:raise RuntimeError('Unexpected rank geometry')
    for name in ['logs','results','outputs','figures','tmp']:(ROOT/name).mkdir(exist_ok=True)

def submit(preset):
    if ROOT.resolve()!=HPC.resolve():raise RuntimeError('Run submission on the named HPC checkout')
    check(preset);cpus,pernode,queue=resources(preset)
    live=command(['squeue','-h','--array','-u',getpass.getuser(),'-o','%i|%j'])
    if any(any('|'+p in row for p in ['gs_revfix_','gs_contract_','gs_fairness_','gs_cert_']) for row in live.splitlines()):raise RuntimeError('This project has a queued/active job; inspect it rather than duplicating')
    if (ROOT/'outputs/ojcs/.campaign.guard').exists():raise RuntimeError('Existing project guard must be inspected before submission')
    if preset=='research':
        pilots=[p for p in (BASE/'studies').glob('review-pilot-*') if (p/'status.json').exists() and read(p/'status.json').get('state')=='COMPLETED' and pilot_source_matches(read(p/'protocol.json')['source'],source())]
        if not pilots:raise RuntimeError('A completed pilot with matching scientific sources/runtime is required; launcher-only changes are allowed')
    used,limit=queue_allowance(command(['sacctmgr','-n','-P','show','qos','where','name=limit','format=Name,MaxTRESPerUser%120']),
        command(['squeue','-h','--array','-u',getpass.getuser(),'-t','RUNNING,COMPLETING,SUSPENDED','-o','%C']),cpus)
    if used+cpus>limit:
        print(f'Currently using {used}/{limit} CPUs; requesting {cpus}. Slurm may keep this job pending until capacity is available.',flush=True)
    fields=dict(x.split('=',1) for x in command(['scontrol','show','partition',queue,'-o']).split() if '=' in x)
    runtime=fields.get('MaxTime')
    if not runtime or runtime in {'INFINITE','UNLIMITED'}:raise RuntimeError('Cannot verify finite partition maximum walltime')
    args=['--job-name=gs_revfix_'+preset,'--partition='+queue,'--qos=limit','--nodes='+str(cpus//pernode),'--ntasks='+str(cpus),'--ntasks-per-node='+str(pernode),
        '--cpus-per-task=1','--distribution=block:block','--mem-per-cpu=4G','--time='+runtime,'--exclude=cn164,cn171','--chdir='+str(ROOT),'--export=ALL,GS_REVIEW_PRESET='+preset]
    # A scheduling forecast can reject temporarily unavailable QoS capacity.
    # The held submission below is the authoritative admission check.
    job=command(['sbatch','--hold','--parsable',*args,str(ROOT/'BatchReview')]).split(';')[0]
    if not job.isdigit():raise RuntimeError('Unexpected sbatch reply; inspect queue before retrying: '+job)
    receipt=dict(job=job,preset=preset,cpus=cpus,per_node=pernode,nodes=cpus//pernode,partition=queue,time_limit=runtime,memory_per_cpu='4G',source_sha256=sha(source()),running_cpus_at_submission=used,qos_cpu_limit=limit,utc=utc())
    immutable(BASE/'submissions'/f'{job}.json',receipt)
    command(['scontrol','release',job])
    print(f'Submitted {job}: gs_revfix_{preset}; {cpus} CPUs ({cpus//pernode} nodes x {pernode}), 4G/CPU; {queue} maximum {runtime}; no GPU; currently running {used}/{limit} CPUs.')
    print(f'Monitor: {sys.executable} -m contractreview.hpc status --job {job}')

def status(job):
    if not job.isdigit():raise ValueError('Numeric job required')
    try:print(command(['squeue','-h','-j',job,'-o','%i|%T|%C|%M|%L|%R']))
    except Exception as e:print('Live queue unavailable:',str(e))
    print(command(['sacct','-n','-P','-j',job,'--format=JobID,JobName%24,State,ExitCode,Elapsed,TotalCPU,AllocCPUS,MaxRSS']))
    p=BASE/'jobs'/f'{job}.json'
    if not p.exists():print('Pipeline has not yet recorded its study; inspect main logs.');return
    study=Path(read(p)['study']);print('Study:',study)
    for stage in ['design','calibration','test','diagnostics','external','allocation']:
        path=study/stage/'manifest.json'
        if not path.exists():continue
        m=read(path);done=len(list((study/stage/'results').glob('*.json')));workers=[read(x) for x in (study/stage/'workers'/job).glob('*.json')]
        print(f'{stage}: committed {done}/{len(m["tasks"])}; workers={len(workers)} finished={sum(r.get("finished",False) for r in workers)}; fresh={sum(r["fresh"] for r in workers)} reused={sum(r["reused"] for r in workers)}')
    if (study/'status.json').exists():print((study/'status.json').read_text())
    print('Report:',study/'report.html','\nBundles:',study/'analysis_bundle.tar.gz',study/'evidence_bundle.tar.gz')

def recover(job):
    if ROOT.resolve()!=HPC.resolve() or not job.isdigit() or not (BASE/'submissions'/f'{job}.json').exists():raise RuntimeError('Numeric project-owned receipt on HPC is required')
    receipt=read(BASE/'submissions'/f'{job}.json')
    lines=[x.split('|')[:4] for x in command(['sacct','-X','-n','-P','-j',job,'--format=JobIDRaw,User%64,JobName%64,State%40']).splitlines() if x.split('|')[0].strip()==job]
    if len(lines)!=1:raise RuntimeError('Cannot verify terminal job')
    _,user,name,state=[x.strip() for x in lines[0]]
    if user!=getpass.getuser() or name!='gs_revfix_'+receipt['preset'] or state.split()[0] not in {'COMPLETED','FAILED','CANCELLED','TIMEOUT','NODE_FAIL','OUT_OF_MEMORY','PREEMPTED'}:raise RuntimeError('Not a confirmed terminal project-owned job')
    if job in command(['squeue','-h','--array','-u',getpass.getuser(),'-o','%i']).splitlines():raise RuntimeError('Job is still live')
    guard=ROOT/'outputs/ojcs/.campaign.guard'
    if guard.exists():
        if guard.is_symlink():raise RuntimeError('Symlinked guard preserved')
        owner=dict(x.split('=',1) for x in (guard/'owner').read_text().splitlines() if '=' in x)
        if owner.get('job_id')!=job:raise RuntimeError('Guard belongs to another job; preserved')
        target=BASE/'guard-recovery'/f'{job}-{time.time_ns()}';target.parent.mkdir(parents=True,exist_ok=True);os.rename(guard,target)
    print('Results preserved. Resume unchanged source with:',sys.executable,'-m contractreview.hpc submit',receipt['preset'])

def probe():
    from collections import Counter
    rank=int(os.environ['SLURM_PROCID']);size=int(os.environ['SLURM_NTASKS']);local=int(os.environ['SLURM_LOCALID'])
    folder=BASE/'probes'/os.environ['SLURM_JOB_ID'];folder.mkdir(parents=True,exist_ok=True)
    if local==0:time.sleep(40)
    atomic(folder/f'{rank:04d}.json',dict(rank=rank,host=os.uname().nodename,size=size,utc=utc()))
    if rank==0:
        deadline=time.monotonic()+180
        while len(list(folder.glob('[0-9]*.json')))<size:
            if time.monotonic()>deadline:raise RuntimeError('Full-geometry I/O probe missing ranks')
            time.sleep(1)
        rows=[read(p) for p in folder.glob('[0-9]*.json')]
        if {r['rank'] for r in rows}!=set(range(size)):raise RuntimeError('Duplicate/missing probe ranks')
        atomic(folder/'passed.json',dict(passed=True,ranks=size,hosts=Counter(r['host'] for r in rows),peer_wait_s=0,utc=utc()))

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True)
    s.add_parser('probe')
    q=s.add_parser('submit');q.add_argument('preset',choices=['smoke','pilot','research'])
    q=s.add_parser('check');q.add_argument('--preset',required=True,choices=['smoke','pilot','research']);q.add_argument('--job')
    q=s.add_parser('status');q.add_argument('--job',required=True)
    q=s.add_parser('recover');q.add_argument('--job',required=True)
    a=p.parse_args()
    if a.cmd=='probe':probe()
    elif a.cmd=='submit':submit(a.preset)
    elif a.cmd=='check':check(a.preset,a.job)
    elif a.cmd=='recover':recover(a.job)
    else:status(a.job)
