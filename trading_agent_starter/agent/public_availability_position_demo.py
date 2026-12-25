"""Fixed public toy role separation, not a general measurement projector.

One invented unit, two invented observations, four fixed variants. Existing
product risk/check and local non-executable decision persistence actually run;
economic, effect/position, and availability attestations are same-process toy
assertions only. No provider, actual account, evidence admission, or broker.
"""
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path

from . import risk, ledger

MODES=('complete','source-gap','cost-gap','effect-gap')
SCHEMA='public-availability-position-demo-v1'
ASSET='PUBLIC-EMBER'
MAX_ENVELOPE=16384

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')

def digest(value):
    return sha256(canonical(value)).hexdigest()

def req(condition,reason):
    if not condition:raise ValueError(reason)

def fields(value,keys,reason):
    req(type(value) is dict and set(value)==set(keys),reason)

def role_id(mode,slot,role):
    return f'PUBLIC:{mode.upper()}:{slot}:{role}'

def fixture(mode):
    req(type(mode) is str and mode in MODES,'INVALID_FIXED_MODE')
    slots=[]
    for j,name in enumerate(('OPEN','NEXT')):
        cut=15+40*j;mark=25+40*j;deadline=35+40*j
        missing_source=(j==0 and mode=='source-gap')
        candidate=(j==1 and mode in ('complete','cost-gap','effect-gap'))
        effect_unknown=(j==0 and mode=='effect-gap')
        cost_unknown=(j==0 and mode in ('cost-gap','effect-gap'))
        bought=(j==1 and mode=='complete')
        def rid(role):return role_id(mode,name,role)
        expected=[['DATA',2]]+([['BUY_FEE',1]] if bought else [])
        slots.append({'slot':name,'cut':cut,'mark':mark,'deadline':deadline,
            'availability':{'id':rid('AVAILABILITY'),'status':'MISSING' if missing_source else 'ORIGINAL',
                            'upper':None if missing_source else cut-1,'score':None if missing_source else int(candidate),
                            'candidate':ASSET if candidate else None},
            'decision':{'id':rid('DECISION'),'intent':'ABSTAIN_SOURCE' if missing_source else 'CANDIDATE' if candidate else 'NO_SIDE'},
            'effect':{'id':rid('EFFECT'),'status':'UNKNOWN' if effect_unknown else 'COMPLETE',
                      'upper':None if effect_unknown else mark-1,'data':None if effect_unknown else True,
                      'side':None if effect_unknown else 'BUY' if bought else 'NONE'},
            'cost':{'id':rid('COST'),'status':'UNKNOWN' if cost_unknown else 'COMPLETE',
                    'upper':None if cost_unknown else mark+4,'expected':expected,'observed':[] if cost_unknown else expected},
            'position':{'id':rid('POSITION'),'upper':mark+3,'literal_holdings':int(bought)},
            'mark_member':{'id':rid('MARK'),'upper':mark+1,'price':26},
        })
    return {'schema':SCHEMA,'fixture_id':'PUBLIC:'+mode.upper(),'mode':mode,'initial_cash':500,'slots':slots,
            'economic_assertion_scope':'SAME_PROCESS_TOY_ONLY'}

def fixture_bytes(mode):
    return canonical(fixture(mode))

def _pairs(pairs):
    out={}
    for k,v in pairs:
        req(k not in out,'DUPLICATE_KEY');out[k]=v
    return out

def validate(raw,mode):
    """Bounded typed exact-fixture envelope; never a general registry."""
    req(type(raw) is bytes and 0<len(raw)<=MAX_ENVELOPE,'ENVELOPE_BOUND')
    req(type(mode) is str and mode in MODES,'INVALID_FIXED_MODE')
    try:x=json.loads(raw,object_pairs_hook=_pairs,parse_constant=lambda _:req(False,'NONFINITE'))
    except (UnicodeError,json.JSONDecodeError,RecursionError):raise ValueError('ENVELOPE_JSON') from None
    fields(x,('schema','fixture_id','mode','initial_cash','slots','economic_assertion_scope'),'ENVELOPE_FIELDS')
    req(x['schema']==SCHEMA and x['mode']==mode and x['fixture_id']=='PUBLIC:'+mode.upper(),'FIXTURE_IDENTITY')
    req(type(x['slots']) is list and len(x['slots'])==2,'SLOT_ROSTER')
    for slot,name in zip(x['slots'],('OPEN','NEXT')):
        fields(slot,('slot','cut','mark','deadline','availability','decision','effect','cost','position','mark_member'),'SLOT_FIELDS')
        req(slot['slot']==name,'SLOT_IDENTITY')
        shapes={'availability':('id','status','upper','score','candidate'),'decision':('id','intent'),
                'effect':('id','status','upper','data','side'),'cost':('id','status','upper','expected','observed'),
                'position':('id','upper','literal_holdings'),'mark_member':('id','upper','price')}
        for role,keys in shapes.items():
            obj=slot[role];fields(obj,keys,role.upper()+'_FIELDS')
            req(obj['id']==role_id(mode,name,'MARK' if role=='mark_member' else role.upper()),'ROLE_ID_MISMATCH')
        avail,decision,effect=slot['availability'],slot['decision'],slot['effect']
        req(not(decision['intent']!='CANDIDATE' and effect['side']=='BUY'),'NO_SIDE_CONTRADICTION')
        if avail['status']=='MISSING':
            req(all(avail[k] is None for k in ('upper','score','candidate')) and decision['intent']=='ABSTAIN_SOURCE',
                'AVAILABILITY_CONTRADICTION')
        if effect['status']=='UNKNOWN':
            req(all(effect[k] is None for k in ('upper','data','side')),'UNKNOWN_EFFECT_POSITIVE_CLAIM')
    # The preceding explicit refusals clarify shape. This exact canonical
    # check refuses every other changed value or cross-variant role assertion.
    req(raw==fixture_bytes(mode),'FIXTURE_BYTES_MISMATCH')
    return x

def shadow_decide(store,slot,mode,prior_nav,reference_cash,known_cost,holding):
    avail=slot['availability'];intent_type=slot['decision']['intent']
    payload={'authority':'NONE','scope':'SAME_PROCESS_INVENTED_ONLY','role':slot['decision']['id'],
             'availability':avail,'intent_type':intent_type}
    called=False
    if intent_type=='CANDIDATE':
        req(avail['status']=='ORIGINAL' and avail['upper']<slot['cut'] and avail['score']==1 and avail['candidate']==ASSET,
            'CANDIDATE_AVAILABILITY')
        known=prior_nav is not None and holding==0
        # Required numeric placeholder fields are explicitly unqualified when
        # known=False; product risk returns unknown_account_state, not approval.
        intent=risk.Intent('BUY',1,25.0,25.0,25.0,float(avail['upper']),float(slot['cut']),ASSET)
        snap=risk.Snapshot(equity=float(prior_nav) if known else 0.0,
                           available_cash=float(reference_cash-known_cost-3) if known else 0.0,
                           gross_usd=0.0,symbol_usd=0.0,known=known)
        limits=risk.Limits(max_symbol=.2)
        payload.update(intent=asdict(intent),snapshot=asdict(snap),limits=asdict(limits),
                       snapshot_scope='INVENTED_KNOWN_TOY' if known else 'UNKNOWN_PLACEHOLDERS_NOT_VALUES')
        def evaluate(halted):
            nonlocal called
            called=True
            return risk.check(intent,replace(snap,halted=halted),limits)
    else:
        def evaluate(halted):return False,intent_type
    result=store.record_shadow(slot['decision']['id'],payload,evaluate)
    req(not result['replayed'] and called==(intent_type=='CANDIDATE'),'FRESH_PRODUCT_GATE_REQUIRED')
    return {**result,'risk_called':called,'executable':False,'stage':'BEFORE_MODELED_SIDE'}

def run(output,mode,*,envelope=None):
    raw=fixture_bytes(mode) if envelope is None else envelope
    data=validate(raw,mode)
    output=Path(output);req(not output.exists() and not output.is_symlink(),'FRESH_OUTPUT_REQUIRED')
    output.mkdir(mode=0o700,parents=False,exist_ok=False)
    store=ledger.Ledger(str(output/'shadow.sqlite'))
    reference_cash=data['initial_cash'];known_cost=0;holding=0;prior_nav=reference_cash
    effect_position_prefix=True;economic_prefix=True;results=[]
    try:
        for slot in data['slots']:
            shadow=shadow_decide(store,slot,mode,prior_nav,reference_cash,known_cost,holding)
            effect=slot['effect'];cost=slot['cost'];position=slot['position']
            modeled_side='NONE'
            if shadow['outcome']=='SHADOW_ONLY':
                req(effect['status']=='COMPLETE' and effect['side']=='BUY' and
                    prior_nav is not None and 5*25<=prior_nav and reference_cash-known_cost>=25+3 and holding==0,
                    'FIXED_MODELED_GATE_CONTRADICTION')
                # Simulated effect occurs only after actual local risk/ledger verdict.
                modeled_side='BUY';holding=1;reference_cash-=25
            if effect['status']=='COMPLETE':
                req(effect['data'] is True and effect['side']==modeled_side and
                    slot['cut']<effect['upper']<position['upper']<slot['deadline'],'EFFECT_CLOSURE_CONTRADICTION')
            else:req(modeled_side=='NONE','UNKNOWN_EFFECT_SIDE')
            effect_position_prefix=(effect_position_prefix and effect['status']=='COMPLETE')
            req(position['literal_holdings']==holding,'POSITION_LITERAL_CONTRADICTION')
            cost_complete=cost['status']=='COMPLETE'
            if cost_complete:
                req(effect['status']=='COMPLETE' and cost['observed']==cost['expected'] and
                    effect['upper']<cost['upper']<slot['deadline'],'COST_CLOSURE_CONTRADICTION')
                expected=[['DATA',2]]+([['BUY_FEE',1]] if modeled_side=='BUY' else [])
                req(cost['observed']==expected,'POSTING_CAUSE_CONTRADICTION')
            else:req(cost['observed']==[] and cost['upper'] is None,'UNKNOWN_COST_POSITIVE_CLAIM')
            known_cost+=sum(amount for _,amount in cost['observed'])
            economic_prefix=economic_prefix and effect_position_prefix and cost_complete
            nav=(reference_cash+holding*slot['mark_member']['price']-known_cost) if economic_prefix else None
            prior_nav=nav
            results.append({'slot':slot['slot'],'source_status':slot['availability']['status'],
                            'decision_role':slot['decision']['id'],'shadow':shadow,'modeled_side':modeled_side,
                            'effect_status':effect['status'],'cost_status':cost['status'],
                            'effect_position_prefix':effect_position_prefix,'economic_prefix':economic_prefix,
                            'literal_modeled_position':holding,'qualified_position':holding if effect_position_prefix else None,
                            'known_posted_cost_total':known_cost,'aggregate_nav':nav})
        rows=store.db.execute('SELECT decision_id,outcome,reason,halt_latched FROM shadow_decisions ORDER BY decision_id').fetchall()
        intents=store.db.execute('SELECT intent_id,status FROM intents ORDER BY intent_id').fetchall()
    finally:store.close()
    req(len(rows)==2 and all(x[1]=='SHADOW_ONLY' for x in intents),'NONEXECUTABLE_LEDGER_INVARIANT')
    req(rows==sorted((r['shadow']['decision_id'],r['shadow']['outcome'],r['shadow']['reason'],int(r['shadow']['halt_latched_at_decision'])) for r in results),
        'LEDGER_READBACK_MISMATCH')
    result={'schema':SCHEMA,'status':'TOY_ASSESSMENT_ONLY','fixture_id':data['fixture_id'],
            'fixture_sha256':sha256(raw).hexdigest(),'envelope':data,'slots':results,
            'product_ledger':{'decision_rows':rows,'intent_rows':intents,'economic_ledger':False},
            'economic_assertion_scope':'SAME_PROCESS_TOY_ONLY','source_admission':'NOT_GRANTED',
            'scientific_evaluated':0,'authority':'NONE','real_shadow_gate':'NOT_INVOKED_HOLD','actual_paper':'HOLD',
            'projector_scope':'NOT_MAPPED_TO_FIXED_M_R_CASH_REGISTRY'}
    (output/'receipt.json').write_bytes(canonical(result))
    return result
