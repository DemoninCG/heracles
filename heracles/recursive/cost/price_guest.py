"""R13. Total guest ticks by budget and comparisons grouped by opening."""
from collections import Counter
from math import sqrt

from scipy.stats import t

from disks import ARMS, CAPS, EXACT, HERE, OUT, digest, load, save, scope


def compare(rows,base,pairs):
    ticks=sum(r[4] for r in rows)
    original=sum(r[4] for r in base)
    ratio=ticks/original
    residual=Counter()
    for a,b,g in zip(rows,base,pairs,strict=True):
        residual[g]+=a[4]-ratio*b[4]
    n=len(residual)
    se=sqrt(n/(n-1)*sum(r*r for r in residual.values()))/original
    radius=float(t.ppf(.975,n-1)*se)
    return dict(groups=n,moved=sum(a[0]!=b[0] for a,b in zip(rows,base)),
                percent=100*(ratio-1),ci=[100*(ratio-1-radius),100*(ratio-1+radius)])


def analyze():
    scope()
    spec=load(OUT/"prefixes.json")
    assert tuple(spec["caps"])==CAPS
    pairs=[r[0] for r in spec["histories"] for _ in CAPS]
    files=[OUT/"prefixes.json",HERE/"price_guest.py"]
    records={}
    for k in ARMS:
        files.extend([OUT/(k+"-disk.json"),OUT/(k+".json.gz")])
        disk,d=map(load,files[-2:])
        assert digest(files[-2])==d["inputs"]["disk_record"]
        jit=d["jit"]
        checks=d["interp"]["turns"]
        assert len(jit["turns"])==len(pairs)
        assert all(x[:4]==y[:4] for x,y in zip(jit["turns"],checks))
        records[k]=dict(arms=disk["patches"],app=disk["bytes"],free=disk["free"],ram=disk["ram"],
            heap=min(s[0] for s in jit["samples"]),slack=min(s[1] for s in jit["samples"]),
            interp_tick_delta=[a[4]-b[4] for a,b in zip(checks,jit["turns"])],turns=jit["turns"])
    budgets={}
    for cap in sorted(set(CAPS)):
        pick=[i for i in range(len(pairs)) if CAPS[i%3]==cap]
        ids=[pairs[i] for i in pick]
        data={k:[r["turns"][i] for i in pick] for k,r in records.items()}
        b=budgets[str(cap)]={}
        for k,rows in data.items():
            r=b[k]=dict(n=len(rows),counts=sum(x[3] for x in rows),ticks=sum(x[4] for x in rows),
                        early=sum(x[3]!=cap for x in rows),vsX=compare(rows,data["X"],ids))
            if k in EXACT:
                other=data[EXACT[k]]
                assert all(a[:4]==b[:4] for a,b in zip(rows,other,strict=True))
                r["matched"]=compare(rows,other,ids)
            print(cap,k,r["ticks"],r["vsX"]["moved"],end="")
            for contrast in ("vsX","matched"):
                if contrast in r:
                    v=r[contrast]
                    print(" %+.3f [%+.3f,%+.3f]"%(v["percent"],*v["ci"]),end="")
            print()
    for k,r in records.items():
        del r["turns"]
        print(k,r["app"],r["free"],r["ram"],r["heap"],r["slack"],r["interp_tick_delta"])
    save(OUT/"cost.json",dict(inputs={f.name:digest(f) for f in files},resources=records,budgets=budgets))


if __name__=="__main__":
    analyze()
