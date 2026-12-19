"""R05 fixed-count screens. Load one isolated, source-pinned player per seat."""
from collections import Counter
import ctypes as ct
import gzip
import json
import multiprocessing as mp
import random
import runpy
import shutil
import subprocess as sp
import sys
import time

import chess
import numpy as np
from common import OUT, ROOT, TMP, SOURCE, digest, lab, load, pins, save
import starts05
import panel

NODES=1536
SEED=321919
BUILD=OUT/"build.json"
NOMINATION=OUT/"nomination.json"
PROBE=lab.HERE.parent/"trials/probe.c"
ELO=runpy.run_path(str(lab.EXACT/"exact32/score.py"))["interval"]


def players(keys):
    global seats
    seats={}
    for k in keys:
        lib=ct.CDLL(str(TMP/k/"player.so"))
        lib.start_player.restype=None
        lib.play_uci.argtypes=[ct.c_char_p]
        lib.play_uci.restype=None
        lib.choose_uci.argtypes=[ct.c_int,ct.POINTER(ct.c_int)]
        lib.choose_uci.restype=ct.c_char_p
        seats[k]=lib
    assert len({s._handle for s in seats.values()})==len(seats)


def trial(task):
    i,prefix,k,white,control=task
    pair=[]
    seats2=[seats[k],seats["clone" if control else "X"]]
    codes=(ct.c_int*3)()
    for who in (white,1-white):
        b=chess.Board()
        for s in seats2:
            s.start_player()
        def play(move):
            assert b.push_uci(move)
            for s in seats2:
                s.play_uci(move.encode())
        for move in prefix:
            play(move)
        turns=[]
        while True:
            result=b.outcome(claim_draw=True)
            if result:
                outcome=result.termination.name
                score=.5 if result.winner is None else int(result.winner==(who==0))
                break
            if len(turns)>=400:
                outcome,score="CAP",.5
                break
            seat=who^(len(turns)%2)
            move=seats2[seat].choose_uci(NODES,codes).decode()
            turns.append([move,*codes])
            play(move)
        pair.append(dict(white=who,score=score,end=outcome,turns=turns))
    return dict(idx=i,arm=k,prefix=prefix,games=pair)


def choices(stage):
    if stage=="screen":
        return [k for k in load(BUILD)["arms"] if k!="X"],panel.verify()
    assert stage=="fresh"
    return [load(NOMINATION)["arm"]],starts05.verify()


def jobs(keys,rows):
    rng=random.Random(SEED)
    tasks=[]
    for i,r in enumerate(rows):
        first=rng.randrange(2)
        tasks.extend((i,r["moves"],k,first,False) for k in keys)
    rng.shuffle(tasks)
    return tasks


def config(stage,keys):
    pins()
    b=load(BUILD)
    assert b["model"]==digest(OUT/"gates.json") and b["host"]==digest(ROOT/"host.c")
    for k,r in b["arms"].items():
        assert digest(TMP/k/"search.c")==r["source"] and digest(TMP/k/"player.so")==r["binary"]
        assert digest(TMP/k/"engine_unity.c")==digest(SOURCE/"engine_unity.c")
    assert digest(TMP/"X/search.c")==digest(SOURCE/"search.c")
    fs=[BUILD,PROBE,ROOT/"play.md",ROOT/"play.py",lab.EXACT/"exact32/score.py",panel.PANEL]
    if stage=="fresh":
        fs.extend([NOMINATION,starts05.PANEL])
    return dict(stage=stage,nodes=NODES,seed=SEED,keys=keys,chess=chess.__version__,
                files={str(f):digest(f) for f in fs})


def probes(keys):
    for k in [*keys,"X"]:
        folder=TMP/k
        sp.run(["gcc","-O3","-std=c99","-DRELEASE_PROBE","-I",str(folder),"-I",str(SOURCE),
                str(PROBE),"-o",str(folder/"probe")],check=True)
    x=lab.EXACT/"build/exact/probe-X"
    assert digest(x)==load(lab.OLD/"host.json")["probes"]["X"]


def check_probe(k,prefix,g,seat):
    cmd=["!"+chess.STARTING_FEN]+["+"+m for m in prefix]
    expected=[]
    for j,t in enumerate(g["turns"]):
        if (g["white"]^(j%2))==seat:
            cmd.append("?")
            expected.append(t)
        cmd.append("+"+t[0])
    # Compare the baseline against the original pinned executable.
    p=lab.EXACT/"build/exact/probe-X" if k=="X" else TMP/k/"probe"
    got=sp.check_output([p,str(NODES)],input="\n".join(cmd)+"\n",text=True)
    for line,t in zip(got.splitlines(),expected,strict=True):
        assert line.split()[-4:]==list(map(str,t)),(k,line,t)
    return len(expected)


def controls(keys,prefix):
    (TMP/"clone").mkdir(exist_ok=True)
    out={}
    for k in [*keys,"X"]:
        # Separate process for each duplicate path to avoid loader caching.
        shutil.copyfile(TMP/k/"player.so",TMP/"clone/player.so")
        with mp.Pool(1,initializer=players,initargs=([k,"clone"],)) as pool:
            row=pool.apply(trial,((-1,prefix,k,0,True),))
        a,b=row["games"]
        assert a["turns"]==b["turns"] and a["score"]+b["score"]==1 and a["end"]==b["end"]
        for seat in (0,1):
            check_probe(k,prefix,a,seat)
        out[k]=row
    return out


def run(stage,n):
    keys,rows=choices(stage)
    cfg=config(stage,keys)
    plan=OUT/(stage+"-plan.json")
    if not plan.exists():
        save(plan,cfg)
    assert cfg==load(plan)
    probes(keys)
    sym=OUT/(stage+"-control.json.gz")
    if not sym.exists():
        save(sym,controls(keys,rows[0]["moves"]))
    folder=TMP/stage
    folder.mkdir(exist_ok=True)
    def file(k,i):
        return folder/f"{k}-{i}.json"
    todo=[t for t in jobs(keys,rows) if not file(t[2],t[0]).exists()]
    start=time.monotonic()
    with mp.Pool(n,initializer=players,initargs=([*keys,"X"],)) as pool:
        for r in pool.imap_unordered(trial,todo,chunksize=2):
            dest=file(r["arm"],r["idx"])
            assert not dest.exists()
            tmp=dest.with_suffix(".tmp")
            tmp.write_text(json.dumps(r,separators=(",",":"))+"\n")
            tmp.rename(dest)
    assert cfg==config(stage,keys)
    records={}
    for k in keys:
        path=OUT/f"{stage}-{k}.jsonl.gz"
        with path.open("xb") as f,gzip.GzipFile(fileobj=f,mode="wb",mtime=0,compresslevel=6) as stream:
            for i in range(len(rows)):
                stream.write(file(k,i).read_bytes())
        records[k]=digest(path)
    save(OUT/(stage+"-run.json"),dict(plan=digest(plan),symmetry=digest(sym),records=records,
         workers=n,dispatched=len(todo),seconds=round(time.monotonic()-start,3)))


def audit_pair(job):
    row,task=job
    i,prefix,k,first,_=task
    assert (row["idx"],row["prefix"],row["arm"])==(i,prefix,k)
    assert [g["white"] for g in row["games"]]==[first,1-first]
    replayed=0
    for g in row["games"]:
        b=chess.Board()
        for m in prefix:
            b.push_uci(m)
        assert len(g["turns"])<=400
        for m,s,d,n in g["turns"]:
            assert b.outcome(claim_draw=True) is None
            assert 0<n<=NODES and b.push_uci(m)
        end=b.outcome(claim_draw=True)
        if end:
            p=.5 if end.winner is None else int(end.winner==(g["white"]==0))
            assert (g["end"],g["score"])==(end.termination.name,p)
        else:
            assert (g["end"],g["score"],len(g["turns"]))==("CAP",.5,400)
        if i%64==0:
            replayed+=check_probe(k,prefix,g,0)+check_probe("X",prefix,g,1)
    return replayed


def result(rows):
    games=[g for r in rows for g in r["games"]]
    points=[g["score"] for g in games]
    y=np.array(points).reshape(-1,2).mean(1)
    cap=np.array([0 if g["end"]=="CAP" else g["score"] for g in games]).reshape(-1,2).mean(1)
    colors=[sum(g["score"] for g in games if g["white"]==k) for k in range(2)]
    work=[[0]*3 for _ in range(2)]
    for g in games:
        for j,(_,_,d,n) in enumerate(g["turns"]):
            v=work[g["white"]^(j%2)]
            v[0]+=1
            v[1]+=d
            v[2]+=n
    return dict(pairs=len(y),points=sum(points),wdl=[points.count(p) for p in (1,.5,0)],
                bins=[int((y==p/4).sum()) for p in range(5)],ends=Counter(g["end"] for g in games),
                colors=colors,work=work,main=ELO(y),cap_loss=ELO(cap))


def audit(stage,n):
    keys,rows=choices(stage)
    plan=OUT/(stage+"-plan.json")
    assert config(stage,keys)==load(plan)
    rec=load(OUT/(stage+"-run.json"))
    assert digest(plan)==rec["plan"] and rec["symmetry"]==digest(OUT/(stage+"-control.json.gz"))
    summary={}
    for k in keys:
        f=OUT/f"{stage}-{k}.jsonl.gz"
        assert digest(f)==rec["records"][k]
        tasks=sorted(jobs([k],rows))
        with gzip.open(f) as stream:
            ledger=list(map(json.loads,stream))
        with mp.Pool(n) as pool:
            total=sum(pool.map(audit_pair,zip(ledger,tasks,strict=True),chunksize=4))
        summary[k]=dict(replayed=total,**result(ledger))
    save(OUT/(stage+"-result.json"),summary)
    if stage=="screen":
        chosen=min(keys,key=lambda k:(-summary[k]["points"],k))
        save(NOMINATION,dict(arm=chosen,screen=digest(OUT/"screen-result.json"),
             build=digest(BUILD),rules=digest(ROOT/"play.md"),fresh=digest(starts05.PANEL)))
    for k,v in summary.items():
        print(k,v["wdl"],v["main"],"reproduced",v["replayed"])


if __name__=="__main__":
    stage,workers,*phases=sys.argv[1:]
    for cmd in phases:
        {"run":run,"audit":audit}[cmd](stage,int(workers))
