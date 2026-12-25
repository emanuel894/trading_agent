"""Read-only handoff diagnostic for the fixed #60 research fixtures."""

import argparse
from pathlib import Path
import sqlite3
import sys

from . import research_workflow_offline as research
from .audit_store import AuditFailure, EvidenceStore, strict_json


class ReadOnlyStore(EvidenceStore):
    """Reuse the chain verifier without initializing or migrating a store."""

    def __init__(self, root):
        self.objects = root / "objects"
        database = (root / "evidence.sqlite").resolve()
        if not database.is_file():
            raise AuditFailure("RESEARCH_RUN_NOT_FOUND")
        self.db = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
        self.db.row_factory = sqlite3.Row


def stop_reason(root, packet_id, decision_record_hash):
    store = ReadOnlyStore(root)
    try:
        store.db.execute("BEGIN")
        store.verify()
        packets = store.records("research_packet")
        if len(packets) != 1 or packets[0]["id"] != packet_id:
            raise AuditFailure("PACKET_MISMATCH")
        packet_record = packets[0]
        decisions = store.records("research_decision", packet_id)
        if len(decisions) != 1:
            raise AuditFailure("SEALED_DECISION_REQUIRED")
        receipt = decisions[0]
        if receipt["record_hash"] != decision_record_hash:
            raise AuditFailure("DECISION_RECEIPT_MISMATCH")

        packet = strict_json(store.raw(packet_record))
        if packet["code_sha256"] != research._code_bindings():
            raise AuditFailure("IMPLEMENTATION_CHANGED_SINCE_PACKET")
        decision = strict_json(store.raw(receipt))
        review = store.get(receipt["metadata"]["critique_record_id"])
        if (
            receipt["metadata"]["packet_record_id"] != packet_id
            or decision["packet_sha256"] != packet_record["blob_sha"]
            or review["kind"] != "research_critique"
            or review["source_key"] != packet_id
            or review["metadata"]["packet_record_id"] != packet_id
            or decision["critique_sha256"] != review["blob_sha"]
            or decision["scope"] != packet["scope"]
            or decision["measurement"] != packet["measurement"]
        ):
            raise AuditFailure("HANDOFF_BINDING_MISMATCH")
        critique = strict_json(store.raw(review))
        research._validate_critique(critique, packet, packet_record["blob_sha"])

        if packet["input_kind"] == "fed-catalog" or packet["scope"] == "CATALOG_ONLY":
            return "BLOCKED_SOURCE_QUARANTINE"
        if packet["input_kind"] != "synthetic" or packet["scope"] != "SYNTHETIC_READINESS_ONLY":
            return "INADMISSIBLE_RESEARCH_SCOPE"
        if critique["verdict"] != "ACCEPT_INTERPRETATION" or critique["findings"]:
            return "BLOCKED_CRITIQUE"
        if decision["status"] == "REJECT_READINESS_HYPOTHESIS":
            return "REJECT_READINESS_HYPOTHESIS"
        # There is no approved positive packet at this exact revision. A sealed
        # hash and reviewer attestation cannot admit a substitute fixture.
        return "NO_ADMISSIBLE_POSITIVE_FIXTURE"
    finally:
        store.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--packet-id", required=True)
    parser.add_argument("--decision-record-hash", required=True)
    args = parser.parse_args()
    try:
        reason = stop_reason(args.root, args.packet_id, args.decision_record_hash)
    except AuditFailure as error:
        reason = str(error)
    except (KeyError, OSError, TypeError, ValueError, sqlite3.Error):
        reason = "INVALID_RESEARCH_RUN"
    print(f"STOPPED: {reason}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
