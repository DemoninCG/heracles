"""Play analysis specified before reading any screen results.

The separate play.md lock controls selection. Here quantify uncertainty
on the reused panel: seven player-vs-X01 contrasts plus five comparisons
of the recursive synthesis to alternatives on *the same openings*. No
second promotion rule. Check every pair for duplicate trajectories.
"""
import gzip
from itertools import combinations
import json
import math
from statistics import mean, stdev
import sys

from scipy.stats import t

from common import OUT, ROOT, digest, load, save


def interval(points,comparisons):
    n=len(points)
    se=stdev(points)/math.sqrt(n)
    center=mean(points)
    out=dict(pp=100*center,se_pp=100*se)
    for k,c in [("ci",1),("simultaneous",comparisons)]:
        h=float(t.ppf(1-.025/c,n-1)*se)
        out[k]=[100*(center-h),100*(center+h)]
    return out


def panel():
    summary=load(OUT/"screen-result.json")
    choices={}
    histories={}
    prefixes=[]
    for k in summary:
        hist=[]
        p=[]
        with gzip.open(OUT/f"screen-{k}.jsonl.gz") as stream:
            for i,r in enumerate(map(json.loads,stream)):
                u,v=sorted(r["games"],key=lambda g:g["white"])
                if i==len(prefixes):
                    prefixes.append(r["prefix"])
                assert r["idx"]==i and r["prefix"]==prefixes[i]
                hist.append(tuple(tuple(t[0] for t in g["turns"]) for g in (u,v)))
                p.append((u["score"]+v["score"])/2)
        choices[k]=p
        histories[k]=hist
        assert len(p)==512 and sum(p)*2==summary[k]["points"]
    equal={}
    for a,b in combinations(histories,2):
        pairs=zip(histories[a],histories[b],strict=True)
        equal[a+"-"+b]=sum(x==y for u,v in pairs for x,y in zip(u,v,strict=True))
    compare=["single","pair","S","L","alpha"]
    count=len(summary)+len(compare)
    scores={k:interval([y-.5 for y in p],count) for k,p in choices.items()}
    relative={k:interval([x-y for x,y in zip(choices["synth"],choices[k],strict=True)],count)
              for k in compare}
    return dict(identical_games=equal,screen_vs_X=scores,synth_minus=relative,
                family_size=count,source=digest(OUT/"screen-result.json"))


def precision():
    k=load(OUT/"nomination.json")["arm"]
    d=load(OUT/"fresh-result.json")[k]
    main=d["main"]
    n=2*d["pairs"]
    # Local delta-method scale about 50% for planning only.
    sigma=1600/math.log(10)*main["se"]*math.sqrt(n)
    detectable=(1.96+.842)*sigma/math.sqrt(n)
    return dict(arm=k,halfwidth_factor=1.96*sigma,detectable80=detectable,
                games5=math.ceil(((1.96+.842)*sigma/5)**2/2)*2,
                source=digest(OUT/"fresh-result.json"))


if __name__=="__main__":
    for arg in sys.argv[1:]:
        obj={"panel":panel,"precision":precision}[arg]()
        obj["script"]=digest(ROOT/"compare.py")
        path=OUT/(arg+".json")
        if path.exists():
            assert obj==load(path)
        else:
            save(path,obj)
        print(obj)
