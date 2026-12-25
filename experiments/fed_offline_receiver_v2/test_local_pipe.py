"""Independent literal expected statuses for actual invented pipe controls."""
import hashlib
import json
from local_pipe import DATA,run_local

EXPECTED={
 "complete":("STRUCTURAL_RECEIPT",True,len(DATA),1),
 "split":("STRUCTURAL_RECEIPT",True,len(DATA),1),
 "partial":("EARLY_EOF",True,len(DATA)-1,1),
 "trailing":("TRAILING_BYTES",False,len(DATA)+1,1),
 "delayed":("STRUCTURAL_RECEIPT",True,len(DATA),1),
 "stall":("LOCAL_DEADLINE",False,0,1),
 "stall_after_body":("LOCAL_DEADLINE",False,len(DATA),1),
 "oversize":("LENGTH_BOUND",False,0,1),
 "expired":("LATE",False,0,0),
}
results=[]
for mode,expected in EXPECTED.items():
    timeout_ns=0 if mode=="expired" else 400_000_000 if mode in ("stall","stall_after_body") else 2_000_000_000
    row=run_local("complete" if mode=="expired" else mode,timeout_ns=timeout_ns)
    row["case"]=mode
    print(json.dumps(row,sort_keys=True,separators=(",",":")),flush=True)
    actual=(row["status"],row["eof"],row["bytes"],row["opens"])
    assert actual==expected,(mode,actual,expected,row)
    assert row["authority"]=="NONE" and row["source_admission"]=="NOT_GRANTED" and row["independent"] is None
    assert row["child_stderr_hex"]==""
    if row["opens"]:
        assert row["producer_pid"]!=row["reader_pid"] and row["child_returncode"] is not None
    else:assert row["producer_pid"] is None
    if row["status"]=="STRUCTURAL_RECEIPT":
        assert row["receipt_sha256"]==hashlib.sha256(DATA).hexdigest() and row["receipt_before_local_cut"] is True
    else:assert row["receipt_sha256"] is None
    if mode in ("stall","stall_after_body"):
        assert row["timeout"] and row["elapsed_ns_including_cleanup"]<2_000_000_000
    results.append(row)
print(json.dumps({"status":"OFFLINE_PIPE_FIXTURE_ONLY","passed":len(results),"cases":results},sort_keys=True,separators=(",",":")))
