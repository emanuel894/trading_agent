"""Invented shape/refusal tests, no expected strategy outputs or scientific conclusions."""
import copy
import unittest
from agent import technical_strategy_measurement_v1 as m
from agent import research_receipt_v3 as core

H=m.H

def registration():
    return {'schema':m.SCHEMA,'comparison_kind':'TECHNICAL_M_R_CASH','base_commit':m.BASE,
        'study_id':'INVENTED_PROJECTOR','fixture_input_sha256':m.FIXTURE_HASH,
        'measurement_basis':core.BASIS,'initial_equity':'1200','initial_mark_utc_ns':0,
        'decision_roster':[{'id':op,'cut_utc_ns':cut} for op,cut,_,_,_ in m.OPS],
        'valuation_grid':[{'id':'G'+str(s),'mark_utc_ns':t,'receipt_cut_utc_ns':t+5} for s,t in enumerate(m.MARKS)],
        'arms':[{'label':x,'version':x+'-v1','method_semantics':m.METHODS[x],
                  **{k:H([x,k]) for k in core._ARM_KEYS-{'label','version'}}} for x in m.LABELS],
        'statistics':dict(m.STATS),'currency':m.CURRENCY,'unit':m.UNIT,
        'cost_census_schema':'independent_effect_allocation_census_v1'}

def seal_decision(d):
    d['decision_sha256']=H({k:v for k,v in d.items() if k not in ('decision_sha256','future_editions')})
def seal_roster(r):
    r['independent_roster_sha256']=H({k:v for k,v in r.items() if k!='independent_roster_sha256'})

def supplied(trade=False):
    # Structural literals only, not the Kepler baseline numeric outcome oracle.
    r=registration();decisions=[];effects=[];vals=[];rosters=[];posts=[]
    for a in r['arms']:
        method=a['label'];binding={'study_id':r['study_id'],'method_id':method,'version':a['version']}
        domain={'currency':m.CURRENCY,'unit':m.UNIT}
        ids=[];ref=net=m.INITIAL
        for s,t in enumerate(m.MARKS):
            g='G'+str(s);prior=0 if s==0 else m.MARKS[s-1]
            closed=[];keys=[]
            op_tuple=next((x for x in m.OPS if x[-1]==s),None)
            taking=bool(trade and method=='M' and s==2)
            if op_tuple:
                op,cut,s0,s1,_=op_tuple
                members=[{'id':i,'session':'S'+str(j),'status':'ORIGINAL','edition_id':i+'-S'+str(j)+'-original',
                          'revision_of':None,'receipt_upper':m.MARKS[j]+4,'receipt_sha256':H([i,j])}
                          for i in m.IDS for j in (s0,s1)]
                if op=='OP2':
                    next(x for x in members if x['id']=='KITE-FX' and x['session']=='S4')['receipt_upper']=cut
                d={**binding,'opportunity_id':op,'cut_utc_ns':cut,'population_sha256':H(list(m.IDS)),
                    'members':members,'future_editions':[],'decision_id':method+op,'predecision_frontier_sha256':
                    H({'method_id':method,'opportunity_id':op,'effect_ids':list(ids),'positions':[],
                       'modeled_cash':m.money(net),'unresolved':False}),
                    'selection':'ZETA-FX' if taking else ('ABSTAIN' if op=='OP2' else 'CASH'),
                    'risk_code':'MODELED_RISK_ACCEPT' if taking else 'NO_CANDIDATE','reason':'INVENTED_SHAPE'}
                seal_decision(d);decisions.append(d)
                def eff(kind,at,reference=None,modeled=None):
                    eid=method+op+kind
                    return {**binding,**domain,'opportunity_id':op,'effect_id':eid,'kind':kind,
                      'id':None if kind=='DATA' else 'ZETA-FX','qty':None if kind=='DATA' else 1,
                      'reference_price':reference,'modeled_price':modeled,'fee':None if kind=='DATA' else '0.10',
                      'effective_at':at,'receipt_upper':at,'edition_id':'edition-'+eid,'revision_of':None,
                      'receipt_sha256':H([eid,'effect']),'decision_sha256':d['decision_sha256']}
                closed.append(eff('DATA',cut+1));net-=m.DATA
                if taking:
                    closed.extend([eff('BUY',cut+2,'100','100.02'),eff('SELL',t,'100','99.98')])
                    net-=m.units('0.24','FIXTURE_INPUT')
                for e in closed:
                    effects.append(e);ids.append(e['effect_id'])
                    rules=[('data','COMMON_OP','0.05')] if e['kind']=='DATA' else [('fee','EXECUTED_SIDE','0.10'),('slippage','EXECUTED_SIDE','0.02')]
                    for kind,allocation,amount in rules:
                        key=m.effect_key(method,e['effect_id'],kind,allocation);keys.append(key)
                        posts.append({**binding,**domain,'grid_id':g,'posting_id':'posting-'+e['effect_id']+'-'+kind,
                            'economic_occurrence_key':key,'original_cause_id':e['effect_id'],'kind':kind,'allocation':allocation,
                            'amount':amount,'effective_at':e['effective_at'],'complete_receipt_upper':e['receipt_upper'],
                            'edition_id':'original-posting-'+e['effect_id']+'-'+kind,'revision_of':None,
                            'cause_edition_id':e['edition_id'],'cost_scope_sha256':a['cost_scope_sha256']})
            v={**binding,**domain,'grid_id':g,'mark_utc_ns':t,'receipt_cut_utc_ns':t+5,
                'mark_status':'MARKED','mark_edition_id':method+g+'-mark','mark_revision_of':None,
                'mark_receipt_upper':t+1,'marks':{i:'100' for i in m.IDS},
                'position_frontier':{'method_id':method,'grid_id':g,'effect_ids':list(ids),'positions':[],
                    'basis':'REFERENCE_AND_NET_SAME_EFFECTS'},
                'reference_cash':m.money(ref),'reference_gross':m.money(ref),'net_readback':m.money(net),
                'effect_frontier_complete':True,'effect_disposition':'COMPLETE_ROUNDTRIP' if taking else ('NO_EFFECT' if op_tuple else 'NO_OP'),
                'unresolved':False,'reference_witness_sha256':H([method,g,'reference']),
                'net_witness_sha256':H([method,g,'net']),'reference_role':'REFERENCE_ORIGINAL_EFFECTS',
                'net_role':'INDEPENDENT_MODELED_LEDGER_READBACK'}
            vals.append(v)
            census={**binding,**domain,'grid_id':g,'interval_start':prior,'interval_end':t,
                'cost_scope_sha256':a['cost_scope_sha256'],'closed_frontier_id':method+g+'-frontier',
                'original_edition_id':method+g+'-edition','complete_receipt_upper':t+2,'expected_keys':keys,
                'status':'COMPLETE','proof_role':'INDEPENDENT_EXPECTED_CENSUS'}
            seal_roster(census);rosters.append(census)
    return r,[decisions,effects,vals,rosters,posts]

def project(r,rows):
    f=m.freeze(r)
    return f,m.project_technical_v1(f,*rows)
def evaluate(r,rows):
    f,p=project(r,rows);return m.evaluate(f,p)
def first(rows,meth,g):
    return next(x for x in rows if x['method_id']==meth and x['grid_id']==g)

class TechnicalProjectorTests(unittest.TestCase):
    def test_distinct_registry_no_fake_arm(self):
        r,rows=supplied();out=evaluate(r,rows)
        self.assertEqual(tuple(out['methods']),m.LABELS)
        self.assertNotIn('paired_c_minus_b',out)
        for k in ('frequency','variance','inferential_uncertainty','p_value'):self.assertIsNone(out[k])
        self.assertEqual(out['authority'],'NONE')
        self.assertEqual(out['source_admission'],'NOT_GRANTED')
        with self.assertRaises(ValueError):core.freeze(r)
        for labels in (('R','M','CASH'),('M','R','D'),('A','B','C')):
            q=copy.deepcopy(r)
            for arm,label in zip(q['arms'],labels):arm['label']=label
            with self.assertRaises(ValueError):m.freeze(q)

    def test_cross_feed_frozen_and_projection(self):
        r,rows=supplied();f,p=project(r,rows)
        with self.assertRaises(ValueError):core.evaluate(f,[],[])
        with self.assertRaises(ValueError):m.evaluate(f,p.replace(b'technical_m_r_cash_projection_v1',b'wrong_projection_v1',1))

    def test_fixed_roster_equal_cut_and_missing_member(self):
        r,rows=supplied();o=evaluate(r,rows)
        self.assertTrue(o['common_decision_roster_complete'])
        self.assertFalse(o['common_decision_evidence_complete'])
        self.assertTrue(o['common_supplied_valuation_evidence_complete'])
        self.assertTrue(all(o['technical_decision_coverage'][label]['LATE']==1 for label in m.LABELS))
        rows[0].pop()
        with self.assertRaises(ValueError):evaluate(r,rows)
        r,rows=supplied()
        d=rows[0][0];d['members'][0].update(status='MISSING',edition_id=None,receipt_upper=None,receipt_sha256=None)
        d['selection']='ABSTAIN';seal_decision(d)
        # This edits a decision with an effect bound to that decision hash;
        # bind the data-only effect to the new explicit missing decision.
        e=next(x for x in rows[1] if x['method_id']=='M' and x['opportunity_id']=='OP1')
        e['decision_sha256']=d['decision_sha256']
        got=evaluate(r,rows);self.assertTrue(got['common_decision_roster_complete'])
        self.assertFalse(got['common_decision_evidence_complete'])
        self.assertEqual(got['technical_decision_coverage']['M']['MISSING'],1)

    def test_accepted_risk_requires_concrete_selection(self):
        r,rows=supplied()
        d=next(x for x in rows[0] if x['method_id']=='M' and x['opportunity_id']=='OP1')
        d['risk_code']='MODELED_RISK_ACCEPT'; d['selection']='CASH'; seal_decision(d)
        for e in rows[1]:
            if e['method_id']=='M' and e['opportunity_id']=='OP1':e['decision_sha256']=d['decision_sha256']
        with self.assertRaisesRegex(ValueError,'ACCEPTED_RISK_REQUIRES_SELECTION'):evaluate(r,rows)

    def test_incomplete_effect_requires_unresolved(self):
        r,rows=supplied(True)
        first(rows[2],'M','G1')['effect_frontier_complete']=False
        with self.assertRaisesRegex(ValueError,'INCOMPLETE_EFFECT_NOT_UNRESOLVED'):evaluate(r,rows)
        r,rows=supplied()
        rows[1][:]=[e for e in rows[1] if not(e['method_id']=='M' and e['opportunity_id']=='OP1' and e['kind']=='DATA')]
        with self.assertRaisesRegex(ValueError,'INCOMPLETE_EFFECT_NOT_UNRESOLVED'):evaluate(r,rows)

    def test_prior_incomplete_effect_blocks_later_buy(self):
        r,rows=supplied(True)
        first(rows[2],'M','G1').update(effect_frontier_complete=False,unresolved=True)
        d=next(x for x in rows[0] if x['method_id']=='M' and x['opportunity_id']=='OP1')
        d['predecision_frontier_sha256']=H({'method_id':'M','opportunity_id':'OP1','effect_ids':[],
          'positions':[],'modeled_cash':m.money(m.INITIAL),'unresolved':True})
        seal_decision(d)
        for e in rows[1]:
            if e['method_id']=='M' and e['opportunity_id']=='OP1':e['decision_sha256']=d['decision_sha256']
        with self.assertRaisesRegex(ValueError,'PRIOR_EFFECT_UNRESOLVED'):evaluate(r,rows)

    def test_missing_predecision_nav_blocks_buy(self):
        r,rows=supplied(True)
        v=first(rows[2],'M','G1')
        v.update(mark_status='MISSING',mark_edition_id=None,mark_receipt_upper=None,
                 reference_cash=None,reference_gross=None,net_readback=None)
        with self.assertRaisesRegex(ValueError,'PRIOR_NAV_UNAVAILABLE'):evaluate(r,rows)

    def test_over_cap_applied_buy_refused(self):
        r,rows=supplied(True)
        buy=next(e for e in rows[1] if e['method_id']=='M' and e['opportunity_id']=='OP1' and e['kind']=='BUY')
        buy.update(reference_price='400',modeled_price='400.08')
        with self.assertRaisesRegex(ValueError,'MODELED_BUY_VALUE_CAP'):evaluate(r,rows)

    def test_exact_modeled_fee_inclusive_cash_guard(self):
        fn=m._validate_modeled_buy_bounds
        fn(m.units('100','TEST'),m.units('500','TEST'),m.units('100.15','TEST'))
        with self.assertRaisesRegex(ValueError,'MODELED_BUY_VALUE_CAP'):
            fn(m.units('100.01','TEST'),m.units('500','TEST'),m.units('200','TEST'))
        with self.assertRaisesRegex(ValueError,'MODELED_BUY_CASH_BOUND'):
            fn(m.units('0.2','TEST'),m.units('1','TEST'),m.units('0.34','TEST'))

    def test_future_edition_preserved_separately(self):
        r,rows=supplied();before=evaluate(r,rows)
        d=next(x for x in rows[0] if x['method_id']=='M' and x['opportunity_id']=='OP3')
        q=next(x for x in d['members'] if x['id']=='KITE-FX' and x['session']=='S7')
        d['future_editions'].append({'id':q['id'],'session':q['session'],'edition_id':'later-correction',
                                    'revision_of':q['edition_id'],'receipt_upper':109,'receipt_sha256':H('later')})
        after=evaluate(r,rows)
        self.assertEqual(before['technical_decision_coverage'],after['technical_decision_coverage'])
        self.assertEqual(before['methods'],after['methods'])
        self.assertNotEqual(before['projection_sha256'],after['projection_sha256'])
        d['future_editions'][0]['receipt_upper']=104
        with self.assertRaises(ValueError):evaluate(r,rows)

    def test_duplicate_id_and_economic_alias_refuse(self):
        r,rows=supplied(True);p=copy.deepcopy(rows[4][0]);rows[4].append(p)
        with self.assertRaisesRegex(ValueError,'DUPLICATE_COST_ID'):evaluate(r,rows)
        p['posting_id']='different-alias'
        with self.assertRaisesRegex(ValueError,'DUPLICATE_ECONOMIC_COST'):evaluate(r,rows)

    def test_double_subtraction_and_wrong_frontier_refuse(self):
        r,rows=supplied(True);v=first(rows[2],'M','G2')
        v['reference_gross']=v['net_readback']
        with self.assertRaisesRegex(ValueError,'GROSS_NET_OR_FRONTIER_MISMATCH'):evaluate(r,rows)
        r,rows=supplied(True);v=first(rows[2],'M','G2')
        v['position_frontier']['effect_ids']=[]
        with self.assertRaisesRegex(ValueError,'POSITION_EFFECT_FRONTIER'):evaluate(r,rows)

    def test_missing_posted_cost_preserves_unknown_prefix(self):
        r,rows=supplied(True);rows[4]=[p for p in rows[4] if not(
            p['method_id']=='M' and p['grid_id']=='G2' and p['kind']=='fee' and p['original_cause_id'].endswith('BUY'))]
        o=evaluate(r,rows);a=o['methods']['M']
        self.assertIsNone(a['complete_posted_cost_total'])
        self.assertTrue(all(x is None for x in a['net_equity_series'][3:]))
        self.assertIsNotNone(a['known_posted_cost_total'])
        self.assertEqual(a['mark_counts']['MARKED'],9)
        self.assertFalse(o['common_supplied_valuation_evidence_complete'])

    def test_known_empty_requires_closed_roster(self):
        r,rows=supplied();base=evaluate(r,rows)
        self.assertTrue(base['common_supplied_valuation_evidence_complete'])
        q=first(rows[3],'M','G0')
        q.update(status='UNKNOWN',closed_frontier_id=None,original_edition_id=None,
                 independent_roster_sha256=None,complete_receipt_upper=None)
        a=evaluate(r,rows)['methods']['M']
        self.assertIsNone(a['complete_posted_cost_total'])
        self.assertTrue(all(x is None for x in a['net_equity_series'][1:]))

    def test_wrong_currency_scope_interval_edition_allocation_or_cut(self):
        for key,value in [('currency','OTHER'),('unit','OTHER'),('cost_scope_sha256','a'*64),
                          ('effective_at',0),('complete_receipt_upper',2**63-1),
                          ('cause_edition_id','changed'),('allocation','wrong'),('revision_of','old')]:
            r,rows=supplied(True); rows[4][0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):evaluate(r,rows)

    def test_missing_mark_retained_separate_cost(self):
        r,rows=supplied();v=first(rows[2],'M','G1')
        v.update(mark_status='MISSING',mark_edition_id=None,mark_receipt_upper=None,
                 reference_cash=None,reference_gross=None,net_readback=None)
        a=evaluate(r,rows)['methods']['M']
        self.assertIsNone(a['net_return']);self.assertIsNotNone(a['complete_posted_cost_total'])
        self.assertEqual(a['mark_counts']['MISSING'],1)

    def test_same_witness_roles_refused(self):
        r,rows=supplied();v=first(rows[2],'M','G0')
        v['net_witness_sha256']=v['reference_witness_sha256']
        with self.assertRaisesRegex(ValueError,'DISTINCT_ECONOMIC_WITNESSES'):evaluate(r,rows)

    def test_effect_disposition_cannot_omit_promised_side(self):
        r,rows=supplied(True);first(rows[2],'M','G2')['effect_disposition']='NO_EFFECT'
        with self.assertRaises(ValueError):evaluate(r,rows)

    def test_non_economic_diagnostics_do_not_change_metrics(self):
        r,rows=supplied(True);base=evaluate(r,rows)
        # A separate observer may add diagnostic records around the immutable
        # projection; they are not supplied economic opportunities or costs.
        observer={'receipt':base,'diagnostics':[{'ordinal':i,'non_economic':True} for i in range(5)]}
        self.assertEqual(observer['receipt']['methods'],evaluate(r,rows)['methods'])
        q=copy.deepcopy(r);q['decision_roster'].append({'id':'diagnostic','cut_utc_ns':106})
        with self.assertRaises(ValueError):m.freeze(q)

    def test_cost_census_omission_and_extra_posting_refuse(self):
        r,rows=supplied(True);q=first(rows[3],'M','G2')
        q['expected_keys'].pop();seal_roster(q)
        with self.assertRaisesRegex(ValueError,'COST_CENSUS_NOT_FULL'):evaluate(r,rows)
        r,rows=supplied(True);p=rows[4][0];p['complete_receipt_upper']=m.MARKS[2]+3
        with self.assertRaisesRegex(ValueError,'POSTING_AFTER_FRONTIER'):evaluate(r,rows)

    def test_prior_frontier_hash_is_not_just_shape(self):
        r,rows=supplied(True);d=next(x for x in rows[0] if x['method_id']=='M' and x['opportunity_id']=='OP3')
        d['predecision_frontier_sha256']='f'*64;seal_decision(d)
        e=next(x for x in rows[1] if x['method_id']=='M' and x['opportunity_id']=='OP3')
        e['decision_sha256']=d['decision_sha256']
        with self.assertRaisesRegex(ValueError,'PREDECISION_FRONTIER_MISMATCH'):evaluate(r,rows)

    def test_no_implicit_economic_disposition(self):
        r,rows=supplied(True);first(rows[2],'M','G2')['effect_disposition']='MISSING_EXIT'
        with self.assertRaises(ValueError):evaluate(r,rows)

    def test_equal_buy_sell_effective_times_refused(self):
        r,rows=supplied(True)
        buy=next(e for e in rows[1] if e['method_id']=='M' and e['opportunity_id']=='OP1' and e['kind']=='BUY')
        sell=next(e for e in rows[1] if e['method_id']=='M' and e['opportunity_id']=='OP1' and e['kind']=='SELL')
        sell['effective_at']=buy['effective_at']
        for p in rows[4]:
            if p['original_cause_id']==sell['effect_id']: p['effective_at']=sell['effective_at']
        with self.assertRaisesRegex(ValueError,'AMBIGUOUS_MODELED_SIDE_ORDER'):evaluate(r,rows)

    def test_late_original_effect_breaks_causal_closure(self):
        for variant,reason in (
            ('posting','POSTING_BEFORE_CAUSE_RECEIPT'),
            ('census','EFFECT_AFTER_COST_FRONTIER'),
            ('valuation','EFFECT_AFTER_MARK_FRONTIER'),
        ):
            with self.subTest(variant=variant):
                r,rows=supplied(True)
                effect=next(e for e in rows[1] if e['method_id']=='M' and e['opportunity_id']=='OP1' and e['kind']=='BUY')
                effect['receipt_upper']=m.MARKS[2]+4
                own=[p for p in rows[4] if p['original_cause_id']==effect['effect_id']]
                if variant=='posting':
                    q=first(rows[3],'M','G2')
                    q['complete_receipt_upper']=effect['receipt_upper'];seal_roster(q)
                    first(rows[2],'M','G2')['mark_receipt_upper']=effect['receipt_upper']
                elif variant=='census':
                    rows[4][:]=[p for p in rows[4] if p not in own]
                else:
                    for p in own:p['complete_receipt_upper']=effect['receipt_upper']
                    q=first(rows[3],'M','G2')
                    q['complete_receipt_upper']=effect['receipt_upper'];seal_roster(q)
                with self.assertRaisesRegex(ValueError,reason):evaluate(r,rows)

if __name__=='__main__':unittest.main()
