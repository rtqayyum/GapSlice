"""Mocked scheduler transaction checks, not remote Slurm execution."""
import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import contractcheck.launch as launch

class LaunchTests(unittest.TestCase):
 def run_request(self,used):
  events=[]
  def command(args):
   events.append(args)
   if args[0]=='squeue':return str(used) if '%C' in args else ''
   if args[0]=='sacctmgr':return 'limit|cpu=1000,gres/gpu=4|'
   if args[:3]==['scontrol','show','partition']:return 'PartitionName=shortq MaxTime=2-00:00:00'
   if args[0]=='sbatch':return '' if '--test-only' in args else '9876543'
   if args[:2]==['scontrol','release']:return ''
   raise AssertionError(args)
  with tempfile.TemporaryDirectory() as td:
   root=Path(td)
   with patch.multiple(launch,ROOT=root,HPC=root),patch.object(launch,'check'),patch.object(launch,'source',return_value={'mock':True}),patch.object(launch,'command',side_effect=command),patch.object(launch,'immutable',side_effect=lambda p,v:events.append(['receipt',v])):
    try:launch.submit()
    except RuntimeError:
     if used+32<=1000:raise
  return events
 def test_exact_32_cpu_request_and_receipt_before_release(self):
  rows=self.run_request(96)
  submitted=[r for r in rows if r[0]=='sbatch' and '--hold' in r][0]
  self.assertIn('--ntasks=32',submitted);self.assertIn('--nodes=1',submitted);self.assertIn('--time=2-00:00:00',submitted)
  self.assertFalse(any('gpu' in r for r in submitted))
  self.assertLess(next(i for i,r in enumerate(rows) if r[0]=='receipt'),next(i for i,r in enumerate(rows) if r[:2]==['scontrol','release']))
 def test_exceeded_effective_quota_prevents_submission(self):
  rows=self.run_request(980)
  self.assertFalse(any(r[0]=='sbatch' for r in rows))

if __name__=='__main__':unittest.main()
