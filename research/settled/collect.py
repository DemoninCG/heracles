"""Deterministic matched positions with their H and S tactical witnesses."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import chess
import numpy as np

from families import HERE,ROOT,OUT,SPLIT,read,write
from live_build import build
from run import NET,NET_HASH,prefix

EXE=OUT/("collect.exe" if os.name=="nt"else "collect")
STOP=np.dtype([(k,"<i2")for k in "h s mat phase side rights ep clock kind depth".split()]+[("pc","u1",64)])
ROW=np.dtype([(k,"<i2")for k in "id cell draw member node beta ply observed live returned_h returned_s iteration".split()]
             +[("line","<u2",64),("hline","<u2",4),("sline","<u2",4),
               ("root",STOP),("hl",STOP),("sl",STOP)])
assert STOP.itemsize==84 and ROW.itemsize==420


def digest(f):
    with f.open("rb")as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def table(split):
    path=OUT/(split+".pairs")
    header=read(ROOT/(split+"-searches.jsonl.gz"))[0]
    assert digest(path)==header["sha"]
    return np.memmap(path,dtype=ROW,mode="r")


def unpack(m):
    m=int(m)
    a,b=m&119,(m>>8)&119
    p=2+((m>>10)&2)+((m>>3)&1)if m&128 else None
    return chess.Move((a&7)+((a>>4)<<3),(b&7)+((b>>4)<<3),promotion=p)


def check_stop(board,stop):
    assert int(board.turn==chess.BLACK)==stop["side"] and board.halfmove_clock==stop["clock"]
    p=np.zeros(64,dtype=np.uint8)
    for sq,pc in board.piece_map().items():
        p[sq]=pc.piece_type + 8*(not pc.color)
    assert np.array_equal(p,stop["pc"])
    assert board.is_check()==bool(stop["kind"]in (2,3,4))
    rights=(board.has_kingside_castling_rights(True)+2*board.has_queenside_castling_rights(True)
            +4*board.has_kingside_castling_rights(False)+8*board.has_queenside_castling_rights(False))
    assert rights==stop["rights"]
    if board.has_legal_en_passant():
        s=board.ep_square
        assert stop["ep"]==s+(s&56)


def trace(start,row):
    b=chess.Board(start["fen"])
    for m in row["line"][:row["ply"]]:
        b.push_uci(unpack(m).uci())
    check_stop(b,row["root"])
    for stop in ("hl","sl"):
        p=b.copy()
        for m in row[stop[0]+"line"][:row[stop]["depth"]]:
            p.push_uci(unpack(m).uci())
        check_stop(p,row[stop])


def generate(rows,path):
    text="".join(f"{r['id']}\t{prefix(r)}"for r in rows)
    r=subprocess.run([EXE,NET,"lessons",path],input=text,text=True,stdout=subprocess.PIPE,check=True)
    logs=list(map(json.loads,r.stdout.splitlines()))
    assert [r[0]for r in logs]==[r["id"]for r in rows]
    assert path.stat().st_size==ROW.itemsize*2*sum(v[1]for v in logs)
    return logs


def audit(d,cases,logs):
    assert np.array_equal(np.bincount(d["id"],minlength=len(cases)),[2*row[1]for row in logs])
    a,b=d[::2],d[1::2]
    for key in ("id","beta","cell","draw","iteration"):
        assert np.array_equal(a[key],b[key])
    assert np.all(a["line"][:,0]!=b["line"][:,0])
    assert np.all(a["member"]==0)and np.all(b["member"]==1)
    assert np.all((a["cell"]>>1)==((a["ply"]^b["ply"])&1))
    assert np.all((a["cell"]&1)==((a["observed"]>=a["beta"])!=(b["observed"]>=b["beta"])))
    assert np.all(abs(d["observed"]-d["beta"])<=160)
    for k in ("h","s"):
        leaf=d[k+"l"]
        assert np.array_equal(d["returned_"+k],leaf[k]*(1-2*(leaf["depth"]&1)))
        assert np.all(d["returned_"+k]>=d["root"][k])
    # Every prefix was reconstructed by the C observer, including unique
    # child-key checks. Repeat a deterministic sample with python-chess.
    for i in np.random.default_rng(826).choice(len(d),size=min(2048,len(d)),replace=False):
        trace(cases[d[i]["id"]],d[i])
    return dict(turns=len(cases),pairs=len(a),cells=np.bincount(a["cell"],minlength=4).tolist(),
                aliases=int(np.count_nonzero(d["root"]["h"]*(1-2*(d["ply"]&1))!=d["observed"])),
                Hdepth=np.bincount(d["hl"]["depth"],minlength=5).tolist(),
                Sdepth=np.bincount(d["sl"]["depth"],minlength=5).tolist(),
                calls=sum(x[2]for x in logs),neural=sum(x[3]for x in logs))


def produce(split,recreate=False):
    dest=ROOT/f"{split}-searches.jsonl.gz"
    if dest.exists() and not recreate:
        raise FileExistsError(dest)
    cases=read(ROOT/f"{split}.jsonl.gz")
    folder=OUT/split
    folder.mkdir(exist_ok=True)
    spec={"executable":digest(EXE),"inputs":digest(ROOT/f"{split}.jsonl.gz"),"chunk":256}
    config=folder/"spec.json"
    if config.exists():
        assert json.loads(config.read_text())==spec
    else:
        config.write_text(json.dumps(spec))
    logs=[]
    final=OUT/(split+".pairs")
    with final.with_suffix(".tmp").open("wb")as stream:
        for i in range(0,len(cases),256):
            file=folder/f"{i}.pairs"
            record=folder/f"{i}.json"
            if not record.exists():
                entries=generate(cases[i:i+256],file)
                tmp=record.with_suffix(".tmp")
                tmp.write_text(json.dumps([digest(file),entries]))
                tmp.replace(record)
            sha,entries=json.loads(record.read_text())
            assert digest(file)==sha
            logs.extend(entries)
            with file.open("rb")as f:
                shutil.copyfileobj(f,stream)
    final.with_suffix(".tmp").replace(final)
    d=np.memmap(final,mode="r",dtype=ROW)
    info=dict(sha=digest(final),**audit(d,cases,logs))
    if recreate:
        assert read(dest)==[info,*logs]
    else:
        write(dest,[info,*logs])
    print(split,info,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",action="store_true")
    p.add_argument("--trial",action="store_true")
    p.add_argument("--recreate",action="store_true")
    p.add_argument("splits",nargs="*")
    a=p.parse_args()
    assert set(a.splits)<=set(SPLIT)
    assert digest(NET)==NET_HASH
    OUT.mkdir(exist_ok=True)
    if a.build:
        build(EXE)
    if a.trial:
        cs=read(ROOT/"fit.jsonl.gz")[:64]
        logs=generate(cs,OUT/"trial.pairs")
        print("trial",audit(np.fromfile(OUT/"trial.pairs",dtype=ROW),cs,logs),flush=True)
    for split in a.splits:
        produce(split,a.recreate)
