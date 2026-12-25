"""Supplied-only research measurement, proposal v3 (not a strategy or broker API).

Separate decision opportunities from a fixed marked valuation path. Values, times,
editions, position references and complete-cost/frontier claims are caller-supplied
assertions. This module does not qualify source rights, clocks, independence,
positions, completeness, scientific design, or any investment inference.

Base: public draft PR67 0529fb9c52ca4bd4b56d56427b072f909c42c978.
No coupling to v2 or mutation of its contract. Same-ID rejection remains strict.
"""
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from math import isqrt
import json
import re

BASE_COMMIT = '0529fb9c52ca4bd4b56d56427b072f909c42c978'
REG_SCHEMA = 'supplied_offline_evaluation_registration_v3'
RECEIPT_SCHEMA = 'supplied_offline_evaluation_receipt_v3'
BASIS = 'CUMULATIVE_GROSS_EQUITY_BEFORE_ALL_POSTED_COSTS'
LABELS = ('A','B','C','D')
DECISION_STATUS = ('EVALUATED','ABSTAIN','MISSING','LATE','UNKNOWN')
MARK_STATUS = ('MARKED','MISSING','LATE','UNKNOWN')
COST_STATUS = ('COMPLETE','MISSING','LATE','UNKNOWN')
COST_KINDS = ('fee','spread','slippage','ai','data','compute','other')
MAX_DECISIONS = 10_000
MAX_GRID = 512
MAX_COSTS_PER_ROW = 32
INPUT_INTEGER_DIGITS = 12
INPUT_FRACTION_DIGITS = 8
MONEY_SCALE = 10**INPUT_FRACTION_DIGITS
METRIC_FRACTION_DIGITS = 34
METRIC_SCALE = 10**METRIC_FRACTION_DIGITS
_REG_KEYS = {'schema','base_commit','study_id','measurement_basis','initial_equity','initial_mark_utc_ns',
             'decision_roster','valuation_grid','arms','statistics'}
_ARM_KEYS = {'label','version','code_sha256','source_policy_sha256','risk_policy_sha256','cost_policy_sha256','cost_scope_sha256'}
_STATS_KEYS = {'interval_utc_ns','periods_per_year','period_risk_free_rate','frequency_basis_sha256','independence_basis_sha256'}
_DECISION_KEYS = {'arm','version','opportunity_id','cut_utc_ns','complete_receipt_upper_utc_ns','source_policy_sha256',
                  'edition_id','revision_of','status','reason'}
_MARK_KEYS = {'arm','version','grid_id','mark_utc_ns','receipt_cut_utc_ns','mark_complete_receipt_upper_utc_ns',
              'source_policy_sha256','mark_edition_id','mark_revision_of','mark_status','reason','gross_equity','positions_sha256',
              'cost_scope_sha256','cost_status','cost_complete_receipt_upper_utc_ns','cost_frontier_sha256','cost_edition_id','cost_revision_of',
              'cost_interval_start_utc_ns','cost_interval_end_utc_ns','costs'}
_POSTING_KEYS = {'id','kind','amount','effective_at_utc_ns','complete_receipt_upper_utc_ns','edition_id','revision_of'}


def _require(ok, code):
    if not ok:
        raise ValueError(code)


def _object(value, keys, code):
    _require(type(value) is dict and set(value) == keys, code)


def _identifier(value):
    return type(value) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}',value) is not None


def _digest(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{64}',value) is not None


def _clock(value):
    return type(value) is int and 0 <= value <= 2**63-1


def _optional_clock(value):
    return value is None or _clock(value)


def _optional_identifier(value):
    return value is None or _identifier(value)


def _units(value, code):
    # All monetary and RF literals parse without coercion or ambient decimal context.
    _require(type(value) is str and len(value) <= 22 and re.fullmatch(r'-?(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,8})?',value),code)
    negative = value.startswith('-')
    positive = value[1:] if negative else value
    integer, _, fraction = positive.partition('.')
    units = int(integer)*MONEY_SCALE + int(fraction.ljust(INPUT_FRACTION_DIGITS,'0'))
    return -units if negative else units


def _scaled_text(units, digits):
    sign = '-' if units < 0 else ''
    whole, part = divmod(abs(units),10**digits)
    if not part:
        return sign+str(whole)
    return sign+str(whole)+'.'+str(part).zfill(digits).rstrip('0')


def _money(units):
    return _scaled_text(units,INPUT_FRACTION_DIGITS)


def _round_integer(numerator,denominator):
    q,r = divmod(numerator,denominator)
    comparison = 2*r-denominator
    return q+int(comparison>0 or (comparison==0 and q%2==1))


def _render(value):
    """Exact rational final rounding to 34 decimal places, ties to even."""
    scaled = _round_integer(abs(value.numerator)*METRIC_SCALE,value.denominator)
    return _scaled_text(-scaled if value<0 else scaled,METRIC_FRACTION_DIGITS)


def _render_sqrt(value,negative=False):
    """Round sqrt(rational) directly, without floating point or intermediate rounding."""
    _require(value>=0,'SQRT_DOMAIN')
    n=value.numerator*METRIC_SCALE**2
    d=value.denominator
    q=isqrt(n//d)
    # The half-integer comparison uses squared exact integers.
    comparison=4*n-(2*q+1)**2*d
    q+=int(comparison>0 or (comparison==0 and q%2==1))
    return _scaled_text(-q if negative else q,METRIC_FRACTION_DIGITS)


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')


@dataclass(frozen=True)
class FrozenRegistration:
    canonical_bytes: bytes

    @property
    def sha256(self):
        return sha256(self.canonical_bytes).hexdigest()


def freeze(reg):
    _object(reg,_REG_KEYS,'REGISTRATION_SCHEMA')
    _require(reg['schema']==REG_SCHEMA and reg['base_commit']==BASE_COMMIT,'REGISTRATION_VERSION')
    _require(_identifier(reg['study_id']),'STUDY_ID')
    _require(reg['measurement_basis']==BASIS,'COST_BASIS')
    _require(_units(reg['initial_equity'],'INITIAL_EQUITY')>0,'INITIAL_EQUITY')
    _require(_clock(reg['initial_mark_utc_ns']),'INITIAL_MARK_CLOCK')
    decisions=reg['decision_roster']
    _require(type(decisions) is list and len(decisions)<=MAX_DECISIONS,'DECISION_LIMIT')
    seen=set();previous=-1
    for item in decisions:
        _object(item,{'id','cut_utc_ns'},'DECISION_ROSTER_SCHEMA')
        _require(_identifier(item['id']) and item['id'] not in seen,'DECISION_ROSTER_ID')
        _require(_clock(item['cut_utc_ns']) and item['cut_utc_ns']>previous,'DECISION_ROSTER_CLOCK')
        seen.add(item['id']);previous=item['cut_utc_ns']
    grid=reg['valuation_grid']
    _require(type(grid) is list and len(grid)>0,'GRID_SCHEMA')
    _require(len(grid)<=MAX_GRID,'GRID_LIMIT')
    seen=set();previous=reg['initial_mark_utc_ns'];previous_cut=previous
    for item in grid:
        _object(item,{'id','mark_utc_ns','receipt_cut_utc_ns'},'GRID_SCHEMA')
        _require(_identifier(item['id']) and item['id'] not in seen,'GRID_ID')
        mark=item['mark_utc_ns'];cut=item['receipt_cut_utc_ns']
        _require(_clock(mark) and _clock(cut) and previous<mark<cut and previous_cut<cut,'GRID_CLOCK')
        seen.add(item['id']);previous=mark;previous_cut=cut
    # Decision roster bounds the registered measurement horizon, without tying
    # event counts to valuation frequency. Marks have later receipt cuts.
    for row in decisions:
        _require(reg['initial_mark_utc_ns']<=row['cut_utc_ns']<=grid[-1]['mark_utc_ns'],'DECISION_OUTSIDE_GRID_HORIZON')
    arms=reg['arms']
    _require(type(arms) is list and len(arms)==4,'ARM_SCHEMA')
    for arm,label in zip(arms,LABELS):
        _object(arm,_ARM_KEYS,'ARM_SCHEMA')
        _require(arm['label']==label and _identifier(arm['version']),'ARM_SCHEMA')
        for key in _ARM_KEYS-{'label','version'}:
            _require(_digest(arm[key]),'ARM_PIN')
    stats=reg['statistics']
    _object(stats,_STATS_KEYS,'STATISTICS_SCHEMA')
    interval=stats['interval_utc_ns']
    if interval is None:
        _require(all(stats[x] is None for x in ('periods_per_year','period_risk_free_rate','frequency_basis_sha256')),'FREQUENCY_STIPULATION_PARTIAL')
    else:
        _require(_clock(interval) and interval>0,'FREQUENCY_INTERVAL')
        _require(type(stats['periods_per_year']) is int and 1<=stats['periods_per_year']<=1_000_000,'ANNUALIZATION')
        _require(_units(stats['period_risk_free_rate'],'RISK_FREE_RATE')>-MONEY_SCALE,'RISK_FREE_RATE')
        _require(_digest(stats['frequency_basis_sha256']),'FREQUENCY_BASIS')
        previous=reg['initial_mark_utc_ns']
        for item in grid:
            _require(item['mark_utc_ns']-previous==interval,'FREQUENCY_GRID_MISMATCH')
            previous=item['mark_utc_ns']
    _require(stats['independence_basis_sha256'] is None or _digest(stats['independence_basis_sha256']),'INDEPENDENCE_BASIS')
    return FrozenRegistration(canonical(reg))


def _registry(frozen):
    _require(type(frozen) is FrozenRegistration and type(frozen.canonical_bytes) is bytes,'FROZEN_REQUIRED')
    try:reg=json.loads(frozen.canonical_bytes)
    except (ValueError,UnicodeError) as e:raise ValueError('REGISTRATION_SCHEMA') from e
    _require(freeze(reg).canonical_bytes==frozen.canonical_bytes,'NONCANONICAL_REGISTRATION')
    return reg


def _arm(row,arms):
    _require(type(row['arm']) is str and row['arm'] in arms,'ARM_MISMATCH')
    arm=arms[row['arm']]
    _require(row['version']==arm['version'],'VERSION_MISMATCH')
    _require(row['source_policy_sha256']==arm['source_policy_sha256'],'SOURCE_POLICY_MISMATCH')
    _require(type(row['reason']) is str and bool(row['reason'].strip()) and len(row['reason'])<=4096,'ROW_REASON')
    return arm


def _decision(row,arms,roster):
    _object(row,_DECISION_KEYS,'DECISION_SCHEMA');_arm(row,arms)
    op=row['opportunity_id'];_require(type(op) is str and op in roster,'DECISION_ROSTER_MISMATCH')
    cut=roster[op]
    _require(_clock(row['cut_utc_ns']) and row['cut_utc_ns']==cut,'DECISION_CUT_MISMATCH')
    _require(row['revision_of'] is None,'REVISED_DECISION')
    status=row['status'];upper=row['complete_receipt_upper_utc_ns'];edition=row['edition_id']
    _require(status in DECISION_STATUS and _optional_clock(upper) and _optional_identifier(edition),'DECISION_STATUS')
    if status in ('EVALUATED','ABSTAIN'):
        _require(upper is not None and upper<cut,'DECISION_CUTOFF_NOT_STRICT')
        _require(_identifier(edition),'DECISION_EDITION_REQUIRED')
    elif status=='LATE':
        _require(upper is not None and upper>=cut and _identifier(edition),'LATE_DECISION_NOT_PROVEN')
    elif status=='MISSING':
        _require(upper is None and edition is None,'MISSING_DECISION_CONFLICT')
    return json.loads(canonical(row))


def _valuation(row,arms,grid,posting_ids):
    _object(row,_MARK_KEYS,'VALUATION_SCHEMA');arm=_arm(row,arms)
    gid=row['grid_id'];_require(type(gid) is str and gid in grid,'VALUATION_ROSTER_MISMATCH')
    previous,mark,cut=grid[gid]
    _require(_clock(row['mark_utc_ns']) and row['mark_utc_ns']==mark and _clock(row['receipt_cut_utc_ns']) and row['receipt_cut_utc_ns']==cut,'VALUATION_CUT_MISMATCH')
    status=row['mark_status'];upper=row['mark_complete_receipt_upper_utc_ns'];edition=row['mark_edition_id']
    _require(row['mark_revision_of'] is None,'REVISED_MARK')
    _require(status in MARK_STATUS and _optional_clock(upper) and _optional_identifier(edition),'MARK_STATUS')
    if status=='MARKED':
        _require(upper is not None and mark<=upper<cut,'MARK_CUTOFF_NOT_STRICT')
        _require(_identifier(edition),'MARK_EDITION_REQUIRED')
        _require(_digest(row['positions_sha256']),'POSITION_MARK_REQUIRED')
        _require(_units(row['gross_equity'],'INVALID_EQUITY')>=0,'INVALID_EQUITY')
    else:
        _require(row['gross_equity'] is None and row['positions_sha256'] is None,'UNQUALIFIED_MARK_VALUE')
        if status=='MISSING':
            _require(upper is None and edition is None,'MISSING_MARK_CONFLICT')
        elif status=='LATE':
            _require(upper is not None and upper>=cut and _identifier(edition),'LATE_MARK_NOT_PROVEN')
    _require(row['cost_scope_sha256']==arm['cost_scope_sha256'],'COST_SCOPE_MISMATCH')
    _require(_clock(row['cost_interval_start_utc_ns']) and row['cost_interval_start_utc_ns']==previous and _clock(row['cost_interval_end_utc_ns']) and row['cost_interval_end_utc_ns']==mark,'COST_INTERVAL_MISMATCH')
    _require(row['cost_revision_of'] is None,'REVISED_COST_FRONTIER')
    cstatus=row['cost_status'];cupper=row['cost_complete_receipt_upper_utc_ns'];cedition=row['cost_edition_id'];frontier=row['cost_frontier_sha256']
    _require(cstatus in COST_STATUS and _optional_clock(cupper) and _optional_identifier(cedition),'COST_STATUS')
    if cstatus=='COMPLETE':
        _require(cupper is not None and mark<=cupper<cut,'COST_CUTOFF_NOT_STRICT')
        _require(_digest(frontier) and _identifier(cedition),'COST_FRONTIER_REQUIRED')
    elif cstatus=='LATE':
        _require(cupper is not None and cupper>=cut and _digest(frontier) and _identifier(cedition),'LATE_COST_NOT_PROVEN')
    else:
        _require(cupper is None and frontier is None and cedition is None,'UNQUALIFIED_COST_FRONTIER')
    _require(type(row['costs']) is list and len(row['costs'])<=MAX_COSTS_PER_ROW,'COST_LIMIT')
    total=0
    for posting in row['costs']:
        _object(posting,_POSTING_KEYS,'POSTING_SCHEMA')
        ident=posting['id'];_require(_identifier(ident) and posting['kind'] in COST_KINDS,'POSTING_SCHEMA')
        _require(ident not in posting_ids,'DUPLICATE_COST_ID');posting_ids.add(ident)
        _require(posting['revision_of'] is None,'REVISED_POSTING')
        _require(_identifier(posting['edition_id']),'POSTING_EDITION_REQUIRED')
        at=posting['effective_at_utc_ns'];receipt=posting['complete_receipt_upper_utc_ns']
        _require(_clock(at) and previous<at<=mark,'POSTING_INTERVAL_MISMATCH')
        _require(_clock(receipt) and at<=receipt<cut,'POSTING_CUTOFF_NOT_STRICT')
        if cstatus=='COMPLETE':_require(receipt<=cupper,'POSTING_AFTER_COST_FRONTIER')
        amount=_units(posting['amount'],'COST_AMOUNT');_require(amount>=0,'COST_AMOUNT')
        total+=amount
    normalized=json.loads(canonical(row));normalized['costs'].sort(key=lambda x:x['id'])
    return normalized,total


def _stats_support(stats):
    if stats['interval_utc_ns'] is None:return 'FREQUENCY_NOT_STIPULATED'
    if stats['independence_basis_sha256'] is None:return 'INDEPENDENCE_NOT_STIPULATED'
    return 'STIPULATED_NOT_INDEPENDENTLY_QUALIFIED'


def _sample_variance(values):
    # Exact bounded rational arithmetic. At most 512 fractions with <=24-digit
    # denominations from bounded positive unit marks; products remain finite
    # Python integers. No Decimal context, implicit rounding or floating math.
    if len(values)<2:return None
    mean=sum(values,Fraction(0))/len(values)
    return sum(((x-mean)**2 for x in values),Fraction(0))/(len(values)-1)


def _measure(grid_rows,initial,stats):
    marks={s:0 for s in MARK_STATUS};costs={s:0 for s in COST_STATUS}
    accumulated=0;known_costs=True;series=[initial];cost_totals=[]
    for row,total in grid_rows:
        marks[row['mark_status']]+=1;costs[row['cost_status']]+=1;accumulated+=total
        known_costs=known_costs and row['cost_status']=='COMPLETE'
        cost_totals.append(_money(accumulated) if known_costs else None)
        series.append(_units(row['gross_equity'],'INVALID_EQUITY')-accumulated if row['mark_status']=='MARKED' and known_costs else None)
    result={'mark_counts':marks,'cost_counts':costs,'known_posted_cost_total':_money(accumulated),
            'complete_posted_cost_total':_money(accumulated) if known_costs else None,
            'complete_cumulative_cost_series':cost_totals,
            'net_equity_series':[None if x is None else _money(x) for x in series],
            'metric_status':'COMPLETE','net_return':None,'max_drawdown':None,'sharpe':None,'sharpe_status':'UNQUALIFIED'}
    if any(x is None for x in series):
        result['metric_status']='UNRESOLVED_VALUATION_GRID';return result,series
    if any(x<=0 for x in series):
        result['metric_status']='NONPOSITIVE_NET_EQUITY';return result,series
    peak=initial;worst=Fraction(0)
    for value in series[1:]:
        peak=max(peak,value);worst=max(worst,Fraction(peak-value,peak))
    result['net_return']=_render(Fraction(series[-1]-initial,initial));result['max_drawdown']=_render(worst)
    support=_stats_support(stats)
    if support!='STIPULATED_NOT_INDEPENDENTLY_QUALIFIED':
        result['sharpe_status']=support;return result,series
    rf=Fraction(_units(stats['period_risk_free_rate'],'RISK_FREE_RATE'),MONEY_SCALE)
    excess=[Fraction(b-a,a)-rf for a,b in zip(series[:-1],series[1:])]
    var=_sample_variance(excess)
    if var is None:
        result['sharpe_status']='INSUFFICIENT_PERIODS';return result,series
    if var==0:
        result['sharpe_status']='ZERO_VARIANCE';return result,series
    mean=sum(excess,Fraction(0))/len(excess)
    result['sharpe']=_render_sqrt(mean**2*stats['periods_per_year']/var,mean<0)
    result['sharpe_status']='COMPUTED';return result,series


def _pair(measurements,series,initial,grid_ids,stats):
    # Matched grid and common initial capital only. No inference/CI by supplied claim.
    result={'status':'UNRESOLVED_MATCHED_GRID','basis':'C_NET_MINUS_B_NET_ON_COMMON_INITIAL_EQUITY',
            'terminal_net_equity_difference':None,'incremental_net_return_difference':None,'grid_path':None,
            'period_incremental_difference_on_initial_equity':None,'descriptive_period_increment_variance':None,
            'descriptive_variance_status':'UNQUALIFIED','inferential_uncertainty':None,'p_value':None,'inference':'NOT_EVALUATED'}
    if any(measurements[x]['metric_status']!='COMPLETE' for x in ('B','C')):return result
    diff=[c-b for b,c in zip(series['B'],series['C'])]
    increments=[Fraction(b-a,initial) for a,b in zip(diff[:-1],diff[1:])]
    result.update(status='MATCHED_COMPLETE',terminal_net_equity_difference=_money(diff[-1]),
                  incremental_net_return_difference=_render(Fraction(diff[-1],initial)),
                  grid_path=[{'grid_id':gid,'net_equity_difference':_money(value),'difference_on_initial_equity':_render(Fraction(value,initial))} for gid,value in zip(grid_ids,diff[1:])],
                  period_incremental_difference_on_initial_equity=[_render(x) for x in increments])
    support=_stats_support(stats)
    if support!='STIPULATED_NOT_INDEPENDENTLY_QUALIFIED':
        result['descriptive_variance_status']=support;return result
    var=_sample_variance(increments)
    if var is None:
        result['descriptive_variance_status']='INSUFFICIENT_PERIODS';return result
    result['descriptive_period_increment_variance']=_render(var)
    result['descriptive_variance_status']='COMPUTED_DESCRIPTIVE_ONLY';return result


def _validated_rows(reg,supplied_decisions,supplied_valuations,labels):
    # Private helper. Only the two separately validated fixed registries call it.
    _require(labels in (LABELS,('M','R','CASH')) and
             tuple(a['label'] for a in reg['arms'])==labels,'INTERNAL_REGISTRY_LABELS')
    _require(type(supplied_decisions) is list and len(supplied_decisions)<=len(labels)*MAX_DECISIONS,'DECISION_LIMIT')
    _require(type(supplied_valuations) is list and len(supplied_valuations)<=len(labels)*MAX_GRID,'VALUATION_LIMIT')
    arms={a['label']:a for a in reg['arms']}
    roster={r['id']:r['cut_utc_ns'] for r in reg['decision_roster']}
    grid={};previous=reg['initial_mark_utc_ns']
    for item in reg['valuation_grid']:
        grid[item['id']]=(previous,item['mark_utc_ns'],item['receipt_cut_utc_ns']);previous=item['mark_utc_ns']
    decision_rows={};value_rows={};posting_ids=set()
    for row in supplied_decisions:
        _object(row,_DECISION_KEYS,'DECISION_SCHEMA')
        _require(type(row['arm']) is str and type(row['opportunity_id']) is str,'DECISION_SCHEMA')
        key=(row['arm'],row['opportunity_id']);_require(key not in decision_rows,'DUPLICATE_DECISION')
        decision_rows[key]=_decision(row,arms,roster)
    _require(set(decision_rows)=={(a,o) for a in labels for o in roster},'DECISION_ROSTER_MISMATCH')
    for row in supplied_valuations:
        _object(row,_MARK_KEYS,'VALUATION_SCHEMA')
        _require(type(row['arm']) is str and type(row['grid_id']) is str,'VALUATION_SCHEMA')
        key=(row['arm'],row['grid_id']);_require(key not in value_rows,'DUPLICATE_VALUATION')
        value_rows[key]=_valuation(row,arms,grid,posting_ids)
    _require(set(value_rows)=={(a,g) for a in labels for g in grid},'VALUATION_ROSTER_MISMATCH')
    return roster,grid,decision_rows,value_rows


def evaluate(frozen,supplied_decisions,supplied_valuations):
    reg=_registry(frozen)
    roster,grid,decision_rows,value_rows=_validated_rows(reg,supplied_decisions,supplied_valuations,LABELS)
    initial=_units(reg['initial_equity'],'INITIAL_EQUITY');stats=reg['statistics'];coverage={};metrics={};series={}
    for arm in LABELS:
        rows=[decision_rows[(arm,op)] for op in roster]
        coverage[arm]={status:sum(r['status']==status for r in rows) for status in DECISION_STATUS}
        metrics[arm],series[arm]=_measure([value_rows[(arm,gid)] for gid in grid],initial,stats)
    payload={'schema':RECEIPT_SCHEMA,'registration_sha256':frozen.sha256,'registration':reg,
             'decision_rows':[decision_rows[(a,o)] for a in LABELS for o in roster],
             'valuation_rows':[value_rows[(a,g)][0] for a in LABELS for g in grid],
             'decision_coverage':coverage,'common_decision_roster_complete':True,
             'decision_roster_empty':not bool(roster),
             'common_decision_evidence_complete':bool(roster) and all(all(c[s]==0 for s in ('MISSING','LATE','UNKNOWN')) for c in coverage.values()),
             'common_valuation_grid_complete':True,
             'common_supplied_valuation_evidence_complete':all(
                 all(count==0 for status,count in item['mark_counts'].items() if status!='MARKED') and
                 all(count==0 for status,count in item['cost_counts'].items() if status!='COMPLETE')
                 for item in metrics.values()),
             'arms':metrics,
             'common_net_return_drawdown_complete':all(x['metric_status']=='COMPLETE' for x in metrics.values()),
             'common_sharpe_available':all(x['sharpe_status']=='COMPUTED' for x in metrics.values()),
             'paired_c_minus_b':_pair(metrics,series,initial,grid,stats),
             'metric_assumptions':{'equal_spacing_and_annualization':'SUPPLIED_STIPULATION_NOT_INDEPENDENTLY_QUALIFIED' if stats['interval_utc_ns'] is not None else 'NOT_STIPULATED',
                                   'independence':'SUPPLIED_STIPULATION_NOT_INDEPENDENTLY_QUALIFIED' if stats['independence_basis_sha256'] is not None else 'NOT_STIPULATED',
                                   'cost_scope_and_frontier':'SUPPLIED_ASSERTIONS_NOT_INDEPENDENTLY_QUALIFIED',
                                   'positions_and_original_editions':'SUPPLIED_ASSERTIONS_NOT_INDEPENDENTLY_QUALIFIED',
                                   'input_max_integer_digits':INPUT_INTEGER_DIGITS,'input_max_fraction_digits':INPUT_FRACTION_DIGITS,
                                   'max_decisions':MAX_DECISIONS,'max_valuation_grid':MAX_GRID,'max_costs_per_row':MAX_COSTS_PER_ROW,
                                   'monetary_postings_and_net_marks':'EXACT_SCALED_INTEGERS',
                                   'dimensionless_metrics':'EXACT_RATIONAL_AND_INTEGER_SQRT_ROUND_ONCE','metric_fraction_digits':METRIC_FRACTION_DIGITS,'metric_rounding':'HALF_EVEN'},
             'authority':'NONE','source_admission':'NOT_GRANTED','investment_inference':'NOT_EVALUATED'}
    return {**payload,'receipt_sha256':sha256(canonical(payload)).hexdigest()}
