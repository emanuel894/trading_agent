import copy
from decimal import localcontext, ROUND_UP
import importlib
import unittest


def registration():
    return {
        'study_id': 'DEMO_MEASUREMENT_V1', 'measurement_basis': 'CUMULATIVE_GROSS_EQUITY_BEFORE_ALL_POSTED_COSTS',
        'initial_equity': '100', 'periods_per_year': 252, 'period_risk_free_rate': '0',
        'roster': [{'id': 'o1', 'cut_utc_ns': 100}, {'id': 'o2', 'cut_utc_ns': 200}],
        'arms': [{'label': x, 'version': x+'-1', 'code_sha256': 'a'*64, 'source_policy_sha256': 'b'*64,
                  'risk_policy_sha256': 'c'*64, 'cost_policy_sha256': 'd'*64} for x in 'ABCD']}


def records():
    return [{'arm': x, 'version': x+'-1', 'opportunity_id': oid, 'cut_utc_ns': cut,
             'complete_receipt_upper_utc_ns': cut-1, 'status': 'EVALUATED', 'reason': 'invented test',
             'gross_equity': gross, 'costs': [{'id': x+'-'+oid, 'kind': 'fee', 'amount': '1'}]}
            for x in 'ABCD' for oid,cut,gross in [('o1',100,'110'),('o2',200,'100')]]


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        try:
            self.m=importlib.import_module('agent.research_receipt')
        except ModuleNotFoundError:
            self.fail('missing supplied-only research receipt implementation')

    def eval(self, rows=None, reg=None):
        return self.m.evaluate(self.m.freeze(reg or registration()), records() if rows is None else rows)

    def test_net_return_and_drawdown_include_initial_and_costs_once(self):
        out=self.eval()['arms']['A'];self.assertEqual(out['net_equity_series'], ['100','109','98'])
        self.assertEqual(out['net_return'], '-0.02');self.assertAlmostEqual(float(out['max_drawdown']),11/109,places=12)
        self.assertEqual(out['posted_cost_total'],'2')

    def test_sharpe_null_for_zero_variance(self):
        rows=records()
        for row in rows: row['gross_equity']='100';row['costs']=[]
        self.assertIsNone(self.eval(rows)['arms']['A']['sharpe']);self.assertEqual(self.eval(rows)['arms']['A']['net_return'],'0')

    def test_positive_finite_sharpe_with_declared_risk_free_rate(self):
        rows=records();reg=registration();reg['period_risk_free_rate']='0.01'
        for row in rows: row['gross_equity']='110' if row['opportunity_id']=='o1' else '132';row['costs']=[]
        out=self.eval(rows,reg)['arms']['A'];self.assertAlmostEqual(float(out['sharpe']),0.14/(.1/2**.5)*252**.5,places=10)

    def test_missing_opportunity_not_a_complete_case_comparison(self):
        with self.assertRaisesRegex(ValueError,'ROSTER_MISMATCH'): self.eval(records()[:-1])

    def test_duplicate_opportunity_refused(self):
        rows=records();rows.append(copy.deepcopy(rows[0]))
        with self.assertRaisesRegex(ValueError,'DUPLICATE_OPPORTUNITY'):self.eval(rows)

    def test_duplicate_cost_id_refused_even_across_arms(self):
        rows=records();rows[-1]['costs'][0]['id']=rows[0]['costs'][0]['id']
        with self.assertRaisesRegex(ValueError,'DUPLICATE_COST_ID'):self.eval(rows)

    def test_version_mismatch_refused(self):
        rows=records();rows[0]['version']='A-2'
        with self.assertRaisesRegex(ValueError,'VERSION_MISMATCH'):self.eval(rows)

    def test_cut_mismatch_refused(self):
        rows=records();rows[0]['cut_utc_ns']=101
        with self.assertRaisesRegex(ValueError,'CUT_MISMATCH'):self.eval(rows)

    def test_late_receipt_cannot_claim_evaluated(self):
        rows=records();rows[0]['complete_receipt_upper_utc_ns']=100
        with self.assertRaisesRegex(ValueError,'CUTOFF_NOT_STRICT'):self.eval(rows)

    def test_late_and_unknown_rows_retained_and_metrics_null(self):
        rows=records();rows[0].update(status='LATE',gross_equity=None,complete_receipt_upper_utc_ns=100)
        rows[-1].update(status='UNKNOWN',gross_equity=None,complete_receipt_upper_utc_ns=None)
        out=self.eval(rows);self.assertEqual(out['arms']['A']['counts']['LATE'],1)
        self.assertEqual(out['arms']['D']['counts']['UNKNOWN'],1)
        self.assertIsNone(out['arms']['A']['net_return']);self.assertIsNone(out['arms']['D']['sharpe']);self.assertEqual(out['arms']['A']['posted_cost_total'],'2')
        self.assertEqual(len(out['rows']),8);self.assertTrue(out['common_roster_complete']);self.assertFalse(out['common_net_return_drawdown_complete']);self.assertFalse(out['common_sharpe_available'])

    def test_explicit_abstention_economics_retained(self):
        rows=records();rows[0].update(status='ABSTAIN',reason='invented no decision')
        out=self.eval(rows);self.assertEqual(out['arms']['A']['counts']['ABSTAIN'],1);self.assertEqual(out['arms']['A']['net_return'],'-0.02')

    def test_registration_immutable_and_row_permutation_invariance(self):
        raw=registration();f=self.m.freeze(raw);orig=f.sha256;raw['arms'][0]['version']='changed'
        self.assertEqual(f.sha256,orig);self.assertEqual(self.m.evaluate(f,records()),self.m.evaluate(f,list(reversed(records()))))

    def test_cost_basis_not_ambiguous(self):
        reg=registration();reg['measurement_basis']='ALREADY_NET'
        with self.assertRaisesRegex(ValueError,'COST_BASIS'): self.eval(reg=reg)

    def test_nonfinite_or_negative_cost_refused(self):
        rows=records();rows[0]['costs'][0]['amount']='-1'
        with self.assertRaisesRegex(ValueError,'COST_AMOUNT'):self.eval(rows)
        rows=records();rows[0]['gross_equity']='NaN'
        with self.assertRaisesRegex(ValueError,'INVALID_EQUITY'): self.eval(rows)

    def test_nonpositive_net_equity_is_unqualified_not_division_by_zero(self):
        rows=records();rows[0]['gross_equity']='1'
        out=self.eval(rows);self.assertIsNone(out['arms']['A']['sharpe']);self.assertEqual(out['arms']['A']['metric_status'],'NONPOSITIVE_NET_EQUITY')

    def test_unknown_row_must_not_carry_economic_value(self):
        rows=records();rows[0].update(status='UNKNOWN')
        with self.assertRaisesRegex(ValueError,'UNQUALIFIED_EQUITY'): self.eval(rows)


class RevisedReceiptTests(unittest.TestCase):
    setUp = EvaluationTests.setUp
    eval = EvaluationTests.eval
    def test_zero_variance_separate_from_net_economics(self):
        rows=records()
        for row in rows: row['gross_equity']='100';row['costs']=[]
        out=self.eval(rows)
        self.assertTrue(out['common_roster_complete']);self.assertTrue(out['common_net_return_drawdown_complete'])
        self.assertFalse(out['common_sharpe_available']);self.assertNotIn('common_metrics_complete',out)
        self.assertEqual(out['arms']['A']['sharpe_status'],'ZERO_VARIANCE')

    def test_one_period_separate_from_sharpe(self):
        reg=registration();reg['roster']=reg['roster'][:1]
        rows=[r for r in records() if r['opportunity_id']=='o1']
        out=self.eval(rows,reg)
        self.assertTrue(out['common_roster_complete']);self.assertTrue(out['common_net_return_drawdown_complete'])
        self.assertFalse(out['common_sharpe_available']);self.assertEqual(out['arms']['C']['sharpe_status'],'INSUFFICIENT_PERIODS')

    def test_all_complete_and_sharpe_available(self):
        out=self.eval()
        self.assertTrue(out['common_roster_complete']);self.assertTrue(out['common_net_return_drawdown_complete']);self.assertTrue(out['common_sharpe_available'])
        self.assertEqual(out['metric_assumptions']['equal_duration_observation_periods'],'DECLARED_ASSUMPTION_NOT_INDEPENDENTLY_QUALIFIED')
        self.assertEqual(out['metric_assumptions']['metric_decimal_precision'],34)

    def test_refuse_excess_equity_digits_and_fraction(self):
        for val in ('1234567890123','100.123456789','1'+('0'*35)):
            rows=records();rows[0]['gross_equity']=val
            with self.subTest(val=val),self.assertRaisesRegex(ValueError,'INVALID_EQUITY'):self.eval(rows)

    def test_refuse_excess_cost_digits_and_fraction(self):
        for val in ('1234567890123','0.123456789','1'+('0'*35)):
            rows=records();rows[0]['costs'][0]['amount']=val
            with self.subTest(val=val),self.assertRaisesRegex(ValueError,'COST_AMOUNT'):self.eval(rows)

    def test_refuse_excess_initial_equity_and_rf_digits(self):
        for key,val,code in [('initial_equity','1234567890123','INITIAL_EQUITY'),('initial_equity','100.000000001','INITIAL_EQUITY'),('period_risk_free_rate','0.000000001','RISK_FREE_RATE')]:
            reg=registration();reg[key]=val
            with self.subTest(key=key,val=val),self.assertRaisesRegex(ValueError,code):self.eval(reg=reg)

    def test_refuse_excess_roster(self):
        reg=registration();reg['roster']=[{'id':f'x{i}','cut_utc_ns':i} for i in range(10001)]
        with self.assertRaisesRegex(ValueError,'ROSTER_LIMIT'):self.m.freeze(reg)

    def test_refuse_excess_cost_rows(self):
        rows=records();rows[0]['costs']=[{'id':f'cost-{i}','kind':'fee','amount':'0.01'} for i in range(33)]
        with self.assertRaisesRegex(ValueError,'COST_LIMIT'):self.eval(rows)

    def test_exact_supplied_value_and_cost_sum_at_bound(self):
        reg=registration();reg['initial_equity']='999999999999.99999999';rows=records()
        for row in rows:
            row['gross_equity']='999999999999.99999999'
            row['costs']=[{'id':row['arm']+row['opportunity_id']+str(i),'kind':'fee','amount':'999999999999.99999999'} for i in range(32)]
        out=self.eval(rows,reg)
        self.assertEqual(out['arms']['A']['posted_cost_total'],'63999999999999.99999936')
        self.assertEqual(out['arms']['A']['net_equity_series'],['999999999999.99999999','-30999999999999.99999969','-62999999999999.99999937'])
        self.assertEqual(out['arms']['A']['metric_status'],'NONPOSITIVE_NET_EQUITY');self.assertFalse(out['common_net_return_drawdown_complete'])

    def test_ambient_decimal_context_does_not_change_receipt(self):
        expected=self.eval()
        with localcontext() as c:
            c.prec=3;c.rounding=ROUND_UP
            actual=self.eval()
        self.assertEqual(actual,expected)


if __name__=='__main__': unittest.main(verbosity=2)
