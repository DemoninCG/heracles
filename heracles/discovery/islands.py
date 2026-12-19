#!/usr/bin/env python3
"""D24. Measure the price of separating square classes, not just the moves involving them."""
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from functools import lru_cache
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import chess
import numpy as np

import capacity
import owner
from capacity import (HERE, DATA as PARENT, MID, PALETTE, design, digest, load, native,
                      parts, predict, reference, save)
from owner import PILOT, OUT, edit

DATA = PILOT/"islands"
WORK = OUT/"d24"
LOCK = PILOT/"islands.md"
PIECES = "NBRQ"
TAIL = load(PARENT/"fit.json")["selection"]["lanes"]["J"]
FIELDS = "eligible broken copied hits walks clocks charged low".split()
TRACE = load(PILOT/"owner.json")
SUITES = tuple(TRACE["rows"])
TICKS = load(PILOT/"combined-result.json")["suites"]


def pins():
    return dict(lock=digest(LOCK),parent=digest(PARENT/"result.json"),
                traffic=digest(PILOT/"owner.json"),denominator=digest(PILOT/"combined-result.json"),
                files={k:digest(HERE/k) for k in ("owner.py","owner.h","islands.py","islands.c","islands.h")})


def record():
    assert owner.evaluate(TRACE)==TRACE["summary"]
    owner.verify("d03-ref","SprintAD")
    # Re-use the locked observer with additional, orthogonal hooks.
    h = (HERE/"islands.h").read_text()+(HERE/"owner.h").read_text()
    def add(text,line):
        nonlocal h
        h = edit(h,text,text+"\n    "+line)
    add("shadow[0].board = describe(b);","event(0,0,0,0);")
    add("shadow[i].same = same;","edge(b,i,same);")
    add("++stats.both_steps;","event(3,p-g_nnue_acc,0,0);")
    add("cost[(j%24)/8] += price[low+2*high]+2*(l>508)+2*(h>508);\n    }",
        "unsigned total = cost[0]+cost[1]+cost[2];\n"
        "    event(4+(b->phase>6),i,total&255,total>>8);")
    add("static void owner_report(void)\n{","event(6,0,0,0); assert(!fflush(stream));")
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        path = Path(tmp)
        (path/"owner.h").write_text(h)
        owner.HERE = path
        try:
            exe = owner.compile_probe(OUT/"d03-ref",path)
        finally:
            owner.HERE = HERE
        engine = path/"engine"
        board = engine/"board.c"
        entry = "int make_move_fast(Board *b, HMove m, Undo *u, int in_chk)\n{"
        board.write_text(edit(board.read_text(),entry,entry+"\n    if (b->acc) endpoints(b,m);"))
        nn = engine/"nnue.c"
        nn.write_text(edit(nn.read_text(),"++stats.standalone;",
                           "++stats.standalone; event(7,0,b->phase>6,0);"))
        subprocess.run(["gcc","-std=c99","-O3",*load(OUT/"d03-ref/manifest.json")["flags"],
                        "-I",engine,path/"probe.c","-o",exe],check=True)
        sets = owner.fixtures()
        def one(k):
            spec = sets[k]
            path = WORK/k
            p = subprocess.run([exe,str(spec["nodes"])],text=True,capture_output=True,
                               input="\n".join(spec["lines"])+"\n",env=dict(os.environ,ISLAND_TRACE=str(path)))
            if p.returncode:
                raise RuntimeError(k,p.stderr[-500:])
            assert p.stdout.splitlines()==spec["host"]
            assert [list(map(int,s.split())) for s in p.stderr.splitlines()]==TRACE["rows"][k]
            return digest(path)
        with ThreadPoolExecutor(3) as pool:
            traces = dict(zip(SUITES,pool.map(one,SUITES),strict=True))
        return dict(exe=digest(exe),traces=traces)


def compile_sim():
    lib = WORK/"price.so"
    subprocess.run(["gcc","-std=c99","-Wall","-Wextra","-Werror","-fPIC","-shared","-O3",
                    HERE/"islands.c","-o",lib],check=True)
    return digest(lib)


class Replay:
    def __init__(self):
        self.sim = ct.CDLL(str(WORK/"price.so")).simulate
        ptr = np.ctypeslib.ndpointer
        self.sim.argtypes = [ptr("u1"),ct.c_size_t,ptr("u1"),ct.c_int,ptr("<i8"),ct.c_int]
        self.sim.restype = None
        self.data = {k:np.memmap(WORK/k,dtype="u1",mode="r").reshape(-1,4) for k in SUITES}

    def run(self,k,ids=(),all_routes=False):
        data = self.data[k]
        mask = np.zeros(128,dtype="u1")
        mask[list(ids)] = 1
        stats = np.zeros((len(TRACE["rows"][k]),len(FIELDS)),dtype="<i8")
        self.sim(data,len(data),mask,all_routes,stats,len(stats))
        return stats

    def check(self):
        for k in SUITES:
            rows = self.run(k,all_routes=True)
            for row,old in zip(rows,TRACE["rows"][k],strict=True):
                orig = dict(zip(owner.FIELDS,old,strict=True))
                assert row[:-1].tolist()==[orig["invariant"],0,orig["copied_views"],orig["Ahits"],
                    orig["walks"],sum(orig["A"+str(i)] for i in range(3)),orig["evals"]]
            counts = np.bincount(self.data[k][:,0],minlength=8)
            obs = TRACE["summary"][k]["totals"]
            assert counts[1]+counts[2]==obs["pushes"] and counts[3]==obs["both_steps"]
            assert counts[4]+counts[5]+counts[7]==obs["evals"]

    def prices(self,ids):
        return {k:self.run(k,ids).tolist() for k in SUITES}

    def broken(self):
        data = self.data["ordinary"]
        edges = data[data[:,0]==2,2:]
        return np.bincount(edges[edges[:,0]!=edges[:,1]].ravel(),minlength=128).tolist()


def prices(rows,extra=48):
    result = {}
    for k in SUITES:
        original = TRACE["summary"][k]["totals"]
        stats = dict(zip(FIELDS,map(sum,zip(*rows[k],strict=True)),strict=True))
        assert len(rows[k])==len(TRACE["rows"][k])
        assert stats["eligible"]==original["invariant"] and stats["charged"]+stats["low"]==original["evals"]
        net = (stats["clocks"]/3+224*stats["copied"]-16*original["pushes"]
               -40*stats["walks"]-150*stats["charged"]-extra*stats["eligible"])
        result[k] = dict(**stats,percent=100*net/(123728*TICKS[k]["ticks"]))
    return result


def clears(price):
    return all(price[k]["percent"]>=(0 if k=="late" else 1) for k in SUITES)


def cell(p,s):
    rank,file = divmod(s,8)
    return 32*(p%6-1)+4*(7-rank if p>=6 else rank)+min(file,7-file)


def groups(ids):
    # An exception splits off both reflection twins at once. Bishops
    # start with separate color classes, so the twins remain separate.
    for g in capacity.groups():
        bucket = {}
        for x in g.tolist():
            v = cell(*divmod(x,64))
            bucket.setdefault(v if v in ids else -1,[]).append(x)
        for subset in bucket.values():
            yield np.array(subset)


@lru_cache(maxsize=1)
def edges():
    # Independently use empty-board legal geometry for every orientation.
    table = []
    for p in (1,2,3,4,7,8,9,10):
        for s in range(64):
            board = chess.Board.empty()
            board.set_piece_at(s,chess.Piece(p%6+1,p<6))
            for t in board.attacks(s):
                def idx(q):
                    u = chess.square_mirror(q) if p>=6 else q
                    return 32*(p%6-1)+4*chess.square_rank(u)+(u&3 if not u&4 else 7-(u&7))
                a,b = idx(s),idx(t)
                assert (a,b)==(cell(p,s),cell(p,t))
                for mask in (0,7,56,63):
                    start = ((p+6)%12 if mask&56 else p)*64
                    table.append([a,b,start+(s^mask),start+(t^mask)])
    return np.array(table).T


def verify_classes(ids):
    a,b,s,t = edges()
    classes = np.full(768,-1)
    for i,g in enumerate(groups(set(ids))):
        assert (classes[g]==-1).all()
        classes[g] = i
    assert (classes>=0).sum()==512 and (classes[s]>=0).all()
    split = np.zeros(128,dtype=bool)
    split[list(ids)] = True
    np.testing.assert_array_equal(classes[s]==classes[t],(a==b)|~(split[a]|split[b]))
    return len(a)


def variant(ids):
    p,index,sign = design("O",TAIL)
    w = parts(p)[0]
    ties = parts(index)[0]
    for g in groups(set(ids)):
        sub = np.ix_(g,TAIL)
        w[sub] = PALETTE[np.searchsorted(MID,w[sub].mean(0))]
        ties[sub] = ties[g[0],TAIL]
    np.testing.assert_array_equal(p,p[index]*sign)
    return p,index,sign


class Proxy:
    def __init__(self):
        self.data = capacity.inputs()[:8192]
        self.terms = predict(self.data,*reference(native()),terms=True)
        np.testing.assert_array_equal(variant(())[0],design("J",TAIL)[0])

    def score(self,ids):
        delta = predict(self.data,*reference(variant(ids)[0]),terms=True)-self.terms
        squared = delta.sum(1)**2
        error = [float(squared[self.data["bucket"]==k].mean()/256) for k in range(8)]
        return dict(balanced=(sum(error[3:])/5)**.5,pooled=float(squared.mean()/256)**.5,
                    bucket_mse=error)


def prepare():
    t0 = time.monotonic()
    assert load(PARENT/"result.json")["decision"]["method"]=="J"
    assert not load(PARENT/"result.json")["decision"]["larger_fit"]
    WORK.mkdir(exist_ok=False)
    DATA.mkdir(exist_ok=False)
    log = dict(inputs=pins(),sim=compile_sim(),events=record())
    replay = Replay()
    replay.check()
    parent = replay.prices(())
    log.update(fields=FIELDS,rows=parent,base=prices(parent,0),toll=prices(parent))
    log["proceed"] = clears(log["toll"])
    for k in SUITES:
        print(k,log["base"][k],log["toll"][k]["percent"],flush=True)
    if log["proceed"]:
        proxy = Proxy()
        log.update(projection=proxy.score(()),single=[],checked_edges=verify_classes(()))
        np.testing.assert_allclose(log["projection"]["pooled"]**2*8192*256,
                                   load(PARENT/"fit.json")["selection"]["sse"]["J"],rtol=1e-12)
        for i,n in enumerate(replay.broken()):
            assert verify_classes([i])==log["checked_edges"]
            log["single"].append(dict(id=i,broken=n,**proxy.score([i])))
    log.update(seconds=round(time.monotonic()-t0,3))
    save(DATA/"exposure.json",log)
    print("D24 author gate:",log["proceed"],log["seconds"])


def restore():
    info = load(DATA/"exposure.json")
    assert info["inputs"]==pins()
    WORK.mkdir(exist_ok=False)
    compile_sim()
    assert record()["traces"]==info["events"]["traces"]
    replay = Replay()
    replay.check()
    assert replay.prices(())==info["rows"]


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in (["prepare"],["restore"]):
        raise SystemExit("use islands.py prepare or restore with assertions enabled")
    (prepare if sys.argv[1]=="prepare" else restore)()
