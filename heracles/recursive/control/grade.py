"""Complete missing R04 prices from full histories; never replace old grades."""
import gzip
import json
import multiprocessing as mp
import time

from common import OUT, REVIEW, ROOT, digest, lab, load, pins, save
from price import ENGINES, rate, read

JITTER=REVIEW/"jitter-tune.json.gz"
GAMES={"X01-S":lab.ARCHIVE,"R02-X01":lab.DATA/"timed.jsonl.gz"}
FILL=OUT/"extra.json.gz"


def first(f):
    with gzip.open(f) as stream:
        for row in map(json.loads,stream):
            g=sorted(row["games"],key=lambda v:v["white"])
            assert [v["white"] for v in g]==[0,1]
            history=" ".join(row["prefix"])
            for side in (0,1):
                if any(len(v["turns"])<=side for v in g):
                    break
                new,old=[v["turns"][side]["move"] for v in g[::1-2*side]]
                yield row["idx"],side,history,old,new
                if new!=old:
                    break
                history+=" "+new


def tune():
    assert digest(JITTER)=="e063103da3a7cb263d284fcfae212ebe9e85cc9acf5972395b3c8da7b6a736b3"
    allsite=load(lab.DATA/"tune-all.json.gz")
    for r,j,a in zip(read("tune"),load(JITTER),allsite["rows"],strict=True):
        assert j[:3]==r[:3] and j[3][2]==r[4][:2] and j[3][5]==r[5][:2] and a[0]==r[4]
        moves={str(n):j[3][k][0] for k,n in enumerate((1408,1472,1536,1600,1664))}
        for name in ["flat","raw"]:
            moves[name]=a[1+allsite["arms"].index(name)][0]
        if len(r)>7:
            moves["one"]=r[12][2][0]
        yield r,moves


def old():
    vals={}
    for name in ["tune-price","tune-more"]:
        d=load(lab.DATA/(name+".json.gz"))
        assert d["config"]["engine"]==digest(ENGINES["sf"]) and d["config"]["depth"]==10
        assert d["config"]["judge"]==digest(lab.HERE.parent/"trials/judge.py")
        assert not vals.keys() & d["values"].keys()
        vals.update(d["values"])
    return vals


def missing():
    jobs=set()
    def include(s,opts):
        if len(set(opts))>1:
            jobs.update("moves "+s+" "+m for m in opts)
    for r,m in tune():
        include(r[3],m.values())
    for f in GAMES.values():
        for _,_,s,a,b in first(f):
            include(s,[a,b])
    return sorted(jobs-old().keys())


if __name__=="__main__":
    locks=pins()
    locks.update({p.name:digest(p) for p in [ROOT/"grade.py",JITTER,ENGINES["sf"],*GAMES.values()]})
    jobs=missing()
    tic=time.monotonic()
    with mp.Pool(1) as pool:
        calls=pool.map(rate,[("sf",10,k) for k in jobs])
        pool.close()
        pool.join()
    extra={r[2]:r[3:] for r in calls}
    assert sorted(extra)==jobs and not any(v[-1]=="bound" for v in extra.values())
    save(FILL,dict(sources=locks,depth=10,seconds=round(time.monotonic()-tic,3),values=extra))
    print(len(jobs),"new d10 prices")
