"""Bounded local pipe exerciser, invented bytes only. Not HTTP or independent custody."""
from dataclasses import dataclass
from pathlib import Path
import os
import selectors
import subprocess
import sys
import time
from controller import Reply, Refusal, capture_once

DATA=b"<html><p>INVENTED ONLY</p></html>"
MODES=("complete","split","partial","trailing","delayed","stall","stall_after_body","oversize")
CHILD="""import os,sys,time
data=b"<html><p>INVENTED ONLY</p></html>"
mode=sys.argv[1]
if mode=="partial": os.write(1,data[:-1])
elif mode=="trailing": os.write(1,data+b"x")
elif mode=="split": os.write(1,data[:4]); time.sleep(.02); os.write(1,data[4:])
elif mode=="delayed": time.sleep(.04); os.write(1,data)
elif mode=="stall": time.sleep(5)
elif mode=="stall_after_body": os.write(1,data); time.sleep(5)
elif mode=="oversize": pass
else: os.write(1,data)
"""
class DeadlineExceeded(OSError):pass

class PipeReader:
    def __init__(self,fd,cut_ns):
        self.fd=fd
        self.cut_ns=cut_ns
        self.timeout=False
        self.calls=0
        self.bytes=0
        self.eof=False
        os.set_blocking(fd,False)
        self.selector=selectors.DefaultSelector()
        self.selector.register(fd,selectors.EVENT_READ)
    def _remaining(self):
        left=self.cut_ns-time.monotonic_ns()
        if left<=0:
            self.timeout=True
            raise DeadlineExceeded("local monotonic deadline")
        return left/1e9
    def read(self,n):
        self.calls+=1
        while True:
            wait=self._remaining()
            ready=self.selector.select(wait)
            if not ready:
                self._remaining()
                continue
            self._remaining()
            try:part=os.read(self.fd,n)
            except BlockingIOError:continue
            self._remaining()
            self.bytes+=len(part)
            if not part:self.eof=True
            return part
    def close(self):self.selector.close()

def run_local(mode,*,timeout_ns,max_bytes=128):
    if mode not in MODES or type(timeout_ns) is not int or timeout_ns<0:raise ValueError("INVENTED_SCOPE")
    born=time.monotonic_ns()
    cut=born+timeout_ns
    calls=0
    child=None
    reader=None
    result=None
    teardown=None
    stderr=b""
    receipt=None
    def open_once():
        nonlocal calls,child,reader
        calls+=1
        child=subprocess.Popen([sys.executable,"-I","-S","-B","-c",CHILD,mode],
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True)
        reader=PipeReader(child.stdout.fileno(),cut)
        length=len(DATA) if mode!="oversize" else max_bytes+1
        headers=(("Content-Type","text/html; charset=utf-8"),("Content-Encoding","identity"),("Content-Length",str(length)))
        return Reply("fixture:fed-minutes",200,headers,reader.read)
    try:
        receipt=capture_once(open_once,role="producer",cut_ns=cut,upper_tick=time.monotonic_ns,max_bytes=max_bytes)
        result="STRUCTURAL_RECEIPT"
    except Refusal as exc:
        result="LOCAL_DEADLINE" if reader is not None and reader.timeout else exc.code
    finally:
        if reader is not None:reader.close()
        if child is not None:
            child.stdout.close()
            try:child.wait(timeout=.25)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=1)
                teardown="KILLED_AFTER_BOUNDED_WAIT"
            else:teardown="EXITED"
            stderr=child.stderr.read(1025)
            child.stderr.close()
    return {"mode":mode,"status":result,"source_admission":"NOT_GRANTED","authority":"NONE",
            "independent":None,"clock":"LOCAL_MONOTONIC_ONLY","opens":calls,
            "reader_pid":os.getpid(),"producer_pid":child.pid if child is not None else None,
            "bytes":reader.bytes if reader is not None else 0,"eof":reader.eof if reader is not None else False,
            "reads":reader.calls if reader is not None else 0,"timeout":bool(reader and reader.timeout),
            "receipt_sha256":receipt.sha256 if receipt is not None else None,
            "receipt_length":receipt.length if receipt is not None else None,
            "receipt_before_local_cut":receipt.receipt_upper_ns<cut if receipt is not None else None,
            "child_returncode":child.returncode if child is not None else None,
            "child_stderr_hex":stderr.hex(),"teardown":teardown,
            "elapsed_ns_including_cleanup":time.monotonic_ns()-born}
