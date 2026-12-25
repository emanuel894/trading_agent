from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from agent.ledger import Ledger


class OfflineShadowTests(unittest.TestCase):
    def setUp(self):
        self.output = Path(self.enterContext(tempfile.TemporaryDirectory())) / "shadow"
        self.database = self.output / "shadow.sqlite"

    def cli(self, phase):
        return subprocess.run(
            [sys.executable, "-S", "-B", "-m", "agent", "shadow-fixture",
             "--output", str(self.output), "--phase", phase],
            capture_output=True, text=True,
            cwd=Path(__file__).resolve().parents[1],
        )

    def test_cli_records_risk_and_abstention_then_restarts_without_new_intent(self):
        first = self.cli("initial")
        self.assertEqual(first.returncode, 0, first.stderr)
        results = json.loads(first.stdout)
        self.assertEqual([(row["outcome"], row["reason"]) for row in results], [
            ("SHADOW_ONLY", "approved"), ("ABSTAIN", "stale_or_future_quote"),
        ])
        self.assertTrue(all(not row["replayed"] for row in results))

        restarted = self.cli("restart")
        self.assertEqual(restarted.returncode, 0, restarted.stderr)
        replay, following = json.loads(restarted.stdout)
        self.assertEqual(replay, dict(results[0], replayed=True))
        self.assertEqual((following["outcome"], following["reason"], following["replayed"]),
                         ("ABSTAIN", "halt_latched", False))
        repeated = self.cli("restart")
        self.assertEqual(repeated.returncode, 0, repeated.stderr)
        self.assertTrue(all(row["replayed"] for row in json.loads(repeated.stdout)))
        self.assertFalse(replay["halt_latched_at_decision"])
        self.assertTrue(following["halt_latched_at_decision"])
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT status FROM intents").fetchall(), [("SHADOW_ONLY",)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM shadow_decisions").fetchone(), (3,))

    def test_missing_intent_stops_restart_without_reserving_again(self):
        first = self.cli("initial")
        self.assertEqual(first.returncode, 0, first.stderr)
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("DELETE FROM intents")
        stopped = self.cli("restart")
        self.assertEqual(stopped.returncode, 1, stopped.stderr)
        self.assertIn("decision and intent disagree", stopped.stderr)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM intents").fetchone(), (0,))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM shadow_decisions").fetchone(), (2,))

    def test_missing_initial_run_fails_closed(self):
        stopped = self.cli("restart")
        self.assertEqual(stopped.returncode, 1, stopped.stderr)
        self.assertIn("initial shadow fixture", stopped.stderr)
        self.assertFalse(self.database.exists())

    def test_failed_decision_write_rolls_back_intent(self):
        store = Ledger(str(self.database))
        self.addCleanup(store.close)
        from agent.offline_shadow import decide

        store.db.execute("""CREATE TRIGGER fail_shadow BEFORE INSERT ON shadow_decisions
                            BEGIN SELECT RAISE(ABORT, 'fixture failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            decide(store, "eligible")
        self.assertEqual(store.db.execute("SELECT COUNT(*) FROM intents").fetchone(), (0,))

    def test_changed_input_cannot_reuse_decision(self):
        from dataclasses import replace
        from agent.offline_shadow import decide, FIXTURES

        store = Ledger(str(self.database))
        self.addCleanup(store.close)
        decide(store, "eligible")
        with patch.dict(FIXTURES, eligible=replace(FIXTURES["eligible"], quantity=2)):
            with self.assertRaisesRegex(ValueError, "changed"):
                decide(store, "eligible")
        self.assertEqual(store.db.execute("SELECT COUNT(*) FROM intents").fetchone(), (1,))


if __name__ == "__main__":
    unittest.main()
