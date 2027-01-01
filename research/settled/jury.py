"""Independent cold judgments of the original measurement endpoints."""

import argparse
from collections import OrderedDict
import json
import sys
import time

import chess
import chess.engine

from label import ROOT,OUT,read,uci,digest,table,executable,np
from families import HERE,write
sys.path.insert(0,str(HERE.parent/"verdicts"))
from judges import evaluate,engine
from grade import key,board_after

DEPTH=12


def histories():
    roots=read(ROOT/"measure.jsonl.gz")
    d=table("measure")
    cases=[]
    for row in d:
        extra=[uci(int(m))for m in row["line"][:row["ply"]]]
        line=roots[row["id"]]["past"]+extra
        cases.append((key(line),line))
    result=OrderedDict()
    sizes=[]
    for mask in (d["draw"]<2,d["draw"]>=2):
        for i in np.flatnonzero(mask):
            k,moves=cases[i]
            old=result.setdefault(k,moves)
            assert old==moves
        sizes.append(len(result))
    assert np.all(d["draw"][::2]==d["draw"][1::2])
    return result,sizes,np.array([k for k,line in cases]),int((d["draw"][::2]<2).sum())


def test(engine_name):
    original=read(HERE.parent/f"verdicts/{engine_name}.jsonl.gz")
    from sample import histories as prior
    lines=prior()
    with engine(engine_name)as e:
        for r in original[:16]:
            z=evaluate(e,lines[r["key"]],(DEPTH,))
            assert z==r["scores"],(r,z)
    print(engine_name,"first 16 historical judgments repeated exactly",flush=True)


def run(name,sequence,amount,meta):
    dest=OUT/("ref-"+name)
    dest.mkdir(exist_ok=True)
    pin=dest/"spec.json"
    if pin.exists():
        assert json.loads(pin.read_text())==meta
    else:
        pin.write_text(json.dumps(meta))
    taken=[]
    jobs=list(sequence.items())
    start=time.monotonic()
    last=amount
    while len(taken)<last:
        i=len(taken)
        chunk=dest/f"{i:06d}.json"
        if not chunk.exists():
            break
        rows=json.loads(chunk.read_text())
        assert 0<len(rows)<=128
        assert [r[0]for r in rows]==[k for k,_ in jobs[i:i+len(rows)]]
        taken.extend(rows)
    print(name,"resume",len(taken),"of",last,flush=True)
    failures=set()
    while len(taken)<last:
        with engine(name)as e:
            while len(taken)<last:
                i=len(taken)
                rows=[]
                try:
                    for k,moves in jobs[i:min(last,i+128)]:
                        v=evaluate(e,moves,(DEPTH,))[str(DEPTH)]
                        cp,depth,n,pv=v
                        b=board_after(moves)
                        assert abs(cp)<=30000 and n>=0
                        if not depth:
                            assert b.outcome()
                        else:
                            assert pv and chess.Move.from_uci(pv)in b.legal_moves
                            assert depth==DEPTH or abs(cp)>=29000 or b.legal_moves.count()==1
                        rows.append([k,*v])
                except (chess.engine.EngineError,TimeoutError,RuntimeError)as exc:
                    if k in failures:raise
                    print(name,"retry",k,str(exc)[:140],flush=True)
                    failures.add(k)
                    break
                output=dest/f"{i:06d}.json"
                temp=output.with_suffix(".tmp")
                temp.write_text(json.dumps(rows,separators=(",",":")))
                temp.replace(output)
                taken.extend(rows)
                if len(taken)%4096==0:
                    print(name,len(taken),"of",last,round(time.monotonic()-start,2),flush=True)
    repeat=[r for r in taken if r[2]][:16]
    with engine(name)as e:
        for k,*v in repeat:
            assert evaluate(e,sequence[k],(DEPTH,))[str(DEPTH)]==v
    assert len(repeat)==16
    print(name,"replays passed",len(repeat),"seconds",round(time.monotonic()-start,1),flush=True)
    return taken[:amount]


def destination(name,subset=False):
    return ROOT/("jury-"+name+("-subset"if subset else "")+".jsonl.gz")


def grades(name,keys=None,subset=False):
    if keys is None:keys=histories()[2]
    spec,*rows=read(destination(name,subset))
    lookup={k:v for k,v,d,n,m in rows}
    assert len(lookup)==spec["n"]==len(rows)
    # The inspector scores are White POV. Convert to public root POV.
    d=table("measure")
    roots=read(ROOT/"measure.jsonl.gz")
    sign=np.array([1-2*(len(r["past"])%2)for r in roots])[d["id"]]
    values=np.array([lookup.get(k,0) for k in keys],dtype=int)*sign
    if subset:
        values=values[d["draw"]<2]
    return values[::2]-values[1::2]


def majority(threshold=20,subset=False):
    keys=histories()[2]
    a,b=[grades(k,keys,subset)for k in ("R","V")]
    vote=(np.sign(a)==np.sign(b))&(abs(a)>=threshold)&(abs(b)>=threshold)
    return np.sign(a)*vote


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+",choices=("R","V"))
    p.add_argument("--run",action="store_true")
    p.add_argument("--subset",action="store_true")
    p.add_argument("--check",action="store_true")
    a=p.parse_args()
    seq,sizes,keys,pairs=histories()
    print("Distinct questions",sizes,"nested pairs",pairs,"total",len(keys)//2,flush=True)
    for k in a.names:
        if a.check:test(k)
        f=destination(k,a.subset)
        pin=dict(engine=k,sha=digest(executable(k)),depth=DEPTH,threads=1,hash=16,
                 index=digest(ROOT/"measure-searches.jsonl.gz"),pgn=digest(ROOT/"measure.jsonl.gz"),
                 chess=chess.__version__,source=digest(HERE.parent/"verdicts/judges.py"))
        n=sizes[0 if a.subset else 1]
        if a.run and not f.exists():
            data=run(k,seq,n,pin)
            write(f,[dict(pin,n=n),*data])
        if f.exists():
            meta,*data=read(f)
            assert meta==dict(pin,n=n) and len(data)==n
            assert [r[0]for r in data]==list(seq)[:n]
            print(k,"nodes",sum(r[3]for r in data),"short",sum(r[2]!=DEPTH for r in data))
