import sqlite3, tempfile, threading, unittest
from pathlib import Path
from toy_lease import FrozenIntent, ToyPermit, initialize, attempt_once

class Clock:
    def __init__(self,*values): self.values=iter(values)
    def __call__(self): return next(self.values)

def normal():return Clock((10,11),(12,13),(14,15),(16,17),(18,19))

class LeaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'claims.sqlite'
        initialize(self.path)
        self.intent=FrozenIntent.freeze('TOY-LEASE-1','INVENTED_NOTE','TOY-PAYLOAD-1',100)
        self.calls=[]
    def callback(self,intent):
        self.calls.append(intent.lease_id)
        with sqlite3.connect(str(self.path)) as db:
            self.assertEqual(db.execute('SELECT intent_sha256 FROM claims WHERE lease_id=?',(intent.lease_id,)).fetchone(),(intent.sha256,))
        return 'INVENTED_CONFIRMED'
    def attempt(self,permit=None,clock=None,callback=None,**kw):
        return attempt_once(self.path,self.intent,permit=permit if permit is not None else ToyPermit(self.intent),
                            clock=clock or normal(),callback=callback or self.callback,**kw)
    def count(self):
        with sqlite3.connect(str(self.path)) as db:return db.execute('SELECT count(*) FROM claims').fetchone()[0]
    def test_exact_first_durable_win_then_restart_duplicate(self):
        r=self.attempt()
        self.assertEqual(r['status'],'TOY_EFFECT_CONFIRMED')
        self.assertEqual(r['first_win'],True)
        self.assertEqual(self.calls,['TOY-LEASE-1'])
        d=self.attempt()
        self.assertEqual((d['status'],d['first_win']),('DUPLICATE_CONSUMED',False))
        self.assertEqual(self.count(),1);self.assertEqual(len(self.calls),1)
    def test_changed_frozen_intent_same_id_refused(self):
        self.attempt()
        different=FrozenIntent.freeze('TOY-LEASE-1','INVENTED_NOTE','TOY-PAYLOAD-2',100)
        r=attempt_once(self.path,different,permit=ToyPermit(different),clock=normal(),callback=self.callback)
        self.assertEqual(r['status'],'CONFLICT_CONSUMED')
        self.assertEqual(len(self.calls),1)
    def test_concurrent_duplicate_connections_one_callback(self):
        barrier=threading.Barrier(2);results=[];errors=[]
        def run():
            try:
                barrier.wait(timeout=3)
                results.append(self.attempt())
            except BaseException as e:errors.append(e)
        a=threading.Thread(target=run);b=threading.Thread(target=run);a.start();b.start();a.join(5);b.join(5)
        self.assertFalse(a.is_alive() or b.is_alive());self.assertEqual(errors,[])
        self.assertCountEqual([r['status'] for r in results],['TOY_EFFECT_CONFIRMED','DUPLICATE_CONSUMED'])
        self.assertEqual(len(self.calls),1);self.assertEqual(self.count(),1)
    def test_lost_commit_ack_consumes_without_callback(self):
        r=self.attempt(fault='LOST_COMMITTED_ACK')
        self.assertEqual((r['status'],r['first_win']),('CONSUMED_ACK_UNKNOWN',False))
        self.assertEqual(self.count(),1);self.assertEqual(self.calls,[])
        self.assertEqual(self.attempt()['status'],'DUPLICATE_CONSUMED')
    def test_unknown_callback_result_does_not_resend(self):
        def unknown(intent):self.calls.append(intent.lease_id);return None
        r=self.attempt(callback=unknown)
        self.assertEqual(r['status'],'CONSUMED_EFFECT_UNKNOWN')
        self.assertEqual(self.attempt()['status'],'DUPLICATE_CONSUMED')
        self.assertEqual(self.calls,['TOY-LEASE-1'])
    def test_callback_raises_after_effect_does_not_resend(self):
        def unknown(intent):self.calls.append(intent.lease_id);raise RuntimeError('invented')
        self.assertEqual(self.attempt(callback=unknown)['status'],'CONSUMED_EFFECT_UNKNOWN')
        self.assertEqual(self.attempt()['status'],'DUPLICATE_CONSUMED')
        self.assertEqual(len(self.calls),1)
    def test_expired_before_claim_burns_permit_without_row(self):
        p=ToyPermit(self.intent)
        self.assertEqual(self.attempt(p,Clock((99,100)))['status'],'PRECLAIM_TIME_REFUSED')
        self.assertEqual(self.count(),0);self.assertEqual(self.calls,[])
        self.assertEqual(self.attempt(p)['status'],'PERMIT_CONSUMED_OR_MISMATCH')
    def test_expired_inside_transaction_before_insert(self):
        p=ToyPermit(self.intent)
        self.assertEqual(self.attempt(p,Clock((10,11),(99,100)))['status'],'PRECLAIM_TIME_REFUSED')
        self.assertEqual(self.count(),0);self.assertEqual(self.calls,[])
        self.assertEqual(self.attempt(p)['status'],'PERMIT_CONSUMED_OR_MISMATCH')
    def test_postclaim_cutoff_refuses_and_keeps_consumed_row(self):
        r=self.attempt(clock=Clock((10,11),(12,13),(99,100)))
        self.assertEqual(r['status'],'CONSUMED_TIME_REFUSED')
        self.assertEqual(self.calls,[]);self.assertEqual(self.count(),1)
        self.assertEqual(self.attempt()['status'],'DUPLICATE_CONSUMED')
    def test_precallback_unknown_or_overlap_refuses_permanently(self):
        r=self.attempt(clock=Clock((10,11),(12,13),(14,15),(14,16)))
        self.assertEqual(r['status'],'CONSUMED_TIME_REFUSED')
        self.assertEqual(self.count(),1);self.assertEqual(self.calls,[])
        self.assertEqual(self.attempt()['status'],'DUPLICATE_CONSUMED')
    def test_earlier_uncertain_write_no_row_no_regrant(self):
        p=ToyPermit(self.intent)
        r=self.attempt(p,fault='UNCONFIRMED_PRECOMMIT')
        self.assertEqual(r['status'],'CLAIM_WRITE_UNCONFIRMED_PERMIT_CONSUMED')
        self.assertEqual(self.count(),0);self.assertEqual(self.calls,[])
        self.assertEqual(r['durable_consumption'],None)
        self.assertEqual(self.attempt(p)['status'],'PERMIT_CONSUMED_OR_MISMATCH')
        self.assertEqual(attempt_once(self.path,self.intent,permit=None,clock=normal(),callback=self.callback)['status'],'PERMIT_CONSUMED_OR_MISMATCH')
    def test_missing_independent_proof_and_scope(self):
        r=self.attempt(require_independent=True)
        self.assertEqual(r['status'],'HOLD_INDEPENDENT_PROOF_UNAVAILABLE')
        self.assertIsNone(r['independent_proof']);self.assertEqual(r['authority'],'NONE')
        self.assertEqual(self.count(),0);self.assertEqual(self.calls,[])
    def test_callback_finishes_at_cut_unknown_not_resend(self):
        r=self.attempt(clock=Clock((10,11),(12,13),(14,15),(16,17),(99,100)))
        self.assertEqual(r['status'],'CONSUMED_EFFECT_UNKNOWN')
        self.assertEqual(len(self.calls),1);self.assertEqual(self.attempt()['status'],'DUPLICATE_CONSUMED')
    def test_invalid_intent_and_mismatched_permit(self):
        with self.assertRaises(ValueError):FrozenIntent.freeze('not-toy','INVENTED_NOTE','TOY-PAYLOAD-1',100)
        other=FrozenIntent.freeze('TOY-OTHER','INVENTED_NOTE','TOY-PAYLOAD-1',100)
        self.assertEqual(self.attempt(ToyPermit(other))['status'],'PERMIT_CONSUMED_OR_MISMATCH')
        self.assertEqual(self.count(),0)
