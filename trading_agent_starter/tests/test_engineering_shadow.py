"""Exercise the fixed engineering handoff through its CLI and durable ledger."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from agent import research_workflow_offline as research
from agent.ledger import Ledger
from agent.offline_shadow import run_fixture


class EngineeringShadowTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "research"
        self.output = self.root / "shadow"
        self.review = self.root / "review.json"

    def cli(self, *args, source=None, error=None):
        result = subprocess.run(
            [sys.executable, "-S", "-B", "-m", "agent.engineering_shadow",
             "--root", str(source or self.source), *map(str, args)],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True,
        )
        if error:
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (2, "", f"STOPPED: {error}\n"))
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def critique(self, packet, **changes):
        self.review.write_text(json.dumps(dict({
            "packet_sha256": packet["blob_sha"],
            "reviewer_id": "review-test-double",
            "independent": True,
            "independence_basis": "Synthetic test double, no independent review performed.",
            "verdict": "ACCEPT_INTERPRETATION",
            "findings": [],
            "rationale": "Exercise the engineering-only receipt gate.",
        }, **changes)), encoding="utf-8")

    def seal(self):
        packet = self.cli("prepare", "--author", "fixture-author")
        self.critique(packet)
        return self.cli("seal", "--critique", self.review)["record_hash"]

    def run_phase(self, receipt, phase="initial", **kwargs):
        return self.cli("run", "--receipt", receipt, "--output", self.output,
                        "--phase", phase, **kwargs)

    def test_review_risk_restart_and_single_intent(self):
        receipt = self.seal()
        first = self.run_phase(receipt)
        self.assertEqual([(r["outcome"], r["reason"]) for r in first], [
            ("SHADOW_ONLY", "approved"), ("ABSTAIN", "stale_or_future_quote"),
        ])
        replay, halted = self.run_phase(receipt, "restart")
        self.assertEqual(replay, dict(first[0], replayed=True))
        self.assertEqual((halted["outcome"], halted["reason"]), ("ABSTAIN", "halt_latched"))
        self.assertTrue(all(r["replayed"] for r in self.run_phase(receipt, "restart")))
        with self.assertRaisesRegex(ValueError, "changed inputs"):
            run_fixture(self.output / receipt, "restart")
        with closing(sqlite3.connect(self.output / receipt / "shadow.sqlite")) as connection:
            [(status, payload)] = connection.execute("SELECT status, payload FROM intents")
            self.assertEqual(status, "SHADOW_ONLY")
            self.assertEqual(json.loads(payload)["engineering_receipt"], receipt)

    def test_missing_stale_objection_or_mismatch_stops_before_output(self):
        packet = self.cli("prepare", "--author", "fixture-author")
        other = self.cli("prepare", "--author", "fixture-author", source=self.root / "other")
        self.assertNotEqual(packet["blob_sha"], other["blob_sha"])
        self.run_phase("0" * 64, error="ENGINEERING_REVIEW_REQUIRED")
        self.critique(other)
        self.cli("seal", "--critique", self.review, error="STALE_CRITIQUE")
        self.critique(packet, findings=["unresolved fixture objection"])
        self.cli("seal", "--critique", self.review, error="BLOCKED_ENGINEERING_CRITIQUE")
        self.critique(packet)
        self.cli("seal", "--critique", self.review)
        self.run_phase("0" * 64, error="ENGINEERING_RECEIPT_MISMATCH")
        self.assertFalse(self.output.exists())

    def test_research_packets_and_overlapping_output_do_not_enter_engineering(self):
        for kind in ("synthetic", "fed-catalog"):
            source = self.root / kind
            packet = research.prepare(source, input_kind=kind)
            self.critique(packet)
            decision = research.finalize(source, packet["id"], json.loads(self.review.read_text()))
            self.run_phase(decision["record_hash"], source=source, error="ENGINEERING_PACKET_REQUIRED")
        self.assertFalse(self.output.exists())
        receipt = self.seal()
        self.cli("run", "--receipt", receipt, "--output", self.source / "shadow",
                 "--phase", "initial", error="ENGINEERING_OUTPUT_OVERLAP")
        self.assertFalse((self.source / "shadow").exists())

    def test_shadow_insert_failure_rolls_back_bound_intent(self):
        receipt = self.seal()
        database = self.output / receipt / "shadow.sqlite"
        store = Ledger(str(database))
        store.db.execute("""CREATE TRIGGER reject_decision BEFORE INSERT ON shadow_decisions
                            BEGIN SELECT RAISE(ABORT, 'fixture failure'); END""")
        store.close()
        self.run_phase(receipt, error="Shadow fixture ledger unavailable.")
        with closing(sqlite3.connect(database)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM intents").fetchone(), (0,))
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM shadow_decisions").fetchone(), (0,))
