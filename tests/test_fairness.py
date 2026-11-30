"""Post-study corrections: intentionally outside the frozen contract fingerprint."""
from dataclasses import replace
from pathlib import Path
import json,tempfile,unittest
import numpy as np
from contractcheck.controls import reference,idm_time_parameter,adapted_nominal,Policy,Model,cbf_upper
from contractlab.baselines import idm,adapted_nominal as original
from contractcheck.campaign import protocol
ROOT=Path(__file__).resolve().parents[1]

class FairnessTests(unittest.TestCase):
    def test_common_reference_smooth_endpoints_and_derivatives(self):
        self.assertEqual(reference(0,1.5,.9),(1.5,0.,0.))
        h,r,a=reference(12,1.5,.9);self.assertAlmostEqual(h,.9);self.assertEqual((r,a),(0.,0.))
        t=6.;eps=1e-4
        self.assertAlmostEqual((reference(t+eps,1.5,.9)[0]-reference(t-eps,1.5,.9)[0])/(2*eps),reference(t,1.5,.9)[1],places=8)
        self.assertAlmostEqual((reference(t+eps,1.5,.9)[1]-reference(t-eps,1.5,.9)[1])/(2*eps),reference(t,1.5,.9)[2],places=8)

    def test_idm_mapping_makes_physical_gap_equilibrium(self):
        for v in [16.7,22.2,30.]:
            for h in [.9,1.2]:
                tau=idm_time_parameter(v,h,35.)
                self.assertAlmostEqual(float(idm(2+h*v,v,v,tau,35.)),0.,places=12)
                self.assertLess(float(idm(2+h*v,v,v,h,35.)),0.)

    def test_legacy_cbf_preserved_and_separate_constraint_has_slack(self):
        policy=Policy(controller='ccc_cbf',variant='legacy')
        args=(30.,22.,21.,-.2,-.5,-2.,1.2,35.,2.,.35,-.05,.01)
        self.assertAlmostEqual(float(adapted_nominal(policy,*args)),float(original(policy,*args)),places=12)
        legacy=cbf_upper(policy,2+1.2*22,22.,22.,0.,-6.,1.2,.35)
        corrected=cbf_upper(replace(policy,variant='separate'),2+1.2*22,22.,22.,0.,-6.,1.2,.35)
        self.assertLess(legacy,0);self.assertGreater(corrected,0)

    def test_manifest_fresh_namespace_pairing_and_resume_serialization(self):
        m=protocol('smoke');self.assertEqual(m,json.loads(json.dumps(m)))
        seeds={t['seed'] for t in m['tasks'] if m['groups'][t['group']]['kind']=='primary'}
        self.assertEqual(len(seeds),1)
        self.assertTrue(m['config']['namespace'].startswith('fairness-design-v1'))
        self.assertNotIn('test_n',m['config']);self.assertEqual(m['config']['stage'],'DESIGN_DIAGNOSTIC_ONLY')
        self.assertEqual(len(protocol('pilot')['tasks']),4992)

    def test_common_plant_physical_and_packet_metrics(self):
        from contractcheck.simulator import simulate
        from gapslice.certified.safety import ensure_tables
        from gapslice.certified.profiles import Profile
        from gapslice.guard.simulator import ENVIRONMENTS
        table=ensure_tables(ROOT/'outputs/fairness/unit-tables')
        p=Profile(n_trucks=3,h_target=1.2,prbs=20,copies=2,layout='parallel',cap=106)
        model=Model(horizon_s=9.,reference_duration_s=3.,radio_mode='absent')
        r=simulate(p,Policy(controller='idm',variant='equilibrium'),ENVIRONMENTS['nominal'],88911,2,'design',table,model)
        self.assertEqual(r['maximum_packet_age_s'],[None,None]);self.assertEqual(r['packet_failures'],2*r['packet_trials_per_episode'])
        self.assertTrue(all(0<=x<=.3+1e-12 for x in r['successful_gain_seconds']))
        self.assertIn('nominal_saturation_ticks',r)

    def test_new_entrypoint_has_only_32_cpu_design_mode(self):
        batch=(ROOT/'BatchFairness').read_text()
        self.assertIn('--ntasks=32',batch);self.assertIn('--wait=0',batch)
        self.assertNotIn('--gres',batch);self.assertNotIn('scancel',batch)
        self.assertIn('--preset pilot',batch)
        launcher=(ROOT/'contractcheck/launch.py').read_text()
        self.assertNotIn("s.add_parser('research')",launcher)

if __name__=='__main__':unittest.main()
