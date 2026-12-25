"""Offline measurement contract over caller-supplied, prequalified records only.

No decisions, predictions, strategies, external data acquisition, account access or
orders. The caller's registration and source receipts are claims, not source or
scientific qualification. Costs are actual supplied postings on a declared common
basis, not estimated or inferred. An unavailable mark is never imputed.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, Context, Inexact, Rounded, ROUND_HALF_EVEN, localcontext
from hashlib import sha256
import json
import re

LABELS = ('A', 'B', 'C', 'D')
STATUSES = ('EVALUATED', 'ABSTAIN', 'UNKNOWN', 'LATE')
COST_KINDS = frozenset(('fee', 'spread', 'slippage', 'ai', 'data', 'compute', 'other'))
BASIS = 'CUMULATIVE_GROSS_EQUITY_BEFORE_ALL_POSTED_COSTS'
MAX_ROSTER = 10_000
MAX_COSTS_PER_ROW = 32
METRIC_PRECISION = 34
INPUT_INTEGER_DIGITS = 12
INPUT_FRACTION_DIGITS = 8
_REG_KEYS = {'study_id', 'measurement_basis', 'initial_equity', 'periods_per_year',
             'period_risk_free_rate', 'roster', 'arms'}
_ARM_KEYS = {'label', 'version', 'code_sha256', 'source_policy_sha256',
             'risk_policy_sha256', 'cost_policy_sha256'}
_ROW_KEYS = {'arm', 'version', 'opportunity_id', 'cut_utc_ns',
             'complete_receipt_upper_utc_ns', 'status', 'reason', 'gross_equity', 'costs'}


def _require(ok, code):
    if not ok:
        raise ValueError(code)


def _object(value, keys, code):
    _require(type(value) is dict and set(value) == keys, code)


def _identifier(value):
    return type(value) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', value) is not None


def _digest(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _clock(value):
    return type(value) is int and 0 <= value <= 2**63-1


def _number(value, code):
    # Bounded decimal literals: no float coercion, exponent, nonfinite or silent clipping.
    _require(type(value) is str and len(value) <= INPUT_INTEGER_DIGITS + INPUT_FRACTION_DIGITS + 2 and
             re.fullmatch(r'-?(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,8})?', value), code)
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(code) from exc
    _require(result.is_finite(), code)
    return result


def _decimal_text(value):
    if value == 0:
        return '0'
    result = format(value, 'f')
    return result.rstrip('0').rstrip('.') if '.' in result else result


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


@dataclass(frozen=True)
class FrozenRegistration:
    """Canonical immutable bytes, not an authentication or signature primitive."""
    canonical_bytes: bytes

    @property
    def sha256(self):
        return sha256(self.canonical_bytes).hexdigest()


def freeze(reg):
    _object(reg, _REG_KEYS, 'REGISTRATION_SCHEMA')
    _require(_identifier(reg['study_id']), 'STUDY_ID')
    _require(reg['measurement_basis'] == BASIS, 'COST_BASIS')
    initial = _number(reg['initial_equity'], 'INITIAL_EQUITY')
    _require(initial > 0, 'INITIAL_EQUITY')
    annualization = reg['periods_per_year']
    _require(type(annualization) is int and 1 <= annualization <= 1_000_000, 'ANNUALIZATION')
    rf = _number(reg['period_risk_free_rate'], 'RISK_FREE_RATE')
    _require(rf > -1, 'RISK_FREE_RATE')
    roster = reg['roster']
    _require(type(roster) is list and len(roster) > 0, 'ROSTER_SCHEMA')
    _require(len(roster) <= MAX_ROSTER, 'ROSTER_LIMIT')
    seen = set()
    previous = -1
    for item in roster:
        _object(item, {'id', 'cut_utc_ns'}, 'ROSTER_SCHEMA')
        _require(_identifier(item['id']) and item['id'] not in seen, 'ROSTER_ID')
        _require(_clock(item['cut_utc_ns']) and item['cut_utc_ns'] > previous, 'ROSTER_CLOCK')
        seen.add(item['id'])
        previous = item['cut_utc_ns']
    arms = reg['arms']
    _require(type(arms) is list and len(arms) == len(LABELS), 'ARM_SCHEMA')
    for arm, label in zip(arms, LABELS):
        _object(arm, _ARM_KEYS, 'ARM_SCHEMA')
        _require(arm['label'] == label and _identifier(arm['version']), 'ARM_SCHEMA')
        for field in _ARM_KEYS - {'label', 'version'}:
            _require(_digest(arm[field]), 'ARM_PIN')
    return FrozenRegistration(canonical(reg))


def _registry(frozen):
    _require(type(frozen) is FrozenRegistration and type(frozen.canonical_bytes) is bytes, 'FROZEN_REQUIRED')
    try:
        reg = json.loads(frozen.canonical_bytes)
    except (UnicodeError, ValueError) as exc:
        raise ValueError('REGISTRATION_SCHEMA') from exc
    # Reject hand-constructed noncanonical bytes or ambiguous duplicate keys.
    _require(freeze(reg).canonical_bytes == frozen.canonical_bytes, 'NONCANONICAL_REGISTRATION')
    return reg


def _row(row, arms, roster, cost_ids):
    _object(row, _ROW_KEYS, 'ROW_SCHEMA')
    arm, opportunity = row['arm'], row['opportunity_id']
    _require(type(arm) is str and type(opportunity) is str and arm in arms and opportunity in roster, 'ROSTER_MISMATCH')
    _require(row['version'] == arms[arm]['version'], 'VERSION_MISMATCH')
    _require(_clock(row['cut_utc_ns']) and row['cut_utc_ns'] == roster[opportunity], 'CUT_MISMATCH')
    status = row['status']
    _require(status in STATUSES, 'ROW_STATUS')
    _require(type(row['reason']) is str and bool(row['reason'].strip()) and len(row['reason']) <= 4096, 'ROW_REASON')
    upper = row['complete_receipt_upper_utc_ns']
    _require(upper is None or _clock(upper), 'RECEIPT_CLOCK')
    if status in ('EVALUATED', 'ABSTAIN'):
        _require(upper is not None and upper < roster[opportunity], 'CUTOFF_NOT_STRICT')
        gross = _number(row['gross_equity'], 'INVALID_EQUITY')
        _require(gross >= 0, 'INVALID_EQUITY')
    else:
        _require(row['gross_equity'] is None, 'UNQUALIFIED_EQUITY')
        if status == 'LATE':
            _require(upper is not None and upper >= roster[opportunity], 'LATE_RECEIPT_NOT_PROVEN')
    _require(type(row['costs']) is list, 'COST_SCHEMA')
    _require(len(row['costs']) <= MAX_COSTS_PER_ROW, 'COST_LIMIT')
    for cost in row['costs']:
        _object(cost, {'id','kind','amount'}, 'COST_SCHEMA')
        _require(_identifier(cost['id']) and type(cost['kind']) is str and cost['kind'] in COST_KINDS, 'COST_SCHEMA')
        _require(cost['id'] not in cost_ids, 'DUPLICATE_COST_ID')
        cost_ids.add(cost['id'])
        amount = _number(cost['amount'], 'COST_AMOUNT')
        _require(amount >= 0, 'COST_AMOUNT')
    # Canonical detached row with cost order normalized; caller cannot mutate output.
    normalized = json.loads(canonical(row))
    normalized['costs'].sort(key=lambda item: item['id'])
    return normalized


def _measure(rows, initial, annualization, rf):
    counts = {status: 0 for status in STATUSES}
    accumulated = Decimal(0)
    series = [initial]
    # Exact postings and subtraction: each arm has at most 320,000 postings,
    # each < 10**12 and scale <= 8. Sum < 3.2*10**17; absolute net mark
    # < 3.2*10**17+10**12. At most 18 integral + 8 fractional digits,
    # below 34 significant digits. Hard traps additionally reject any rounding.
    with localcontext(Context(prec=METRIC_PRECISION, rounding=ROUND_HALF_EVEN)) as money_ctx:
        money_ctx.traps[Inexact] = True
        money_ctx.traps[Rounded] = True
        # Retain per-opportunity mark + cumulative posted cost, including unknowns.
        for row in rows:
            counts[row['status']] += 1
            accumulated += sum((_number(cost['amount'], 'COST_AMOUNT') for cost in row['costs']), Decimal(0))
            series.append(None if row['gross_equity'] is None else _number(row['gross_equity'], 'INVALID_EQUITY') - accumulated)
    result = {'counts': counts, 'posted_cost_total': _decimal_text(accumulated),
              'net_equity_series': [None if x is None else _decimal_text(x) for x in series],
              'metric_status': 'COMPLETE', 'net_return': None, 'max_drawdown': None, 'sharpe': None,
              'sharpe_status': 'UNQUALIFIED'}
    if any(x is None for x in series):
        result['metric_status'] = 'UNRESOLVED_ROSTER'
        return result
    if any(x <= 0 for x in series):
        result['metric_status'] = 'NONPOSITIVE_NET_EQUITY'
        return result
    peak = series[0]
    worst = Decimal(0)
    for equity in series[1:]:
        peak = max(peak, equity)
        worst = max(worst, (peak - equity) / peak)
    result['net_return'] = _decimal_text(series[-1] / initial - 1)
    result['max_drawdown'] = _decimal_text(worst)
    excess = [(current / previous - 1) - rf for previous, current in zip(series[:-1], series[1:])]
    if len(excess) < 2:
        result['sharpe_status'] = 'INSUFFICIENT_PERIODS'
        return result
    mean = sum(excess, Decimal(0)) / len(excess)
    variance = sum(((value - mean)**2 for value in excess), Decimal(0)) / (len(excess)-1)
    if variance == 0:
        result['sharpe_status'] = 'ZERO_VARIANCE'
        return result
    result['sharpe'] = _decimal_text(mean / variance.sqrt() * Decimal(annualization).sqrt())
    result['sharpe_status'] = 'COMPUTED'
    return result


def evaluate(frozen, supplied_rows):
    """Return immutable-content receipt for exactly the four complete rosters.

    Numeric results describe supplied records only. Null means unqualified, not
    zero or omitted. Annualized Sharpe assumes equal-duration observation periods;
    a caller must independently qualify that frequency. No portfolio or model code.
    """
    reg = _registry(frozen)
    _require(type(supplied_rows) is list, 'ROW_SCHEMA')
    _require(len(supplied_rows) <= len(LABELS)*MAX_ROSTER, 'ROW_LIMIT')
    arms = {arm['label']: arm for arm in reg['arms']}
    roster = {item['id']: item['cut_utc_ns'] for item in reg['roster']}
    known_keys = {(arm, opportunity) for arm in LABELS for opportunity in roster}
    rows = {}
    cost_ids = set()
    # Explicit metric context: independent of caller's precision, rounding and traps.
    # Only dimensionless metrics are rounded; posted amounts/net marks are exact.
    with localcontext(Context(prec=METRIC_PRECISION, rounding=ROUND_HALF_EVEN)):
        for row in supplied_rows:
            # Distinguish duplicate opportunity from a repeated cost posting.
            _object(row, _ROW_KEYS, 'ROW_SCHEMA')
            _require(type(row['arm']) is str and type(row['opportunity_id']) is str, 'ROW_SCHEMA')
            key = (row['arm'], row['opportunity_id'])
            _require(key not in rows, 'DUPLICATE_OPPORTUNITY')
            rows[key] = _row(row, arms, roster, cost_ids)
        _require(set(rows) == known_keys, 'ROSTER_MISMATCH')
        by_arm = {arm: [rows[(arm, opportunity)] for opportunity in roster] for arm in LABELS}
        initial = _number(reg['initial_equity'], 'INITIAL_EQUITY')
        rf = _number(reg['period_risk_free_rate'], 'RISK_FREE_RATE')
        measurements = {arm: _measure(by_arm[arm], initial, reg['periods_per_year'], rf) for arm in LABELS}
    payload = {'schema': 'supplied_offline_evaluation_receipt_v2', 'registration_sha256': frozen.sha256,
               'registration': reg, 'rows': [row for arm in LABELS for row in by_arm[arm]],
               'arms': measurements, 'common_roster_complete': True,
               'common_net_return_drawdown_complete': all(x['metric_status']=='COMPLETE' for x in measurements.values()),
               'common_sharpe_available': all(x['sharpe_status']=='COMPUTED' for x in measurements.values()),
               'metric_assumptions': {
                   'equal_duration_observation_periods': 'DECLARED_ASSUMPTION_NOT_INDEPENDENTLY_QUALIFIED',
                   'metric_decimal_precision': METRIC_PRECISION,
                   'metric_rounding': 'ROUND_HALF_EVEN',
                   'input_max_integer_digits': INPUT_INTEGER_DIGITS,
                   'input_max_fraction_digits': INPUT_FRACTION_DIGITS,
                   'max_roster': MAX_ROSTER, 'max_costs_per_row': MAX_COSTS_PER_ROW,
                   'monetary_postings_and_net_marks': 'EXACT_NO_ROUNDING'},
               'authority': 'NONE', 'source_admission': 'NOT_GRANTED', 'investment_inference': 'NOT_EVALUATED'}
    return {**payload, 'receipt_sha256': sha256(canonical(payload)).hexdigest()}
