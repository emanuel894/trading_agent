"""Product entry-point smoke tests for the fixed, non-executable DEMO fixture."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
BOOT = r"""
import runpy,sys
def audit(event,args):
    if event.startswith("socket.") or event.startswith("subprocess.") or event == "os.system":
        raise RuntimeError("EXTERNAL_EFFECT_FORBIDDEN")
    if event == "import" and args and args[0].split(".")[0] == "alpaca":
        raise RuntimeError("PROVIDER_IMPORT_FORBIDDEN")
sys.addaudithook(audit)
sys.path.insert(0,sys.argv.pop(1))
runpy.run_module("agent",run_name="__main__")
"""


class PaperLifecycleFixtureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="test-fixture-", dir=ROOT)
        self.output = Path(self.tmp.name) / "fresh"

    def tearDown(self):
        self.tmp.cleanup()

    def invoke(self, phase, success=True):
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", BOOT, str(ROOT),
             "paper-lifecycle-fixture", "--output", str(self.output), "--phase", phase],
            capture_output=True, text=True, timeout=10,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["mode"], "SYNTHETIC_FIXTURE_ONLY")
            self.assertEqual(report["authority"], "NONE")
            self.assertFalse(report["executable"])
            return report
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("STOPPED:", result.stderr)
        return result

    def persisted(self):
        db = sqlite3.connect((self.output / "fixture.sqlite").as_uri() + "?mode=ro", uri=True)
        try:
            return tuple(db.iterdump())
        finally:
            db.close()

    def test_fixed_five_phase_entrypoint_and_inventory_cash_finality(self):
        phases = ("initial", "buy-fills", "buy-terminal", "sell-fills", "flat-unresolved")
        reports = [self.invoke(p) for p in phases]
        self.assertEqual(len({r["pid"] for r in reports}), 5)
        projections = [(r["state"]["cash"], r["state"]["shares"],
                        r["state"]["cash_reserved"], r["state"]["shares_reserved"],
                        r["state"]["fees"], r["state"]["hold"]) for r in reports]
        self.assertEqual(projections, [
            (1000, 0, 202, 0, 0, True),
            (798, 2, 0, 0, 2, True),
            (798, 2, 0, 0, 2, False),
            (1000, 0, 0, 0, 4, True),
            (1000, 0, 0, 0, 4, True),
        ])
        buy_partial = reports[1]["checkpoints"][0]["state"]
        self.assertEqual((buy_partial["cash"],buy_partial["shares"],buy_partial["cash_reserved"],
                          buy_partial["fees"],buy_partial["gross_buy"]), (899,1,101,1,100))
        sell_partial = reports[3]["checkpoints"][2]["state"]
        self.assertEqual((sell_partial["cash"],sell_partial["shares"],sell_partial["shares_reserved"],
                          sell_partial["fees"],sell_partial["gross_sell"],sell_partial["net_realized"]),
                         (899,1,1,3,102,0))
        self.assertEqual(reports[0]["state"]["buy_ack"], "MISSING")
        self.assertFalse(reports[1]["state"]["buy_terminal"])
        self.assertFalse(reports[1]["state"]["sellable_observed"])
        self.assertTrue(reports[2]["state"]["buy_terminal"])
        self.assertTrue(reports[2]["state"]["sellable_observed"])
        self.assertEqual(reports[3]["state"]["sell_ack"], "OBSERVED_SYNTHETIC")
        self.assertFalse(reports[-1]["state"]["sell_terminal"])
        self.assertEqual(reports[-1]["state"]["net_realized"], 0)
        self.assertEqual(reports[-1]["state"]["effects"], 4)
        probes = {p["reason"]:p for r in reports for p in r["refusals"]}
        self.assertEqual(set(probes), {"duplicate_event_id", "changed_event_id",
                                      "sellable_observation_required", "terminal_attempt_mismatch"})
        self.assertTrue(all(p["before_sha256"] == p["after_sha256"] for p in probes.values()))
        db = sqlite3.connect((self.output / "fixture.sqlite").as_uri() + "?mode=ro", uri=True)
        try:
            self.assertEqual(db.execute("SELECT status FROM intents").fetchall(), [("SHADOW_ONLY",)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM fixture_phases").fetchone()[0],5)
        finally:
            db.close()

    def test_duplicate_phase_and_out_of_sequence_preserve_database(self):
        self.invoke("initial")
        before = self.persisted()
        self.invoke("initial", False)
        self.invoke("sell-fills", False)
        self.assertEqual(self.persisted(), before)
        self.invoke("buy-fills")
        after = self.persisted()
        self.invoke("buy-fills", False)
        self.assertEqual(self.persisted(), after)

    def test_restart_refuses_without_initial_directory(self):
        self.invoke("buy-fills", False)
        self.assertFalse(self.output.exists())

    def test_sidecar_symlink_refused_before_store_open(self):
        self.invoke("initial")
        sentinel = Path(self.tmp.name) / "not-a-database"
        sentinel.write_bytes(b"synthetic sentinel")
        sidecar = Path(str(self.output / "fixture.sqlite") + "-journal")
        try:
            sidecar.symlink_to(sentinel)
        except OSError:
            self.skipTest("symlink creation unsupported in this runner")
        failure = self.invoke("buy-fills", False)
        self.assertIn("fixture_sidecar_symlink_refused", failure.stderr)
        self.assertEqual(sentinel.read_bytes(), b"synthetic sentinel")
        self.assertTrue(sidecar.is_symlink())

    def test_tampered_history_rejected_without_advancing(self):
        self.invoke("initial")
        db = sqlite3.connect(self.output/"fixture.sqlite")
        try:
            with db:
                db.execute("UPDATE fixture_events SET payload='{}' WHERE event_id='DEMO_BUY_BEGIN'")
        finally:
            db.close()
        before = self.persisted()
        self.invoke("buy-fills", False)
        self.assertEqual(self.persisted(), before)


if __name__ == "__main__":
    unittest.main()
