"""Fixed public invented M/R/CASH rehearsal, not a strategy recommendation.
Actual risk/SQLite shadow decision code runs; all price, position, census and
economic evidence here are toy same-process assertions, not a broker ledger.
"""
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from . import risk, ledger
from . import technical_strategy_measurement_v1 as m
from . import research_receipt_v3 as core
from .offline_chart_gov_demo import Bar, Clocks, chart_snapshot

FIXTURE_JSON='{"expected_baseline_costs":{"CASH":"0.15","M":"0.6196","R":"0.6158"},"expected_baseline_final":{"CASH":"1199.85","M":"1201.3804","R":"1202.3842"},"expected_selection":{"CASH":["CASH","ABSTAIN","CASH"],"M":["ZETA-FX","ABSTAIN","KITE-FX"],"R":["KITE-FX","ABSTAIN","ZETA-FX"]},"late_member":{"id":"KITE-FX","op":"OP2","session":"S4"},"marks":[[80,90,110],[84,87,110],[83,89,109],[81,89,109],[83,86,111],[82,88,112],[76,88,100],[74,90,100],[77,92,100]],"modes":["baseline","stale","halt"],"opens":[[82,88,108],[82,87,111],[75,91,101]],"schema":"public-synthetic-risk-demo-fixture-v1","veto_cost":"0.15","veto_final":"1199.85"}'
PUBLIC_FIXTURE_HASH=m.PUBLIC_DEMO_FIXTURE_HASH
EPOCH=datetime(2000,1,1,tzinfo=timezone.utc)

def fixture_hash():
    return sha256(FIXTURE_JSON.encode('ascii')).hexdigest()

def fixture():
    if fixture_hash()!=PUBLIC_FIXTURE_HASH:
        raise ValueError('PUBLIC_FIXTURE_PIN_MISMATCH')
    return json.loads(FIXTURE_JSON)

def registration():
    return {'schema':m.SCHEMA,'comparison_kind':'TECHNICAL_M_R_CASH',
            'base_commit':m.PUBLIC_DEMO_BASE,'study_id':'PUBLIC_SYNTHETIC_RISK_DEMO',
            'fixture_input_sha256':fixture_hash(),'measurement_basis':core.BASIS,
            'initial_equity':'1200','initial_mark_utc_ns':0,
            'decision_roster':[{'id':op,'cut_utc_ns':cut} for op,cut,_,_,_ in m.OPS],
            'valuation_grid':[{'id':'G'+str(s),'mark_utc_ns':t,'receipt_cut_utc_ns':t+5} for s,t in enumerate(m.MARKS)],
            'arms':[{'label':a,'version':a+'-public-demo-v1','method_semantics':m.METHODS[a],
                     **{k:m.H(['PUBLIC_SYNTHETIC_DEMO',a,k,fixture_hash()]) for k in core._ARM_KEYS-{'label','version'}}} for a in m.LABELS],
            'statistics':dict(m.STATS),'currency':m.CURRENCY,'unit':m.UNIT,
            'cost_census_schema':'public_same_process_toy_census_v1'}

def tick(n):
    return EPOCH+timedelta(seconds=n)

def close_members(f,op,cut,s0,s1):
    """Use the public chart's exact as-of selector on public invented closes."""
    members=[];scores={};latest={}
    for j,asset in enumerate(m.IDS):
        bars=[]
        for s in (s0,s1):
            t=m.MARKS[s];price=f['marks'][s][j]
            late=(op,asset,'S'+str(s))==(f['late_member']['op'],f['late_member']['id'],f['late_member']['session'])
            upper=cut if late else t+4
            edition=f'PUBLIC-{op}-{asset}-S{s}'
            clocks=Clocks(tick(t+1),tick(t+1),tick(t+2),tick(t+3),tick(upper))
            bars.append(Bar(edition,tick(t),price,price+1,price-1,price,10,clocks))
            members.append({'id':asset,'session':'S'+str(s),'status':'ORIGINAL','edition_id':edition,
                            'revision_of':None,'receipt_upper':upper,
                            'receipt_sha256':m.H(['INVENTED_PUBLIC_ORIGINAL',edition,price,upper])})
        snapshot=chart_snapshot(tuple(b.end for b in bars),tuple(bars),tick(cut))
        if len(snapshot['rows'])==2 and all(x['status']=='available' for x in snapshot['rows']):
            a,b=(x['close'] for x in snapshot['rows'])
            scores[asset]=Fraction(b,a)-1;latest[asset]=b
    return members,scores,latest

def choose(method,scores):
    if set(scores)!=set(m.IDS):
        return 'ABSTAIN','INCOMPLETE_OR_LATE_ORIGINAL'
    if method=='CASH':
        return 'CASH','CASH_BASELINE'
    sign=1 if method=='M' else -1
    eligible=[(sign*score,asset) for asset,score in scores.items() if sign*score>0]
    if not eligible:return 'CASH','NO_POSITIVE_SCORE'
    return sorted(eligible,key=lambda x:(-x[0],x[1]))[0][1],'RANKED_INVENTED_CLOSE'

def actual_gate(store,mode,binding,op,cut,s1,selection,reason,latest,cash):
    """Execute actual pure risk and transactional non-executable shadow recorder."""
    payload={'authority':'NONE','scope':'PUBLIC_INVENTED_ONLY','selection':selection,
             'reason':reason,'method':binding['method_id'],'opportunity':op,'fixture_sha256':fixture_hash()}
    called=False
    if selection in m.IDS:
        price=float(latest[selection]);quote=m.MARKS[s1]-(100 if mode=='stale' else 0)
        intent=risk.Intent('BUY',1,price*1.0002,price,price,float(quote),float(cut),selection)
        snapshot=risk.Snapshot(equity=float(m.money(cash)),available_cash=float(m.money(cash-m.FEE-m.DATA)),
                               gross_usd=0.0,symbol_usd=0.0,known=True)
        limits=risk.Limits(max_symbol=.2)
        payload.update(intent=asdict(intent),snapshot=asdict(snapshot),limits=asdict(limits),
                       snapshot_scope='INVENTED_FLAT_SAME_PROCESS_NOT_ACCOUNT_RECONCILIATION',
                       quote_scope='INVENTED_ZERO_SPREAD_PRIOR_CLOSE')
        def evaluate(halted):
            nonlocal called
            called=True
            return risk.check(intent,replace(snapshot,halted=halted),limits)
    else:
        def evaluate(halted):return False,reason
    verdict=store.record_shadow(f'PUBLIC-DEMO:{mode}:{binding["method_id"]}:{op}',payload,evaluate)
    if verdict['replayed'] or (selection in m.IDS and not called):
        raise ValueError('FRESH_ACTUAL_GATE_REQUIRED')
    return {**verdict,'risk_called':called,'executable':False,'stage':'PRE_EFFECT'}

def key(method,cause,kind,allocation):
    # Predeclared expected key roles use fixed fixture selection and mode, not posted records.
    return m.H({'method':method,'cause':cause,'kind':kind,'allocation':allocation})

def build_inputs(store,mode,f,reg):
    decisions=[];effects=[];vals=[];rosters=[];posts=[];traces=[]
    for arm in reg['arms']:
        method=arm['label'];binding={'study_id':reg['study_id'],'method_id':method,'version':arm['version']}
        domain={'currency':m.CURRENCY,'unit':m.UNIT}
        cash=m.INITIAL;reference=m.INITIAL;effect_ids=[]
        for s,t in enumerate(m.MARKS):
            g='G'+str(s);previous=0 if s==0 else m.MARKS[s-1]
            op_data=next(((j,row) for j,row in enumerate(m.OPS) if row[-1]==s),None)
            current=[];expected=[];disposition='NO_OP';positions=[]
            if op_data:
                j,(op,cut,s0,s1,_)=op_data
                members,scores,latest=close_members(f,op,cut,s0,s1)
                selection,reason=choose(method,scores)
                if selection!=f['expected_selection'][method][j]:raise ValueError('PUBLIC_RANK_CONTROL_MISMATCH')
                verdict=actual_gate(store,mode,binding,op,cut,s1,selection,reason,latest,cash)
                traces.append(verdict)
                accepted=verdict['outcome']=='SHADOW_ONLY'
                rc='MODELED_RISK_ACCEPT' if accepted else ('PRODUCT_RISK_REFUSED' if selection in m.IDS else 'NO_CANDIDATE')
                d={**binding,'opportunity_id':op,'cut_utc_ns':cut,'population_sha256':m.H(list(m.IDS)),
                   'members':members,'future_editions':[],'decision_id':method+op,
                   'predecision_frontier_sha256':m.H({'method_id':method,'opportunity_id':op,'effect_ids':list(effect_ids),
                          'positions':[],'modeled_cash':m.money(cash),'unresolved':False}),
                   'selection':selection,'risk_code':rc,'reason':reason}
                d['decision_sha256']=m.H({k:v for k,v in d.items() if k!='future_editions'})
                decisions.append(d)
                expected_selection=f['expected_selection'][method][j]
                expected_trade=(mode=='baseline' and expected_selection in m.IDS)
                data_id=method+':'+op+':DATA'
                expected.append(key(method,data_id,'data','COMMON_OP'))
                if expected_trade:
                    k=m.IDS.index(expected_selection)
                    # Separate reference path from frozen expected trade, never net plus received costs.
                    reference+=m.units(str(f['marks'][s][k]-f['opens'][j][k]),'REFERENCE_CHANGE')
                    for side in ('BUY','SELL'):
                        for kind in ('fee','slippage'):
                            expected.append(key(method,method+':'+op+':'+side,kind,'EXECUTED_SIDE'))
                cash_before=cash
                def effect(kind,eid,at,asset=None,raw=None,modeled=None):
                    return {**binding,**domain,'opportunity_id':op,'effect_id':eid,'kind':kind,'id':asset,
                            'qty':None if asset is None else 1,'reference_price':None if raw is None else m.money(raw),
                            'modeled_price':None if modeled is None else m.money(modeled),
                            'fee':None if asset is None else m.money(m.FEE),'effective_at':at,'receipt_upper':at+1,
                            'edition_id':'PUBLIC-EDITION-'+eid,'revision_of':None,
                            'receipt_sha256':m.H(['SAME_PROCESS_INVENTED_EFFECT',eid,at,raw,modeled]),
                            'decision_sha256':d['decision_sha256']}
                # Charge once even on abstention. No modeled side can occur before actual ledger verdict.
                current.append(effect('DATA',data_id,cut+1));cash-=m.DATA;disposition='NO_EFFECT'
                if accepted:
                    k=m.IDS.index(selection)
                    raw_buy=m.units(str(f['opens'][j][k]),'RAW_BUY')
                    raw_sell=m.units(str(f['marks'][s][k]),'RAW_SELL')
                    buy=raw_buy+raw_buy//5000;sell=raw_sell-raw_sell//5000
                    # Strict integer frozen one-unit and fee-inclusive no-leverage bounds.
                    if 5*buy>cash_before or buy+m.FEE>cash:
                        disposition='LATER_PRICE_REFUSED'
                    else:
                        current.append(effect('BUY',method+':'+op+':BUY',cut+2,selection,raw_buy,buy))
                        cash-=buy+m.FEE
                        current.append(effect('SELL',method+':'+op+':SELL',t,selection,raw_sell,sell))
                        cash+=sell-m.FEE;disposition='COMPLETE_ROUNDTRIP'
                for e in current:
                    effects.append(e);effect_ids.append(e['effect_id'])
                    if e['kind']=='DATA':costs=[('data','COMMON_OP',m.DATA)]
                    else:
                        adverse=abs(m.units(e['modeled_price'],'MODELED')-m.units(e['reference_price'],'RAW'))
                        costs=[('fee','EXECUTED_SIDE',m.FEE),('slippage','EXECUTED_SIDE',adverse)]
                    for kind,alloc,amount in costs:
                        posts.append({**binding,**domain,'grid_id':g,'posting_id':'posting-'+e['effect_id']+'-'+kind,
                                      'economic_occurrence_key':key(method,e['effect_id'],kind,alloc),'original_cause_id':e['effect_id'],
                                      'kind':kind,'allocation':alloc,'amount':m.money(amount),'effective_at':e['effective_at'],
                                      'complete_receipt_upper':e['receipt_upper'],'edition_id':'PUBLIC-POST-'+e['effect_id']+'-'+kind,
                                      'revision_of':None,'cause_edition_id':e['edition_id'],'cost_scope_sha256':arm['cost_scope_sha256']})
            vals.append({**binding,**domain,'grid_id':g,'mark_utc_ns':t,'receipt_cut_utc_ns':t+5,
                         'mark_status':'MARKED','mark_edition_id':'PUBLIC-MARK-'+method+g,'mark_revision_of':None,'mark_receipt_upper':t+2,
                         'marks':dict(zip(m.IDS,map(str,f['marks'][s]))),
                         'position_frontier':{'method_id':method,'grid_id':g,'effect_ids':list(effect_ids),
                                             'positions':positions,'basis':'REFERENCE_AND_NET_SAME_EFFECTS'},
                         'reference_cash':m.money(reference),'reference_gross':m.money(reference),'net_readback':m.money(cash),
                         'effect_frontier_complete':True,'effect_disposition':disposition,'unresolved':False,
                         'reference_witness_sha256':m.H(['SAME_PROCESS_TOY_EXPECTED_REFERENCE',method,g,reference]),
                         'net_witness_sha256':m.H(['SAME_PROCESS_TOY_MODELED_NET',method,g,cash]),
                         'reference_role':'SAME_PROCESS_TOY_REFERENCE','net_role':'SAME_PROCESS_TOY_MODELED_NET'})
            r={**binding,**domain,'grid_id':g,'interval_start':previous,'interval_end':t,
               'cost_scope_sha256':arm['cost_scope_sha256'],'closed_frontier_id':'PUBLIC-CENSUS-'+method+g,
               'original_edition_id':'PUBLIC-CENSUS-EDITION-'+method+g,
               'complete_receipt_upper':t+3,'expected_keys':expected,'status':'COMPLETE','proof_role':'SAME_PROCESS_PREDECLARED_TOY_CENSUS'}
            r['independent_roster_sha256']=m.H(r);rosters.append(r)
    return {'registration':reg,'decisions':decisions,'effects':effects,'valuations':vals,'rosters':rosters,'postings':posts},traces

def run(output,mode):
    f=fixture()
    if mode not in f['modes']:raise ValueError('INVALID_FIXED_MODE')
    output=Path(output)
    if output.exists() or output.is_symlink():raise ValueError('FRESH_OUTPUT_REQUIRED')
    output.mkdir(mode=0o700,parents=False,exist_ok=False)
    reg=registration();frozen=m.freeze(reg)
    store=ledger.Ledger(str(output/'shadow.sqlite'))
    try:
        if mode=='halt':store.halt('PUBLIC_INVENTED_HALT_CONTROL')
        inputs,traces=build_inputs(store,mode,f,reg)
        rows=store.db.execute('SELECT decision_id,outcome,reason,halt_latched FROM shadow_decisions ORDER BY decision_id').fetchall()
        intents=store.db.execute('SELECT intent_id,status FROM intents ORDER BY intent_id').fetchall()
    finally:store.close()
    if len(rows)!=9 or len(traces)!=9 or any(x[1]!='SHADOW_ONLY' for x in intents):
        raise ValueError('NONEXECUTABLE_LEDGER_INVARIANT')
    if sorted((x['decision_id'],x['outcome'],x['reason'],int(x['halt_latched_at_decision'])) for x in traces)!=rows:
        raise ValueError('ACTUAL_LEDGER_READBACK_MISMATCH')
    try:
        projected=m.project_technical_v1(frozen,inputs['decisions'],inputs['effects'],inputs['valuations'],inputs['rosters'],inputs['postings'])
        receipt=m.evaluate(frozen,projected)
        for method in m.LABELS:
            expected_cost=f['expected_baseline_costs'][method] if mode=='baseline' else f['veto_cost']
            expected_final=f['expected_baseline_final'][method] if mode=='baseline' else f['veto_final']
            arm=receipt['methods'][method]
            if arm['complete_posted_cost_total']!=expected_cost or arm['net_equity_series'][-1]!=expected_final:
                raise ValueError('PREDECLARED_PUBLIC_TOY_EXPECTATION_MISMATCH')
        measurement={'status':'PROJECTED','receipt':receipt,'projection_inputs':inputs}
    except (ValueError,KeyError,TypeError) as exc:
        measurement={'status':'REFUSED','reason':type(exc).__name__+':'+str(exc),'receipt':None,'projection_inputs':inputs}
    result={'authority':'NONE','scientific_evaluated':0,'source_admission':'NOT_GRANTED',
            'actual_paper':'HOLD','real_shadow_gate':'NOT_INVOKED_HOLD','mode':mode,
            'shadow_decisions':traces,'product_ledger':{'decision_rows':rows,'intent_rows':intents,'economic_ledger':False},
            'measurement':measurement,
            'scope':'PUBLIC INVENTED FIXTURE ONLY; actual non-executable risk/decision ledger; toy economics and all reference/net/census evidence SAME_PROCESS_ASSERTIONS_NOT_INDEPENDENT_CUSTODY'}
    (output/'receipt.json').write_text(json.dumps(result,sort_keys=True,allow_nan=False),encoding='utf-8')
    return result
