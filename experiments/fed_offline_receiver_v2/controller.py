"""Detached Fed-minutes response-shape fixture. No HTTP client, real URL, clock, SDK, or execution authority.

The caller injects one response and upper-bound ticks. The source boundary is a
synthetic stand-in, not a verified transport. A returned receipt is structural
only; no source admission, original-publication claim or independent receipt
is inferred. The response reader is expected to enforce its own read deadline;
this fixture cannot interrupt a blocking reader.
"""
from dataclasses import dataclass
import hashlib
import re
from typing import Callable

ROUTE="fixture:fed-minutes"
HARD_MAX=2*1024*1024
ROLES=("producer","observer","recipient")

class Refusal(Exception):
    def __init__(self,code):
        self.code=code
        super().__init__(code)

@dataclass(frozen=True)
class Reply:
    route:str
    status:int
    headers:tuple
    read:Callable[[int],bytes]

@dataclass(frozen=True)
class Receipt:
    role:str
    route:str
    cut_ns:int
    start_upper_ns:int
    receipt_upper_ns:int
    content_type:str
    encoding:str
    length:int
    sha256:str
    raw:bytes

def _tick(tick):
    try:value=tick()
    except Exception:raise Refusal("CLOCK_UNKNOWN") from None
    if type(value) is not int or value<0:raise Refusal("CLOCK_UNKNOWN")
    return value

def _headers(items):
    if type(items) is not tuple:raise Refusal("HEADERS")
    result={}
    for pair in items:
        if (type(pair) is not tuple or len(pair)!=2 or
            not all(type(v) is str for v in pair)):raise Refusal("HEADERS")
        key,value=pair
        if not re.fullmatch(r"[A-Za-z0-9-]+",key) or not value.isascii() or "\r" in value or "\n" in value:raise Refusal("HEADERS")
        key=key.lower()
        if key in result:raise Refusal("DUPLICATE_HEADER")
        result[key]=value.strip()
    return result

def capture_once(injected_once,*,role,cut_ns,upper_tick,max_bytes):
    if role not in ROLES or type(cut_ns) is not int or cut_ns<=0 or type(max_bytes) is not int or not 0<max_bytes<=HARD_MAX:raise Refusal("CONFIG")
    start=_tick(upper_tick)
    if start>=cut_ns:raise Refusal("LATE")
    try:reply=injected_once()
    except Exception:raise Refusal("OPEN_FAILED") from None
    if type(reply) is not Reply or reply.route!=ROUTE:raise Refusal("ROUTE")
    if type(reply.status) is not int or reply.status!=200:raise Refusal("HTTP_STATUS")
    h=_headers(reply.headers)
    content_type=h.get("content-type","").lower()
    if content_type not in ("text/html","text/html; charset=utf-8"):raise Refusal("CONTENT_TYPE")
    encoding=h.get("content-encoding","").lower()
    if encoding!="identity":raise Refusal("ENCODING")
    if "transfer-encoding" in h:raise Refusal("TRANSFER_ENCODING")
    length=h.get("content-length","")
    if not re.fullmatch(r"[1-9][0-9]{0,6}",length) or int(length)>max_bytes:raise Refusal("LENGTH_BOUND")
    length=int(length)
    received=bytearray()
    while len(received)<length:
        want=min(65536,length-len(received))
        try:part=reply.read(want)
        except Exception:raise Refusal("READ_FAILED") from None
        if type(part) is not bytes or len(part)>want:raise Refusal("READ_CONTRACT")
        if not part:raise Refusal("EARLY_EOF")
        received.extend(part)
    try:eof=reply.read(1)
    except Exception:raise Refusal("READ_FAILED") from None
    if type(eof) is not bytes:raise Refusal("READ_CONTRACT")
    if eof:raise Refusal("TRAILING_BYTES")
    finish=_tick(upper_tick)
    if finish<start:raise Refusal("CLOCK_ORDER")
    if finish>=cut_ns:raise Refusal("LATE")
    raw=bytes(received)
    try:raw.decode("utf-8",errors="strict")
    except UnicodeDecodeError:raise Refusal("UTF8") from None
    return Receipt(role,ROUTE,cut_ns,start,finish,content_type,encoding,length,hashlib.sha256(raw).hexdigest(),raw)

def _valid(r,role):
    if not (type(r) is Receipt and r.role==role and r.route==ROUTE and
      type(r.cut_ns) is int and type(r.start_upper_ns) is int and type(r.receipt_upper_ns) is int and
      0<=r.start_upper_ns<=r.receipt_upper_ns<r.cut_ns and
      r.content_type in ("text/html","text/html; charset=utf-8") and r.encoding=="identity" and
      type(r.raw) is bytes and type(r.length) is int and 0<r.length<=HARD_MAX and
      r.length==len(r.raw) and r.sha256==hashlib.sha256(r.raw).hexdigest()):return False
    try:r.raw.decode("utf-8",errors="strict")
    except UnicodeDecodeError:return False
    return True

def reconcile_receipts(producer,observer,recipient):
    def result(status):return {"status":status,"independent":None,"source_admission":"NOT_GRANTED","authority":"NONE"}
    if any(r is None for r in (producer,observer,recipient)):return result("HOLD_MISSING_ROLES")
    roles=(producer,observer,recipient)
    if not all(_valid(r,role) for r,role in zip(roles,ROLES)):return result("HOLD_RECEIPT_MISMATCH")
    if not all((r.route,r.cut_ns,r.content_type,r.encoding,r.length,r.sha256,r.raw)==
        (producer.route,producer.cut_ns,producer.content_type,producer.encoding,producer.length,producer.sha256,producer.raw)
        for r in roles):return result("HOLD_RECEIPT_MISMATCH")
    return result("STRUCTURAL_MATCH_ONLY")
