"""Read-only evidence audit. No checkout of X01, engine binaries, model calls or ROM.

The timed-game mode requires python-chess and scipy. The decision checks
use Python's standard library, WDL ledgers and the 96 recorded FE outputs.
"""
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
DATA=HERE/"evidence"
GRID=[-48,-16,-4,0,4,16,48]
assert __debug__


def record(name):
    path=DATA/name
    return json.loads(gzip.open(path).read() if name.endswith(".gz") else path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_files():
    lines=(HERE/"SHA256SUMS").read_text().splitlines()
    for row in lines:
        h,name=row.split("  ",1)
        assert sha(HERE/name)==h,name
    print(len(lines),"file hashes")


def confidence(values,keys,expected):
    mean=math.fsum(values)/len(keys)
    sums=Counter()
    for i,x in zip(keys,values,strict=True):
        sums[i]+=x-mean
    assert abs(mean*100-expected["pp"])<1e-9 and len(sums)==256
    se=math.sqrt(sum(s*s for s in sums.values())*256/255)/len(keys)
    for sign,bound in zip((-1,1),expected["ci"],strict=True):
        assert abs(100*(mean+sign*1.9693105699*se)-bound)<1e-6
    assert sum(x>=.10-1e-12 for x in values)==expected["wins10"]
    assert sum(x<=-.10+1e-12 for x in values)==expected["losses10"]


def choices(r):
    return [x[0] for x in r[12]]


def evidence():
    models=record("models.json")["programs"]
    p=models["raw"]
    assert p==models["mixed"] and p["features"]==["q24","q80","q5"]
    assert len(p["outer"])==len(p["inner"])==64
    assert set(p["outer"])<=set(range(7)) and set(p["inner"])<=set(range(8))
    rows=record("check.json.gz")
    allsite=record("check-all.json.gz")
    assert allsite["models"]==sha(DATA/"models.json")
    result=record("check-summary.json")
    tagged=iter(record("persist.json.gz")["rows"])
    sf=record("check-price.json.gz")["values"]
    more=record("check-more.json.gz")["values"]
    assert not sf.keys() & more.keys()
    sf.update(more)
    assert not any(v[-1]=="bound" for v in sf.values())
    review=record("review.json.gz")["values"]
    flags=record("final-flags.json.gz")
    assert len(review)==len(flags["flags"])==4828
    for v,f in zip(review.values(),flags["flags"],strict=True):
        assert bool(any(f))==(v[-1]=="bound") and not f[-1]
    seen=set()
    keys,matched,leverage,local,global_,pat=[],[],[],[],[],[]
    k=1+allsite["arms"].index("raw")
    traffic=Counter()
    changes=Counter()
    for r,a in zip(rows,allsite["rows"],strict=True):
        i,leg,j,hist,base,deep,n=r[:7]
        assert 768<=i<1024 and leg in (0,1) and 4<=j<56 and len(hist.split())==10+j
        assert (i,leg,j) not in seen and a[0]==base
        seen.add((i,leg,j))
        keys.append(i)
        def value(move,ledger):
            if move==base[0]:
                return 0
            s="moves "+hist+" "
            return ledger[s+base[0]][1]-ledger[s+move][1]
        global_.append(value(a[k][0],sf))
        pat.append(value(a[k][0],review))
        for name,out in zip(allsite["arms"],a[1:],strict=True):
            changes[name]+=int(out[0]!=base[0])
        if len(r)==7:
            continue
        ident,node,d,ply,kind,alpha,beta,score,side,lo,hi=r[7]
        assert 0<abs(ident)<=n and 1<=node<=1536
        assert base[1]==(score if ident>0 else -score) and (ident>0)==(side==j%2)
        assert r[9]>6 and len(r[12])==7 and r[12][3]==base
        if len(r)>13:
            assert len(r)==16 and r[13][2]==d and r[13][8]==side
            assert r[13][-2:]!=[lo,hi]
            target=any(r[12][v][0]!=base[0] for v in (0,6))
            control=any(v[0]!=base[0] for v in r[14:])
            matched.append(i)
            leverage.append(int(target)-int(control))
            traffic["target"]+=target
            traffic["control"]+=control
        q=bytes.fromhex(r[11])
        assert len(q)==96 and max(q)<=127
        u,v,w=[min(7,q[t]//8) for t in (24,80,5)]
        action=p["outer"][8*p["inner"][8*u+v]+w]
        pred=choices(r)[action]
        local.append((i,value(pred,sf)))
        fork=next(tagged)
        assert fork[0][0]==base and fork[-1][0]==a[k]
        for name,turn in zip(("base","first","cell","code","all"),fork,strict=True):
            if pred!=base[0]:
                traffic[name]+=int(turn[0][0]==pred)
            else:
                traffic[name+"new"]+=int(turn[0][0]!=base[0])
    assert next(tagged,None) is None and len(rows)==13200
    assert [traffic["target"],traffic["control"]]==result["trace"]["target_control"]
    confidence(leverage,matched,result["trace"]["excess"])
    confidence([d for _,d in local],[i for i,_ in local],result["local"]["raw"])
    confidence(global_,keys,result["adoption"]["raw"])
    confidence(pat,keys,flags["revised"])
    for name,row in record("persistence.json")["arms"].items():
        assert (traffic[name],traffic[name+"new"])==(row["retained"],row["unpredicted"])
    for name,row in result["adoption"].items():
        assert row["changes"]==changes[name]
    print(len(rows),"check forks,",len(local),"producers,",len(matched),"matched; primary and corrected review agree")


def games():
    import chess
    from scipy.stats import t
    import random
    panel=record("openings.json.gz")["rows"]
    result=record("timed-result.json")
    assert result["ledger"]==sha(DATA/"timed.jsonl.gz")
    rng=random.Random(321829)
    points,ends,turns=[],Counter(),0
    with gzip.open(DATA/"timed.jsonl.gz") as stream:
        for i,(start,row) in enumerate(zip(panel,map(json.loads,stream),strict=True)):
            assert row["idx"]==i and start["moves"]==row["prefix"]
            first=rng.randrange(2)
            assert [g["white"] for g in row["games"]]==[first,1-first]
            for game in row["games"]:
                b=chess.Board()
                for m in row["prefix"]:
                    b.push_uci(m)
                credit=[3609,3609]
                assert len(game["turns"])<=400
                for n,r in enumerate(game["turns"]):
                    assert b.outcome(claim_draw=True) is None
                    side=game["white"]^(n%2)
                    rem=credit[side]
                    alloc=max(12., min(rem/26.+45.,rem*.35))
                    hard=min(alloc*2,max(18.,rem*.65))
                    assert (rem,round(alloc),round(hard))==(r["rem"],r["soft"],r["hard"])
                    assert rem>r["debit"]>=r["ticks"]>=0
                    credit[side]+=60-r["debit"]
                    assert b.push_uci(r["move"])
                    turns+=1
                out=b.outcome(claim_draw=True)
                if out:
                    reason=out.termination.name
                    p=.5 if out.winner is None else int(out.winner==(game["white"]==0))
                else:
                    assert len(game["turns"])==400
                    reason,p="CAP",.5
                assert (reason,p)==(game["end"],game["score"])
                points.append(p)
                ends[reason]+=1
    assert len(points)==1024 and turns==result["replayed"] and ends==result["endings"]
    assert [points.count(x) for x in (1,.5,0)]==result["wdl"]
    y=[(a+b)/2 for a,b in zip(points[::2],points[1::2],strict=True)]
    mu=sum(y)/len(y)
    radius=t.ppf(.975,len(y)-1)*math.sqrt(sum((v-mu)**2 for v in y)/(len(y)*(len(y)-1)))
    for v,w in zip((mu,mu-radius,mu+radius),[result["main"]["elo"],*result["main"]["elo_ci"]],strict=True):
        assert abs(400*math.log10(v/(1-v))-w)<1e-8
    print(len(points),"games,",turns,"moves, debits, results and paired Elo verified")


if __name__=="__main__":
    check_files()
    evidence()
    if "--games" in sys.argv:
        games()
