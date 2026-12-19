#!/usr/bin/env python3
"""D34. Fork intermediate searches; match *every* original D33 event by digest."""
import gzip
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import numpy as np
import scout_data as stock
from scout_data import HALVES, HERE, HOME, OUT, PILOT, SOURCE, digest, edit, load, save, verify

LOCK = PILOT/"rungs.md"
DATA = PILOT/"rungs"
OUTCOMES = ["rung","paid","retry","extra","stop"]


def inputs(half):
    paths = [LOCK,Path(__file__),HERE/"rungs.h",HERE/"scout_data.py",HERE/"scouts.h",
             stock.DATA/"result.json",stock.DATA/(half+".json")]
    if half=="transfer":
        paths.append(DATA/"seal.json")
    return {p.name:digest(p) for p in paths}


def instrument(tmp,base):
    exe,sources = stock.instrument(tmp)
    assert sources==base["sources"]
    eng = tmp/"engine"
    search = eng/"search.c"
    code = edit(search.read_text(),'#include "scouts.h"','#include "scouts.h"\n#include "rungs.h"')
    mark = "                        if (R > 0 && sc > alpha && !g_ctx.stopped) {"
    code = edit(code,mark,mark+"""
                            if (offer.before && R>=2) buy(b,ply,depth,R,alpha,m);""")
    search.write_text(code)
    probe = tmp/"probe.c"
    main = edit(probe.read_text(),"    board_init_tables();",
                '    ledger = fopen(argv[2],"wx");\n    assert(ledger);\n    board_init_tables();')
    main = edit(main,"        search_go(&b, &lim, &res);",
                "        search_go(&b, &lim, &res);\n        invoice(&res);")
    probe.write_text(edit(main,"    tt_free();","    assert(fclose(ledger)==0);\n    tt_free();"))
    flags = load(SOURCE/"manifest.json")["flags"]
    subprocess.run(["gcc","-std=c99","-Wall","-Wextra","-O3",*flags,"-I",eng,"-I",HERE,probe,
                    "-o",exe],check=True)
    return exe,dict(search=digest(search),probe=digest(probe))


def original(half):
    h = hashlib.sha256()
    with gzip.open(stock.DATA/(half+".gz"),"rb") as f:
        while block := f.read(1048576):
            h.update(block)
    return h.hexdigest()


def run(half):
    if half=="design":
        DATA.mkdir(exist_ok=False)
    else:
        from rung_score import audit
        audit()
    verify(SOURCE.name,"SprintAD")
    log = DATA/(half+".gz")
    assert not log.exists()
    base = load(stock.DATA/(half+".json"))
    assert base["inputs"]==stock.inputs(half) and base["events"]==digest(stock.DATA/(half+".gz"))
    cmd = []
    for r in stock.prior.panel(half)[128:]:
        cmd.append("!"+stock.prior.START)
        for i,m in enumerate(r["moves"]):
            if r["warm"] and i==len(r["moves"])-2:
                cmd.append("? 10240 0")
            cmd.append("+"+m)
        cmd.append("?")
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(dir=OUT) as work:
        tmp = Path(work)
        exe,sources = instrument(tmp,base)
        ledger,trace = tmp/"forks",tmp/"original"
        with trace.open("xb") as f:
            p = subprocess.run([exe,str(stock.prior.STOP),ledger],text=True,stdout=subprocess.PIPE,
                               stderr=f,input="\n".join(cmd)+"\n")
        elapsed = time.monotonic()-t0
        if p.returncode:
            with trace.open("rb") as f:
                f.seek(max(trace.stat().st_size-800,0))
                print(f.read())
            p.check_returncode()
        with log.open("xb") as f:
            f.write(gzip.compress(ledger.read_bytes(),mtime=0))
        rec = dict(inputs=inputs(half),exe=digest(exe),sources=sources,fields=OUTCOMES,
                   events=digest(log),trace=digest(trace),lines=p.stdout.splitlines(),
                   seconds=round(elapsed,3))
        save(DATA/(half+".json"),rec)


def parse(log):
    events = []
    with gzip.open(log,"rt") as f:
        for line in f:
            if line.startswith("R "):
                _,n,bill = line.split()
                assert len(events)==int(n)
                yield events,int(bill)
                events = []
            else:
                events.append(list(map(int,line.split())))
    assert not events


def read(half):
    rec = load(DATA/(half+".json"))
    assert rec["inputs"]==inputs(half) and rec["fields"]==OUTCOMES
    if half=="transfer":
        assert rec["sources"]==load(DATA/"design.json")["sources"]
    base = load(stock.DATA/(half+".json"))
    assert rec["lines"]==base["lines"] and rec["trace"]==original(half)
    log = DATA/(half+".gz")
    assert rec["events"]==digest(log)
    stream = parse(log)
    rows,bill = [],0
    for root in stock.read(half):
        x = root.pop("x")
        active = np.flatnonzero((x["reduction"]>=2)&(x["mid"]<x["end"]))
        order = active[x["mid"][active].argsort()]
        row = {k:v[order] for k,v in x.items()}
        assert np.all(np.diff(row["mid"])>0)
        if root["warm"]:
            blank,n = next(stream)
            bill += root["warm"]
            assert n==bill and not blank
        events,total = next(stream)
        bill += root["work"]
        assert len(events)==len(order)
        a,b = [],[]
        extra = checks = control = 0
        for j,e in enumerate(events):
            mid,ply,d,r,alpha,m = e[:6]
            assert e[:6]==[row[k][j] for k in ("mid","ply","depth","reduction","alpha","move")]
            assert 4<=d<=7 and 2<=r<=d-2
            cap = min(76800,mid//64*64+8192)-mid
            pos = 6
            for _ in range(1+(r>2)):
                _,n,_,w,s = e[pos:pos+5]
                assert n>0 and 0<=w<=cap-n and s==(0 if n+w<cap else 1 if n==cap else 2)
                assert (s==1)==(w==0)
                extra += n+w
                pos += 5
            a.append(e[6:11])
            b.append(e[pos-5:pos])
            if j%97==0:
                _,zero,sc,n,s = e[pos:pos+5]
                assert not zero and mid+n==row["end"][j] and sc==row["final"][j] and s==2*row["stop"][j]
                checks += 1
                control += n
                pos += 5
            assert pos==len(e)
        bill += extra+control
        assert bill==total<=50000000
        def fields(vals):
            return dict(zip(OUTCOMES,np.array(vals,dtype=np.int32).reshape(-1,5).T,strict=True))
        rows.append(dict(**root,x=row,A=fields(a),B=fields(b),checks=checks,control=control,
                         extra=extra,paths=len(events)+int((row["reduction"]>2).sum())))
    assert next(stream,None) is None
    return rows


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["design"],["transfer"]):
        raise SystemExit("use rung_data.py [design | transfer] with assertions")
    if len(sys.argv)==2:
        run(sys.argv[1])
    for half in sys.argv[1:] or HALVES:
        rows = read(half)
        print(half,len(rows),"roots",sum(len(r["x"]["move"]) for r in rows),"retries",
              {k:sum(r[k] for r in rows) for k in ("work","warm","extra","control","checks","paths")})
