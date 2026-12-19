"""Frozen 60+1 screen. Observe stop modes without modifying either player."""
from collections import Counter
import gzip
import json
import multiprocessing as mp
import random
import runpy
import subprocess as sp
import sys
import time

import numpy as np
from lab import DATA, EXACT, HERE, WORK, X, digest, load, save
from mac import LOCK, MODELS, PATCH, PROBE, RAW, RECORD, check, live
from panel import PANEL, verify
import match
import pairs
import referee
import stops

interval=runpy.run_path(str(EXACT/"exact32/score.py"))["interval"]

ORDER = 321829
DIR = WORK/"pairs"
LEDGER = DATA/"timed.jsonl.gz"
PLAN = DATA/"timed-plan.json"
EXES = {"M":PROBE,"X":check.BASE/"probe-X"}
IMAGES = {"M":RAW/"mac.dsk","X":X/"mac.dsk"}
NAMES = ["M","X"]
ADDR = {}


class Player(match.Player):
    def search(self,rem,done,moves):
        t=super().search(rem,done,moves)
        t["mode"]=stops.observe(self.mac,ADDR[self.name],t)
        return t


def setup(a="M",b="X"):
    match.IMAGES.update(IMAGES)
    pairs.limits,pairs.debit=match.limits,match.debit
    pairs.WORKERS[:]=[Player(a),Player(b)]


def jobs():
    rows=verify()
    rng=random.Random(ORDER)
    first=[rng.randrange(2) for r in rows]
    tasks=[(i,r["moves"],first[i]) for i,r in enumerate(rows)]
    rng.shuffle(tasks)
    return tasks


def config():
    rec=load(RECORD)
    assert rec["disk"]==digest(IMAGES["M"]) and digest(IMAGES["X"])==check.DISKS["X"]
    assert rec["probe"]==digest(PROBE) and rec["patch"]==digest(PATCH)
    assert digest(EXES["X"])==load(check.DATA/"host.json")["probes"]["X"]
    assert rec["models"]==digest(MODELS) and rec["lock"]==digest(LOCK)
    assert rec["memory"]["tt"]==2097152 and rec["memory"]["eval_cache"]==262144
    assert all(sum(map(len,v.values()))==299 for v in rec["tests"].values())
    for name,path in (("X",X),("M",RAW)):
        table,_=live.symbols(path,"Q")
        ADDR[name]={k:table[k][0] for k in ("pulse_phase","g_ctx","g_mailbox")}
    files=[LOCK,MODELS,RECORD,PANEL,PATCH,HERE/"games.py",*IMAGES.values(),*EXES.values(),
           check.TRIAL/"pairs.py",check.LAB/"match/mac_driver.py",check.MAXPLUS_DEFAULT,check.ROM_DEFAULT]
    files.extend(EXACT/"exact32"/(s+".py") for s in ("match","stops","referee","score"))
    files.extend(p/"heracles/build/cmake/Heracles.code.bin.gdb" for p in (RAW,X))
    return dict(seed=ORDER,pairs=512,base=match.BASE_TICKS,inc=match.INC,addresses=ADDR,
                chess=match.chess.__version__,files={str(p):digest(check.Path(p)) for p in files})


def run(workers):
    cfg=config()
    assert not LEDGER.exists()
    if PLAN.exists():
        assert load(PLAN)==cfg
    else:
        save(PLAN,cfg)
    if not (DATA/"symmetry.json.gz").exists():
        tests={}
        for name,prefix in zip(NAMES,match.CONTROL.values(),strict=True):
            setup(name,name)
            r=match.pair((-1,prefix.split(),0))
            a,b=r["games"]
            assert a["turns"]==b["turns"] and a["score"]+b["score"]==1
            assert a["end"]==b["end"] and a["end"] not in ("FLAG","ILLEGAL")
            tests[name]=r
        save(DATA/"symmetry.json.gz",tests)
    DIR.mkdir(exist_ok=True)
    todo=[t for t in jobs() if not (DIR/f"{t[0]}.json").exists()]
    tic=time.monotonic()
    with mp.Pool(workers,initializer=setup) as pool:
        for row in pool.imap_unordered(match.pair,todo):
            path=DIR/f"{row['idx']}.json"
            assert not path.exists()
            tmp=path.with_suffix(".tmp")
            tmp.write_text(json.dumps(row,separators=(",",":"))+"\n")
            tmp.rename(path)
    assert config()==cfg
    with LEDGER.open("xb") as f,gzip.GzipFile(fileobj=f,mode="wb",mtime=0,compresslevel=5) as stream:
        for i in range(512):
            stream.write((DIR/f"{i}.json").read_bytes())
    save(DATA/"timed-run.json",dict(plan=digest(PLAN),symmetry=digest(DATA/"symmetry.json.gz"),
         ledger=digest(LEDGER),workers=workers,dispatched=len(todo),seconds=round(time.monotonic()-tic,3)))


def recheck(job):
    (idx,prefix,white),row=job
    assert row["idx"]==idx and row["prefix"]==prefix
    count=0
    for leg,g in enumerate(row["games"]):
        assert g["white"]==white^leg
        referee.referee(prefix,g)
        for arm,exe in enumerate(EXES.values()):
            cmds=["!"+check.START]+["+"+m for m in prefix]
            want=[]
            for j,t in enumerate(g["turns"]):
                if g["white"]^(j%2)==arm:
                    mode=t["mode"]
                    assert mode in ("F","D","H")
                    if mode=="H":
                        assert not t["nodes"]%64 and t["ticks"]>=t["hard"]
                    if mode=="F":
                        assert t["nodes"]==1
                    cmds.append(f"? 0 {t['depth']}" if mode=="D" else f"? {t['nodes']} 0")
                    want.append([str(t[k]) for k in ("move","score","depth","nodes")])
                if j+1<len(g["turns"]):
                    cmds.append("+"+t["move"])
            got=sp.check_output([exe,"102400"],input="\n".join(cmds)+"\n",text=True)
            for n,(line,w) in enumerate(zip(got.splitlines(),want,strict=True)):
                assert line.split()[-4:]==w,(idx,leg,arm,n,line,w)
            count+=len(want)
    return count


def score(rows):
    assert [r["idx"] for r in rows]==list(range(512))
    games=[g for r in rows for g in r["games"]]
    y=np.array([[g["score"] for g in r["games"]] for r in rows]).mean(1)
    adj=[sum(0 if g["end"]=="CAP" else g["score"] for g in r["games"])/2 for r in rows]
    work={}
    for name in NAMES:
        turns=[t for g in games for j,t in enumerate(g["turns"]) if NAMES[g["white"]^(j%2)]==name]
        work[name]=dict(count=len(turns),nodes=sum(t["nodes"] for t in turns),
                        debit=sum(t["debit"] for t in turns),modes=Counter(t["mode"] for t in turns))
    first=[]
    for row in rows:
        a,b=sorted(row["games"],key=lambda g:g["white"])
        first.append((a["turns"][0],b["turns"][0]))
    return dict(pairs=len(y),wdl=[sum(g["score"]==x for g in games) for x in (1,.5,0)],
        endings=Counter(g["end"] for g in games),bins=[int((y==x/4).sum()) for x in range(5)],
        by_color=[sum(g["score"] for g in games if g["white"]==c) for c in (0,1)],
        main=interval(y),cap_loss=interval(adj),turns=work,
        first_changed=sum(a["move"]!=b["move"] for a,b in first))


def audit(workers):
    assert load(PLAN)==config()
    log=load(DATA/"timed-run.json")
    assert log["plan"]==digest(PLAN) and log["ledger"]==digest(LEDGER)
    rows=list(map(json.loads,gzip.open(LEDGER)))
    with mp.Pool(workers) as pool:
        total=sum(pool.map(recheck,zip(sorted(jobs()),rows,strict=True),chunksize=2))
    out=score(rows)
    assert total==sum(t["count"] for t in out["turns"].values())
    save(DATA/"timed-result.json",dict(ledger=digest(LEDGER),replayed=total,**out))
    print(out)


if __name__=="__main__":
    n=int(sys.argv[1])
    for phase in sys.argv[2:]:
        {"run":run,"audit":audit}[phase](n)
