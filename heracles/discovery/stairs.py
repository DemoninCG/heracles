#!/usr/bin/env python3
"""D50. Integrate paired iteration staircases, with and without the omitted levels."""
from bisect import bisect_left
import gzip
from pathlib import Path
import sys
import time

import stride
from stride import HERE, HOME, PILOT, digest, fp, load, resume, save, score

LOCK = PILOT/"stairs.md"
RESULT = PILOT/"stairs.json"
UNIT = score.UNIT
STEP = 64*UNIT


def pins():
    assert digest(LOCK)=="c8631b645baababdafbae803c97ce418edb497826807a828e78d943e89b8160a"
    assert digest(fp.DATA/"result.json")=="cc4a70b9932d57e67bdeb42c6c2070f8bc337014206fedaca3878ce6c609dada"
    assert digest(stride.DATA/"result.json")=="c583b27aa909b69d9543d7fa22e905b2aa718875ced4309ed6816175599368b1"
    files = [LOCK,Path(__file__),HERE/"stride.py",HERE/"footprint_score.py",HERE/"footprint_resume.py",
             fp.DATA/"result.json",fp.DATA/"seal.json",fp.DATA/"design.json",fp.DATA/"transfer.json",
             stride.DATA/"result.json",stride.DATA/"active.json",stride.DATA/"baseline.json"]
    return {str(p.relative_to(HOME)):digest(p) for p in files}


def prefix(line):
    *iterations,_,_,depth,counts = line.split()
    values = []
    for d,entry in enumerate(iterations,1):
        i,_,n,_ = entry.split(":")
        assert int(i)==d and (values[-1] if values else 0)<int(n)<=int(counts)
        values.append(int(n))
    assert len(values)==int(depth)-(counts=="1")
    return values


def pairs(path,old,new):
    with gzip.open(path,"rb") as f:
        for g,p in zip(old,new,strict=True):
            a,b = prefix(g),prefix(p)
            fees = []
            for row in f:
                if row.startswith(b"A "):
                    continue
                kind,d,n,*v = row.split()
                cost = score.price("P",dict(zip(fp.FIELDS,map(int,v[:len(fp.FIELDS)]),strict=True)))
                assert cost>=(fees[-1] if fees else 0)
                if kind==b"R":
                    assert d==b"0" and int(n)==int(p.split()[-1])
                    break
                assert kind==b"I" and int(d)==len(fees)+1 and int(n)==b[len(fees)]
                fees.append(cost)
            assert len(fees)==len(b)
            yield a,b,fees
        assert len(f.read().splitlines())==8


def panels():
    old = load(fp.DATA/"result.json")
    assert old["seal"]==digest(fp.DATA/"seal.json")
    for which in ("design","transfer"):
        block = load(fp.DATA/"seal.json")["design"]["block"] if which=="design" else old["transfer"]
        assert block["record"]==digest(fp.DATA/f"{which}.json")
        runs = resume.records(which)["runs"]
        turns = list(pairs(fp.DATA/f"{which}-P.gz",runs["G"]["lines"],runs["P"]["lines"]))
        for i,leg in enumerate(("warm","target")):
            live = block["arms"]["P"][leg]["live"]
            yield which+"_"+leg,fp.CAPS[i],turns[i::2],live
    prior = load(stride.DATA/"result.json")
    assert prior["active"]==digest(stride.DATA/"active.json") and not prior["advance"]
    g,p = stride.records(False),stride.records(True)
    for name,s in stride.fixtures().items():
        turns = list(pairs(stride.DATA/f"P-{name}.gz",g[name]["lines"],p[name]["lines"]))
        yield name,s["nodes"],turns,prior["blocks"][name]


def area(values,lo,hi):
    # A finish at exactly a polling boundary is not available at that cap.
    return sum(max(0,hi-max(lo,t//STEP)) for t in values)


def contribution(a,b,top):
    m = min(len(a),len(b))
    mid = top//2
    common = area(b[:m],mid,top)-area(a[:m],mid,top)
    extra = area(b[m:],mid,top)-area(a[m:],mid,top)
    gaps = [bisect_left(b,i*STEP)-bisect_left(a,i*STEP) for i in range(1,top+1)]
    assert sum(gaps[mid:])==common+extra
    assert sum(gaps)==area(b,0,top)-area(a,0,top)
    return [gaps[top*i//4-1] for i in range(1,5)]+[common,extra]


def features(g,p,top):
    hi = 3*top//4
    a,b = (v[:bisect_left(v,hi*STEP)] for v in (g,p))
    d = min(len(a),len(b))
    return dict(last=abs(a[d-1]-b[d-1]) if d else 0,
                area=abs(area(b,top//2,hi)-area(a,top//2,hi)))


def review(rows):
    size = len(rows)//4
    utility = [abs(r["depth"]) for r in rows]
    result = dict(uniform=sum(utility)/4,oracle=sum(sorted(utility,reverse=True)[:size]))
    for name in ("last","area"):
        order = sorted(range(len(rows)),key=lambda i:-rows[i]["features"][name])[:size]
        result[name] = dict(indices=order,plies=sum(utility[i] for i in order),
                            roots=sum(utility[i]>0 for i in order))
    result["lead"] = result["area"]["plies"]-result["last"]["plies"]
    return result


def analyze(cap,turns,prior):
    assert cap%256==0 and len(turns)%4==0
    top = cap//64
    rows = []
    surfaces = {j:[] for j in range(3)}
    for (a,b,fees),old in zip(turns,prior["rows"],strict=True):
        m = min(len(a),len(b))
        assert len(b)-len(a)==old["depth"]
        if not m:
            assert a==b==fees==[] and old["last"] is None and old["base"]==old["new"]==1
        g = [v*UNIT for v in a]
        for j in surfaces:
            p = [n*UNIT+j*t for n,t in zip(b,fees,strict=True)]
            # Forced depth one is a common constant, absent from both event lists.
            surfaces[j].append(contribution(g,p,top))
            if j==0:
                assert surfaces[j][-1][3]==old["depth"] and max(g+p,default=0)<top*STEP
            if j==1:
                rank = features(g,p,top)
                savings = [x-y for x,y in zip(g,p)]
        for k,i in (("last",m-1),("prior",m-2)):
            if i>=0:
                t = old[k]
                assert (t["depth"],t["g"],t["new"],t["fee"])==(i+1,a[i],b[i],fees[i])
            else:
                assert old[k] is None
        last = savings[-1] if m else 0
        prev = savings[-2] if m>1 else 0
        rows.append(dict(depth=old["depth"],levels=m,den=g[m-1] if m else 0,
                         prior=prev,increment=last-prev,net=last,features=rank))
    denom = sum(r["den"] for r in rows)
    total = sum(r["net"] for r in rows)
    assert abs(100*total/denom-prior["last"]["net"])<1e-10
    assert sum(r["depth"] for r in rows)==prior.get("plies",prior.get("depth"))
    def pp(field,subset=rows):
        return 100*sum(r[field] for r in subset)/denom
    def split(sign):
        group = [r for r in rows if r["levels"] and (r["depth"]>0)-(r["depth"]<0)==sign]
        return dict(roots=len(group),positive=sum(r["net"]>0 for r in group),
                    negative=sum(r["net"]<0 for r in group),plies=sum(r["depth"] for r in group),
                    pp=pp("net",group))
    deletion = [100*(total-r["net"])/(denom-r["den"]) for r in rows if r["levels"]]
    switches = [r for r in rows if r["net"]*r["prior"]]
    curves = {}
    for name,values in zip(("raw","priced","double"),surfaces.values(),strict=True):
        sums = [sum(col) for col in zip(*values,strict=True)]
        scale = len(turns)*top//2
        curves[name] = dict(points=[n/len(turns) for n in sums[:4]],plies=sums[3],
                            common=sums[4]/scale,extra=sums[5]/scale,mean=sum(sums[4:])/scale)
    return dict(roots=len(turns),cap=cap,grid=top,net=pp("net"),prefix=pp("prior"),
                increment=pp("increment"),delete=[min(deletion),max(deletion)],
                flips=sum(r["net"]*r["prior"]<0 for r in switches),nonzero=len(switches),
                deeper=split(1),equal=split(0),shallower=split(-1),curves=curves,
                review=review(rows),rows=rows)


def result():
    config = pins()
    blocks = {k:analyze(*args) for k,*args in panels()}
    lead = {k:r["review"]["lead"] for k,r in blocks.items()}
    keep = (lead["transfer"]>=2 and lead["ordinary"]+lead["late"]>=0 and
            lead["design_target"]+lead["transfer_target"]>=0)
    return dict(inputs=config,blocks=blocks,lead=lead,keep_area=keep)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("stairs.py [result] with assertions")
    t = time.monotonic()
    r = result()
    if sys.argv[1:]:
        save(RESULT,r)
    assert load(RESULT)==r
    for k,b in r["blocks"].items():
        print(k,[round(b[f],4) for f in ("prefix","increment","net")],b["flips"],b["nonzero"],
              [(x["plies"],round(x["mean"],4)) for x in b["curves"].values()])
    print(r["lead"],r["keep_area"],digest(RESULT),round(time.monotonic()-t,3),"s")
