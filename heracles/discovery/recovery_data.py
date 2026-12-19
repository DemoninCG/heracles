#!/usr/bin/env python3
"""D25: new public histories and fixed windows; no student sees them during fitting."""
import hashlib
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import time

import chess
import numpy as np

import capacity
from capacity_data import INPUT, check, edit, parse, verify
from measure import START
from recovery_route import DATA, LOCK, PARENT, audit, digest, load, save
from timed import HOME, OUT, PANEL, PILOT, exclude, games, key

SUITES = ("late","ordinary")
SEED, SIZE, CAP = 321225,96,65536
CONTROL = OUT/"d03-ref"
CALIBRATION = PILOT/"calibration/panel.json"


def inputs():
    return dict(seal=digest(DATA/"seal.json"),lock=digest(LOCK),script=digest(Path(__file__)),
                old=digest(PARENT/"data.json"),probe=digest(HOME/"trials/probe.c"))


def phase(b):
    return (b.knights|b.bishops).bit_count()+2*b.rooks.bit_count()+4*b.queens.bit_count()


def eligible(k,b):
    v = phase(b)
    return (7<=v<=9 if k=="late" else v>=16) and b.legal_moves.count()>=2 and not b.is_game_over(claim_draw=True)


def sample(archive):
    old = load(CALIBRATION)
    assert digest(archive)==old["archive"]
    used,_,hashes = exclude()
    hashes["D17"] = digest(PANEL)
    assert hashes==old["excluded"]
    hashes["D18"] = digest(CALIBRATION)
    for r in load(PANEL)["rows"]+old["rows"]:
        b = chess.Board()
        for m in r["moves"][:10]:
            b.push_uci(m)
        used.update([r["family"],key(b)])
        if "fen" in r:
            used.add(key(chess.Board(r["fen"])))
    excluded = {r["game"] for r in old["rows"]}
    pool = list(enumerate(games([archive])))
    assert len(pool)==old["games"]
    rng = random.Random(SEED)
    rng.shuffle(pool)
    clusters,rows = set(),[]
    for i,moves in pool:
        if i in excluded or len(moves)<26:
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
        suite = SUITES[len(rows)%2]
        choices = []
        for ply,m in enumerate(moves[10:-1],11):
            b.push(m)
            if ply>=12 and eligible(suite,b) and key(b) not in used:
                choices.append((ply,key(b),b.fen(),phase(b)))
        if not choices:
            continue
        ply,ident,fen,v = rng.choice(choices)
        rows.append(dict(suite=suite,game=i,cluster=cluster,family=family,opening=opening,fen=fen,
                         phase=v,eligible=len(choices),moves=[m.uci() for m in moves[:ply]]))
        clusters.add(cluster)
        used.update((family,opening,ident))
        if len(rows)==2*SIZE:
            break
    return dict(inputs=inputs(),rows=rows,seed=SEED,archive=old["archive"],games=len(pool),
                excluded=hashes,chess=chess.__version__)


def histories(panel):
    assert panel["inputs"]==inputs() and panel["seed"]==SEED
    rows = panel["rows"]
    assert len(rows)==len({r["cluster"] for r in rows})==len({r["game"] for r in rows})==2*SIZE
    out = {k:[] for k in SUITES}
    for i,r in enumerate(rows):
        k = r["suite"]
        b = chess.Board()
        assert k==SUITES[i%2] and len(r["moves"])>=12
        for ply,m in enumerate(r["moves"],1):
            b.push_uci(m)
            if ply in (6,8,10):
                assert key(b)==r[{6:"cluster",8:"family",10:"opening"}[ply]]
        assert eligible(k,b) and b.fen()==r["fen"] and r["phase"]==phase(b)
        out[k].append(r)
    return out


def binaries(tmp):
    eng = tmp/"engine"
    shutil.copytree(CONTROL/"heracles/engine",eng)
    main = (HOME/"trials/probe.c").read_text()
    def build(name,code):
        path = tmp/"probe.c"
        path.write_text(code)
        subprocess.run(["gcc","-O3","-std=c99",*load(CONTROL/"manifest.json")["flags"],"-I",eng,
                        path,"-o",tmp/name],check=True)
        return tmp/name
    stock = build("stock",main)
    # Same observation point and cadence as the two old panels. Only
    # the sampling counter survives search_clear_state() between roots.
    path = eng/"eval.c"
    code = edit(path.read_text(),"Score eval_position_lazy(", "static unsigned samples;\nScore eval_position_lazy(")
    path.write_text(edit(code,"    return eval_position(b);\n}",'''    Score score = eval_position(b);
    if (b->phase > 6 && ++samples % 97 == 0) {
        char fen[128];
        board_to_fen(b, fen, sizeof fen);
        fprintf(stderr, "%d %d %s\\n", beta, score, fen);
    }
    return score;
}'''))
    anchor = "        move_to_str(res.best_move, move);"
    return stock,build("stand",edit(main,anchor,anchor+'\n        fprintf(stderr,"#%u\\n",samples);'))


def check_trace(roots,trace):
    total = 0
    for root,line in zip(roots,trace,strict=True):
        move,_,_,nodes = line.split()[-4:]
        assert chess.Move.from_uci(move) in chess.Board(root["fen"]).legal_moves and 0<int(nodes)<=CAP
        total += int(nodes)
    return 2*total


def observe(exes,roots,exclude_keys):
    lines = ["\n".join(["!"+START,*("+"+m for m in r["moves"]),"?"]) for r in roots]
    stock,obs = [subprocess.run([exe,str(CAP)],text=True,check=True,capture_output=True,
                                input="\n".join(lines)+"\n") for exe in exes]
    assert not stock.stderr and stock.stdout==obs.stdout
    trace = stock.stdout.splitlines()
    counts = check_trace(roots,trace)
    events = obs.stderr.splitlines()
    marks = [int(s[1:]) for s in events if s.startswith("#")]
    assert len(marks)==SIZE and len(events)==SIZE+marks[-1]//97
    all_rows = np.zeros(marks[-1]//97,dtype=INPUT)
    keep = np.zeros(len(all_rows),dtype=bool)
    root = i = 0
    for s in events:
        if s.startswith("#"):
            assert i==marks[root]//97
            root += 1
        else:
            beta,ref,fen = s.split(maxsplit=2)
            keep[i] = parse(fen,all_rows[i]) not in exclude_keys
            all_rows[i]["root"],all_rows[i]["ref"],all_rows[i]["beta"] = root,int(ref),int(beta)
            i += 1
    assert i==len(all_rows) and (all_rows["bucket"]>=3).all()
    check(all_rows)
    rows = all_rows[keep]
    info = dict(eligible=marks[-1],per_root=np.diff([0,*marks]).tolist(),sampled=i,excluded=i-len(rows),
                roots=len(np.unique(rows["root"])),counts=counts,trace=trace,
                events=hashlib.sha256(obs.stderr.encode()).hexdigest(),
                retained=hashlib.sha256(rows.tobytes()).hexdigest())
    return rows,info


def prepare(archive):
    t0 = time.monotonic()
    audit()
    verify(CONTROL.name,"SprintAD")
    panel = sample(archive)
    save(DATA/"panel.json",panel)
    sets = histories(panel)
    t1 = time.monotonic()
    print("sampled",len(panel["rows"]),"distinct clusters",round(t1-t0,3),flush=True)
    with np.load(PARENT/"panels.npz") as prior:
        exclude_keys = {x.tobytes() for a in [capacity.inputs(),*prior.values()] for x in a["x"]}
    record = dict(panel=digest(DATA/"panel.json"),excluded_keys=len(exclude_keys))
    windows = {}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        exes = binaries(Path(tmp))
        record["binaries"] = {p.name:digest(p) for p in exes}
        for k,roots in sets.items():
            windows[k],record[k] = observe(exes,roots,exclude_keys)
            print(k,len(windows[k]),{f:record[k][f] for f in ("eligible","excluded","roots","counts")},flush=True)
    with (DATA/"windows.npz").open("xb") as f:
        np.savez_compressed(f,**windows)
    record.update(windows=digest(DATA/"windows.npz"),sampling_s=round(t1-t0,3),search_s=round(time.monotonic()-t1,3))
    save(DATA/"windows.json",record)
    validated()


def validated():
    info = load(DATA/"windows.json")
    assert info["panel"]==digest(DATA/"panel.json") and info["windows"]==digest(DATA/"windows.npz")
    sets = histories(load(DATA/"panel.json"))
    windows = dict(np.load(DATA/"windows.npz"))
    for k,roots in sets.items():
        r,a = info[k],windows[k]
        assert check_trace(roots,r["trace"])==r["counts"]
        assert a.dtype==INPUT and hashlib.sha256(a.tobytes()).hexdigest()==r["retained"]
        assert len(a)>=2000 and r["roots"]==len(np.unique(a["root"]))>=50
        assert sum(r["per_root"])==r["eligible"] and r["eligible"]//97==r["sampled"]==len(a)+r["excluded"]
        assert (a["bucket"]>=3).all() and (a["root"]<SIZE).all()
        check(a)
    assert sum(info[k]["counts"] for k in sets)<=25165824
    return windows


if __name__=="__main__":
    if not __debug__ or len(sys.argv) not in (1,2):
        raise SystemExit("use recovery_data.py [TWIC1611_ZIP] with assertions enabled")
    if len(sys.argv)>1:
        prepare(Path(sys.argv[1]))
    else:
        print({k:len(a) for k,a in validated().items()})
