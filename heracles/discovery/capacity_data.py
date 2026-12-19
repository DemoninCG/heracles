#!/usr/bin/env python3
"""D23: actual two-view board inputs, archived targets and frozen stand-pat windows."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

from tail import DATA as TAIL, HERE, HOME, OUT, GOLDEN, PILOT, arrays, decode, lut, fixtures, digest, edit, load, save
from integer import QQ, ROW
from handoff import verify
from owner import ROOT

LOCK = PILOT/"capacity.md"
DATA = PILOT/"capacity"
WORK = OUT/"d23"
N_TRAIN, N_DRIFT = 262144, 32768
EPDS = [QQ/(name+"_E.epd") for name in ("base","targeted","main")]
FE = arrays((HOME/"engine/nnue_data.h").read_text())
AD = dict(FE,**{k:np.array(v) for k,v in load(GOLDEN/"AD.json").items()})
INPUT = np.dtype([("x","<u2",(2,32)),("bucket","u1"),("side","u1"),("mat","<i2"),
                  ("ref","<i2"),("label","<i2"),("result","<i2"),("root","<u2"),
                  ("kind","<i2"),("beta","<i2")])
assert INPUT.itemsize==144


def pin():
    return dict(lock=digest(LOCK),states=digest(TAIL/"states.json"),
                parent=digest(GOLDEN/"AD.json"),extract=digest(Path(__file__)))


def parse(fen,row):
    text,turn = fen.split()[:2]
    pieces = []
    sq = 56
    for ch in text:
        if ch=="/":
            sq -= 16
        elif ch.isdigit():
            sq += int(ch)
        else:
            pieces.append(("PNBRQKpnbrqk".index(ch),sq))
            sq += 1
    assert sq==8 and len(pieces)<=32 and turn in ("w","b")
    black = turn=="b"
    row["side"] = black
    phase = sum((0,1,1,2,4,0)[p%6] for p,s in pieces)
    row["bucket"] = sum(phase>=v for v in (1,4,7,10,13,16,20))
    row["mat"] = sum((94,338,353,518,981,0)[p%6]*(1 if (p>=6)==black else -1)
                     for p,s in pieces)
    x = row["x"]
    x.fill(768)
    for i,color in enumerate((black,not black)):
        king, = [s for p,s in pieces if p==5+6*color]
        mask = (56 if color else 0) ^ (7 if king&4 else 0)
        x[i,:len(pieces)] = sorted(((p+6*color)%12)*64+(s^mask) for p,s in pieces)
    return x.tobytes()


def predict(rows,weights,bias,a,terms=False):
    """Integer reference, independent of the compiled student trainer."""
    w = np.vstack([weights,np.zeros(48,dtype=np.int16)]).astype(np.int16)
    t = lut(a)
    k = rows["bucket"]
    q = np.empty((len(rows),96),dtype=np.uint8)
    for i in range(0,len(rows),2048):
        block = rows["x"][i:i+2048]
        acc = w[block].sum(axis=2,dtype=np.int32)+bias
        q[i:i+len(block)] = acc.reshape(-1,96).clip(0,127)
    values = t[k[:,None],np.arange(96),q]
    if terms:
        return values[:,:48]+values[:,48:]
    total = a["NNUE_B1"][k].astype(np.int64)+values.sum(1)
    return q,total//16+rows["mat"]


def check(rows,old=None):
    w = decode(FE)
    if old is not None:
        for key in ("side","bucket","mat","label","result"):
            np.testing.assert_array_equal(rows[key],old[key])
        q,cp = predict(rows,w,FE["NNUE_B0"],FE)
        np.testing.assert_array_equal(q,old["q"])
        np.testing.assert_array_equal(cp,old["raw"])
    _,cp = predict(rows,w,AD["NNUE_B0"],AD)
    if old is not None:
        rows["ref"] = cp
    else:
        np.testing.assert_array_equal(cp,rows["ref"])


def visits():
    points = load(OUT/"sample.json")["points"]
    valid = {tuple(x[:3]) for x in map(json.loads,(OUT/"labels.jsonl").read_text().splitlines())
             if x[-1] in ("wdl","logistic")}
    old = np.load(OUT/"visits.npy")
    rows = np.zeros(len(old),dtype=INPUT)
    assert old.dtype==ROW and len(rows)==19261
    keys = set()
    i = 0
    for root,kind,_,fen in points:
        if ("sf",8,fen) not in valid or ("pat",6,fen) not in valid:
            continue
        keys.add(parse(fen,rows[i]))
        rows[i]["root"],rows[i]["kind"] = root,kind
        i += 1
    assert i==len(rows)
    rows["label"],rows["result"] = old["label"],old["result"]
    check(rows,old)
    return rows,keys


def draw(keys):
    old = np.memmap(OUT/"anchors.raw",dtype=ROW,mode="r")
    assert len(old)==5570969
    n = N_TRAIN+N_DRIFT
    order = np.random.default_rng(321224).permutation(len(old))
    # Read EPD bytes sequentially but admit examples in permutation order.
    sources = {}
    keep = set(order[:2*n].tolist())
    j = 0
    for path in EPDS:
        with path.open("rb") as f:
            for line in f:
                if j in keep:
                    sources[j] = line
                j += 1
    assert j==len(old)
    rows = np.zeros(n,dtype=INPUT)
    indices = []
    for j,idx in enumerate(order):
        r = rows[len(indices)]
        fen,y,z = sources[int(idx)].decode("ascii").split("|")
        key = parse(fen,r)
        if key in keys:
            continue
        keys.add(key)
        r["label"],r["result"] = int(y),int(z)
        indices.append(idx)
        if len(indices)==n:
            break
    assert len(indices)==n
    indices = np.array(indices,dtype="<i4")
    check(rows,old[indices])
    return rows,dict(indices=hashlib.sha256(indices.tobytes()).hexdigest(),discarded=j+1-n)


def windows():
    # The hook is *after* material-only decisions. No second evaluation.
    src = OUT/"d03-ref"
    verify(src.name,"SprintAD")
    rec,sets = {},{}
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        tree = Path(tmp)
        eng = tree/"engine"
        shutil.copytree(src/"heracles/engine",eng)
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
        code = (HOME/"trials/probe.c").read_text()
        anchor = "        move_to_str(res.best_move, move);"
        (tree/"probe.c").write_text(edit(code,anchor,anchor+'\n        fprintf(stderr,"#%u\\n",samples);'))
        exe = tree/"stand"
        subprocess.run(["gcc","-O3","-std=c99",*load(src/"manifest.json")["flags"],"-I",eng,
                        tree/"probe.c","-o",exe],check=True)
        rec["exe"] = digest(exe)
        for key,spec in fixtures().items():
            if key=="transfer":
                continue
            p = subprocess.run([exe,str(spec["nodes"])],text=True,capture_output=True,check=True,
                               input="\n".join(spec["lines"])+"\n")
            assert p.stdout.splitlines()==spec["host"]
            roots = [int(s[1:]) for s in p.stderr.splitlines() if s.startswith("#")]
            assert len(roots)==len(spec["host"])
            rows = np.zeros(roots[-1]//97,dtype=INPUT)
            root = i = 0
            for line in p.stderr.splitlines():
                if line.startswith("#"):
                    assert i==roots[root]//97
                    root += 1
                    continue
                beta,score,fen = line.split(maxsplit=2)
                parse(fen,rows[i])
                rows[i]["root"],rows[i]["ref"],rows[i]["beta"] = root,int(score),int(beta)
                i += 1
            assert i==len(rows) and (rows["bucket"]>=3).all()
            check(rows)
            rec[key] = dict(counts=sum(int(s.split()[-1]) for s in spec["host"]),samples=i,
                            eligible=roots[-1],per_root=np.diff([0,*roots]).tolist(),
                            events=hashlib.sha256(p.stderr.encode()).hexdigest())
            sets[key] = rows
    assert sum(rec[k]["counts"] for k in sets)==14533916
    return rec,sets


def prepare():
    t0 = time.monotonic()
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    subprocess.run([sys.executable,HERE/"tail_check.py"],check=True)
    WORK.mkdir(exist_ok=False)
    DATA.mkdir(exist_ok=False)
    files = [*EPDS,*(OUT/s for s in ("anchors.raw","sample.json","labels.jsonl","visits.npy"))]
    info = dict(inputs=pin(),numpy=np.__version__,sources={f.name:digest(f) for f in files})
    current,keys = visits()
    print("Visit inputs checked",len(current),len(keys),flush=True)
    old,draw_info = draw(keys)
    np.save(WORK/"train.npy",old[:N_TRAIN])
    info.update(draw=draw_info,train=digest(WORK/"train.npy"))
    print("Actual EPD features checked",len(old),draw_info,flush=True)
    info["stand"],tests = windows()
    tests.update(visits=current,drift=old[N_TRAIN:])
    np.savez_compressed(DATA/"panels.npz",**tests)
    info.update(panels=digest(DATA/"panels.npz"),seconds=round(time.monotonic()-t0,3))
    save(DATA/"data.json",info)
    print({k:len(v) for k,v in tests.items()},info["seconds"])


if __name__=="__main__":
    if not __debug__ or sys.argv[1:]!=["prepare"]:
        raise SystemExit("use capacity_data.py prepare with assertions enabled")
    prepare()
