from contextlib import closing
import json,sqlite3,tempfile,unittest
from pathlib import Path
from agent import public_availability_position_demo as s
class PublicAvailabilityTests(unittest.TestCase):
    def run_mode(self,mode):
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'demo';r=s.run(out,mode)
            with closing(sqlite3.connect(str(out/'shadow.sqlite'))) as db:
                self.assertEqual(db.execute('select count(*) from shadow_decisions').fetchone()[0],2)
                self.assertEqual(db.execute('select status,count(*) from intents group by status').fetchall(),
                                 [('SHADOW_ONLY',1)] if mode=='complete' else [])
            self.assertEqual(r['authority'],'NONE')
            self.assertEqual(r['economic_assertion_scope'],'SAME_PROCESS_TOY_ONLY')
            self.assertFalse(r['product_ledger']['economic_ledger'])
            return r
    def test_complete_actual_pre_effect_risk(self):
        r=self.run_mode('complete');a,b=r['slots']
        self.assertEqual((a['qualified_position'],a['aggregate_nav']),(0,498))
        self.assertEqual((b['qualified_position'],b['aggregate_nav']),(1,496))
        self.assertFalse(a['shadow']['risk_called'])
        self.assertTrue(b['shadow']['risk_called'])
        self.assertEqual(b['shadow']['outcome'],'SHADOW_ONLY')
        self.assertEqual(b['modeled_side'],'BUY')
    def test_cost_gap_retains_known_position_but_nav_unknown(self):
        r=self.run_mode('cost-gap');a,b=r['slots']
        self.assertEqual([x['qualified_position'] for x in (a,b)],[0,0])
        self.assertEqual([x['aggregate_nav'] for x in (a,b)],[None,None])
        self.assertEqual([x['known_posted_cost_total'] for x in (a,b)],[0,2])
        self.assertEqual([x['modeled_side'] for x in (a,b)],['NONE','NONE'])
        self.assertTrue(b['shadow']['risk_called']);self.assertEqual(b['shadow']['reason'],'unknown_account_state')
    def test_effect_gap_keeps_position_prefix_unqualified(self):
        r=self.run_mode('effect-gap');a,b=r['slots']
        self.assertEqual([x['qualified_position'] for x in (a,b)],[None,None])
        self.assertEqual([x['literal_modeled_position'] for x in (a,b)],[0,0])
        self.assertEqual([x['aggregate_nav'] for x in (a,b)],[None,None])
        self.assertEqual([x['known_posted_cost_total'] for x in (a,b)],[0,2])
        self.assertEqual(b['shadow']['reason'],'unknown_account_state')
    def test_source_gap_alone_no_economic_or_position_taint(self):
        r=self.run_mode('source-gap');a,b=r['slots']
        self.assertEqual(a['source_status'],'MISSING')
        self.assertEqual(a['shadow']['reason'],'ABSTAIN_SOURCE')
        self.assertEqual([x['qualified_position'] for x in (a,b)],[0,0])
        self.assertEqual([x['aggregate_nav'] for x in (a,b)],[498,496])
    def test_missing_second_slot_field_no_side_and_variant_roles_refuse_before_db(self):
        for mutation,reason in [
            (lambda x:x['slots'][1].pop('availability'),'SLOT_FIELDS'),
            (lambda x:x['slots'][1]['decision'].pop('intent'),'DECISION_FIELDS'),
            (lambda x:x['slots'][0]['effect'].__setitem__('side','BUY'),'NO_SIDE_CONTRADICTION'),
            (lambda x:x['slots'][1]['effect'].__setitem__('id','PUBLIC:SOURCE-GAP:NEXT:EFFECT'),'ROLE_ID_MISMATCH')]:
            with self.subTest(reason=reason),tempfile.TemporaryDirectory() as t:
                x=json.loads(s.fixture_bytes('cost-gap'));mutation(x);out=Path(t)/'never'
                with self.assertRaisesRegex(ValueError,reason):s.run(out,'cost-gap',envelope=s.canonical(x))
                self.assertFalse(out.exists())
    def test_duplicate_json_and_cross_variant_refuse(self):
        with self.assertRaisesRegex(ValueError,'DUPLICATE_KEY'):
            s.validate(b'{"schema":"a","schema":"b"}','complete')
        with self.assertRaisesRegex(ValueError,'FIXTURE_IDENTITY'):
            s.validate(s.fixture_bytes('source-gap'),'cost-gap')
