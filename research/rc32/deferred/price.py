"""Historical tick comparisons only. Excluded from design selection."""
import argparse
from collections import defaultdict
import gzip
import json
import math
import random
from host import OUT, R


def compare(a,b,panel,core):
    def load(tag):
        path=OUT/f"{tag}-{panel}-{core}.json"
        return json.loads(path.read_text())
    x,y=load(a),load(b)
    print(panel,core,a,x["sha"][:16],b,y["sha"][:16])
    assert len(x["rows"])==len(y["rows"])
    data=defaultdict(lambda:defaultdict(lambda:[0]*4))
    with gzip.open(R/"referee/starts.jsonl.gz","rt") as f:
        families={r["id"]:r["cluster"] for r in map(json.loads,f) if r["id"]<4}
    for old,new in zip(x["rows"],y["rows"]):
        assert old[:2]==new[:2]
        if (a in ("control","system"))==(b in ("control","system")):
            assert old[:-1]==new[:-1]
        name,ix=old[:2]
        group=(name,families[ix//2] if name=="warm" else ix)
        for k in ("all",name):
            row=data[k][group]
            for i,count in enumerate(old[-2:]+new[-2:]): row[i]+=count
    for k,groups in data.items():
        def price(sample):
            cs,ts,cc,tc=map(sum,zip(*sample))
            return (tc/cc)/(ts/cs)
        pop=list(groups.values())
        p=price(pop)
        rng=random.Random(20261230)
        draws=sorted(price(rng.choices(pop,k=len(pop))) for _ in range(4000))
        extra=[]
        if a in ("control","system") and b not in ("control","system"):
            extra=["Elo cost vs 1.045 at 185",round(185*math.log2(p/1.045),2)]
        print(k,len(pop),"groups",list(map(sum,zip(*pop))),"ratio",round(p,6),
              "resampled 2.5/97.5%",round(draws[99],6),round(draws[3900],6),*extra)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("panel")
    p.add_argument("--core",default="jit")
    args=p.parse_args()
    compare(args.a,args.b,args.panel,args.core)
