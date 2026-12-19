#!/usr/bin/env python3
"""D18: independent sensitivity control for signed child grading."""
from concurrent.futures import ThreadPoolExecutor
import json
import multiprocessing as mp
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time

import chess
import numpy as np
from timed import HOME, OUT, PANEL, PILOT, digest, exclude, games, key, load, save
from grade import interval
from handoff import verify
from judge import ENGINES, rate
from measure import START
from price import PRIMARY, REVIEW

SEED = 321232
STOPS = (81920,128000)
LOCK = PILOT/"calibration.md"
ROOTS = PILOT/"calibration"


def sample(archive,dst):
    assert digest(archive)=="d2d3a36f10801fd5615a30a3a20c71fd3f67966527ccf88484aefa14e66f27c9"
    used,_,hashes = exclude()
    hashes["D17"] = digest(PANEL)
    for row in load(PANEL)["rows"]:
        b = chess.Board()
        for m in row["moves"]:
            b.push_uci(m)
        used.update((row["family"],key(b)))
    pool = list(enumerate(games([archive])))
    rng = random.Random(SEED)
    rng.shuffle(pool)
    clusters, rows = set(), []
    for i,moves in pool:
        if len(moves)<26:
            continue
        b = chess.Board()
        prefix = []
        for ply,m in enumerate(moves[:10],1):
            b.push(m)
            if ply in (6,8,10):
                prefix.append(key(b))
        cluster,family,opening = prefix
        if cluster in clusters or used.intersection([family,opening]):
            continue
        candidates = []
        for ply,m in enumerate(moves[10:-1],11):
            b.push(m)
            if ply>=12 and b.legal_moves.count()>=2 and not b.is_game_over(claim_draw=True):
                if key(b) not in used:
                    candidates.append((ply,key(b),b.fen()))
        if not candidates:
            continue
        ply,ident,fen = rng.choice(candidates)
        rows.append(dict(game=i,cluster=cluster,family=family,fen=fen,eligible=len(candidates),
                         moves=[m.uci() for m in moves[:ply]],warm=bool(len(rows)%2)))
        used.update((family,opening,ident))
        clusters.add(cluster)
        if len(rows)==256:
            break
    assert len(rows)==len(clusters)==256
    dst.mkdir(exist_ok=False)
    save(dst/"panel.json",dict(rows=rows,seed=SEED,archive=digest(archive),games=len(pool),
                              chess=chess.__version__,excluded=hashes,lock=digest(LOCK)))


def probe(exe,rows,cap):
    lines = []
    for row in rows:
        lines.append("!"+START)
        for i,m in enumerate(row["moves"]):
            if row["warm"] and i==len(row["moves"])-2:
                lines.append("? 10240 0")
            lines.append("+"+m)
        lines.append("?")
    out = subprocess.check_output([exe,str(cap)],input="\n".join(lines)+"\n",text=True)
    assert len(out.splitlines())==384
    return out.splitlines()


def verified(rows,answers):
    a,b = map(iter,answers)
    changes = []
    for i,row in enumerate(rows):
        pos = chess.Board()
        for move in row["moves"]:
            pos.push_uci(move)
        assert pos.fen()==row["fen"] and not pos.is_game_over(claim_draw=True)
        if row["warm"]:
            assert next(a)==next(b)
        lo,hi = next(a).split(),next(b).split()
        assert lo[:-4]==hi[:len(lo)-4]
        assert int(lo[-1])<=STOPS[0] and int(hi[-1])<=STOPS[1]
        row["submitted"] = [lo[-4],hi[-4]]
        assert all(chess.Move.from_uci(m) in pos.legal_moves for m in row["submitted"])
        if lo[-4]!=hi[-4]:
            changes.append(i)
    assert next(a,None) is next(b,None) is None
    return changes


def run(dst):
    panel = load(dst/"panel.json")
    assert panel["lock"]==digest(LOCK)
    verify("Bsafe","Bsafe")
    src = OUT/"Bsafe"
    code = HOME/"trials/probe.c"
    rows = panel["rows"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        exe = Path(tmp)/"probe"
        subprocess.run(["gcc","-O3","-std=c99","-I",src/"heracles/engine",code,"-o",exe],check=True)
        start = time.monotonic()
        with ThreadPoolExecutor(2) as pool:
            answers = list(pool.map(lambda cap:probe(exe,rows,cap),STOPS))
        elapsed = time.monotonic()-start
        binary = digest(exe)
    changed = verified(rows,answers)
    counts = [sum(int(s.split()[-1]) for s in lines) for lines in answers]
    assert sum(counts)<=57000000
    print(len(changed),"changed",counts,"counts",flush=True)
    save(dst/"search.json",dict(stops=STOPS,panel=digest(dst/"panel.json"),script=digest(Path(__file__)),
         binary=binary,source=digest(code),engine=digest(src/"manifest.json"),traces=answers,
         counts=counts,seconds=round(elapsed,3)))


def grade(dst,group,rows,ids,specs,buy):
    tasks = [(e,d,i,m) for e,d in specs for i in ids for m in rows[i]["submitted"]]
    random.Random(SEED).shuffle(tasks)
    plan = dst/(group+".plan")
    bill = dst/(group+".bill")
    log = dst/(group+".jsonl")
    assert len(tasks)<= (512 if group=="main" else 400)
    if buy:
        versions = {e:digest(ENGINES[e]) for e,d in specs}
        save(plan,dict(versions=versions,search=digest(dst/"search.json"),tasks=tasks,
                       workers=6,chess=chess.__version__,judge=digest(HOME/"trials/judge.py")))
        calls = {(e,d,"moves "+" ".join(rows[i]["moves"]+[m])):(i,m) for e,d,i,m in tasks}
        assert len(calls)==len(tasks)
        t0 = time.monotonic()
        with log.open("x") as f, mp.Pool(6) as pool:
            for e,d,p,cp,u,depth,n,tag in pool.imap_unordered(rate,calls):
                print(json.dumps([e,d,*calls[e,d,p],cp,u,depth,n,tag]),file=f,flush=True)
            pool.close()
            pool.join()
        save(bill,dict(seconds=round(time.monotonic()-t0,3),sha=digest(log)))
    cfg = load(plan)
    assert list(map(tuple,cfg["tasks"]))==tasks and digest(log)==load(bill)["sha"]
    assert cfg["search"]==digest(dst/"search.json")
    records = {}
    for e,d,i,m,cp,u,depth,n,tag in map(json.loads,log.read_text().splitlines()):
        assert tag in ("terminal","mate", "wdl" if e=="sf" else "logistic")
        assert 0<=u<=1 and (depth==d or tag in ("terminal","mate"))
        assert (e,d,i,m) not in records
        records[e,d,i,m] = u
    assert set(records)==set(tasks)
    def gain(spec,i,lo,hi):
        if lo==hi:
            return 0.
        return round(100*(records[(*spec,i,lo)]-records[(*spec,i,hi)]),7)
    values = {}
    for spec in specs:
        values[spec] = {}
        for i in ids:
            a,b = rows[i]["submitted"]
            delta = gain(spec,i,a,b)
            assert delta==-gain(spec,i,b,a) and gain(spec,i,a,a)==gain(spec,i,b,b)==0
            values[spec][i] = delta
    return values


def summarize(rows,deltas):
    groups = [r["cluster"] for r in rows]
    v = np.array(deltas)
    assert len(set(groups))==len(v)
    return dict(n=len(v),mean=round(float(v.mean()),6),ci=interval(v,groups),
                changed=sum(r["submitted"][0]!=r["submitted"][1] for r in rows),
                repairs=int(sum(v>=10)),harms=int(sum(v<=-10)),
                drop_largest=round(float(np.delete(v,np.argmax(abs(v))).mean()),6))


def assess(dst,buy):
    inputs = load(dst/"panel.json")
    rec = load(dst/"search.json")
    assert inputs["lock"]==digest(LOCK) and rec["panel"]==digest(dst/"panel.json")
    rows = inputs["rows"]
    ids = verified(rows,rec["traces"])
    diffs = grade(dst,"main",rows,ids,[PRIMARY],buy)[PRIMARY]
    primary = [diffs.get(i,0.) for i in range(len(rows))]
    rank = sorted(ids,key=lambda i:-abs(primary[i]))
    samples = {"extreme":rank[:50],"remaining":random.Random(SEED).sample(
        rank[50:],min(50,len(rank[50:])))}
    audit = grade(dst,"audit",rows,samples["extreme"]+samples["remaining"],REVIEW,buy)
    result = {"all":summarize(rows,primary),"halves":[summarize(rows[a:a+128],primary[a:a+128])
              for a in (0,128)],"deltas":primary}
    passed = result["all"]["ci"][0]>0 and min(v["mean"] for v in result["halves"])>0
    for group,idx in samples.items():
        result[group] = dict(rows=idx,main=round(sum(primary[i] for i in idx),6))
        for (engine,_),values in audit.items():
            result[group][engine] = dict(total=round(sum(values[i] for i in idx),6),
                  conflicts=sum(values[i]*primary[i]<0 for i in idx))
    if len(ids)<=100:
        for (engine,_),values in audit.items():
            result[engine] = summarize(rows,[values.get(i,0.) for i in range(len(rows))])
            passed &= result[engine]["mean"]>0
    result["broad_pass"] = passed
    print({k:v for k,v in result.items() if k!="deltas"})
    if buy:
        save(dst/"result.json",result)
    else:
        assert load(dst/"result.json")==result


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    if len(sys.argv)==1:
        assess(ROOTS,False)
    else:
        archive,dst = map(Path,sys.argv[1:])
        sample(archive,dst)
        run(dst)
        assess(dst,True)
