"""Resume allocation while preserving completed simulation stages and provenance."""
import importlib.util
import json
from pathlib import Path

import pytest


@pytest.fixture
def recovery(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[1] / 'scripts/resume_review_allocation.py'
    spec = importlib.util.spec_from_file_location('review_recovery', script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    base = tmp_path / 'outputs/reviewerfix'
    study = base / 'studies/review-research-example'
    study.mkdir(parents=True)
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    monkeypatch.setattr(module, 'HPC', tmp_path)
    monkeypatch.setattr(module, 'BASE', base)
    source = {'frozen': 'original-science-and-runtime'}
    monkeypatch.setattr(module.campaign, 'source', lambda: source)
    cfg = {'source': source, 'preset': 'research'}
    module.atomic(study / 'protocol.json', cfg)
    for stage in module.STAGES:
        tasks = [{'id': 'first'}, {'id': 'second'}]
        module.atomic(study / stage / 'manifest.json', {'config': cfg, 'stage': stage, 'tasks': tasks})
        for task in tasks[:1] if stage == 'allocation' else tasks:
            module.atomic(study / stage / 'results' / (task['id'] + '.json'), {'saved': True})
    for name in ['selected.json', 'contracts.json', 'inputs.json', 'phy_lookup.json',
                 'design/aggregate.json', 'calibration/aggregate.json',
                 'test/aggregate.json', 'diagnostics/aggregate.json']:
        module.atomic(study / name, {})
    module.atomic(study / 'status.json', {'state': 'FAILED', 'job': '123'})
    module.immutable(base / 'jobs/123.json', {'study': str(study)})
    module.immutable(base / 'submissions/123.json', {'preset': 'research', 'source_sha256': module.sha(source)})
    return module, study


def test_recovery_validation_preserves_prior_results_and_rejects_changed_source(recovery, monkeypatch):
    module, study = recovery
    before = (study / 'test/results/first.json').read_bytes()
    _, _, pending = module.validate_study(study)
    assert pending == ['second']
    assert (study / 'test/results/first.json').read_bytes() == before
    monkeypatch.setattr(module.campaign, 'source', lambda: {'frozen': 'changed'})
    with pytest.raises(RuntimeError, match='source/runtime differs'):
        module.validate_study(study)


def test_recovery_rejects_missing_prior_stage_record(recovery):
    module, study = recovery
    (study / 'test/results/first.json').unlink()
    with pytest.raises(RuntimeError, match='Earlier stage is incomplete'):
        module.validate_study(study)


def test_submit_then_run_recovers_only_allocation_and_reporting(recovery, monkeypatch):
    module, study = recovery
    calls = []

    def command(args):
        calls.append(args)
        if args[0] == 'sacct':
            return f'123|{module.getpass.getuser()}|gs_revfix_research|FAILED'
        if args[0] == 'squeue':
            return ''
        if args[0] == 'sacctmgr':
            return 'limit|cpu=1000|'
        if args[:3] == ['scontrol', 'show', 'partition']:
            return 'MaxTime=20-00:00:00'
        if args[0] == 'bash':
            module.subprocess.run(args, check=True)
            return ''
        if args[0] == 'sbatch':
            assert '--hold' in args and '--ntasks=32' in args
            assert '--mem-per-cpu=8G' in args and not any('--gres' in x for x in args)
            return '456'
        if args[:2] == ['scontrol', 'release']:
            receipt = module.read(module.BASE / 'submissions/456.json')
            assert receipt['pending_allocation_tasks'] == ['second']
            assert receipt['prior_study_status']['state'] == 'FAILED'
            return ''
        raise AssertionError(args)

    monkeypatch.setattr(module, 'command', command)
    module.submit('123')
    assert calls[-1] == ['scontrol', 'release', '456']
    monkeypatch.setenv('SLURM_JOB_ID', '456')
    monkeypatch.setenv('SLURM_NTASKS', '32')
    stages = []
    before = (study / 'test/results/first.json').read_bytes()

    def stage_run(path, stage, groups, cfg, local):
        assert path == study and stage == 'allocation' and not local
        stages.append(stage)

    monkeypatch.setattr(module.campaign, 'stage_run', stage_run)
    monkeypatch.setattr(module.campaign, 'report', lambda *args: stages.append('report'))
    module.run('123')
    assert stages == ['allocation', 'report']
    assert module.read(study / 'status.json')['state'] == 'COMPLETED'
    assert (study / 'test/results/first.json').read_bytes() == before


def test_active_original_job_cannot_be_resumed(recovery, monkeypatch):
    module, study = recovery
    monkeypatch.setattr(module, 'command', lambda args:
                        f'123|{module.getpass.getuser()}|gs_revfix_research|RUNNING')
    with pytest.raises(RuntimeError, match='terminal project-owned'):
        module.submit('123')
