"""R04: extend R01's exact provenance reader to three matched count budgets."""
import json
import multiprocessing as mp
import random
import subprocess as sp
import sys
import time

from common import OUT, ROOT, SOURCE, TMP, digest, lab, load, pins, save
import trace as provenance
from price import read

SEED=321904
EXE=TMP/"depth"


def build():
    locks=pins()
    assert provenance.__file__==str(lab.HERE/"trace.py")
    provenance.WORK=TMP
    # Intercept compilation so all generated files live in this pilot's scratch.
    provenance.compile_c=lambda *_: None
    provenance.instrument()
    code=(lab.HERE/"trace.c").read_text()
    code=code[:code.index("static void probe")] + (ROOT/"depth.h").read_text() + code[code.index("int main(void)"):]
    code=lab.edit(code,"LIMIT=1536","LIMIT=98304")
    code=lab.edit(code,"static int target,","static int flat, target,")
    code=lab.edit(code,"if (!tracking && !target) return sc;","if (!tracking && !target) return sc-flat*4;")
    code=lab.edit(code,"if (!delta) describe(b);","")
    code=code[:code.index("static void describe")]+code[code.index("static Score intercept(const Board *b, Score sc)"):]
    f=TMP/"depth.c"
    f.write_text(code)
    lab.compile_c("control/depth",f,TMP/"track",["-I",str(SOURCE)])
    files=[ROOT/"depth.py",ROOT/"depth.h",f,EXE,*sorted((TMP/"track").glob("*.c"))]
    return locks | {p.name:digest(p) for p in files}


def tasks():
    rng=random.Random(SEED)
    for cmds,rows in lab.histories("fit"):
        if not rows:
            continue
        index=rng.randrange(len(rows))
        lines=cmds.split("*\n")
        assert len(lines)==len(rows)+1
        yield ("".join(lines[:index+1])+"*\n"+"".join(lines[index+1:]),rows[index][:3])


def collect(job):
    cmds,key=job
    return key+[json.loads(sp.check_output([EXE],input=cmds,text=True))]


def verify(rows):
    old={tuple(r[:3]):r for r in read("fit")}
    assert [r[:3] for r in rows]==[t[1] for t in tasks()]
    for r in rows:
        rec=old[tuple(r[:3])]
        assert len(r[3])==3
        for v,cap in zip(r[3],(1536,24576,98304),strict=True):
            assert len(v) in (5,10,13) and v[0][-1]<=cap
            if len(v)>5:
                site=v[5]
                assert 1<=abs(site[0])<=v[1] and 1<=site[1]<=cap
                assert v[0][1]==(site[7] if site[0]>0 else -site[7])
            if len(v)>10:
                assert v[5][2]==v[10][2] and v[5][8]==v[10][8] and v[5][-2:]!=v[10][-2:]
        v=r[3][0]
        assert v[:2]==[rec[4],rec[6]] and (len(v)>5)==(len(rec)>7)
        if len(rec)>7:
            assert v[5]==rec[7] and v[6:10]==[rec[12][i] for i in (0,2,4,6)]
            assert v[10:]==rec[13:]


if __name__=="__main__":
    locks=build()
    jobs=list(tasks())
    start=time.monotonic()
    n=int(sys.argv[1])
    with mp.Pool(n) as pool:
        rows=pool.map(collect,jobs,chunksize=2)
    verify(rows)
    save(OUT/"depth.json.gz",dict(inputs=locks,seed=SEED,warm=sum(t[0].count("?") for t in jobs),
         seconds=round(time.monotonic()-start,3),workers=n,rows=rows))
    print(len(rows),"common forks verified")
