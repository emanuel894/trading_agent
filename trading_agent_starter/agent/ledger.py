"""Durable local intent deduplication and stop latch. No broker exactly-once claim."""
import json
import sqlite3
from pathlib import Path


class Ledger:
    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS intents (
            intent_id TEXT PRIMARY KEY, payload TEXT NOT NULL, status TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS shadow_decisions (
            decision_id TEXT PRIMARY KEY, inputs TEXT NOT NULL,
            outcome TEXT NOT NULL CHECK(outcome IN ('ABSTAIN', 'SHADOW_ONLY')),
            reason TEXT NOT NULL, halt_latched INTEGER NOT NULL CHECK(halt_latched IN (0, 1)));
        CREATE TABLE IF NOT EXISTS control (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)

    def reserve(self, intent_id: str, payload: dict) -> bool:
        data = json.dumps(payload, sort_keys=True, allow_nan=False)
        with self.db:
            return self._reserve(intent_id, data, "RESERVED")

    def _reserve(self, intent_id: str, data: str, status: str) -> bool:
        row = self.db.execute("SELECT payload FROM intents WHERE intent_id=?", (intent_id,)).fetchone()
        if row:
            if row[0] != data:
                raise ValueError("Intent ID reused with changed payload.")
            return False
        try:
            self.db.execute("INSERT INTO intents VALUES (?, ?, ?)", (intent_id, data, status))
        except sqlite3.IntegrityError:
            # Another process won the reservation: never submit twice.
            return False
        return True

    def record_shadow(self, decision_id, inputs, evaluate, *, replay_only=False):
        """Atomically persist a fixture verdict and any non-executable intent."""
        data = json.dumps(inputs, sort_keys=True, allow_nan=False)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prior = self.db.execute(
                "SELECT inputs, outcome, reason, halt_latched FROM shadow_decisions WHERE decision_id=?",
                (decision_id,),
            ).fetchone()
            if prior:
                old_data, outcome, reason, halted = prior
                if old_data != data:
                    raise ValueError("Shadow decision ID reused with changed inputs.")
                intent = self.db.execute(
                    "SELECT payload, status FROM intents WHERE intent_id=?", (decision_id,),
                ).fetchone()
                expected = (data, "SHADOW_ONLY") if outcome == "SHADOW_ONLY" else None
                if intent != expected:
                    raise ValueError("Persisted shadow decision and intent disagree.")
            else:
                if replay_only:
                    raise ValueError("Expected an existing shadow decision on restart.")
                halted = self.halted
                approved, reason = evaluate(halted)
                outcome = "SHADOW_ONLY" if approved else "ABSTAIN"
                if approved and not self._reserve(decision_id, data, outcome):
                    raise ValueError("Shadow intent already exists without its decision.")
                self.db.execute(
                    "INSERT INTO shadow_decisions VALUES (?, ?, ?, ?, ?)",
                    (decision_id, data, outcome, reason, halted),
                )
        return {"decision_id": decision_id, "outcome": outcome, "reason": reason,
                "halt_latched_at_decision": bool(halted), "replayed": prior is not None}

    def halt(self, reason: str) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO control VALUES ('halt', ?)", (reason,))

    @property
    def halted(self) -> bool:
        return self.db.execute("SELECT 1 FROM control WHERE key='halt'").fetchone() is not None

    def close(self) -> None:
        self.db.close()
