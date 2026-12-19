#!/usr/bin/env python3
"""D28: price every whole-type bank against demanded, not generated, moves."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import gzip
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import chess
import numpy as np

from owner import (HERE, HOME, OUT, PILOT, digest, edit, fixtures, load, save, verify)

DATA = PILOT/"edges"
LOCK = PILOT/"edges.md"
TYPES = "PNBRQK"
SUITES = ("ordinary","late","transfer")
LIMIT = 600*1024
COLS = [*TYPES,"promotions","captures","ep","--","-+","+-","++"]


def pins():
    return {p.name:digest(p) for p in (LOCK,Path(__file__),HERE/"edges.h",HERE/"owner.py",
            HOME/"trials/probe.c",PILOT/"owner.json",PILOT/"combined-result.json")}


def instrument(src,tmp):
    eng = tmp/"engine"
    shutil.copytree(src/"heracles/engine",eng)
    shutil.copyfile(HERE/"edges.h",eng/"edges.h")
    board = eng/"board.c"
    text = edit(board.read_text(),"#include <string.h>",'#include <string.h>\n#include "edges.h"')
    point = "    /* Lazy NNUE delta push"
    board.write_text(edit(text,point,"    witness_edge(b,m);\n"+point))
    nn = eng/"nnue.c"
    point = "    const NnueAcc *acc = nnue_sync(b);"
    nn.write_text(edit(nn.read_text(),point,"    demanded_edges(b);\n"+point))
    # Keep the text trace on a separate stream, including all iterations.
    main = (HOME/"trials/probe.c").read_text().replace("printf(","fprintf(stderr,")
    point = "        move_to_str(res.best_move, move);"
    (tmp/"observe.c").write_text(edit(main,point,point+"""
        assert(fwrite((unsigned char[8]){0},1,8,stdout)==8);"""))
    exe = tmp/"observe"
    subprocess.run(["gcc","-std=c99","-O3","-Wall","-Wextra",*load(src/"manifest.json")["flags"],
                    "-I",eng,tmp/"observe.c","-o",exe],check=True)
    return exe


@lru_cache
def domain():
    # Attack geometry on an empty board, not the producer's DELTA_ATK.
    ok = np.zeros((16,128,128),dtype=bool)
    def sq(i):
        return i+i//8*8
    for color in (chess.WHITE,chess.BLACK):
        for kind in chess.PIECE_TYPES:
            pc = kind+8*(not color)
            for f in chess.SQUARES:
                if kind==chess.PAWN and not 0<chess.square_rank(f)<7:
                    continue
                b = chess.Board.empty()
                b.set_piece_at(f,chess.Piece(kind,color))
                targets = set(b.attacks(f))
                if kind==chess.PAWN:
                    targets.add(f+(8 if color else -8))
                    if chess.square_rank(f)==(1 if color else 6):
                        targets.add(f+(16 if color else -16))
                    targets = {t for t in targets if 0<chess.square_rank(t)<7}
                for t in targets:
                    ok[pc,sq(f),sq(t)] = True
    for pc,f,t in zip(*np.nonzero(ok)):
        assert ok[pc,t,f]==(pc%8!=1)
        assert ok[pc,f^7,t^7] and ok[pc^8,f^112,t^112]
    return ok


def observe(exe,case):
    run = subprocess.run([exe,str(case["nodes"])],input=("\n".join(case["lines"])+"\n").encode(),
                         capture_output=True)
    if run.returncode:
        raise RuntimeError(run.stderr[-800:])
    assert run.stderr.decode().splitlines()==case["host"]
    events = np.frombuffer(run.stdout,dtype=np.uint8).reshape(-1,8)
    ends = np.flatnonzero(events[:,0]==0)
    assert len(ends)==len(case["host"]) and ends[-1]==len(events)-1
    ok = domain()
    visits = np.zeros(ok.shape,dtype=np.uint32)
    rows = []
    start = 0
    for end in ends:
        pc,f,new,t,v,at,wx,bx = events[start:end].T
        start = end+1
        assert not ((f|t|at)&136).any() and not ((wx&248)|(bx&248)^112).any()
        assert np.isin(wx,[0,7]).all() and np.isin(bx,[112,119]).all()
        kind = pc%8
        promo = pc!=new
        assert ((kind>=1)&(kind<=6)&(pc<15)).all()
        assert ((kind[promo]==1)&(new[promo]//8==pc[promo]//8)&
                (new[promo]%8>=2)&(new[promo]%8<=5)).all()
        assert ((f[promo]//16==np.where(pc[promo]<8,6,1)) &
                (t[promo]//16==np.where(pc[promo]<8,7,0))).all()
        assert not ((kind==6)&(((f^t)&4)!=0)).any()
        assert not ((v!=0)&((v//8==pc//8)|(v%8==0)|(v%8>5))).any()
        ep = at!=t
        assert ((v[ep]%8==1)&(kind[ep]==1)&((at[ep]&7)==(t[ep]&7))&
                (at[ep]//16==f[ep]//16)).all()
        for p,x in ((pc,wx),(pc^8,bx)):
            assert np.array_equal(ok[p,f^x,t^x],~promo)
            np.add.at(visits,(p,f^x,t^x),1)
        index = 2*((f^wx)<(t^wx)).astype(int)+((f^bx)<(t^bx))
        nonpawn = kind!=1
        rows.append([*np.bincount(kind[~promo],minlength=7)[1:].tolist(),
                     int(promo.sum()),int((v!=0).sum()),int(ep.sum()),
                     *np.bincount(index[nonpawn],minlength=4).tolist()])
    return rows,visits


def build_cost(family,mask):
    if family=="P":
        assert not mask
        return 16384
    assert family in "GQ"
    cells = domain().sum(axis=(1,2)).reshape(2,8).sum(0)
    size = 32768+4+512
    for j in range(6):
        if mask>>j&1:
            n = int(cells[j+1])
            size += 32768+96*(n//2 if family=="Q" and j else n)
    return size


def score(totals,family,mask):
    cost = build_cost(family,mask)
    d = dict(mask=mask,types="".join(c for j,c in enumerate(TYPES) if mask>>j&1),
             bytes=cost,feasible=cost<=LIMIT)
    ticks = load(PILOT/"combined-result.json")["suites"]
    for suite,t in totals.items():
        steps = sum(t[c] for c in TYPES)+t["promotions"]
        hits = sum(t[c] for c in d["types"])
        inc = (672-(48 if family=="Q" else 0))*hits-(128*steps if family!="P" else 0)
        clocks = inc+180*steps+100*t["captures"]
        base = 123728*ticks[suite]["ticks"]
        d[suite] = dict(steps=steps,hits=hits,clocks=clocks,gain=100*clocks/base,over_P=100*inc/base)
    return d


def solve(obs):
    assert obs["inputs"]==pins() and obs["columns"]==COLS
    parent = load(PILOT/"owner.json")
    pos = parent["columns"].index("both_steps")
    totals = {}
    ok = domain()
    work = 0
    for name,case in fixtures().items():
        rows = obs["rows"][name]
        assert len(rows)==len(case["host"])
        work += sum(int(h.split()[-1]) for h in case["host"])
        for row,original in zip(rows,parent["rows"][name],strict=True):
            assert len(row)==len(COLS) and sum(row[:7])==original[pos]
            assert sum(row[1:6])==sum(row[-4:]) and row[8]<=row[7]<=original[pos]
        archived = DATA/(name+".gz")
        assert digest(archived)==obs["coverage"][name]
        v = np.frombuffer(gzip.decompress(archived.read_bytes()),dtype="<u4").reshape(ok.shape)
        assert not v[[0,7,8,15]].any()
        t = dict(zip(COLS,map(sum,zip(*rows,strict=True)),strict=True))
        for j,c in enumerate(TYPES,1):
            assert sum(int(v[i][ok[i]].sum()) for i in (j,j+8))==2*t[c]
        assert v[~ok].sum()==2*t["promotions"]
        totals[name] = dict(**t,directed_seen=int((v[ok]>0).sum()))
    assert work==20695976
    choices = {k:[score(totals,k,i) for i in range(64 if k!="P" else 1)] for k in "PGQ"}
    best = {k:min((d for d in ds if d["feasible"]),
                  key=lambda d:(-d["ordinary"]["clocks"],d["bytes"],d["mask"]))
            for k,ds in choices.items()}
    arms = ["P"]+[k for k in "GQ" if all(best[k][name]["over_P"]>=(0 if name=="late" else .5)
                                          for name in SUITES)]
    return dict(counts=work,totals=totals,arms=arms,best=best,choices=choices,
                traffic=digest(DATA/"traffic.json"))


def run():
    DATA.mkdir(exist_ok=False)
    verify("d03-ref","SprintAD")
    t0 = time.monotonic()
    spec = fixtures()
    domain()
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        exe = instrument(OUT/"d03-ref",Path(d))
        with ThreadPoolExecutor(3) as pool:
            results = dict(zip(spec,pool.map(lambda arg:observe(exe,arg),spec.values()),strict=True))
        obs = dict(inputs=pins(),exe=digest(exe),columns=COLS,coverage={},rows={})
        for name,(rows,v) in results.items():
            path = DATA/(name+".gz")
            with path.open("xb") as f:
                f.write(gzip.compress(v.astype("<u4").tobytes(),mtime=0))
            obs["coverage"][name] = digest(path)
            obs["rows"][name] = rows
    obs["seconds"] = round(time.monotonic()-t0,3)
    save(DATA/"traffic.json",obs)
    save(DATA/"solve.json",solve(obs))


def audit():
    s = solve(load(DATA/"traffic.json"))
    assert s==load(DATA/"solve.json")
    return s


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["run"]):
        raise SystemExit("edge_data.py [run] with assertions")
    if sys.argv[1:]:
        run()
    s = audit()
    for k in ("counts","totals","arms","best"):
        print(k,s[k])
    print("knight only",s["choices"]["G"][2])
