"""Fixed invented DEMO lifecycle replay. No broker transport or order authority."""

from dataclasses import asdict, dataclass, replace
import hashlib
import json
import os
from pathlib import Path
import sqlite3

from .ledger import Ledger
from .risk import Intent, Limits, Snapshot, check


PHASES = ("initial", "buy-fills", "buy-terminal", "sell-fills", "flat-unresolved")
DECISION = "DEMO_FIXTURE_SHADOW_V1"
BUY = Intent("BUY", 2, 100, 100, 100, 99, 100, "DEMO")
SELL = Intent("SELL", 2, 102, 102, 102, 199, 200, "DEMO")
SNAPSHOT = Snapshot(1000, 1000, 0, 0)
LIMITS = Limits()
SHADOW_INPUT = {
    "scope": "SYNTHETIC_FIXTURE_ONLY", "authority": "NONE",
    "intent": asdict(BUY), "snapshot": asdict(SNAPSHOT), "limits": asdict(LIMITS),
}


@dataclass(frozen=True)
class FixtureEvent:
    event_id: str
    kind: str
    attempt: str
    qty: int = 0
    price: int = 0
    fee: int = 0


BEGIN = FixtureEvent("DEMO_BUY_BEGIN", "BUY_BEGIN", "DEMO_BUY_A")
ACK_MISSING = FixtureEvent("DEMO_BUY_ACK_UNKNOWN", "BUY_ACK_MISSING", "DEMO_BUY_A")
BUY_ONE = FixtureEvent("DEMO_BUY_F1", "BUY_FILL", "DEMO_BUY_A", 1, 100, 1)
BUY_TWO = FixtureEvent("DEMO_BUY_F2", "BUY_FILL", "DEMO_BUY_A", 1, 100, 1)
BUY_TERMINAL = FixtureEvent("DEMO_BUY_TERMINAL", "BUY_TERMINAL", "DEMO_BUY_A")
SELLABLE = FixtureEvent("DEMO_SELLABLE_OBS", "SELLABLE_OBS", "DEMO_BUY_A", 2)
SELL_BEGIN = FixtureEvent("DEMO_SELL_BEGIN", "SELL_BEGIN", "DEMO_SELL_A")
SELL_ACK = FixtureEvent("DEMO_SELL_ACK", "SELL_ACK", "DEMO_SELL_A")
SELL_ONE = FixtureEvent("DEMO_SELL_F1", "SELL_FILL", "DEMO_SELL_A", 1, 102, 1)
SELL_TWO = FixtureEvent("DEMO_SELL_F2", "SELL_FILL", "DEMO_SELL_A", 1, 102, 1)
WRONG_TERMINAL = FixtureEvent("DEMO_WRONG_TERM", "SELL_TERMINAL", "DEMO_FOREIGN_ATTEMPT")


class _FakeFixtureTransport:
    """Only returns the immutable phase roster; no submit, provider or IO methods."""
    events = {
        "initial": (BEGIN, ACK_MISSING),
        "buy-fills": (BUY_ONE, BUY_TWO),
        "buy-terminal": (BUY_TERMINAL, SELLABLE),
        "sell-fills": (SELL_BEGIN, SELL_ACK, SELL_ONE, SELL_TWO),
        "flat-unresolved": (),
    }

    def phase_events(self, phase):
        return self.events[phase]


FAKE = _FakeFixtureTransport()
EXPECTED = tuple(e for phase in PHASES for e in FAKE.phase_events(phase))


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value):
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _rows(db, table, ordering):
    # Both identifiers are internal constants, not external input.
    return db.execute(f"SELECT * FROM {table} ORDER BY {ordering}").fetchall()


def _events(db):
    rows = _rows(db, "fixture_events", "seq")
    result = []
    try:
        for index, (seq, eid, payload) in enumerate(rows, 1):
            event = FixtureEvent(**json.loads(payload))
            if (seq != index or event.event_id != eid or
                    payload != _canonical(asdict(event))):
                raise ValueError("fixture_event_not_canonical")
            result.append(event)
    except (TypeError, KeyError, json.JSONDecodeError) as exc:
        raise ValueError("fixture_event_not_canonical") from exc
    if tuple(result) != EXPECTED[:len(result)] or len(result) > len(EXPECTED):
        raise ValueError("fixture_event_prefix_mismatch")
    return result


def _state(events):
    cash = 1000
    bought = sold = buy_fees = sell_fees = gross_buy = gross_sell = 0
    buy_started = sell_started = buy_terminal = sell_terminal = observed = False
    buy_ack = sell_ack = "NOT_OBSERVED"
    for event in events:
        if event.kind == "BUY_BEGIN":
            buy_started = True
        elif event.kind == "BUY_ACK_MISSING":
            buy_ack = "MISSING"
        elif event.kind == "BUY_FILL":
            bought += event.qty
            cash -= event.qty * event.price + event.fee
            gross_buy += event.qty * event.price
            buy_fees += event.fee
        elif event.kind == "BUY_TERMINAL":
            buy_terminal = True
        elif event.kind == "SELLABLE_OBS":
            observed = True
        elif event.kind == "SELL_BEGIN":
            sell_started = True
        elif event.kind == "SELL_ACK":
            sell_ack = "OBSERVED_SYNTHETIC"
        elif event.kind == "SELL_FILL":
            sold += event.qty
            cash += event.qty * event.price - event.fee
            gross_sell += event.qty * event.price
            sell_fees += event.fee
        elif event.kind == "SELL_TERMINAL":
            sell_terminal = True
    allocated_cost = 0
    if sold:
        if not bought or sold > bought or ((gross_buy + buy_fees) * sold) % bought:
            raise ValueError("fixture_cost_basis_not_exact")
        allocated_cost = ((gross_buy + buy_fees) * sold) // bought
    return {
        "cash": cash, "shares": bought - sold,
        "cash_reserved": (2 - bought) * 101 if buy_started and not buy_terminal else 0,
        "shares_reserved": 2 - sold if sell_started and not sell_terminal else 0,
        "fees": buy_fees + sell_fees, "gross_buy": gross_buy, "gross_sell": gross_sell,
        "allocated_cost": allocated_cost, "remaining_cost": gross_buy + buy_fees - allocated_cost,
        "effects": bought + sold, "bought": bought, "sold": sold,
        "buy_terminal": buy_terminal, "sell_terminal": sell_terminal,
        "sellable_observed": observed, "buy_ack": buy_ack, "sell_ack": sell_ack,
        "net_realized": gross_sell - allocated_cost - sell_fees,
        "hold": (buy_started and (not buy_terminal or not observed)) or
                (sell_started and not sell_terminal),
    }


def _shadow_rows(db):
    rows = {
        "intents": _rows(db, "intents", "intent_id"),
        "shadow_decisions": _rows(db, "shadow_decisions", "decision_id"),
        "control": _rows(db, "control", "key"),
    }
    expected_data = json.dumps(SHADOW_INPUT, sort_keys=True, allow_nan=False)
    if rows != {
        "intents": [(DECISION, expected_data, "SHADOW_ONLY")],
        "shadow_decisions": [(DECISION, expected_data, "SHADOW_ONLY", "approved", 0)],
        "control": [],
    }:
        raise ValueError("fixture_shadow_identity_mismatch")
    return rows


def _snapshot(db):
    events = _events(db)
    return {
        **_shadow_rows(db), "events": [asdict(e) for e in events],
        "phase_rows": _rows(db, "fixture_phases", "ordinal"),
        "state": _state(events),
    }


def _core_digest(db, events):
    return _digest({**_shadow_rows(db), "events": [asdict(e) for e in events],
                    "state": _state(events)})


def _check_prior(db, phase):
    rows = _rows(db, "fixture_phases", "ordinal")
    expected_index = PHASES.index(phase)
    if len(rows) != expected_index:
        raise ValueError("fixture_phase_refused_no_repeat_or_skip")
    events = _events(db)
    count = 0
    for index, (ordinal, previous, digest) in enumerate(rows):
        count += len(FAKE.phase_events(PHASES[index]))
        if (ordinal != index + 1 or previous != PHASES[index] or
                digest != _core_digest(db, events[:count])):
            raise ValueError("fixture_phase_history_mismatch")
    if count != len(events):
        raise ValueError("fixture_unsealed_history")


def _append(db, event):
    existing = db.execute(
        "SELECT payload FROM fixture_events WHERE event_id=?", (event.event_id,)
    ).fetchone()
    payload = _canonical(asdict(event))
    if existing:
        raise ValueError("duplicate_event_id" if existing[0] == payload else "changed_event_id")
    events = _events(db)
    state = _state(events)
    if event.kind == "SELL_BEGIN" and not state["sellable_observed"]:
        raise ValueError("sellable_observation_required")
    if event.kind == "SELL_TERMINAL" and event.attempt != "DEMO_SELL_A":
        raise ValueError("terminal_attempt_mismatch")
    if len(events) >= len(EXPECTED) or event != EXPECTED[len(events)]:
        raise ValueError("fixture_event_not_next")
    if event.kind == "BUY_BEGIN":
        allowed, reason = check(BUY, SNAPSHOT, LIMITS)
        if not allowed:
            raise ValueError(reason)
        if state["cash"] < 2 * (100 + 1):
            raise ValueError("fee_inclusive_cash_reserve")
    if event.kind == "SELL_BEGIN":
        if not state["buy_terminal"] or state["shares"] != 2:
            raise ValueError("fixture_sell_not_eligible")
        allowed, reason = check(
            SELL, Snapshot(1000, state["cash"], 200, 200, sellable_shares=2), LIMITS
        )
        if not allowed:
            raise ValueError(reason)
    db.execute("INSERT INTO fixture_events VALUES(?,?,?)",
               (len(events) + 1, event.event_id, payload))


def _refuse(db, event, expected_reason):
    before = _digest(_snapshot(db))
    try:
        _append(db, event)
    except ValueError as exc:
        if str(exc) != expected_reason:
            raise ValueError("fixture_unexpected_refusal") from exc
    else:
        raise ValueError("fixture_negative_accepted")
    after = _digest(_snapshot(db))
    if before != after:
        raise ValueError("fixture_refusal_mutated_state")
    return {"reason": expected_reason, "before_sha256": before, "after_sha256": after}


def run_fixture(output, phase):
    if phase not in PHASES:
        raise ValueError("unknown_fixture_phase")
    output = Path(output)
    if not output.is_absolute() or output.resolve() != output or output.is_symlink():
        raise ValueError("fixture_requires_absolute_unaliased_path")
    database = output / "fixture.sqlite"
    if phase == "initial":
        output.mkdir(exist_ok=False)
        ledger = Ledger(str(database))
        try:
            verdict = ledger.record_shadow(
                DECISION, SHADOW_INPUT,
                lambda halted: check(BUY, replace(SNAPSHOT, halted=halted), LIMITS),
            )
            if verdict["outcome"] != "SHADOW_ONLY":
                raise ValueError("fixture_shadow_refused")
            with ledger.db:
                ledger.db.execute(
                    "CREATE TABLE fixture_events (seq INTEGER PRIMARY KEY, "
                    "event_id TEXT NOT NULL UNIQUE, payload TEXT NOT NULL)"
                )
                ledger.db.execute(
                    "CREATE TABLE fixture_phases (ordinal INTEGER PRIMARY KEY, "
                    "phase TEXT NOT NULL UNIQUE, content_sha TEXT NOT NULL)"
                )
        finally:
            ledger.close()
    elif database.is_symlink() or not database.is_file():
        raise ValueError("fixture_initialization_required")
    if any(Path(str(database) + suffix).is_symlink()
           for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("fixture_sidecar_symlink_refused")
    db = sqlite3.connect(database, timeout=5)
    try:
        db.execute("PRAGMA synchronous=FULL")
        with db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("fixture_store_integrity_failed")
            _check_prior(db, phase)
            refusals = []
            checkpoints = []
            for event in FAKE.phase_events(phase):
                _append(db, event)
                observed = _snapshot(db)
                checkpoints.append({"event_id": event.event_id, "state": observed["state"],
                                    "snapshot_sha256": _digest(observed)})
                if event == BUY_ONE:
                    refusals.append(_refuse(db, event, "duplicate_event_id"))
                    refusals.append(_refuse(db, replace(event, fee=2), "changed_event_id"))
                elif event == BUY_TERMINAL:
                    refusals.append(_refuse(db, SELL_BEGIN, "sellable_observation_required"))
            if phase == "flat-unresolved":
                refusals.append(_refuse(db, WRONG_TERMINAL, "terminal_attempt_mismatch"))
            db.execute(
                "INSERT INTO fixture_phases VALUES (?,?,?)",
                (PHASES.index(phase) + 1, phase, _core_digest(db, _events(db))),
            )
            snapshot = _snapshot(db)
        return {
            "mode": "SYNTHETIC_FIXTURE_ONLY", "authority": "NONE", "executable": False,
            "pid": os.getpid(), "phase": phase, "state": snapshot["state"],
            "snapshot_sha256": _digest(snapshot), "snapshot": snapshot,
            "refusals": refusals, "checkpoints": checkpoints,
        }
    except sqlite3.Error as exc:
        raise ValueError("fixture_store_unavailable") from exc
    finally:
        db.close()
