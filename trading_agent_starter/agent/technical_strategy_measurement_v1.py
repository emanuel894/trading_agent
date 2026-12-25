"""Fixed M/R/CASH technical projector. Supplied assertions only, unreleased.
No external readers, effects, statistics, ABCD alias or actual source admission.
"""
from dataclasses import dataclass
import json
from hashlib import sha256
from . import research_receipt_v3 as c

SCHEMA='technical_m_r_cash_registration_v1'
PROJECTION='technical_m_r_cash_projection_v1'
RECEIPT='technical_m_r_cash_receipt_v1'
LABELS=('M','R','CASH')
IDS=('ZETA-FX','KITE-FX','VELA-FX')
METHODS={'M':'POSITIVE_MOMENTUM','R':'POSITIVE_REVERSAL','CASH':'CASH_BASELINE'}
BASE='c52a43e66251762b57c1ef5243e79e005d0d61f5'
FIXTURE_HASH='bdb5b66dca0054edd7270b1e315c7f0e58def9c755b72e8c62bb8dc6a5f222c4'
PUBLIC_DEMO_BASE='a35d7e6ab4f05ae030fd324238df9e2cf86ca435'
PUBLIC_DEMO_FIXTURE_HASH='8715d912b679164dd02e035e8befb9d2c31e9d540c8f7c2606ef681ca09e7280'
STATS={k:None for k in c._STATS_KEYS}
OPS=(('OP1',25,0,1,2),('OP2',65,3,4,5),('OP3',105,6,7,8))
MARKS=(10,20,40,50,60,80,90,100,120)
OP_MAP={op:(cut,a,b,s) for op,cut,a,b,s in OPS}
UNIT='TOY_UNIT'
CURRENCY='TOY_CURRENCY'
FEE=c._units('0.10','FEE')
DATA=c._units('0.05','DATA')
INITIAL=c._units('1200','INITIAL')
H=lambda v:sha256(c.canonical(v)).hexdigest()
require=c._require
obj=c._object
ident=c._identifier
dig=c._digest
clock=c._clock
units=c._units
money=c._money

@dataclass(frozen=True)
class FrozenTechnical:
    canonical_bytes: bytes
    @property
    def sha256(self): return sha256(self.canonical_bytes).hexdigest()

def _public_demo(reg):
    return (reg['base_commit'],reg['fixture_input_sha256'])==(PUBLIC_DEMO_BASE,PUBLIC_DEMO_FIXTURE_HASH)

def freeze(reg):
    obj(reg,{'schema','comparison_kind','base_commit','study_id','fixture_input_sha256',
             'measurement_basis','initial_equity','initial_mark_utc_ns','decision_roster',
             'valuation_grid','arms','statistics','currency','unit','cost_census_schema'},'TECH_REG_SCHEMA')
    require(reg['schema']==SCHEMA and reg['comparison_kind']=='TECHNICAL_M_R_CASH'
            and (reg['base_commit'],reg['fixture_input_sha256']) in ((BASE,FIXTURE_HASH),(PUBLIC_DEMO_BASE,PUBLIC_DEMO_FIXTURE_HASH))
            and ident(reg['study_id']) and reg['measurement_basis']==c.BASIS,'TECH_REG_VERSION')
    require(units(reg['initial_equity'],'INITIAL_EQUITY')==INITIAL and
            type(reg['initial_mark_utc_ns']) is int and reg['initial_mark_utc_ns']==0,'TECH_INITIAL')
    require(reg['decision_roster']==[{'id':op,'cut_utc_ns':cut} for op,cut,_,_,_ in OPS]
            and all(clock(x['cut_utc_ns']) for x in reg['decision_roster']),'TECH_OP_ROSTER')
    # Synthetic clock symbols only; no equal-duration/frequency assertion.
    require(reg['valuation_grid']==[{'id':'G'+str(i),'mark_utc_ns':t,'receipt_cut_utc_ns':t+5}
                                     for i,t in enumerate(MARKS)]
            and all(clock(x['mark_utc_ns']) and clock(x['receipt_cut_utc_ns']) for x in reg['valuation_grid']),'TECH_GRID')
    require(type(reg['arms']) is list and len(reg['arms'])==3,'TECH_METHOD_ROSTER')
    for a,label in zip(reg['arms'],LABELS):
        obj(a,c._ARM_KEYS|{'method_semantics'},'TECH_METHOD_SCHEMA')
        require(a['label']==label and a['method_semantics']==METHODS[label] and ident(a['version']),'TECH_METHOD_ID')
        require(all(dig(a[k]) for k in c._ARM_KEYS-{'label','version'}),'TECH_METHOD_PIN')
    require(reg['statistics']==STATS and reg['currency']==CURRENCY and reg['unit']==UNIT
            and reg['cost_census_schema']==('public_same_process_toy_census_v1' if _public_demo(reg) else 'independent_effect_allocation_census_v1'),'TECH_STATISTICS_OR_UNIT')
    return FrozenTechnical(c.canonical(reg))

def registry(frozen):
    require(type(frozen) is FrozenTechnical and type(frozen.canonical_bytes) is bytes,'TECH_FROZEN_REQUIRED')
    reg=json.loads(frozen.canonical_bytes)
    require(freeze(reg).canonical_bytes==frozen.canonical_bytes,'TECH_NONCANONICAL')
    return reg

def indexed(rows,expected,key,code):
    require(type(rows) is list and len(rows)==len(expected),code)
    out={}
    for r in rows:
        require(type(r) is dict and all(type(r.get(k)) is str for k in key),code)
        k=tuple(r[v] for v in key)
        require(k in expected and k not in out,code);out[k]=r
    require(set(out)==expected,code);return out

def bind(r,reg,arm):
    require(r['study_id']==reg['study_id'] and
            r['method_id']==arm['label'] and r['version']==arm['version'],'METHOD_BINDING')
def bound_money(r):
    require(r['currency']==CURRENCY and r['unit']==UNIT,'MONEY_DOMAIN')
def check_pos(value):
    require(type(value) is list,'POSITIONS_SCHEMA')
    out={}
    for r in value:
        obj(r,{'id','qty'},'POSITIONS_SCHEMA')
        require(r['id'] in IDS and r['id'] not in out and type(r['qty']) is int and r['qty']==1,'POSITION_QUANTITY')
        out[r['id']]=1
    require(len(out)<=1,'ONE_LONG_LIMIT')
    return out
def pos_rows(pos):return [{'id':i,'qty':pos[i]} for i in IDS if i in pos]

def decision_project(row,reg,arm,op):
    obj(row,{'study_id','method_id','version','opportunity_id','cut_utc_ns',
             'population_sha256','members','future_editions','decision_id','decision_sha256',
             'predecision_frontier_sha256','selection','risk_code','reason'},'TECH_DECISION_SCHEMA')
    bind(row,reg,arm)
    cut,s0,s1,_=OP_MAP[op]
    require(type(row['cut_utc_ns']) is int and row['cut_utc_ns']==cut and
            row['population_sha256']==H(list(IDS)) and ident(row['decision_id']) and
            dig(row['predecision_frontier_sha256']),'DECISION_BINDING')
    # Assertion hash includes original roles, excludes separately retained future editions.
    require(row['decision_sha256']==H({k:v for k,v in row.items() if k not in ('decision_sha256','future_editions')}),'DECISION_HASH')
    slots={(i,'S'+str(s)) for i in IDS for s in (s0,s1)}
    # Explicit missing member is different from missing row.
    members=indexed(row['members'],slots,('id','session'),'MEMBER_ROSTER')
    status=[]; uppers=[]; known=[]; seen_editions=set()
    for key in sorted(members):
        m=members[key]
        obj(m,{'id','session','status','edition_id','revision_of','receipt_upper','receipt_sha256'},'MEMBER_SCHEMA')
        require(m['status'] in ('ORIGINAL','MISSING','UNKNOWN') and m['revision_of'] is None,'MEMBER_ROLE')
        if m['status']=='MISSING':
            require(all(m[k] is None for k in ('edition_id','receipt_upper','receipt_sha256')),'MISSING_MEMBER_CONFLICT')
            status.append('MISSING');continue
        if m['status']=='UNKNOWN':
            require(c._optional_identifier(m['edition_id']) and c._optional_clock(m['receipt_upper']) and
                    (m['receipt_sha256'] is None or dig(m['receipt_sha256'])),'UNKNOWN_MEMBER_SHAPE')
            status.append('UNKNOWN');continue
        require(ident(m['edition_id']) and m['edition_id'] not in seen_editions and
                clock(m['receipt_upper']) and dig(m['receipt_sha256']) and
                m['receipt_upper']>=MARKS[int(m['session'][1:])],'MEMBER_RECEIPT')
        seen_editions.add(m['edition_id']);known.append(m);uppers.append(m['receipt_upper'])
        status.append('LATE' if m['receipt_upper']>=cut else 'QUALIFIED')
    require(type(row['future_editions']) is list,'FUTURE_EDITION_SCHEMA')
    future_seen=set()
    for f in row['future_editions']:
        obj(f,{'id','session','edition_id','revision_of','receipt_upper','receipt_sha256'},'FUTURE_EDITION_SCHEMA')
        key=(f['id'],f['session']);require(key in members and members[key]['status']=='ORIGINAL' and
            f['revision_of']==members[key]['edition_id'] and ident(f['edition_id']) and
            f['edition_id'] not in seen_editions|future_seen and clock(f['receipt_upper']) and
            f['receipt_upper']>=cut and dig(f['receipt_sha256']),'FUTURE_EDITION_BINDING')
        future_seen.add(f['edition_id'])
    require(row['selection'] in (*IDS,'CASH','ABSTAIN') and ident(row['risk_code']) and
            type(row['reason']) is str and row['reason'].strip(),'DECISION_SHAPE')
    if arm['label']=='CASH':require(row['selection'] not in IDS,'CASH_POSITION')
    require(row['risk_code']!='MODELED_RISK_ACCEPT' or row['selection'] in IDS,
            'ACCEPTED_RISK_REQUIRES_SELECTION')
    if 'UNKNOWN' in status:st='UNKNOWN';upper=None;edition=None
    elif 'MISSING' in status:st='MISSING';upper=None;edition=None
    elif 'LATE' in status:st='LATE';upper=max(uppers);edition='projection:'+H(known)
    else:
        st='EVALUATED' if row['selection'] in IDS and row['risk_code']=='MODELED_RISK_ACCEPT' else 'ABSTAIN'
        upper=max(uppers);edition='projection:'+H(known)
    if st in ('UNKNOWN','MISSING','LATE'):
        require(row['selection'] not in IDS and row['risk_code']!='MODELED_RISK_ACCEPT','UNQUALIFIED_SELECTION')
    projected={'arm':arm['label'],'version':arm['version'],'opportunity_id':op,'cut_utc_ns':cut,
      'complete_receipt_upper_utc_ns':upper,'source_policy_sha256':arm['source_policy_sha256'],
      'edition_id':edition,'revision_of':None,'status':st,'reason':row['reason']}
    return projected

def effect_key(method,cause,kind,allocation):
    return H({'method':method,'cause':cause,'kind':kind,'allocation':allocation})

def effect_check(e,reg,arm,decision,seen):
    obj(e,{'study_id','method_id','version','opportunity_id','effect_id','kind','id','qty',
           'reference_price','modeled_price','fee','effective_at','receipt_upper','edition_id',
           'revision_of','receipt_sha256','decision_sha256','currency','unit'},'EFFECT_SCHEMA')
    bind(e,reg,arm);bound_money(e)
    require(ident(e['effect_id']) and e['effect_id'] not in seen and e['revision_of'] is None and
            ident(e['edition_id']) and dig(e['receipt_sha256']) and e['decision_sha256']==decision['decision_sha256'],'EFFECT_ID_BINDING')
    seen.add(e['effect_id'])
    op=e['opportunity_id'];cut,_,_,s=OP_MAP[op];mark=MARKS[s]
    require(clock(e['effective_at']) and cut<e['effective_at']<=mark and
            clock(e['receipt_upper']) and e['effective_at']<=e['receipt_upper']<mark+5,'EFFECT_CLOCK')
    if e['kind']=='DATA':
        require(all(e[k] is None for k in ('id','qty','reference_price','modeled_price','fee')),'DATA_EFFECT_SHAPE')
        return s,[(effect_key(arm['label'],e['effect_id'],'data','COMMON_OP'),e['effect_id'],'data','COMMON_OP',DATA)]
    require(e['kind'] in ('BUY','SELL') and arm['label']!='CASH' and decision['selection']==e['id'] and
            e['id'] in IDS and decision['risk_code']=='MODELED_RISK_ACCEPT' and type(e['qty']) is int and e['qty']==1,'EFFECT_RISK_BINDING')
    ref=units(e['reference_price'],'REFERENCE_PRICE');modeled=units(e['modeled_price'],'MODELED_PRICE')
    require(ref>0 and modeled>0 and units(e['fee'],'FEE')==FEE,'EFFECT_PRICE')
    adverse=modeled-ref if e['kind']=='BUY' else ref-modeled
    require(adverse*5000==ref,'EXACT_ADVERSE_2BP')
    return s,[(effect_key(arm['label'],e['effect_id'],kind,'EXECUTED_SIDE'),e['effect_id'],kind,'EXECUTED_SIDE',amount)
        for kind,amount in (('fee',FEE),('slippage',adverse))]

def cost_project(roster,postings,expected,reg,arm,g,previous,mark,cut,global_ids,global_keys):
    obj(roster,{'study_id','method_id','version','grid_id','interval_start','interval_end',
      'cost_scope_sha256','closed_frontier_id','original_edition_id','independent_roster_sha256',
      'complete_receipt_upper','expected_keys','unit','currency','status','proof_role'},'COST_ROSTER_SCHEMA')
    bind(roster,reg,arm);bound_money(roster)
    require(roster['grid_id']==g and type(roster['interval_start']) is int and type(roster['interval_end']) is int and
            roster['interval_start']==previous and roster['interval_end']==mark and
            roster['cost_scope_sha256']==arm['cost_scope_sha256'] and roster['proof_role']==('SAME_PROCESS_PREDECLARED_TOY_CENSUS' if _public_demo(reg) else 'INDEPENDENT_EXPECTED_CENSUS'),'COST_ROSTER_BINDING')
    require(type(roster['expected_keys']) is list and all(dig(k) for k in roster['expected_keys']) and
            len(set(roster['expected_keys']))==len(roster['expected_keys']),'EXPECTED_COST_KEYS')
    keys=set(roster['expected_keys']);require(keys<=set(expected),'UNEXPECTED_COST_CENSUS_KEY')
    status=roster['status'];upper=roster['complete_receipt_upper'];edition=roster['original_edition_id']
    require(status in c.COST_STATUS,'COST_ROSTER_STATUS')
    if status in ('COMPLETE','LATE'):
        require(ident(roster['closed_frontier_id']) and ident(edition) and clock(upper) and
                roster['independent_roster_sha256']==H({k:v for k,v in roster.items() if k!='independent_roster_sha256'}),'COST_CLOSURE')
        require((mark<=upper<cut) if status=='COMPLETE' else upper>=cut,'COST_CLOSURE_CLOCK')
        require(keys==set(expected),'COST_CENSUS_NOT_FULL')
        require(all(record[6]<=upper for record in expected.values()),'EFFECT_AFTER_COST_FRONTIER')
    else:
        require(all(roster[k] is None for k in ('closed_frontier_id','original_edition_id','independent_roster_sha256','complete_receipt_upper')),'UNQUALIFIED_CLOSURE')
    require(type(postings) is list and len(postings)<=c.MAX_COSTS_PER_ROW,'POSTING_LIMIT')
    out=[];received=set()
    for p in postings:
        obj(p,{'study_id','method_id','version','grid_id','posting_id','economic_occurrence_key',
           'original_cause_id','kind','allocation','amount','currency','unit','effective_at',
           'complete_receipt_upper','edition_id','revision_of','cause_edition_id','cost_scope_sha256'},'TECH_POSTING_SCHEMA')
        bind(p,reg,arm);bound_money(p)
        key=effect_key(arm['label'],p['original_cause_id'],p['kind'],p['allocation'])
        require(key==p['economic_occurrence_key'] and key in expected and p['grid_id']==g and
                p['cost_scope_sha256']==arm['cost_scope_sha256'],'POSTING_BINDING')
        require(ident(p['posting_id']) and p['posting_id'] not in global_ids,'DUPLICATE_COST_ID')
        require(key not in global_keys,'DUPLICATE_ECONOMIC_COST')
        global_ids.add(p['posting_id']);global_keys.add(key);received.add(key)
        cause,kind,allocation,amount,at,cause_edition,cause_receipt_upper=expected[key]
        require((p['original_cause_id'],p['kind'],p['allocation'],p['cause_edition_id'])==(cause,kind,allocation,cause_edition)
                and units(p['amount'],'COST_AMOUNT')==amount,'POSTING_CAUSE_AMOUNT')
        require(p['revision_of'] is None and ident(p['edition_id']) and clock(p['effective_at']) and
                p['effective_at']==at and previous<at<=mark and clock(p['complete_receipt_upper']) and
                at<=p['complete_receipt_upper']<cut,'POSTING_CLOCK_EDITION')
        require(cause_receipt_upper<=p['complete_receipt_upper'],'POSTING_BEFORE_CAUSE_RECEIPT')
        if status=='COMPLETE':require(p['complete_receipt_upper']<=upper,'POSTING_AFTER_FRONTIER')
        out.append({'id':p['posting_id'],'kind':kind,'amount':money(amount),'effective_at_utc_ns':at,
                    'complete_receipt_upper_utc_ns':p['complete_receipt_upper'],'edition_id':p['edition_id'],'revision_of':None})
    # Preserve admitted totals, but an incomplete expected posting set cannot
    # advertise complete cost or silently manufacture zero.
    if status=='COMPLETE' and received!=keys:status='UNKNOWN'
    reason='QUALIFIED_POSTING_CENSUS' if status=='COMPLETE' else 'UNRESOLVED_COST_PREFIX'
    if status not in ('COMPLETE','LATE'):upper=edition=frontier=None
    else:frontier=roster['independent_roster_sha256']
    return {'cost_status':status,'cost_complete_receipt_upper_utc_ns':upper,'cost_frontier_sha256':frontier,
            'cost_edition_id':edition,'cost_revision_of':None,'cost_interval_start_utc_ns':previous,
            'cost_interval_end_utc_ns':mark,'costs':out},reason

def _validate_modeled_buy_bounds(modeled_value,predecision_nav,predecision_cash):
    # Consistency of a supplied later modeled BUY with the frozen one-unit
    # no-leverage cap. This does not certify the earlier asserted risk decision.
    require(modeled_value>0 and predecision_nav>0 and
            5*modeled_value<=predecision_nav,'MODELED_BUY_VALUE_CAP')
    require(modeled_value+FEE+DATA<=predecision_cash,'MODELED_BUY_CASH_BOUND')

def project_technical_v1(frozen,supplied_decision_records,supplied_effect_records,supplied_valuation_records,
                         supplied_closed_cost_rosters,supplied_original_postings):
    reg=registry(frozen);arms={a['label']:a for a in reg['arms']}
    op_slots={(m,op) for m in LABELS for op,_,_,_,_ in OPS}
    g_slots={(m,'G'+str(s)) for m in LABELS for s in range(9)}
    decisions=indexed(supplied_decision_records,op_slots,('method_id','opportunity_id'),'TECH_DECISION_ROSTER')
    vals=indexed(supplied_valuation_records,g_slots,('method_id','grid_id'),'TECH_VALUATION_ROSTER')
    rosters=indexed(supplied_closed_cost_rosters,g_slots,('method_id','grid_id'),'TECH_COST_ROSTER')
    drows=[decision_project(decisions[(m,op)],reg,arms[m],op) for m in LABELS for op,_,_,_,_ in OPS]
    require(type(supplied_effect_records) is list and len(supplied_effect_records)<=27,'EFFECT_LIMIT')
    effects={slot:[] for slot in g_slots};seen=set();census={slot:{} for slot in g_slots}
    for e in supplied_effect_records:
        require(type(e) is dict and (e.get('method_id'),e.get('opportunity_id')) in op_slots,'EFFECT_ROSTER')
        m,op=e['method_id'],e['opportunity_id']
        s,keys=effect_check(e,reg,arms[m],decisions[(m,op)],seen);slot=(m,'G'+str(s));effects[slot].append(e)
        for key,cause,kind,allocation,amount in keys:
            require(key not in census[slot],'DUPLICATE_EFFECT_COST')
            census[slot][key]=(cause,kind,allocation,amount,e['effective_at'],e['edition_id'],e['receipt_upper'])
    require(type(supplied_original_postings) is list and len(supplied_original_postings)<=27*c.MAX_COSTS_PER_ROW,'POSTING_LIMIT')
    posts={slot:[] for slot in g_slots}
    for p in supplied_original_postings:
        require(type(p) is dict and (p.get('method_id'),p.get('grid_id')) in g_slots,'POSTING_ROSTER')
        posts[(p['method_id'],p['grid_id'])].append(p)
    vrows=[]; audit=[];all_ids=set();all_keys=set()
    for m in LABELS:
        arm=arms[m];ref_cash=INITIAL;modeled_cash=INITIAL;pos={};effect_ids=[];cost_sum=0
        prefix=True;effect_prefix=True;prior_unresolved=False
        prior_nav=INITIAL;prior_nav_cut=0;effect_receipt_frontier=0
        for s,mark in enumerate(MARKS):
            g='G'+str(s);slot=(m,g);previous=0 if s==0 else MARKS[s-1];cut=mark+5
            v=vals[slot]
            obj(v,{'study_id','method_id','version','grid_id','mark_utc_ns','receipt_cut_utc_ns',
                  'mark_status','mark_edition_id','mark_revision_of','mark_receipt_upper','marks',
                  'position_frontier','reference_cash','reference_gross','net_readback',
                  'effect_frontier_complete','effect_disposition','unresolved','currency','unit','reference_witness_sha256',
                  'net_witness_sha256','reference_role','net_role'},'TECH_VALUATION_SCHEMA')
            bind(v,reg,arm);bound_money(v)
            require(type(v['mark_utc_ns']) is int and type(v['receipt_cut_utc_ns']) is int and
                    v['mark_utc_ns']==mark and v['receipt_cut_utc_ns']==cut and v['mark_revision_of'] is None and
                    type(v['effect_frontier_complete']) is bool and type(v['unresolved']) is bool,'VALUATION_BINDING')
            es=sorted(effects[slot],key=lambda e:(e['effective_at'],e['effect_id']))
            op=next((op for op,_,_,_,ss in OPS if ss==s),None)
            if op:
                decision=decisions[(m,op)]
                require(decision['predecision_frontier_sha256']==H({'method_id':m,'opportunity_id':op,
                         'effect_ids':list(effect_ids),'positions':pos_rows(pos),'modeled_cash':money(modeled_cash),
                         'unresolved':prior_unresolved}),'PREDECISION_FRONTIER_MISMATCH')
                data_count=sum(e['kind']=='DATA' for e in es)
                require(data_count<=1,'DUPLICATE_OP_CHARGE')
                if data_count!=1:
                    require(v['unresolved'],'INCOMPLETE_EFFECT_NOT_UNRESOLVED')
                    effect_prefix=False
            else:require(not es and v['effect_disposition']=='NO_OP','EFFECT_OUTSIDE_OP')
            if op:
                side_effects=[e for e in es if e['kind']!='DATA']
                require(all(a['effective_at']<b['effective_at'] for a,b in zip(side_effects,side_effects[1:])),
                        'AMBIGUOUS_MODELED_SIDE_ORDER')
                sides=[e['kind'] for e in side_effects]
                disposition=v['effect_disposition']
                allowed={'NO_EFFECT':[], 'LATER_PRICE_REFUSED':[], 'MISSING_ENTRY':[],
                         'MISSING_EXIT':['BUY'], 'COMPLETE_ROUNDTRIP':['BUY','SELL'],
                         'PRIOR_UNRESOLVED':[]}
                require(disposition in allowed and sides==allowed[disposition],'EFFECT_DISPOSITION')
                if decision['risk_code']=='MODELED_RISK_ACCEPT':
                    require(disposition in ('LATER_PRICE_REFUSED','MISSING_ENTRY','MISSING_EXIT','COMPLETE_ROUNDTRIP'),'MISSING_PROMISED_EFFECT')
                else:require(disposition in ('NO_EFFECT','PRIOR_UNRESOLVED'),'UNQUALIFIED_EFFECT')
                if disposition in ('MISSING_ENTRY','MISSING_EXIT','PRIOR_UNRESOLVED'):
                    require(v['unresolved'],'MISSING_EFFECT_NOT_CLOSED')
                    effect_prefix=False
                elif disposition=='COMPLETE_ROUNDTRIP':require(v['effect_frontier_complete'],'INCOMPLETE_ROUNDTRIP_FRONTIER')
            if not v['effect_frontier_complete']:
                require(v['unresolved'],'INCOMPLETE_EFFECT_NOT_UNRESOLVED')
                effect_prefix=False
            buys=[e for e in es if e['kind']=='BUY']
            require(not prior_unresolved or not buys,'PRIOR_EFFECT_UNRESOLVED')
            if buys:
                require(prior_nav is not None and prior_nav_cut<=decision['cut_utc_ns'],'PRIOR_NAV_UNAVAILABLE')
                # Starting same-cut cash is measured before this OP; reserve its
                # one common DATA charge exactly once regardless of effect order.
                for buy in buys:
                    _validate_modeled_buy_bounds(units(buy['modeled_price'],'MODELED'),prior_nav,modeled_cash)
            local_sides=set()
            for e in es:
                effect_ids.append(e['effect_id'])
                effect_receipt_frontier=max(effect_receipt_frontier,e['receipt_upper'])
                if e['kind']=='DATA':modeled_cash-=DATA;continue
                require(e['kind'] not in local_sides,'DUPLICATE_OP_SIDE');local_sides.add(e['kind'])
                i=e['id'];r=units(e['reference_price'],'REFERENCE');actual=units(e['modeled_price'],'MODELED')
                if e['kind']=='BUY':
                    require(not pos,'ONE_LONG_LIMIT')
                    ref_cash-=r;modeled_cash-=actual+FEE;pos[i]=1
                else:
                    require(pos=={i:1},'SELL_FRONTIER_MISMATCH')
                    ref_cash+=r;modeled_cash+=actual-FEE;del pos[i]
            if v['unresolved']:prior_unresolved=True
            require(not prior_unresolved or v['unresolved'],'UNRESOLVED_CANNOT_SILENTLY_CLEAR')
            expected_frontier={'method_id':m,'grid_id':g,'effect_ids':list(effect_ids),'positions':pos_rows(pos),
                 'basis':'REFERENCE_AND_NET_SAME_EFFECTS'}
            require(v['position_frontier']==expected_frontier and check_pos(v['position_frontier']['positions'])==pos,'POSITION_EFFECT_FRONTIER')
            crow,creason=cost_project(rosters[slot],posts[slot],census[slot],reg,arm,g,previous,mark,cut,all_ids,all_keys)
            cost_sum+=sum(units(p['amount'],'COST_AMOUNT') for p in crow['costs'])
            prefix=prefix and crow['cost_status']=='COMPLETE' and effect_prefix
            status=v['mark_status'];upper=v['mark_receipt_upper'];edition=v['mark_edition_id']
            require(status in c.MARK_STATUS,'MARK_STATUS')
            require(type(v['marks']) is dict and set(v['marks'])==set(IDS),'MARK_MEMBERSHIP')
            gross=None;position_hash=None;reason=creason
            if status=='MARKED':
                require(clock(upper) and mark<=upper<cut and ident(edition),'MARK_CUTOFF')
                require(effect_receipt_frontier<=upper,'EFFECT_AFTER_MARK_FRONTIER')
                require(all(x is not None and units(x,'MARK_PRICE')>0 for x in v['marks'].values()),'MARK_PRICE')
                require(v['reference_role']==('SAME_PROCESS_TOY_REFERENCE' if _public_demo(reg) else 'REFERENCE_ORIGINAL_EFFECTS') and
                        v['net_role']==('SAME_PROCESS_TOY_MODELED_NET' if _public_demo(reg) else 'INDEPENDENT_MODELED_LEDGER_READBACK')
                        and dig(v['reference_witness_sha256']) and dig(v['net_witness_sha256'])
                        and v['reference_witness_sha256']!=v['net_witness_sha256'],'DISTINCT_ECONOMIC_WITNESSES')
                reference=ref_cash+sum(units(v['marks'][i],'MARK_PRICE')*q for i,q in pos.items())
                net=modeled_cash+sum(units(v['marks'][i],'MARK_PRICE')*q for i,q in pos.items())
                require(units(v['reference_cash'],'REFERENCE_CASH')==ref_cash and
                       units(v['reference_gross'],'REFERENCE_GROSS')==reference and
                       units(v['net_readback'],'NET_READBACK')==net,'GROSS_NET_OR_FRONTIER_MISMATCH')
                if prefix and effect_prefix and not prior_unresolved:
                    require(reference-cost_sum==net,'DOUBLE_COST_OR_RECONCILIATION')
                if effect_prefix and not prior_unresolved and reference>0:
                    gross=money(reference);position_hash=H(expected_frontier)
                else:
                    status='UNKNOWN';gross=None;position_hash=None;reason='UNRESOLVED_EFFECT_OR_VALUATION'
            else:
                require(all(v[k] is None for k in ('reference_cash','reference_gross','net_readback')),'UNQUALIFIED_MARK_VALUE')
                if status=='MISSING':require(upper is None and edition is None,'MISSING_MARK_CONFLICT')
                elif status=='LATE':require(clock(upper) and upper>=cut and ident(edition),'LATE_MARK_NOT_PROVEN')
            # Next decision may use only a known positive immediately preceding
            # modeled NAV, with the preceding receipt cut and qualified prefixes.
            prior_nav=(net if status=='MARKED' and gross is not None and prefix and
                       not prior_unresolved and net>0 else None)
            prior_nav_cut=cut
            if not effect_prefix:
                # Incomplete effect membership means cost closure also unproved.
                crow.update(cost_status='UNKNOWN',cost_complete_receipt_upper_utc_ns=None,
                            cost_frontier_sha256=None,cost_edition_id=None)
            vrows.append({'arm':m,'version':arm['version'],'grid_id':g,'mark_utc_ns':mark,'receipt_cut_utc_ns':cut,
              'mark_complete_receipt_upper_utc_ns':upper,'source_policy_sha256':arm['source_policy_sha256'],
              'mark_edition_id':edition,'mark_revision_of':None,'mark_status':status,'reason':reason,
              'gross_equity':gross,'positions_sha256':position_hash,'cost_scope_sha256':arm['cost_scope_sha256'],**crow})
            audit.append({'method':m,'grid_id':g,'gross_role':v['reference_role'],'net_role':v['net_role'],
                 'reference_witness_sha256':v['reference_witness_sha256'],'net_witness_sha256':v['net_witness_sha256'],
                 'prefix_complete':prefix,'effect_prefix_complete':effect_prefix,'unresolved':prior_unresolved,
                 'reference_gross_supplied':v['reference_gross'],'net_readback_supplied':v['net_readback'],
                 'expected_cost_keys':sorted(census[slot]),'admitted_cost_keys':sorted(p['economic_occurrence_key'] for p in posts[slot])})
    # Bind originals, including rejected/unavailable members, separate future
    # editions and independent asserted roles; no real provenance implied.
    payload={'schema':PROJECTION,'registration_sha256':frozen.sha256,'decision_rows':drows,
             'valuation_rows':vrows,'audit':audit,
             'supplied_originals':{'decisions':supplied_decision_records,'effects':supplied_effect_records,
                                   'valuations':supplied_valuation_records,'closed_cost_rosters':supplied_closed_cost_rosters,
                                   'postings':supplied_original_postings}}
    return c.canonical(payload)

def evaluate(frozen,projected_bytes):
    reg=registry(frozen)
    require(type(projected_bytes) is bytes,'TECH_PROJECTION_BYTES')
    p=json.loads(projected_bytes)
    require(p['schema']==PROJECTION and p['registration_sha256']==frozen.sha256,'TECH_PROJECTION_BINDING')
    raw=p['supplied_originals']
    # A caller cannot bypass validation by inventing a projected dict or hash.
    require(project_technical_v1(frozen,raw['decisions'],raw['effects'],raw['valuations'],
                                 raw['closed_cost_rosters'],raw['postings'])==projected_bytes,'TECH_PROJECTION_REVALIDATION')
    roster,grid,ds,vs=c._validated_rows(reg,p['decision_rows'],p['valuation_rows'],LABELS)
    cov={};metrics={}
    for m in LABELS:
        cov[m]={st:sum(ds[(m,o)]['status']==st for o in roster) for st in c.DECISION_STATUS}
        metrics[m],_=c._measure([vs[(m,g)] for g in grid],INITIAL,STATS)
    payload={'schema':RECEIPT,'comparison_kind':'TECHNICAL_M_R_CASH','registration_sha256':frozen.sha256,
             'projection_sha256':sha256(projected_bytes).hexdigest(),'methods':metrics,
             'technical_decision_coverage':cov,'decision_roster_empty':not bool(roster),
             'common_decision_roster_complete':True,
             'common_decision_evidence_complete':bool(roster) and all(all(v[s]==0 for s in ('MISSING','LATE','UNKNOWN')) for v in cov.values()),
             'technical_valuation_coverage':{m:{'marks':v['mark_counts'],'costs':v['cost_counts'],'metric_status':v['metric_status']} for m,v in metrics.items()},
             'common_valuation_grid_complete':True,
             'common_supplied_valuation_evidence_complete':all(all(n==0 for st,n in v['mark_counts'].items() if st!='MARKED')
                 and all(n==0 for st,n in v['cost_counts'].items() if st!='COMPLETE') for v in metrics.values()),
             'frequency':None,'variance':None,'inferential_uncertainty':None,'p_value':None,
             'authority':'NONE','source_admission':'NOT_GRANTED','investment_inference':'NOT_EVALUATED'}
    if _public_demo(reg):payload['economic_assertion_scope']='SAME_PROCESS_TOY_NOT_INDEPENDENT_CUSTODY'
    return {**payload,'receipt_sha256':H(payload)}
