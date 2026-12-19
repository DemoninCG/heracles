#!/usr/bin/env python3
"""D31: observe unmodified search and retain sufficient statistics for all pairings."""
from concurrent.futures import ThreadPoolExecutor
import gzip
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

from cash_data import START, panel
from owner import HERE, HOME, OUT, PILOT, digest, edit, fixtures, load, save, verify

LOCK = PILOT/"lanes.md"
DATA = PILOT/"lanes"
SRC = OUT/"d03-ref"
SHAPE = (48,48,4,4)


def pins():
    return {f.name:digest(f) for f in (LOCK,Path(__file__),HERE/"lanes.h",HOME/"trials/probe.c",
            HERE/"cash_data.py",PILOT/"cash/panel.json",PILOT/"owner.json",PILOT/"edges/result.json")}


def design():
    lines = []
    for r in panel("design")[:128]:
        lines.append("!"+START)
        for i,m in enumerate(r["moves"]):
            if r["warm"] and i==len(r["moves"])-2:
                lines.append("? 10240 0")
            lines.append("+"+m)
        lines.append("?")
    assert lines.count("?")==128 and lines.count("? 10240 0")==64
    return dict(nodes=65536,lines=lines)


def compile_probes(dst,control):
    flags = load(SRC/"manifest.json")["flags"]
    eng = SRC/"heracles/engine"
    code = (HOME/"trials/probe.c").read_text()
    def build(name,text,opts):
        src,exe = dst/(name+".c"),dst/name
        src.write_text(text)
        subprocess.run(["gcc","-std=c99","-O3",*opts,*flags,"-I",dst,"-I",eng,src,"-o",exe],check=True)
        return exe
    if control:
        build("stock",code,[])
    shutil.copyfile(HERE/"lanes.h",dst/"lanes.h")
    code = edit(code,'#include "traffic.h"','#include "lanes.h"')
    code = edit(code,"    traffic_report();","    finish_lanes();")
    point = "        move_to_str(res.best_move, move);"
    return build("observe",edit(code,point,point+"\n        observe_report();"),
                 ["-mpopcnt","-DTRAFFIC_AUDIT"])


def run(exe,w):
    p = subprocess.run([exe,str(w["nodes"])],input=("\n".join(w["lines"])+"\n").encode(),
                       capture_output=True)
    if p.returncode:
        raise RuntimeError((p.returncode,p.stderr[-500:]))
    return p.stdout.decode().splitlines(),p.stderr


def collect(exe,which,w):
    trace,raw = run(exe,w)
    assert trace==w["host"]
    counters = np.frombuffer(raw,dtype="<u4")
    rows = counters[:len(trace)*7].reshape(-1,7)
    a = counters[rows.size:].reshape(SHAPE)
    assert not a[np.tril_indices(48,-1)].any()
    path = DATA/(which+".gz")
    with path.open("xb") as f:
        f.write(gzip.compress(a.tobytes(),mtime=0))
    return dict(sha=digest(path),rows=rows.tolist(),counts=sum(int(h.split()[-1]) for h in trace))


def fetch(which):
    d = load(DATA/("design.json" if which=="design" else "checks.json"))
    assert d["files"]==pins()
    rec = d["cases"][which]
    path = DATA/(which+".gz")
    assert rec["sha"]==digest(path)
    a = np.frombuffer(gzip.decompress(path.read_bytes()),dtype="<u4").reshape(SHAPE).astype(np.int64)
    rows = np.array(rec["rows"],dtype=np.int64)
    assert (rows[:,:4].sum(1)==rows[:,6]*48).all()
    total = rows.sum(0)
    if which=="design":
        assert len(rows)==len(d["host"])==192 and d["lines"]==design()["lines"]
        trace = d["host"]
    else:
        assert d["nomination"]==digest(DATA/"nomination.json")
        trace = fixtures()[which]["host"]
        old = load(PILOT/"owner.json")
        col = old["columns"].index("evals")
        assert np.array_equal(rows[:,6],np.array(old["rows"][which])[:,col])
        if which=="ordinary":
            assert total.tolist()==[31968829,28040869,36491248,19021566,584901,727713,2406719]
    assert len(trace)==len(rows) and sum(int(h.split()[-1]) for h in trace)==rec["counts"]
    lo,hi = np.triu_indices(48,1)
    assert not a[hi,lo].any()
    a[hi,lo] = a[lo,hi].transpose(0,2,1)
    assert np.array_equal(a,a.transpose(1,0,3,2)) and (a.sum((2,3))==2*total[6]).all()
    marginal = a[:,0].sum(2)
    assert (a.sum(3)==marginal[:,None,:]).all()
    assert np.array_equal(a[np.arange(48),np.arange(48)],marginal[:,:,None]*np.eye(4,dtype=int))
    # Reconstruct the deployed path counts without using packed signs.
    actual = np.zeros(6,dtype=np.int64)
    cells = a[::2,1::2].trace(axis1=0,axis2=1)
    for (l,h),n in np.ndenumerate(cells):
        r = h>=2 or (h==1 and l>0)
        p = l>=2 or (l==1 and r)
        actual[2*r+p] += n
        actual[4] += n*((h==1 and r)+(l==1 and p))
        actual[5] += n*((l==3)+(h==3))
    assert np.array_equal(actual,total[:6])
    return a


def measure(phase):
    t0 = time.monotonic()
    first = phase=="design"
    target = DATA/(phase+".json")
    if first:
        DATA.mkdir(exist_ok=False)
    else:
        assert (DATA/"nomination.json").exists() and not target.exists()
    verify("d03-ref","SprintAD")
    record = dict(files=pins())
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        exe = compile_probes(Path(tmp),first)
        record["observer"] = digest(exe)
        if first:
            w = design()
            stock = Path(tmp)/"stock"
            w["host"],errors = run(stock,w)
            assert not errors
            record.update(stock=digest(stock),**w)
            cases = dict(design=w)
        else:
            record.update(nomination=digest(DATA/"nomination.json"))
            cases = fixtures()
        with ThreadPoolExecutor(len(cases)) as pool:
            jobs = {k:pool.submit(collect,exe,k,w) for k,w in cases.items()}
            record["cases"] = {k:v.result() for k,v in jobs.items()}
    record["seconds"] = round(time.monotonic()-t0,3)
    record["charged"] = (2 if first else 1)*sum(r["counts"] for r in record["cases"].values())
    assert record["charged"]<=18100000 if first else record["charged"]==20695976
    save(target,record)
    for k in cases:
        print(k,int(fetch(k)[0,1].sum())//2,"evaluations")
    print(record["charged"],"counts",record["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in (["design"],["checks"]):
        raise SystemExit("lane_data.py {design|checks}")
    measure(sys.argv[1])
