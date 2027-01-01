"""Bound a foreground or background experiment and all its descendants on Windows.

Usage: python -B research/limit.py 1 research/choice/games.py --run S16-qrandom25
Use slots 1, 2 and 3 for background jobs. Slot 0 is for short foreground checks
and shares a processor with slot 1. A second use of a busy slot fails immediately.
"""

import ctypes as ct
from ctypes import wintypes as wt
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
LOG=ROOT/"research/choice/build/slots"
SIZE=ct.c_size_t
IDLE=0x40


class Basic(ct.Structure):
    _fields_=[("per_process",ct.c_longlong),("per_job",ct.c_longlong),
              ("flags",wt.DWORD),("min_working_set",SIZE),("max_working_set",SIZE),
              ("active_limit",wt.DWORD),("affinity",SIZE),("priority",wt.DWORD),
              ("scheduling",wt.DWORD)]


class Limits(ct.Structure):
    _fields_=[("basic",Basic),("io_counters",ct.c_ulonglong*6),
              ("process_memory",SIZE),("job_memory",SIZE),("peak_process",SIZE),("peak_job",SIZE)]


def windows(slot):
    """An unnamed, non-inherited job handle is held only by this supervisor.
    On forced exit the kernel reaps its subprocesses, including engine workers.
    """
    k=ct.WinDLL("kernel32",use_last_error=True)
    def api(name,result,*args):
        f=getattr(k,name)
        f.argtypes=args
        f.restype=result
        return f
    def checked(result):
        if not result:raise ct.WinError(ct.get_last_error())
        return result
    current=api("GetCurrentProcess",wt.HANDLE)()
    get_affinity=api("GetProcessAffinityMask",wt.BOOL,wt.HANDLE,ct.POINTER(SIZE),ct.POINTER(SIZE))
    allowed,system=SIZE(),SIZE()
    checked(get_affinity(current,ct.byref(allowed),ct.byref(system)))
    cpus=[j for j in range(8*ct.sizeof(SIZE)) if allowed.value&(1<<j)]
    if len(cpus)<4:raise RuntimeError("Insufficient available CPUs for this workstation profile")
    index=(len(cpus)*max(slot,1))//4
    mask=1<<cpus[index]
    limits=Limits()
    limits.basic.flags=0x2000|0x10|0x20 # KILL_ON_JOB_CLOSE | AFFINITY | PRIORITY_CLASS
    limits.basic.affinity=mask
    limits.basic.priority=IDLE
    create=api("CreateJobObjectW",wt.HANDLE,wt.LPVOID,wt.LPCWSTR)
    set_limits=api("SetInformationJobObject",wt.BOOL,wt.HANDLE,ct.c_int,wt.LPVOID,wt.DWORD)
    assign=api("AssignProcessToJobObject",wt.BOOL,wt.HANDLE,wt.HANDLE)
    priority=api("GetPriorityClass",wt.DWORD,wt.HANDLE)
    job=checked(create(None,None))
    checked(set_limits(job,9,ct.byref(limits),ct.sizeof(limits)))
    checked(assign(job,current))
    checked(get_affinity(current,ct.byref(allowed),ct.byref(system)))
    if allowed.value!=mask or priority(current)!=IDLE:
        raise RuntimeError("Windows did not apply requested limits")
    return mask


def start(slot,cmd):
    if os.name!="nt":raise RuntimeError("This supervisor requires Windows job objects")
    import msvcrt
    LOG.mkdir(exist_ok=True,parents=True)
    lock=(LOG/f"slot{slot}.lock").open("a+b")
    if not lock.tell():
        lock.write(b"\0")
        lock.flush()
    lock.seek(0)
    try:
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:
        raise SystemExit(f"Slot {slot} is already occupied")
    mask=windows(slot)
    for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS",
                "BLIS_NUM_THREADS","VECLIB_MAXIMUM_THREADS"):
        os.environ[key]="1"
    # Check that a newly created process belongs to a limited job as well.
    probe="""import ctypes as c
k=c.WinDLL('kernel32')
h=c.c_void_p(-1)
a,b=c.c_size_t(),c.c_size_t()
assert k.GetProcessAffinityMask(h,c.byref(a),c.byref(b))
print(a.value,k.GetPriorityClass(h))"""
    state=subprocess.check_output([sys.executable,"-B","-c",probe],text=True)
    if list(map(int,state.split()))!=[mask,IDLE]:
        raise RuntimeError("Child process did not inherit limits")
    print(f"Slot {slot}, supervisor {os.getpid()}, inherited CPU mask {mask:#x}, idle priority",flush=True)
    if cmd==["--check"]:return
    sequences=[[]]
    for x in cmd:
        if x=="--then":sequences.append([])
        else:sequences[-1].append(x)
    for argv in sequences:
        if not argv or not argv[0].endswith(".py"):
            raise ValueError("Expected a research Python entry point")
        path=(ROOT/argv[0]).resolve(strict=True)
        if not path.is_relative_to(ROOT/"research") or path==Path(__file__).resolve():
            raise ValueError("Expected a script within research/")
    for argv in sequences:
        before=time.monotonic()
        entry=dict(slot=slot,cpu_mask=mask,pid=os.getpid(),command=argv,started=time.time())
        def log():
            with (LOG/f"slot{slot}.jsonl").open("a",encoding="utf8")as f:
                f.write(json.dumps(entry)+"\n")
        log()
        print("Running"," ".join(argv),flush=True)
        status=subprocess.run([sys.executable,"-B",*argv],cwd=ROOT).returncode
        entry.update(seconds=round(time.monotonic()-before,2),exit=status)
        log()
        if status:raise SystemExit(status)


if __name__=="__main__":
    if len(sys.argv)<3 or sys.argv[1]not in ("0","1","2","3"):
        raise SystemExit(__doc__)
    start(int(sys.argv[1]),sys.argv[2:])
