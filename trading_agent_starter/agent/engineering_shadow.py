"""Fixed engineering-only prepare, review and shadow replay."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import re
import sqlite3
import sys
from uuid import uuid4

from . import offline_shadow as shadow
from .audit_store import AuditFailure, EvidenceStore, canonical, digest, strict_json
from .research_shadow_gate import ReadOnlyStore
from .research_workflow_offline import _validate_critique


PURPOSE = "engineering-shadow-fixture-v1"
KINDS = ("engineering_packet", "engineering_critique", "engineering_receipt")


def packet_bytes(author, challenge):
    if not isinstance(author, str) or not author.strip():
        raise AuditFailure("ENGINEERING_AUTHOR_REQUIRED")
    if not isinstance(challenge, str) or not re.fullmatch(r"[0-9a-f]{32}", challenge):
        raise AuditFailure("ENGINEERING_CHALLENGE_INVALID")
    names = ("engineering_shadow", "offline_shadow", "risk", "ledger", "audit_store",
             "research_workflow_offline", "research_shadow_gate")
    directory = Path(__file__).parent
    return canonical({
        "purpose": PURPOSE, "synthetic": True, "author_id": author, "challenge": challenge,
        "authority": "NONE", "source_admission": "NOT_GRANTED", "predictive_research": "NOT_RUN",
        "cases": {name: asdict(intent) for name, intent in shadow.FIXTURES.items()},
        "snapshot": asdict(shadow.SNAPSHOT), "limits": asdict(shadow.LIMITS),
        "code_sha256": {name: digest((directory / f"{name}.py").read_bytes()) for name in names},
    })


def prepare(root, author):
    raw = packet_bytes(author, uuid4().hex)
    root.mkdir(parents=True, exist_ok=False)
    store = EvidenceStore(root)
    try:
        return store.append(KINDS[0], PURPOSE, {}, raw)
    finally:
        store.close()


def read_packet(store):
    store.verify()
    records = store.records()
    if not records or (records[0]["kind"], records[0]["source_key"]) != (KINDS[0], PURPOSE):
        raise AuditFailure("ENGINEERING_PACKET_REQUIRED")
    record = records[0]
    raw = store.raw(record)
    packet = strict_json(raw)
    if raw != packet_bytes(packet["author_id"], packet["challenge"]):
        raise AuditFailure("ENGINEERING_FIXTURE_MISMATCH")
    return records, packet


def require_acceptance(packet, packet_record, critique):
    _validate_critique(critique, packet, packet_record["blob_sha"])
    if critique["verdict"] != "ACCEPT_INTERPRETATION" or critique["findings"]:
        raise AuditFailure("BLOCKED_ENGINEERING_CRITIQUE")


def receipt_bytes(packet, review):
    return canonical({"purpose": PURPOSE, "authority": "NONE",
                      "packet_record_hash": packet["record_hash"],
                      "critique_record_hash": review["record_hash"]})


def seal(root, critique):
    reader = ReadOnlyStore(root)
    try:
        read_packet(reader)
    finally:
        reader.close()
    store = EvidenceStore(root)
    try:
        with store.transaction():
            records, packet = read_packet(store)
            if len(records) != 1:
                raise AuditFailure("ENGINEERING_PACKET_ALREADY_REVIEWED")
            require_acceptance(packet, records[0], critique)
            review = store.append_in_transaction(KINDS[1], PURPOSE, {}, canonical(critique))
            return store.append_in_transaction(KINDS[2], PURPOSE, {}, receipt_bytes(records[0], review))
    finally:
        store.close()


def run(root, receipt_hash, output, phase):
    store = ReadOnlyStore(root)
    try:
        store.db.execute("BEGIN")
        records, packet = read_packet(store)
        if [(row["kind"], row["source_key"]) for row in records] != [(kind, PURPOSE) for kind in KINDS]:
            raise AuditFailure("ENGINEERING_REVIEW_REQUIRED")
        prepared, review, receipt = records
        if receipt["record_hash"] != receipt_hash or store.raw(receipt) != receipt_bytes(prepared, review):
            raise AuditFailure("ENGINEERING_RECEIPT_MISMATCH")
        require_acceptance(packet, prepared, strict_json(store.raw(review)))
    finally:
        store.close()

    root, output = root.resolve(), output.resolve()
    target = output / receipt_hash
    if (output.is_relative_to(root) or root.is_relative_to(output)
            or target.is_symlink() or (target / "shadow.sqlite").is_symlink()):
        raise AuditFailure("ENGINEERING_OUTPUT_OVERLAP")
    return shadow.run_fixture(target, phase, engineering_receipt=receipt_hash)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare").add_argument("--author", required=True)
    commands.add_parser("seal").add_argument("--critique", required=True, type=Path)
    execute = commands.add_parser("run")
    execute.add_argument("--receipt", required=True)
    execute.add_argument("--output", required=True, type=Path)
    execute.add_argument("--phase", required=True, choices=("initial", "restart"))
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            result = prepare(args.root, args.author)
        elif args.command == "seal":
            with args.critique.open("rb") as handle:
                raw = handle.read(16_385)
            if len(raw) > 16_384:
                raise AuditFailure("CRITIQUE_TOO_LARGE")
            result = seal(args.root, strict_json(raw))
        else:
            result = run(args.root, args.receipt, args.output, args.phase)
        print(json.dumps(result, allow_nan=False))
        return 0
    except (AuditFailure, ValueError, RuntimeError) as error:
        reason = str(error)
    except (KeyError, TypeError, OSError, sqlite3.Error):
        reason = "ENGINEERING_STORE_UNAVAILABLE"
    print(f"STOPPED: {reason}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
