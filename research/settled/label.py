"""Matched Stockfish and Patricia labels in isolated, shuffled UCI blocks."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

import chess
import numpy as np

from collect import ROOT,OUT,SPLIT,read,unpack,table,digest
from grade import board_after,ENGINES,LOCAL,OUT as PANEL

SEED=2026122710
BLOCK=256
NAMES=("root","hl","sl")


def make_design(d,roots,seed):
    slots=np.full((len(d),3),-1,dtype=np.int32)
    order=[]
    groups={}
    previous=-1
    for i,row in enumerate(d):
        j=int(row["id"])
        if j!=previous:
            assert j>previous
            seen={}
            previous=j
            group=groups.setdefault(roots[j]["cluster"],[])
        prefix=row["line"][:row["ply"]].tobytes()
        for col,k in enumerate(NAMES):
            if row[k]["kind"]:
                continue
            seq=prefix
            if col:
                seq+=row[k[0]+"line"][:row[k]["depth"]].tobytes()
            if seq not in seen:
                seen[seq]=len(order)
                group.append(len(order))
                order.append((i,col))
            slots[i,col]=seen[seq]
    assert (slots[:,0]>=0).all()
    rng=np.random.default_rng(seed)
    queues=list(groups.values())
    for queue in queues:
        rng.shuffle(queue)
    batches=[]
    while queues:
        rng.shuffle(queues)
        layer=[q.pop()for q in queues]
        batches.extend(layer[j:j+BLOCK] for j in range(0,len(layer),BLOCK))
        queues=[q for q in queues if q]
    ids=np.array(order,dtype=np.int32)
    offsets=np.cumsum([0]+[len(b)for b in batches],dtype=np.int32)
    permutation=np.array([i for b in batches for i in b],dtype=np.int32)
    return dict(slots=slots,ids=ids,offsets=offsets,index=permutation)


def design(split,d,roots,create=False):
    doc=ROOT/(split+"-design.npz")
    if create and not doc.exists():
        spec=make_design(d,roots,SEED+list(SPLIT).index(split))
        with doc.open("xb")as f:
            np.savez_compressed(f,**spec)
    with np.load(doc,allow_pickle=False)as f:
        spec=dict(f)
    assert len(spec["slots"])==len(d)
    order,ids=spec["index"],spec["ids"]
    assert np.array_equal(np.sort(order),np.arange(len(ids)))
    c=np.array([r["cluster"]for r in roots])[d["id"][ids[order,0]]]
    offsets=spec["offsets"]
    assert offsets[0]==0 and offsets[-1]==len(order)
    for a,b in zip(offsets,offsets[1:]):
        assert 0<b-a<=BLOCK and len(np.unique(c[a:b]))==b-a
    return spec


@lru_cache(maxsize=32768)
def uci(m):
    return unpack(m).uci()


def request(row,col,roots):
    target=NAMES[col]
    extra=[uci(int(m))for m in row["line"][:row["ply"]]]
    if col:
        extra.extend(uci(int(m))for m in row[target[0]+"line"][:row[target]["depth"]])
    line=roots[row["id"]]["past"]+extra
    # Fivefold repetition requires at least four cycles of four plies. The
    # public start was separately checked; this also covers 75 moves. Cases
    # with no legal move are handled via the engine's terminal response.
    stop=row[target]
    if stop["clock"]>=16 or stop["phase"]<=6:
        b=board_after(line)
        outcome=b.outcome()
        if outcome:
            price=0 if outcome.winner is None else (30000 if outcome.winner==b.turn else -30000)
            return (price,0,0,price,0,0)
    return " ".join(line)


def executable(k):
    url,_,pin=ENGINES[k]
    home=LOCAL/"bin/stockfish" if k=="S" else PANEL
    path=Path(os.getenv("PANEL_"+k,home/Path(url).name))
    if digest(path)!=pin:
        raise ValueError(path)
    return path


class Engine:
    def __init__(self,path):
        self.proc=subprocess.Popen([path],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL,bufsize=65536)
        self.send("uci")
        self.until(b"uciok")
        self.send("setoption name Threads value 1\nsetoption name Hash value 16\nisready")
        self.until(b"readyok")

    def send(self,text):
        self.proc.stdin.write((text+"\n").encode("ascii"))
        self.proc.stdin.flush()

    def line(self):
        z=self.proc.stdout.readline()
        if not z:
            raise RuntimeError("UCI engine exited")
        return z.strip()

    def until(self,marker):
        while self.line()!=marker:
            pass

    def close(self):
        try:
            self.proc.communicate(b"quit\n",timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.communicate()

    def one(self,line):
        if not isinstance(line,str):
            return line
        self.send("position startpos moves "+line+"\ngo depth 8")
        results={}
        while True:
            info=self.line()
            if info.startswith(b"bestmove"):
                if info.split()[1] in (b"(none)",b"0000",b"none",b"a1a1"):
                    b=board_after(line.split())
                    if not b.outcome():
                        raise RuntimeError(("Unexpected no move",line,info))
                    assert not b.is_check() # selected endpoints are unchecked
                    return 0,0,0,0,0,0
                if not results and board_after(line.split()).is_stalemate():
                    return 0,0,0,0,0,0
                break
            if b" score " not in info or b"bound" in info:
                continue
            fields=info.split()
            if b"depth" not in fields or b"nodes" not in fields:
                continue
            j=fields.index(b"score")+1
            cp=int(fields[j+1])
            if fields[j]==b"mate":
                cp=30000-cp if cp>0 else -30000-cp
            elif fields[j]!=b"cp":
                raise ValueError(info)
            depth=int(fields[fields.index(b"depth")+1])
            nodes=int(fields[fields.index(b"nodes")+1])
            if not depth:
                continue
            assert abs(cp)<=30000 and nodes>=0
            results[depth]=(cp,depth,nodes)
        if not results:
            raise RuntimeError(("Missing analysis",line))
        d=max(results)
        if d<8 and abs(results[d][0])<29000:
            b=board_after(line.split())
            if b.legal_moves.count()!=1:
                raise RuntimeError(("Early exit",b.fen(),results))
        return (*results.get(4,results[min(results,key=lambda z:abs(z-4))]),*results[d])

    def batch(self,lines):
        self.send("ucinewgame\nisready")
        self.until(b"readyok")
        return np.asarray([self.one(line)for line in lines],dtype="<i4")


def generate(split,teacher,workers=1,first=0,last=None):
    path=executable(teacher)
    f=ROOT/f"{split}-{teacher}.npz"
    if f.exists():
        raise FileExistsError(f)
    d=table(split)
    roots=read(ROOT/(split+".jsonl.gz"))
    spec=design(split,d,roots)
    offsets,order,ids=(spec[k]for k in ("offsets","index","ids"))
    last=len(offsets)-1 if last is None else last
    if not 0<=first<last<=len(offsets)-1:
        raise ValueError("Invalid block interval")
    folder=OUT/f"{split}-{teacher}-{digest(Path(__file__))[:12]}"
    folder.mkdir(exist_ok=True)
    signature=dict(engine=digest(path),design=digest(ROOT/(split+"-design.npz")),
                   pairs=read(ROOT/f"{split}-searches.jsonl.gz")[0]["sha"],
                   source=digest(Path(__file__)),depth=8,block=BLOCK)
    meta=folder/"spec.json"
    if meta.exists():
        assert json.loads(meta.read_text())==signature
    else:
        meta.write_text(json.dumps(signature,indent=2))

    def lines(i):
        return [request(d[row],col,roots)for row,col in ids[order[offsets[i]:offsets[i+1]]]]
    def filename(i):
        return folder/f"{i:06d}.npy"
    def block(i,e):
        if filename(i).exists():
            return
        result=e.batch(lines(i))
        dest=filename(i)
        with dest.with_suffix(".tmp").open("wb")as out:
            np.save(out,result,allow_pickle=False)
        dest.with_suffix(".tmp").replace(dest)

    def work(j):
        e=Engine(path)
        try:
            for i in range(first+j,last,workers):
                try:
                    block(i,e)
                except (RuntimeError,BrokenPipeError)as exc:
                    print("retry",split,teacher,i,exc,flush=True)
                    e.close()
                    e=Engine(path)
                    block(i,e)
                if i==first:
                    other=Engine(path)
                    try:
                        repeat=other.batch(lines(i))
                        assert np.array_equal(np.load(filename(i)),repeat)
                    finally:
                        other.close()
        finally:
            e.close()

    started=time.monotonic()
    print(split,teacher,"distinct positions",len(ids),"blocks",len(offsets)-1,flush=True)
    with ThreadPoolExecutor(workers)as pool:
        list(pool.map(work,range(workers)))
    if first or last!=len(offsets)-1:
        count=offsets[last]-offsets[first]
        elapsed=time.monotonic()-started
        print(split,teacher,first,last,int(count),"positions",round(elapsed,1),"seconds",
              round(count/elapsed,1),"per second",flush=True)
        return
    results=np.zeros((len(ids),6),dtype="<i4")
    for i,(a,b)in enumerate(zip(offsets,offsets[1:])):
        y=np.load(filename(i),allow_pickle=False)
        assert y.shape==(b-a,6)
        results[order[a:b]]=y
    with f.open("xb")as out:
        np.savez_compressed(out,scores=results)
    metadata=dict(signature,questions=len(ids),sha=digest(f),positions=int(sum(results[:,4]>0)),
                  short4=int(sum(results[:,1]!=4)),short8=int(sum(results[:,4]!=8)),
                  work=int(results[:,5].sum()))
    f.with_suffix(".json").write_text(json.dumps(metadata,indent=2)+"\n")
    print(split,teacher,metadata,round(time.monotonic()-started,1),"seconds",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("splits",nargs="+",choices=tuple(SPLIT))
    p.add_argument("--design",action="store_true")
    p.add_argument("--engine",choices=("S","P"))
    p.add_argument("-j",type=int,default=1)
    p.add_argument("--first",type=int,default=0)
    p.add_argument("--last",type=int)
    a=p.parse_args()
    for split in a.splits:
        if a.design:
            spec=design(split,table(split),read(ROOT/(split+".jsonl.gz")),create=True)
            print(split,len(spec["ids"]),len(spec["offsets"])-1,flush=True)
        if a.engine:
            generate(split,a.engine,a.j,a.first,a.last)
