"""Exercise the real sealed #60 input, with synthetic critique test doubles."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from agent import research_workflow_offline as research
from agent.ledger import Ledger


class ResearchShadowGateTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.packet_root = self.root / "research"
        self.shadow = self.root / "shadow.sqlite"
        ledger = Ledger(str(self.shadow))
        ledger.close()
        self.original_shadow = self.shadow.read_bytes()

    def packet(self, kind="synthetic"):
        return research.prepare(self.packet_root, input_kind=kind)

    def critique(self, packet, **changes):
        return dict({
            "packet_sha256": packet["blob_sha"],
            "reviewer_id": "fixture-reviewer",
            "independent": True,
            "independence_basis": "Synthetic test double, no independent review performed.",
            "verdict": "ACCEPT_INTERPRETATION",
            "findings": [],
            "rationale": "Exercise the gate with a sealed fixture decision.",
        }, **changes)

    def invoke(self, packet_id, receipt_hash, reason):
        before = {p.relative_to(self.root): p.read_bytes()
                  for p in self.root.rglob("*") if p.is_file()}
        result = subprocess.run(
            [sys.executable, "-S", "-B", "-m", "agent.research_shadow_gate",
             "--root", str(self.packet_root), "--packet-id", packet_id,
             "--decision-record-hash", receipt_hash],
            cwd=self.root, capture_output=True, text=True,
            env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1])),
        )
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, "", f"STOPPED: {reason}\n"))
        self.assertEqual(self.shadow.read_bytes(), self.original_shadow)
        after = {p.relative_to(self.root): p.read_bytes()
                 for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(after, before)

    def test_rejected_hypothesis_stops_despite_accepting_critique(self):
        packet = self.packet()
        receipt = research.finalize(self.packet_root, packet["id"], self.critique(packet))
        self.invoke(packet["id"], receipt["record_hash"], "REJECT_READINESS_HYPOTHESIS")

    def test_fed_is_quarantined_despite_accepting_critique(self):
        packet = self.packet("fed-catalog")
        receipt = research.finalize(self.packet_root, packet["id"], self.critique(packet))
        self.invoke(packet["id"], receipt["record_hash"], "BLOCKED_SOURCE_QUARANTINE")

    def test_review_objection_stops(self):
        packet = self.packet()
        critique = self.critique(packet, verdict="REQUEST_CHANGES", findings=["Fixture objection"])
        receipt = research.finalize(self.packet_root, packet["id"], critique)
        self.invoke(packet["id"], receipt["record_hash"], "BLOCKED_CRITIQUE")

    def test_missing_or_stale_critique_cannot_create_handoff(self):
        packet = self.packet()
        self.invoke(packet["id"], "0" * 64, "SEALED_DECISION_REQUIRED")
        with self.assertRaisesRegex(research.AuditFailure, "STALE_CRITIQUE"):
            research.finalize(self.packet_root, packet["id"],
                              self.critique(packet, packet_sha256="0" * 64))
        self.invoke(packet["id"], "0" * 64, "SEALED_DECISION_REQUIRED")

    def test_receipt_hash_is_distinct_from_its_blob_hash(self):
        packet = self.packet()
        receipt = research.finalize(self.packet_root, packet["id"], self.critique(packet))
        self.invoke(packet["id"], receipt["blob_sha"], "DECISION_RECEIPT_MISMATCH")

    def test_wrong_packet_or_missing_run_stops(self):
        self.invoke("missing", "0" * 64, "RESEARCH_RUN_NOT_FOUND")
        packet = self.packet()
        receipt = research.finalize(self.packet_root, packet["id"], self.critique(packet))
        self.invoke("missing", receipt["record_hash"], "PACKET_MISMATCH")

    def test_corrupt_blob_stops(self):
        packet = self.packet()
        receipt = research.finalize(self.packet_root, packet["id"], self.critique(packet))
        (self.packet_root / "objects" / receipt["blob_sha"]).write_bytes(b"{}")
        self.invoke(packet["id"], receipt["record_hash"], "BLOB_HASH_MISMATCH")


    def test_sealed_substitute_positive_has_no_admission(self):
        fixture_result = {"sma_3": "1", "sma_5": "1", "rate_change_pp": "1"}
        with patch.object(research.integration, "decide", return_value=fixture_result):
            packet = self.packet()
        receipt = research.finalize(self.packet_root, packet["id"], self.critique(packet))
        store = research.EvidenceStore(self.packet_root)
        try:
            self.assertEqual(research.strict_json(store.raw(receipt))["status"],
                             "SYNTHETIC_HYPOTHESIS_SUPPORTED")
        finally:
            store.close()
        self.invoke(packet["id"], receipt["record_hash"], "NO_ADMISSIBLE_POSITIVE_FIXTURE")
