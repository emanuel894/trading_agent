"""Invented-only deterministic controller acceptance. No real URL, clock, or network."""
import hashlib
import json
import unittest
from dataclasses import replace
from controller import Reply, Refusal, capture_once, reconcile_receipts

DATA=b"<html><p>INVENTED ONLY</p></html>"
DIGEST=hashlib.sha256(DATA).hexdigest()
CUT=100
HEADERS=(("Content-Type","text/html; charset=utf-8"),("Content-Encoding","identity"),("Content-Length",str(len(DATA))))

class Stream:
    def __init__(self, data, *, fail=False):
        self.data=data; self.at=0; self.calls=[]; self.fail=fail
    def read(self,n):
        self.calls.append(n)
        if self.fail: raise OSError("invented read failure")
        piece=self.data[self.at:self.at+n]; self.at+=len(piece); return piece

class Ticks:
    def __init__(self,*values):self.values=iter(values)
    def __call__(self):return next(self.values)

def invoke(data=DATA,headers=HEADERS,status=200,ticks=(10,20),role="producer",fail=False,max_bytes=128,route="fixture:fed-minutes"):
    reader=Stream(data,fail=fail); calls=[]
    def injected_once():
        calls.append(1); return Reply(route,status,headers,reader.read)
    try:
        result=capture_once(injected_once,role=role,cut_ns=CUT,upper_tick=Ticks(*ticks),max_bytes=max_bytes)
    except Refusal as exc:
        result=exc.code
    return result,calls,reader.calls

class Controls(unittest.TestCase):
    def test_complete_original_and_explicit_eof(self):
        r,c,reads=invoke()
        self.assertEqual((r.raw,r.sha256,r.length,r.receipt_upper_ns),(DATA,DIGEST,len(DATA),20))
        self.assertEqual(c,[1]); self.assertEqual(sum(reads[:-1]),len(DATA)); self.assertEqual(reads[-1],1)
    def test_redirect_refused_before_read(self):
        r,c,reads=invoke(status=302);self.assertEqual((r,c,reads),("HTTP_STATUS", [1], []))
    def test_no_retry_on_read_failure(self):
        r,c,reads=invoke(fail=True);self.assertEqual(r,"READ_FAILED"); self.assertEqual(len(c),1);self.assertEqual(len(reads),1)
    def test_wrong_route_refused(self):
        self.assertEqual(invoke(route="fixture:other")[0],"ROUTE")
    def test_short_body_refused(self):
        self.assertEqual(invoke(DATA[:-1])[0],"EARLY_EOF")
    def test_trailing_byte_refused(self):
        self.assertEqual(invoke(DATA+b"x")[0],"TRAILING_BYTES")
    def test_oversize_declared_refused_before_read(self):
        self.assertEqual(invoke(max_bytes=len(DATA)-1),("LENGTH_BOUND",[1],[]))
    def test_wrong_encoding_type_and_duplicate_headers(self):
        for headers,reason in [
            ((("Content-Type","text/html"),("Content-Encoding","gzip"),HEADERS[2]),"ENCODING"),
            ((("Content-Type","application/pdf"),HEADERS[1],HEADERS[2]),"CONTENT_TYPE"),
            (HEADERS+(("content-length",str(len(DATA))),),"DUPLICATE_HEADER"),
            (HEADERS[:-1],"LENGTH_BOUND")]:
            with self.subTest(reason=reason): self.assertEqual(invoke(headers=headers)[0],reason)
    def test_late_equal_or_backward_receipt(self):
        for end,why in [(CUT,"LATE"),(CUT+1,"LATE"),(9,"CLOCK_ORDER")]:
            with self.subTest(end=end):self.assertEqual(invoke(ticks=(10,end))[0],why)
    def test_missing_independent_receipts_and_same_process(self):
        a=invoke()[0]
        self.assertEqual(reconcile_receipts(a,None,None)["status"],"HOLD_MISSING_ROLES")
        b=invoke(role="observer")[0]
        c=invoke(role="recipient")[0]
        result=reconcile_receipts(a,b,c)
        self.assertEqual(result["status"],"STRUCTURAL_MATCH_ONLY")
        self.assertIsNone(result["independent"]);self.assertEqual(result["source_admission"],"NOT_GRANTED")
    def test_receipt_scope_hash_and_role_mismatch(self):
        a=invoke()[0]; b=invoke(role="observer")[0]; c=invoke(role="recipient")[0]
        for bad in (replace(b,sha256="0"*64),replace(b,role="producer"),replace(b,receipt_upper_ns=CUT),replace(b,raw=DATA+b"x"),replace(b,cut_ns=CUT+1)):
            with self.subTest(bad=bad):self.assertEqual(reconcile_receipts(a,bad,c)["status"],"HOLD_RECEIPT_MISMATCH")

    def test_matching_malformed_utf8_receipts_refused(self):
        a=invoke()[0]; b=invoke(role="observer")[0]; c=invoke(role="recipient")[0]
        malformed=b"\xff"
        digest=hashlib.sha256(malformed).hexdigest()
        forged=[replace(r,raw=malformed,length=len(malformed),sha256=digest) for r in (a,b,c)]
        self.assertEqual(reconcile_receipts(*forged)["status"],"HOLD_RECEIPT_MISMATCH")

if __name__=="__main__":unittest.main(verbosity=2)
