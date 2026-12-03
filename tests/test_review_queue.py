"""Regression checks for submission while other projects occupy the CPU quota."""
from copy import deepcopy
import json

import pytest

from contractreview import hpc


def sample_source():
    return {
        'previous': {'runtime': 'same-runtime'},
        'review_files': {
            'contractreview/hpc.py': 'old-launcher',
            'contractreview/controls.py': 'same-controls',
            'BatchReview': 'same-batch',
        },
    }


def test_busy_capacity_can_queue_but_oversized_request_is_rejected():
    assert hpc.queue_allowance('limit|cpu=1000,gres/gpu=4|', '192\n132\n132\n132', 480) == (588, 1000)
    with pytest.raises(RuntimeError):
        hpc.queue_allowance('limit|cpu=1000|', '', 1280)
    with pytest.raises(RuntimeError):
        hpc.queue_allowance('limit|gres/gpu=4|', '', 480)


def test_pilot_accepts_only_launcher_difference():
    pilot = sample_source()
    current = deepcopy(pilot)
    current['review_files']['contractreview/hpc.py'] = 'new-launcher'
    assert hpc.pilot_source_matches(pilot, current)
    current['review_files']['contractreview/controls.py'] = 'new-controls'
    assert not hpc.pilot_source_matches(pilot, current)
    current = deepcopy(pilot)
    current['previous']['runtime'] = 'changed-runtime'
    assert not hpc.pilot_source_matches(pilot, current)
    current = deepcopy(pilot)
    del current['review_files']['contractreview/hpc.py']
    assert not hpc.pilot_source_matches(pilot, current)


def test_normal_research_entrypoint_queues_busy_account_and_writes_receipt(tmp_path, monkeypatch):
    base = tmp_path / 'outputs/reviewerfix'
    pilot = base / 'studies/review-pilot-existing'
    pilot.mkdir(parents=True)
    (pilot / 'status.json').write_text(json.dumps({'state': 'COMPLETED'}))
    (pilot / 'protocol.json').write_text(json.dumps({'source': sample_source()}))
    current = sample_source()
    current['review_files']['contractreview/hpc.py'] = 'new-launcher'
    monkeypatch.setattr(hpc, 'ROOT', tmp_path)
    monkeypatch.setattr(hpc, 'HPC', tmp_path)
    monkeypatch.setattr(hpc, 'BASE', base)
    monkeypatch.setattr(hpc, 'check', lambda preset: None)
    monkeypatch.setattr(hpc, 'source', lambda: current)
    calls = []

    def command(args):
        calls.append(args)
        if args[0] == 'sacctmgr':
            return 'limit|cpu=1000|'
        if args[0] == 'squeue':
            return '588' if '%C' in args else 'other-job|unrelated_project'
        if args[:3] == ['scontrol', 'show', 'partition']:
            return 'PartitionName=longq MaxTime=20-00:00:00'
        if args[0] == 'sbatch':
            assert '--hold' in args and '--ntasks=480' in args
            assert '--test-only' not in args
            return '123456'
        if args[:2] == ['scontrol', 'release']:
            receipt = json.loads((base / 'submissions/123456.json').read_text())
            assert receipt['running_cpus_at_submission'] == 588
            assert receipt['qos_cpu_limit'] == 1000
            assert receipt['source_sha256'] == hpc.sha(current)
            return ''
        raise AssertionError(args)

    monkeypatch.setattr(hpc, 'command', command)
    hpc.submit('research')
    assert calls[-1] == ['scontrol', 'release', '123456']
    assert sum(args[0] == 'sbatch' for args in calls) == 1
