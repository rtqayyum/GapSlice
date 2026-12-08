"""Finish an interrupted allocation stage using the exact frozen research code."""
import argparse
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contractlab.common import ROOT, atomic, digest, immutable, sha, utc
from contractlab.hpc import HPC, command
from contractreview import campaign, hpc

BASE = ROOT / 'outputs/reviewerfix'
STAGES = ['design', 'calibration', 'test', 'diagnostics', 'external', 'allocation']
CPUS = 32


def read(path):
    return json.loads(Path(path).read_text())


def terminal_job(job):
    receipt = read(BASE / 'submissions' / f'{job}.json')
    rows = [line.split('|')[:4] for line in command([
        'sacct', '-X', '-n', '-P', '-j', job,
        '--format=JobIDRaw,User%64,JobName%64,State%40',
    ]).splitlines() if line.split('|')[0].strip() == job]
    if len(rows) != 1:
        raise RuntimeError('Cannot verify the original job in accounting')
    _, user, name, state = [value.strip() for value in rows[0]]
    expected_name = receipt.get('job_name', 'gs_revfix_' + receipt['preset'])
    terminal = {'FAILED', 'CANCELLED', 'COMPLETED', 'TIMEOUT', 'NODE_FAIL',
                'OUT_OF_MEMORY', 'PREEMPTED'}
    if user != getpass.getuser() or name != expected_name or state.split()[0] not in terminal:
        raise RuntimeError('Recovery requires a terminal project-owned job')
    return receipt


def validate_study(study):
    cfg = read(study / 'protocol.json')
    if cfg['source'] != campaign.source():
        raise RuntimeError('Frozen scientific source/runtime differs. Preserve the checkout and inspect it.')
    snapshots = {}
    pending = []
    for stage in STAGES:
        path = study / stage / 'manifest.json'
        manifest = read(path)
        if manifest['config'] != cfg or manifest['stage'] != stage:
            raise RuntimeError('Manifest/protocol mismatch in ' + stage)
        expected = {task['id'] for task in manifest['tasks']}
        if len(expected) != len(manifest['tasks']):
            raise RuntimeError('Duplicate task IDs in ' + stage)
        present = {p.stem for p in (study / stage / 'results').glob('*.json')}
        if present - expected:
            raise RuntimeError('Unexpected committed task in ' + stage)
        missing = expected - present
        if stage != 'allocation' and missing:
            raise RuntimeError('Earlier stage is incomplete: ' + stage)
        if stage == 'allocation':
            pending = sorted(missing)
        snapshots[str(path.relative_to(study))] = digest(path)
    for name in ['selected.json', 'contracts.json', 'inputs.json', 'phy_lookup.json',
                 'design/aggregate.json', 'calibration/aggregate.json',
                 'test/aggregate.json', 'diagnostics/aggregate.json']:
        snapshots[name] = digest(study / name)
    return cfg, snapshots, pending


def batch_text(job):
    return f'''#!/bin/bash -l
set -euo pipefail
ulimit -c 0
PROJECT={ROOT}
cd "$PROJECT"
export GS_OJCS_PROJECT="$PROJECT"
source "$PROJECT/hpc/environment.sh"
source "$PROJECT/hpc/project_lock.sh"
finish() {{
  local code=$?
  trap - EXIT
  if ! gs_release_project_lock; then code=74; fi
  exit "$code"
}}
trap finish EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
gs_acquire_project_lock "$PROJECT"
type module >/dev/null 2>&1 && module load anaconda3
"$PROJECT/.venv-contract/bin/python" "$PROJECT/scripts/resume_review_allocation.py" run --from-job {job}
'''


def submit(job):
    if ROOT.resolve() != HPC.resolve():
        raise RuntimeError('Submit from the named HPC project checkout')
    original = terminal_job(job)
    live = command(['squeue', '-h', '--array', '-u', getpass.getuser(), '-o', '%i|%j'])
    if any(any('|' + prefix in line for prefix in
               ['gs_revfix_', 'gs_contract_', 'gs_fairness_', 'gs_cert_'])
           for line in live.splitlines()):
        raise RuntimeError('This project has a queued/active job. Inspect it before recovery.')
    study = Path(read(BASE / 'jobs' / f'{job}.json')['study']).resolve()
    if study.parent != (BASE / 'studies').resolve():
        raise RuntimeError('Study is outside this project')
    cfg, snapshots, pending = validate_study(study)
    if original['source_sha256'] != sha(cfg['source']):
        raise RuntimeError('Original receipt differs from the study source')
    if (study / 'status.json').exists() and read(study / 'status.json').get('state') == 'COMPLETED':
        print('Study already completed. Report:', study / 'report.html')
        return
    guard = ROOT / 'outputs/ojcs/.campaign.guard'
    if guard.exists():
        if guard.is_symlink():
            raise RuntimeError('Symlinked guard preserved')
        owner = dict(line.split('=', 1) for line in (guard / 'owner').read_text().splitlines() if '=' in line)
        if owner.get('job_id') != job:
            raise RuntimeError('Guard belongs to another job and was preserved')
        target = BASE / 'guard-recovery' / f'{job}-allocation-{time.time_ns()}'
        target.parent.mkdir(parents=True, exist_ok=True)
        os.rename(guard, target)
    _, limit = hpc.queue_allowance(
        command(['sacctmgr', '-n', '-P', 'show', 'qos', 'where', 'name=limit', 'format=Name,MaxTRESPerUser%120']), '', CPUS)
    fields = dict(value.split('=', 1) for value in command([
        'scontrol', 'show', 'partition', 'longq', '-o']).split() if '=' in value)
    runtime = fields.get('MaxTime')
    if not runtime or runtime in {'INFINITE', 'UNLIMITED'}:
        raise RuntimeError('Cannot verify longq maximum time')
    folder = BASE / 'recovery' / f'{job}-{time.time_ns()}'
    folder.mkdir(parents=True)
    batch = folder / 'Batch'
    batch.write_text(batch_text(job))
    command(['bash', '-n', str(batch)])
    args = ['sbatch', '--hold', '--parsable', '--job-name=gs_revfix_finish',
            '--partition=longq', '--qos=limit', '--nodes=1', '--ntasks=32',
            '--ntasks-per-node=32', '--cpus-per-task=1', '--mem-per-cpu=8G',
            '--distribution=block:block', '--time=' + runtime, '--exclude=cn164,cn171',
            '--chdir=' + str(ROOT), '--output=' + str(ROOT / 'logs/%x_%j.out'),
            '--error=' + str(ROOT / 'logs/%x_%j.err'), str(batch)]
    new_job = command(args).split(';')[0]
    if not new_job.isdigit():
        raise RuntimeError('Unexpected sbatch response. Inspect the queue before retrying.')
    receipt = dict(job=new_job, job_name='gs_revfix_finish', preset=cfg['preset'],
                   from_job=job, study=str(study), source_sha256=sha(cfg['source']),
                   input_hashes=snapshots, pending_allocation_tasks=pending,
                   prior_study_status=read(study / 'status.json') if (study / 'status.json').exists() else None,
                   recovery_script_sha256=digest(__file__), cpus=CPUS, qos_cpu_limit=limit,
                   memory_per_cpu='8G', time_limit=runtime, batch=str(batch),
                   batch_sha256=digest(batch), utc=utc())
    immutable(BASE / 'submissions' / f'{new_job}.json', receipt)
    immutable(BASE / 'jobs' / f'{new_job}.json', dict(study=str(study)))
    command(['scontrol', 'release', new_job])
    print(f'Submitted {new_job}, 32 CPUs on one node, 8G/CPU, no GPU, longq time {runtime}.')
    print(f'Allocation tasks missing at submission: {len(pending)}. Saved tasks will be verified and reused.')
    print(f'Monitor: {sys.executable} -m contractreview.hpc status --job {new_job}')
    print('Report:', study / 'report.html')


def run(job):
    new_job = os.environ['SLURM_JOB_ID']
    if ROOT.resolve() != HPC.resolve() or int(os.environ['SLURM_NTASKS']) != CPUS:
        raise RuntimeError('Run inside the 32-rank HPC allocation')
    receipt = read(BASE / 'submissions' / f'{new_job}.json')
    if receipt['from_job'] != job or receipt['recovery_script_sha256'] != digest(__file__):
        raise RuntimeError('Recovery receipt/script mismatch')
    if digest(receipt['batch']) != receipt['batch_sha256']:
        raise RuntimeError('Recovery batch changed')
    study = Path(receipt['study'])
    cfg, snapshots, pending = validate_study(study)
    if receipt['input_hashes'] != snapshots or receipt['source_sha256'] != sha(cfg['source']):
        raise RuntimeError('Study inputs changed after submission')
    atomic(study / 'status.json', dict(state='RUNNING', job=new_job, recovery_from=job, utc=utc()))
    try:
        print(f'RECOVER allocation missing={len(pending)} workers={CPUS}', flush=True)
        campaign.stage_run(study, 'allocation', {}, cfg, False)
        print('REPORT starting full data verification and analysis', flush=True)
        campaign.report(study, read(study / 'selected.json'), read(study / 'contracts.json'))
        atomic(study / 'status.json', dict(state='COMPLETED', job=new_job, recovery_from=job, utc=utc()))
    except BaseException as error:
        atomic(study / 'status.json', dict(state='FAILED', job=new_job, recovery_from=job,
                                         error=repr(error), partial_results_preserved=True, utc=utc()))
        raise
    print('REPORT', study / 'report.html', flush=True)
    print('BUNDLES', study / 'analysis_bundle.tar.gz', study / 'evidence_bundle.tar.gz', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['submit', 'run'])
    parser.add_argument('--from-job', required=True, type=str)
    args = parser.parse_args()
    if not args.from_job.isdigit():
        parser.error('--from-job requires a numeric project job ID')
    if args.command == 'submit':
        submit(args.from_job)
    else:
        run(args.from_job)
