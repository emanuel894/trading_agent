import copy
from fractions import Fraction
from decimal import localcontext, ROUND_UP
import importlib
import unittest

BASE='0529fb9c52ca4bd4b56d56427b072f909c42c978'


def registration(stats=True):
    return {
        'schema':'supplied_offline_evaluation_registration_v3','base_commit':BASE,
        'study_id':'DEMO_MEASUREMENT_V3','measurement_basis':'CUMULATIVE_GROSS_EQUITY_BEFORE_ALL_POSTED_COSTS',
        'initial_equity':'100','initial_mark_utc_ns':0,
        'decision_roster':[{'id':'d1','cut_utc_ns':50}],
        'valuation_grid':[{'id':'g1','mark_utc_ns':100,'receipt_cut_utc_ns':120},{'id':'g2','mark_utc_ns':200,'receipt_cut_utc_ns':220},{'id':'g3','mark_utc_ns':300,'receipt_cut_utc_ns':320}],
        'arms':[{'label':x,'version':x+'-1','code_sha256':'a'*64,'source_policy_sha256':'b'*64,'risk_policy_sha256':'c'*64,'cost_policy_sha256':'d'*64,'cost_scope_sha256':'e'*64} for x in 'ABCD'],
        'statistics':{'interval_utc_ns':100 if stats else None,'periods_per_year':252 if stats else None,
                      'period_risk_free_rate':'0' if stats else None,'frequency_basis_sha256':'f'*64 if stats else None,
                      'independence_basis_sha256':'9'*64 if stats else None}}


def decisions(reg):
    return [{'arm':x,'version':x+'-1','opportunity_id':r['id'],'cut_utc_ns':r['cut_utc_ns'],
            'complete_receipt_upper_utc_ns':r['cut_utc_ns']-1,'source_policy_sha256':'b'*64,'edition_id':'demo-decision-original',
            'revision_of':None,'status':'EVALUATED','reason':'invented'} for x in 'ABCD' for r in reg['decision_roster']]


def valuations(reg):
    values={'A':['100','100','100'],'B':['110','100','104'],'C':['110','102','108'],'D':['100','90','100']}
    out=[]
    for x in 'ABCD':
        prev=reg['initial_mark_utc_ns']
        for i,g in enumerate(reg['valuation_grid']):
            stamp=g['mark_utc_ns'];cut=g['receipt_cut_utc_ns']
            out.append({'arm':x,'version':x+'-1','grid_id':g['id'],'mark_utc_ns':stamp,'receipt_cut_utc_ns':cut,
                'mark_complete_receipt_upper_utc_ns':stamp+1,'source_policy_sha256':'b'*64,'mark_edition_id':'mark-'+x+g['id'],
                'mark_revision_of':None,'mark_status':'MARKED','reason':'invented', 'gross_equity':values[x][i],
                'positions_sha256':'7'*64,'cost_scope_sha256':'e'*64,'cost_status':'COMPLETE',
                'cost_complete_receipt_upper_utc_ns':stamp+2,'cost_frontier_sha256':'8'*64,'cost_edition_id':'cost-frontier-'+x+g['id'],'cost_revision_of':None,
                'cost_interval_start_utc_ns':prev,'cost_interval_end_utc_ns':stamp,
                'costs':[] if x=='A' else [{'id':x+g['id'],'kind':'fee','amount':'1','effective_at_utc_ns':stamp,
                    'complete_receipt_upper_utc_ns':stamp+1,'edition_id':'posting-'+x+g['id'],'revision_of':None}]})
            prev=stamp
    return out


class V3Tests(unittest.TestCase):
    def setUp(self):
        try:self.m=importlib.import_module('agent.research_receipt_v3')
        except ModuleNotFoundError:self.fail('V3 supplied-measurement module missing')

    def eval(self,reg=None,d=None,v=None):
        reg=registration() if reg is None else reg
        return self.m.evaluate(self.m.freeze(reg),decisions(reg) if d is None else d,valuations(reg) if v is None else v)

    def test_decision_density_does_not_change_grid_metrics_or_pair(self):
        a=self.eval();reg=registration();reg['decision_roster']=[{'id':f'd{i}','cut_utc_ns':i*10} for i in range(1,10)]
        b=self.eval(reg);self.assertEqual(a['arms'],b['arms']);self.assertEqual(a['paired_c_minus_b'],b['paired_c_minus_b'])
        self.assertNotEqual(a['registration_sha256'],b['registration_sha256']);self.assertEqual(a['decision_coverage']['A']['EVALUATED'],1);self.assertEqual(b['decision_coverage']['A']['EVALUATED'],9)

    def test_decision_missing_retained_not_path_missing(self):
        reg=registration();d=decisions(reg);d[0].update(status='MISSING',edition_id=None,complete_receipt_upper_utc_ns=None)
        out=self.eval(reg,d=d);self.assertEqual(out['decision_coverage']['A']['MISSING'],1);self.assertFalse(out['common_decision_evidence_complete']);self.assertEqual(out['arms'],self.eval()['arms'])

    def test_net_and_pair_initial_equity_basis(self):
        out=self.eval();b=out['arms']['B'];c=out['arms']['C'];pair=out['paired_c_minus_b']
        self.assertEqual(b['net_equity_series'],['100','109','98','101']);self.assertEqual(c['net_equity_series'],['100','109','100','105'])
        self.assertEqual(b['net_return'],'0.01');self.assertEqual(c['net_return'],'0.05');self.assertEqual(pair['terminal_net_equity_difference'],'4');self.assertEqual(pair['incremental_net_return_difference'],'0.04')
        self.assertEqual([x['difference_on_initial_equity'] for x in pair['grid_path']],['0','0.02','0.04']);self.assertEqual(pair['period_incremental_difference_on_initial_equity'],['0','0.02','0.02'])
        self.assertEqual(pair['descriptive_period_increment_variance'],'0.0001333333333333333333333333333333');self.assertIsNone(pair['inferential_uncertainty']);self.assertIsNone(pair['p_value']);self.assertEqual(pair['inference'],'NOT_EVALUATED')

    def test_no_frequency_support_null_stats_but_path_available(self):
        out=self.eval(registration(False));self.assertEqual(out['arms']['B']['net_return'],'0.01');self.assertIsNone(out['arms']['B']['sharpe']);self.assertIsNone(out['paired_c_minus_b']['descriptive_period_increment_variance']);self.assertIsNone(out['paired_c_minus_b']['inferential_uncertainty']);self.assertFalse(out['common_sharpe_available'])

    def test_frequency_without_independence_null_stats(self):
        r=registration();r['statistics']['independence_basis_sha256']=None;out=self.eval(r)
        self.assertIsNone(out['arms']['B']['sharpe']);self.assertEqual(out['arms']['B']['sharpe_status'],'INDEPENDENCE_NOT_STIPULATED');self.assertIsNone(out['paired_c_minus_b']['descriptive_period_increment_variance'])

    def test_irregular_grid_frequency_claim_rejected_including_initial_gap(self):
        r=registration();r['initial_mark_utc_ns']=1
        with self.assertRaisesRegex(ValueError,'FREQUENCY_GRID_MISMATCH'):self.m.freeze(r)
        r=registration();r['valuation_grid'][1]['mark_utc_ns']=210
        with self.assertRaisesRegex(ValueError,'FREQUENCY_GRID_MISMATCH'):self.m.freeze(r)

    def test_irregular_grid_without_claim_can_measure_path(self):
        r=registration(False);r['initial_mark_utc_ns']=1;r['valuation_grid'][1]['mark_utc_ns']=210
        out=self.eval(r);self.assertEqual(out['arms']['B']['net_return'],'0.01');self.assertIsNone(out['arms']['B']['sharpe'])

    def test_zero_variance_and_complete_flags_separate(self):
        out=self.eval();self.assertEqual(out['arms']['A']['sharpe_status'],'ZERO_VARIANCE');self.assertTrue(out['common_net_return_drawdown_complete']);self.assertFalse(out['common_sharpe_available'])

    def test_explicit_missing_mark_suppresses_arm_and_pair(self):
        r=registration();v=valuations(r);x=next(z for z in v if z['arm']=='C' and z['grid_id']=='g2');x.update(mark_status='MISSING',gross_equity=None,positions_sha256=None,mark_edition_id=None,mark_complete_receipt_upper_utc_ns=None)
        out=self.eval(r,v=v);self.assertEqual(out['arms']['C']['mark_counts']['MISSING'],1);self.assertIsNone(out['arms']['C']['net_return']);self.assertIsNone(out['arms']['C']['net_equity_series'][2]);self.assertIsNone(out['paired_c_minus_b']['incremental_net_return_difference']);self.assertEqual(len(out['valuation_rows']),12);self.assertTrue(out['common_valuation_grid_complete']);self.assertFalse(out['common_supplied_valuation_evidence_complete'])

    def test_cost_unknown_preserved_with_known_postings_and_null_path(self):
        r=registration();v=valuations(r);x=next(z for z in v if z['arm']=='B' and z['grid_id']=='g2');x.update(cost_status='UNKNOWN',cost_complete_receipt_upper_utc_ns=None,cost_frontier_sha256=None,cost_edition_id=None)
        out=self.eval(r,v=v);b=out['arms']['B'];self.assertEqual(b['known_posted_cost_total'],'3');self.assertIsNone(b['complete_posted_cost_total']);self.assertEqual(b['cost_counts']['UNKNOWN'],1);self.assertEqual(b['net_equity_series'],['100','109',None,None]);self.assertIsNone(out['paired_c_minus_b']['terminal_net_equity_difference']);self.assertTrue(out['common_valuation_grid_complete']);self.assertFalse(out['common_supplied_valuation_evidence_complete'])

    def test_complete_valuation_evidence_nonpositive_path_metrics_refused(self):
        reg=registration();v=valuations(reg);v[0]['gross_equity']='0'
        out=self.eval(reg,v=v)
        self.assertTrue(out['common_valuation_grid_complete'])
        self.assertTrue(out['common_supplied_valuation_evidence_complete'])
        self.assertFalse(out['common_net_return_drawdown_complete'])
        self.assertEqual(out['arms']['A']['metric_status'],'NONPOSITIVE_NET_EQUITY')

    def test_empty_decision_roster_explicit_not_evidence_complete(self):
        reg=registration();reg['decision_roster']=[]
        out=self.eval(reg)
        self.assertTrue(out['common_decision_roster_complete'])
        self.assertTrue(out['decision_roster_empty'])
        self.assertFalse(out['common_decision_evidence_complete'])
        self.assertEqual(out['arms'],self.eval()['arms'])
        self.assertEqual(out['paired_c_minus_b'],self.eval()['paired_c_minus_b'])

    def test_same_id_reject_even_identical_and_conflicting(self):
        r=registration();v=valuations(r);v[4]['costs'].append(copy.deepcopy(v[4]['costs'][0]))
        with self.assertRaisesRegex(ValueError,'DUPLICATE_COST_ID'):self.eval(r,v=v)
        v[-1]['costs'][0]['id']=v[3]['costs'][0]['id'];v[4]['costs'].pop()
        with self.assertRaisesRegex(ValueError,'DUPLICATE_COST_ID'):self.eval(r,v=v)

    def test_duplicate_mark_and_decision_refused(self):
        r=registration();v=valuations(r);v.append(copy.deepcopy(v[0]));v[-1]['gross_equity']='101'
        with self.assertRaisesRegex(ValueError,'DUPLICATE_VALUATION'):self.eval(r,v=v)
        d=decisions(r);d.append(copy.deepcopy(d[0]))
        with self.assertRaisesRegex(ValueError,'DUPLICATE_DECISION'):self.eval(r,d=d)

    def test_absent_rows_refused_no_silent_imputation(self):
        r=registration();v=valuations(r)
        with self.assertRaisesRegex(ValueError,'VALUATION_ROSTER_MISMATCH'):self.eval(r,v=v[:-1])
        with self.assertRaisesRegex(ValueError,'DECISION_ROSTER_MISMATCH'):self.eval(r,d=decisions(r)[:-1])

    def test_late_mark_and_cost_claim_not_accepted(self):
        r=registration();v=valuations(r);v[0]['mark_complete_receipt_upper_utc_ns']=120
        with self.assertRaisesRegex(ValueError,'MARK_CUTOFF_NOT_STRICT'):self.eval(r,v=v)
        v=valuations(r);v[0]['cost_complete_receipt_upper_utc_ns']=120
        with self.assertRaisesRegex(ValueError,'COST_CUTOFF_NOT_STRICT'):self.eval(r,v=v)
        v=valuations(r);v[3]['costs'][0]['complete_receipt_upper_utc_ns']=120
        with self.assertRaisesRegex(ValueError,'POSTING_CUTOFF_NOT_STRICT'):self.eval(r,v=v)

    def test_explicit_late_mark_retained_without_economic_value(self):
        r=registration();v=valuations(r);v[0].update(mark_status='LATE',gross_equity=None,positions_sha256=None,mark_complete_receipt_upper_utc_ns=120)
        out=self.eval(r,v=v);self.assertEqual(out['arms']['A']['mark_counts']['LATE'],1);self.assertIsNone(out['arms']['A']['net_return'])

    def test_revised_input_refusal_every_lane(self):
        r=registration();v=valuations(r);v[0]['mark_revision_of']='old'
        with self.assertRaisesRegex(ValueError,'REVISED_MARK'):self.eval(r,v=v)
        v=valuations(r);v[0]['cost_revision_of']='old'
        with self.assertRaisesRegex(ValueError,'REVISED_COST_FRONTIER'):self.eval(r,v=v)
        v=valuations(r);v[3]['costs'][0]['revision_of']='old'
        with self.assertRaisesRegex(ValueError,'REVISED_POSTING'):self.eval(r,v=v)
        d=decisions(r);d[0]['revision_of']='old'
        with self.assertRaisesRegex(ValueError,'REVISED_DECISION'):self.eval(r,d=d)

    def test_cost_scope_interval_and_frontier_not_substituted(self):
        r=registration();v=valuations(r);v[0]['cost_scope_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'COST_SCOPE_MISMATCH'):self.eval(r,v=v)
        v=valuations(r);v[0]['cost_interval_end_utc_ns']=101
        with self.assertRaisesRegex(ValueError,'COST_INTERVAL_MISMATCH'):self.eval(r,v=v)
        v=valuations(r);v[0]['cost_frontier_sha256']=None
        with self.assertRaisesRegex(ValueError,'COST_FRONTIER_REQUIRED'):self.eval(r,v=v)
        v=valuations(r);v[3]['costs'][0]['effective_at_utc_ns']=0
        with self.assertRaisesRegex(ValueError,'POSTING_INTERVAL_MISMATCH'):self.eval(r,v=v)
        v=valuations(r);v[3]['costs'][0]['complete_receipt_upper_utc_ns']=103
        with self.assertRaisesRegex(ValueError,'POSTING_AFTER_COST_FRONTIER'):self.eval(r,v=v)

    def test_version_source_cut_position_bindings(self):
        r=registration();v=valuations(r);v[0]['version']='bad'
        with self.assertRaisesRegex(ValueError,'VERSION_MISMATCH'):self.eval(r,v=v)
        v=valuations(r);v[0]['source_policy_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'SOURCE_POLICY_MISMATCH'):self.eval(r,v=v)
        v=valuations(r);v[0]['receipt_cut_utc_ns']=121
        with self.assertRaisesRegex(ValueError,'VALUATION_CUT_MISMATCH'):self.eval(r,v=v)
        v=valuations(r);v[0]['positions_sha256']=None
        with self.assertRaisesRegex(ValueError,'POSITION_MARK_REQUIRED'):self.eval(r,v=v)

    def test_exact_rational_and_integer_sqrt_rounding(self):
        self.assertEqual(self.m._render(Fraction(1,3)),'0.3333333333333333333333333333333333')
        self.assertEqual(self.m._render(Fraction(5,10**35)),'0')
        self.assertEqual(self.m._render(Fraction(15,10**35)),'0.0000000000000000000000000000000002')
        self.assertEqual(self.m._render_sqrt(Fraction(2,1)),'1.4142135623730950488016887242096981')
        self.assertEqual(self.m._render_sqrt(Fraction(25,10**70)),'0')
        self.assertEqual(self.m._render_sqrt(Fraction(225,10**70)),'0.0000000000000000000000000000000002')

    def test_decimal_context_no_effect_and_canonical_permutation(self):
        r=registration();a=self.eval(r)
        with localcontext() as ctx:
            ctx.prec=3;ctx.rounding=ROUND_UP
            b=self.eval(r,d=list(reversed(decisions(r))),v=list(reversed(valuations(r))))
        self.assertEqual(a,b);self.assertEqual(a['authority'],'NONE');self.assertEqual(a['source_admission'],'NOT_GRANTED');self.assertEqual(a['investment_inference'],'NOT_EVALUATED')
        import hashlib
        self.assertEqual(a['receipt_sha256'],hashlib.sha256(self.m.canonical({k:v for k,v in a.items() if k!='receipt_sha256'})).hexdigest())

    def test_bounds_reject_excess_literal_and_grid(self):
        r=registration();v=valuations(r);v[0]['gross_equity']='100.123456789'
        with self.assertRaisesRegex(ValueError,'INVALID_EQUITY'):self.eval(r,v=v)
        r=registration(False);r['valuation_grid']=[{'id':f'g{i}','mark_utc_ns':i*100,'receipt_cut_utc_ns':i*100+20} for i in range(1,514)]
        with self.assertRaisesRegex(ValueError,'GRID_LIMIT'):self.m.freeze(r)

if __name__=='__main__':unittest.main(verbosity=2)
