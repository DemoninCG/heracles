"""R03 post hoc. New searches, no new training; tie each comparison to R01 and R02."""
import json
import multiprocessing as mp
import subprocess as sp
import sys

import numpy as np

from lab import DATA, HERE, WORK, X, compile_c, digest, edit, histories, load, save
from price import read
from replay import BIN, UNIQUE, expr, function
from signals import GRID

RAW = UNIQUE["raw"]


def build():
    assert RAW["features"]==["q24","q80","q5"]
    # Generate an observer from the original locked emitter. Regenerate
    # the host-only new-write tap in a separate translation unit.
    src=X/"heracles/engine"
    ev=edit((src/"eval.c").read_text(),"sc = nnue_eval_board(b);",
            "sc = nnue_eval_board(b); if (b->phase > 6) sc = intercept(b,sc);")
    (WORK/"watch_eval.c").write_text(ev)
    code=(HERE/"trace.c").read_text()
    code=code[:code.index("static void describe")] + code[code.index("/* This driver"):]
    code=code[:code.index("static void site")] + (HERE/"persist.h").read_text() + code[code.index("int main(void)"):]
    code=edit(code,'#include "teval.c"','#include "watch_eval.c"')
    code=edit(code,'#include "ttable.c"','#include "tt.c"')
    code=edit(code,'#include "tsearch.c"','#include "search.c"')
    code=edit(code,"else if (line[0]=='*') probe();","else if (line[0]=='*') probe(line+1);")
    impl=BIN+function("model",RAW)
    f=[expr(k) for k in RAW["features"]]
    impl+="\nstatic int addr(const Board *b, const NnueAcc *a) {return "+f"64*{f[0]}+8*{f[1]}+{f[2]};"+"}\n"
    impl+="static int codebook[]={"+",".join(map(str,RAW["inner"]))+"};"
    path=WORK/"watch.c"
    path.write_text(edit(code,"/* PROGRAMS */",impl))
    return compile_c("watch",path,src,["-Wno-unused-function","-Wno-unused-variable","-Wno-unused-parameter"])


def request(r):
    if len(r)==7:
        return ""
    q=bytes.fromhex(r[11])
    a,b,c=[min(7,q[i]//8) for i in (24,80,5)]
    cell=64*a+8*b+c
    k=RAW["outer"][RAW["inner"][8*a+b]*8+c]
    return f"* {r[7][9]} {r[7][10]} {cell} {GRID[k]} {abs(r[7][0])}\n"


def task(text):
    return list(map(json.loads,sp.check_output([WORK/"watch"],input=text,text=True).splitlines()))


def run():
    exe=build()
    rows=read("check")
    stream=iter(rows)
    jobs=[]
    for cmds,group in histories("check"):
        parts=cmds.split("*\n")
        text=parts[0]
        for prefix,tail in zip(group,parts[1:],strict=True):
            r=next(stream)
            assert prefix==r[:4]
            text+=request(r)+tail
        jobs.append(text)
    assert next(stream,None) is None
    with mp.Pool(6) as pool:
        a=[v for batch in pool.map(task,jobs,chunksize=3) for v in batch]
    out=DATA/"persist.json.gz"
    save(out,dict(files={p.name:digest(p) for p in (exe,HERE/"R03.md",HERE/"persist.h",HERE/"persist.py",
             DATA/"models.json",DATA/"check.json.gz",DATA/"check-all.json.gz")},arms=["base","first","cell","code","all"],rows=a))


def analyze():
    rows=read("check")
    allsite=load(DATA/"check-all.json.gz")
    x=load(DATA/"persist.json.gz")
    bytag=[(r,v[1+allsite["arms"].index("raw")]) for r,v in zip(rows,allsite["rows"],strict=True) if len(r)>7]
    turns=[]
    for (r,y),out in zip(bytag,x["rows"],strict=True):
        assert out[0][0]==r[4] and out[-1][0]==y
        base=r[4][0]
        k=int(np.where(GRID==int(request(r).split()[4]))[0][0])
        pred=r[12][k]
        assert out[0][1]>=1
        if out[0][1]==1:
            assert out[1][0]==pred
        turns.append([[v[0][0]==base,v[0][0]==pred[0],v[1],v[2],v[3]] for v in out]
                     +[[pred[0]!=base,0,0,0,0]])
    m=np.array(turns)
    flip=m[:,-1,0]>0
    rec=dict(archive=digest(DATA/"persist.json.gz"),multiple=int((m[:,0,2]>1).sum()),
             traceable=len(m),local=int(flip.sum()),arms={})
    for i,k in enumerate(x["arms"]):
        same,pred,seen,before,edits=m[:,i].T
        yes=flip & (seen>0)
        no=flip & (seen==0)
        rec["arms"][k]=dict(retained=int(pred[flip].sum()),unpredicted=int((1-same[~flip]).sum()),
           present=int(yes.sum()),retained_present=int(pred[yes].sum()),retained_missing=int(pred[no].sum()),
           median_prior=float(np.median(before[yes])),median_edits=float(np.median(edits)),
           missing_all=int((seen==0).sum()))
    save(DATA/"persistence.json",rec)
    print(rec)


if __name__=="__main__":
    for cmd in sys.argv[1:]:
        {"run":run,"analyze":analyze}[cmd]()
