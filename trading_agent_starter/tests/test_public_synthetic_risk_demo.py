from contextlib import closing
import unittest,tempfile,sqlite3
from pathlib import Path
from agent import public_synthetic_risk_demo as s
from agent import technical_strategy_measurement_v1 as m
class PublicSyntheticRiskTests(unittest.TestCase):
    def test_distinct_public_fixture_identity_and_old_tuple(self):
        self.assertEqual(s.fixture_hash(),s.PUBLIC_FIXTURE_HASH)
        self.assertNotEqual(s.PUBLIC_FIXTURE_HASH,m.FIXTURE_HASH)
        r=s.registration()
        m.freeze(r)
        r['fixture_input_sha256']=m.FIXTURE_HASH
        with self.assertRaises(ValueError):m.freeze(r)
    def test_actual_approvals_and_toy_measurement(self):
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'demo';r=s.run(out,'baseline')
            self.assertEqual(r['authority'],'NONE')
            self.assertEqual(len(r['shadow_decisions']),9)
            self.assertEqual(sum(x['risk_called'] for x in r['shadow_decisions']),4)
            self.assertEqual(sum(x['outcome']=='SHADOW_ONLY' for x in r['shadow_decisions']),4)
            self.assertEqual(r['measurement']['status'],'PROJECTED')
            self.assertEqual([r['measurement']['receipt']['methods'][x]['complete_posted_cost_total'] for x in ('M','R','CASH')],['0.6196','0.6158','0.15'])
            self.assertEqual([r['measurement']['receipt']['methods'][x]['net_equity_series'][-1] for x in ('M','R','CASH')],['1201.3804','1202.3842','1199.85'])
            self.assertFalse(r['measurement']['receipt']['common_decision_evidence_complete'])
            self.assertTrue(r['measurement']['receipt']['common_supplied_valuation_evidence_complete'])
            with closing(sqlite3.connect(str(out/'shadow.sqlite'))) as db:
                self.assertEqual(db.execute('select status,count(*) from intents group by status').fetchall(),[('SHADOW_ONLY',4)])
            self.assertEqual(r['actual_paper'],'HOLD')
    def test_stale_halt_real_veto_precedes_modeled_buy(self):
        for mode,reason in [('stale','stale_or_future_quote'),('halt','halt_latched')]:
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as t:
                out=Path(t)/mode;r=s.run(out,mode)
                self.assertEqual(sum(x['risk_called'] for x in r['shadow_decisions']),4)
                self.assertEqual({x['reason'] for x in r['shadow_decisions'] if x['risk_called']},{reason})
                self.assertTrue(all(x['outcome']=='ABSTAIN' for x in r['shadow_decisions']))
                self.assertEqual(r['measurement']['status'],'PROJECTED')
                inputs=r['measurement']['projection_inputs']
                self.assertEqual(len(inputs['effects']),9)
                self.assertTrue(all(e['kind']=='DATA' for e in inputs['effects']))
                self.assertEqual(len(inputs['postings']),9)
                for x in ('M','R','CASH'):
                    self.assertEqual(r['measurement']['receipt']['methods'][x]['net_equity_series'][-1],'1199.85')
                with closing(sqlite3.connect(str(out/'shadow.sqlite'))) as db:
                    self.assertEqual(db.execute('select count(*) from intents').fetchone()[0],0)
    def test_public_toy_roles_cannot_claim_legacy_independence(self):
        import copy
        with tempfile.TemporaryDirectory() as t:
            r=s.run(Path(t)/'demo','baseline')
            i=r['measurement']['projection_inputs']
            self.assertEqual(i['registration']['cost_census_schema'],'public_same_process_toy_census_v1')
            self.assertTrue(all(x['proof_role']=='SAME_PROCESS_PREDECLARED_TOY_CENSUS' for x in i['rosters']))
            self.assertTrue(all(x['net_role']=='SAME_PROCESS_TOY_MODELED_NET' for x in i['valuations']))
            self.assertTrue(all(x['reference_role']=='SAME_PROCESS_TOY_REFERENCE' for x in i['valuations']))
            def reproject(q):
                return m.project_technical_v1(m.freeze(q['registration']),q['decisions'],q['effects'],q['valuations'],q['rosters'],q['postings'])
            q=copy.deepcopy(i);q['rosters'][0]['proof_role']='INDEPENDENT_EXPECTED_CENSUS'
            q['rosters'][0]['independent_roster_sha256']=m.H({k:v for k,v in q['rosters'][0].items() if k!='independent_roster_sha256'})
            with self.assertRaises(ValueError):reproject(q)
            q=copy.deepcopy(i);q['valuations'][0]['net_role']='INDEPENDENT_MODELED_LEDGER_READBACK'
            with self.assertRaises(ValueError):reproject(q)
    def test_existing_destination_and_unknown_mode_refuse(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(ValueError):s.run(Path(t),'baseline')
            with self.assertRaises(ValueError):s.run(Path(t)/'new','unsupported')
