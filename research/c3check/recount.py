"""Reconstruct all six requested results independently from their archives."""
from collections import Counter, defaultdict
import json
import math
import chess
import numpy as np
from inputs import OUT, C3, archive, starts, parse, settings


def elo(p):
    return 400*math.log10(p/(1-p))


def selfplay(tag,book,first,n,cap):
    h,rows=archive(tag)
    assert (h["book"],h["first"],h["n"],h["cap_a"],h["cap_b"])==(book,first,n,cap,cap)
    assert not h.get("forget",False)
    roots=starts(book,first,n)
    assert sorted(x["id"] for x in rows)==list(range(first,first+n))
    by_family=defaultdict(list)
    scores,ends=Counter(),Counter()
    counts=[0,0]
    plies=0
    for row in rows:
        start=roots[row["id"]-first]
        assert start["cluster"]==row["cluster"]
        turns=[0,0]
        for side in (0,1):
            board=chess.Board(start["fen"])
            assert board.is_valid() and board.turn==chess.WHITE
            moves=row["moves"][side].split()
            assert 0<len(moves)<=400
            for ply,m in enumerate(moves):
                assert m!="0000"
                board.push_uci(m)
                turns[side^(ply%2)]+=1
            end=board.outcome(claim_draw=True)
            if end is None:
                assert len(moves)==400
                reason,score="cap",1
            else:
                reason=end.termination.name
                score=1 if end.winner is None else 2*int(end.winner==(side==0))
            assert (reason,score)==(row["end"][side],row["score"][side]),(tag,row["id"],side)
            ends[reason]+=1
            scores[score]+=1
            plies+=len(moves)
        for i,(moves,depth,work) in enumerate(row["work"]):
            assert moves==turns[i] and moves<=work<=moves*cap and moves<=depth<=moves*63
            counts[i]+=work
        by_family[row["cluster"]].append(sum(row["score"])/4)
    p=(scores[2]+scores[1]/2)/(2*n)
    k=len(by_family)
    variance=sum((sum(g)-p*len(g))**2 for g in by_family.values())*k/(k-1)/n**2
    spread=1.96*math.sqrt(variance)
    return dict(wdl=[scores[2],scores[1],scores[0]],families=k,plies=plies,work=counts,
                ends=dict(ends),elo=[round(elo(x),3) for x in (p,p-spread,p+spread)])


def strangers(tag):
    h,rows=archive(tag)
    first=512 if tag=="S1" else 1024
    variants=["3.6","C2"] if tag=="S1" else ["3.6","C2","C3"]
    ops=["ethereal","stockfish"]
    assert h["design"]==dict(book="dev",first=first,n=512,cap=65536,players=variants,
                              levels=dict(ethereal=12,stockfish=3600))
    roots=starts("dev",first,512)
    assert len(rows)==len(variants)*2*512
    groups=defaultdict(Counter)
    sizes=Counter(s["cluster"] for s in roots)
    outcomes=defaultdict(Counter)
    seen=set()
    for g in rows:
        i,op,v=g["row"],g["opponent"],g["player"]
        assert 0<=i<512 and op in ops and v in variants and (i,op,v) not in seen
        seen.add((i,op,v))
        assert roots[i]["cluster"]==g["cluster"]
        assert len(g["score"])==len(g["end"])==len(g["plies"])==2
        for side,(score,end,n) in enumerate(zip(g["score"],g["end"],g["plies"])):
            assert 1<=n<=400
            if end=="CHECKMATE":
                assert score==2*int(n%2!=side)
            else:
                assert score==1 and end in ("cap","FIFTY_MOVES","INSUFFICIENT_MATERIAL",
                                            "THREEFOLD_REPETITION","STALEMATE")
                if end=="cap": assert n==400
            outcomes[op,v][score]+=1
            groups[g["cluster"]][op,v]+=score
    keys=[(op,v) for op in ops for v in variants]
    summary={op+" "+v:[outcomes[op,v][i] for i in (2,1,0)] for op,v in keys}
    families=sorted(sizes)
    den=np.array([4*sizes[k] for k in families])
    num=np.array([[groups[k][key] for key in keys] for k in families])
    # Preserve the published paired family bootstrap, using blocks for memory.
    rng=np.random.default_rng(1)
    prob=[num.sum(axis=0)/den.sum()]
    for _ in range(100):
        sample=rng.integers(len(families),size=(100,len(families)))
        prob.extend(num[sample].sum(axis=1)/den[sample].sum(axis=1)[:,None])
    p=np.array(prob).reshape(-1,2,len(variants))
    rating=400*np.log10(p/(1-p))
    for v in range(1,len(variants)):
        for w in range(v):
            diff=rating[:,:,v]-rating[:,:,w]
            avg=diff.mean(axis=1)
            summary[variants[v]+" vs "+variants[w]]=dict(
                elo_by_opponent=diff[0].round(3).tolist(),
                equal_weight=[round(float(avg[0]),3),*np.percentile(avg[1:],[2.5,97.5]).round(3).tolist()])
    return dict(pairs=len(rows),families=len(families),plies=sum(sum(g["plies"]) for g in rows),results=summary)


def main():
    assert __debug__
    settings()
    c1,c2,c3,l36=[archive(t)[0] for t in ("C1","C2","C3","L36")]
    assert c1["b"]=="" and parse(c2["b"])==dict(parse(c1["a"]),exe="f2-x1")
    assert parse(c2["a"])==parse(l36["a"]) and parse(l36["b"])==dict(exe="f2-x1",rc=0)
    assert parse(c3["b"])==dict(parse(c2["a"]),exe="f3-wise4t")
    assert parse(c3["a"])==dict(C3,exe="f3-p17g2")
    report={}
    for t in ("S1","S2","C3","L36","C1","C2"):
        if t.startswith("S"):
            result=strangers(t)
        else:
            result=selfplay(t,"dev2" if t=="C3" else "dev",
                            dict(C1=4096,C2=10240,C3=4096,L36=0)[t],
                            1024 if t=="L36" else 2048,163840 if t=="L36" else 65536)
        print(t,result,flush=True)
        report[t]=result
    OUT.mkdir(exist_ok=True)
    (OUT/"archives.json").write_text(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
