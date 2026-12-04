"""Fixed synthetic risk-to-ledger rehearsal with no broker or model dependency."""

from dataclasses import asdict, replace
import sqlite3

from .ledger import Ledger
from .risk import Intent, Limits, Snapshot, check


ELIGIBLE = Intent("BUY", 1, 100.0, 99.95, 100.0, 99.0, 100.0)
FIXTURES = {
    "eligible": ELIGIBLE,
    "stale": replace(ELIGIBLE, quote_time=80.0),
    "after_restart": replace(ELIGIBLE, quote_time=199.0, decision_time=200.0),
}
SNAPSHOT = Snapshot(equity=10000.0, available_cash=10000.0, gross_usd=0.0, symbol_usd=0.0)
LIMITS = Limits()


def decide(store, case, *, replay_only=False, engineering_receipt=None):
    intent = FIXTURES[case]
    inputs = {"intent": asdict(intent), "snapshot": asdict(SNAPSHOT), "limits": asdict(LIMITS)}
    if engineering_receipt is not None:
        inputs["engineering_receipt"] = engineering_receipt
    return store.record_shadow(
        f"shadow-fixture-v1:{case}", inputs,
        lambda halted: check(intent, replace(SNAPSHOT, halted=halted), LIMITS),
        replay_only=replay_only,
    )


def run_fixture(output, phase, *, engineering_receipt=None):
    database = output / "shadow.sqlite"
    if phase == "restart" and not database.is_file():
        raise ValueError("Run the initial shadow fixture before restart.")
    try:
        store = Ledger(str(database))
        try:
            if phase == "initial":
                decisions = [decide(store, case, engineering_receipt=engineering_receipt)
                             for case in ("eligible", "stale")]
                store.halt("synthetic_restart_fixture")
                return decisions
            if not store.halted:
                raise ValueError("Restart requires the initial shadow fixture's persisted halt.")
            return [decide(store, "eligible", replay_only=True, engineering_receipt=engineering_receipt),
                    decide(store, "after_restart", engineering_receipt=engineering_receipt)]
        finally:
            store.close()
    except sqlite3.Error as error:
        raise RuntimeError("Shadow fixture ledger unavailable.") from error
