"""One-use invented local SQLite claim/effect model, not a service integration.

The caller-supplied clock bounds and ToyPermit are assertions, not qualified
independent time or authorization. No real effect is permitted by this module.
An exact confirmed unique committed row is necessary for an inline callback.
There is no resend/recovery-token path. Ambiguous earlier writes consume the
supplied in-process permit; a missing durable row is NOT proof of no effect
or of persistent consumption. An outside authority must never regrant after
such uncertainty. No claim is made about distributed storage, clock transfer,
independent custody, crash durability beyond this local model, or exactly-once
external effects. Protect the local database against deletion/replacement.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from threading import Lock

@dataclass(frozen=True)
class FrozenIntent:
    lease_id:str
    effect:str
    payload:str
    cut_ns:int
    sha256:str

    @classmethod
    def freeze(cls,lease_id,effect,payload,cut_ns):
        if (type(lease_id) is not str or not re.fullmatch(r'TOY-[A-Z0-9-]{1,64}',lease_id)
            or effect!='INVENTED_NOTE' or type(effect) is not str
            or type(payload) is not str or not re.fullmatch(r'TOY-[A-Z0-9-]{1,64}',payload)
            or type(cut_ns) is not int or not 0<cut_ns<2**63):
            raise ValueError('INVALID_INVENTED_INTENT')
        raw=_canonical(lease_id,effect,payload,cut_ns)
        return cls(lease_id,effect,payload,cut_ns,sha256(raw.encode('ascii')).hexdigest())

def _canonical(lease_id,effect,payload,cut_ns):
    return json.dumps({'schema':'toy-local-intent-v1','lease_id':lease_id,'effect':effect,
                       'payload':payload,'cut_ns':cut_ns},sort_keys=True,separators=(',',':'),ensure_ascii=True)

def _valid(intent):
    try:
        return type(intent) is FrozenIntent and intent==FrozenIntent.freeze(intent.lease_id,intent.effect,intent.payload,intent.cut_ns)
    except (ValueError,TypeError):return False

class ToyPermit:
    """One-use in-process assertion. Not a durable or independently issued grant."""
    def __init__(self,intent):
        if not _valid(intent):raise ValueError('INVALID_INVENTED_INTENT')
        self._digest=intent.sha256;self._used=False;self._lock=Lock()

    def take(self,intent):
        with self._lock:
            if self._used:return False
            self._used=True
            return _valid(intent) and self._digest==intent.sha256

def initialize(path):
    """Prepare one fresh local db; never silently reinitialize an existing one."""
    path=Path(path)
    if path.exists() or path.is_symlink():raise ValueError('FRESH_DB_REQUIRED')
    # Exclusively create the file before SQLite setup.
    with path.open('xb'):pass
    db=sqlite3.connect(str(path),timeout=3)
    try:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('PRAGMA synchronous=FULL')
        db.execute('CREATE TABLE claims(lease_id TEXT PRIMARY KEY, intent_sha256 TEXT NOT NULL, frozen_payload TEXT NOT NULL)')
        db.commit()
    finally:db.close()

def _open(path,readonly=False):
    path=Path(path)
    if not path.is_file() or path.is_symlink():raise ValueError('EXISTING_DB_REQUIRED')
    return sqlite3.connect(path.resolve().as_uri()+('?mode=ro' if readonly else '?mode=rw'),uri=True,timeout=3)

def _bound(clock,cut,previous=None):
    try:
        pair=clock()
        if type(pair) is not tuple or len(pair)!=2:return None
        lo,hi=pair
        # Non-overlap is a conservative assertion: uncertainty cannot establish
        # definite progression if the new lower bound precedes the old upper.
        if (type(lo) is not int or type(hi) is not int or not 0<=lo<=hi<cut
            or (previous is not None and lo<previous[1])):return None
        return pair
    except Exception:return None

def _result(status,*,durable=None,first_win=False,callback_started=False,bounds=()):
    return {'status':status,'durable_consumption':durable,'first_win':first_win,
            'callback_started':callback_started,'synthetic_bounds':list(bounds),
            'independent_proof':None,'authority':'NONE','scope':'INVENTED_LOCAL_SQLITE_ONLY'}

def attempt_once(path,intent,*,permit,clock,callback,fault=None,require_independent=False):
    """Insert once, verify commit and cutoff, then run inline invented callback.
    fault labels are explicit test controls, not actual I/O fault simulation.
    """
    if type(permit) is not ToyPermit or not permit.take(intent):
        return _result('PERMIT_CONSUMED_OR_MISMATCH')
    if require_independent:
        return _result('HOLD_INDEPENDENT_PROOF_UNAVAILABLE')
    if fault not in (None,'LOST_COMMITTED_ACK','UNCONFIRMED_PRECOMMIT'):
        return _result('INVALID_FIXED_FAULT')
    bounds=[]
    sample=_bound(clock,intent.cut_ns)
    if sample is None:return _result('PRECLAIM_TIME_REFUSED')
    bounds.append(sample)
    raw=_canonical(intent.lease_id,intent.effect,intent.payload,intent.cut_ns)
    wanted=(intent.sha256,raw)
    db=None
    try:
        db=_open(path)
        db.execute('PRAGMA synchronous=FULL')
        db.execute('BEGIN IMMEDIATE')
        sample=_bound(clock,intent.cut_ns,bounds[-1])
        if sample is None:
            db.rollback();return _result('PRECLAIM_TIME_REFUSED',bounds=bounds)
        bounds.append(sample)
        count=db.execute('INSERT INTO claims VALUES(?,?,?) ON CONFLICT(lease_id) DO NOTHING',
                         (intent.lease_id,*wanted)).rowcount
        if count!=1:
            prior=db.execute('SELECT intent_sha256,frozen_payload FROM claims WHERE lease_id=?',(intent.lease_id,)).fetchone()
            db.rollback()
            if count==0 and prior is not None:
                return _result('DUPLICATE_CONSUMED' if prior==wanted else 'CONFLICT_CONSUMED',durable=True,bounds=bounds)
            return _result('CLAIM_WRITE_UNCONFIRMED_PERMIT_CONSUMED',bounds=bounds)
        if fault=='UNCONFIRMED_PRECOMMIT':
            # Deliberate local rollback simulates no retained claim. The client
            # is NOT allowed to infer no effect or regrant from a missing row.
            db.rollback()
            return _result('CLAIM_WRITE_UNCONFIRMED_PERMIT_CONSUMED',bounds=bounds)
        db.commit()
    except (sqlite3.Error,ValueError,OSError):
        # No exact confirmed first win. Commit may have happened; this permit
        # remains consumed even if a later row lookup is absent.
        return _result('CLAIM_WRITE_UNCONFIRMED_PERMIT_CONSUMED',bounds=bounds)
    finally:
        if db is not None:db.close()
    if fault=='LOST_COMMITTED_ACK':
        # Model knows commit occurred; simulated caller cannot recover a grant.
        return _result('CONSUMED_ACK_UNKNOWN',durable=True,bounds=bounds)
    # Fresh connection rereads only the exact committed row; still not an
    # independently controlled recipient, and a replaced db is outside scope.
    try:
        db=_open(path,readonly=True)
        try:readback=db.execute('SELECT intent_sha256,frozen_payload FROM claims WHERE lease_id=?',(intent.lease_id,)).fetchone()
        finally:db.close()
    except (sqlite3.Error,ValueError,OSError):
        return _result('CLAIM_WRITE_UNCONFIRMED_PERMIT_CONSUMED',bounds=bounds)
    if readback!=wanted:return _result('CLAIM_WRITE_UNCONFIRMED_PERMIT_CONSUMED',bounds=bounds)
    for _ in range(2): # after commit/readback, immediately before callback
        sample=_bound(clock,intent.cut_ns,bounds[-1])
        if sample is None:return _result('CONSUMED_TIME_REFUSED',durable=True,bounds=bounds)
        bounds.append(sample)
    # Only the exact first confirmed local admission reaches this callback.
    # No reusable token is returned, and no recovery can call it again.
    try:confirmed=callback(intent)=='INVENTED_CONFIRMED'
    except Exception:confirmed=False
    sample=_bound(clock,intent.cut_ns,bounds[-1])
    if sample is not None:bounds.append(sample)
    return _result('TOY_EFFECT_CONFIRMED' if confirmed and sample is not None else 'CONSUMED_EFFECT_UNKNOWN',
                   durable=True,first_win=True,callback_started=True,bounds=bounds)
