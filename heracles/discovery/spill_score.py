#!/usr/bin/env python3
"""D58. Attribute ghost opportunities once per count and charge the complete paths."""
from collections import Counter
import gzip
from pathlib import Path
import struct
import sys
import time

from census import union
from spill import (BLOCKS, CC, CLASSES, DATA, FIELDS, HERE, HOME, SEAL, SOURCE, WRITERS,
                   digest, jobs, load, pins, save, verify)

READERS = "TAD"
FIELD = ["PASS"]+[w+r for w in WRITERS for r in READERS]
EVENT = struct.Struct("<HIIHIhhHHHhHHHHhH")
RESULT = DATA/"result.json"


def events(raw,age,n):
    assert EVENT.size==40
    for row in EVENT.iter_unpack(raw):
        t,a,z,ix,key,lo,hi,ply,d,move,score,depth,tag,proof,bits,actual,prior = row
        assert t==age and 0<a<=z<=n and 0<=(tag>>2)-1<age<=55 and tag&3
        assert d<=64 and depth<=64 and ply<=62 and lo<hi and bits<128
        if d:
            assert ply>0 and hi==lo+1
        mask = bits&15
        assert not (mask&12) or depth>=2
        usable = bool(bits&64)
        hint,stopped = bool(bits&16),bool(bits&32)
        ts = score-ply if score>28872 else score+ply if score < -28872 else score
        flag = tag&3
        cut = usable and depth>=d and (flag==1 or (flag==2 and ts>=hi) or (flag==3 and ts<=lo))
        assert hint==bool(prior) and hint!=cut
        if hint:
            assert d and move and a<z<n and actual>=hi and not stopped
        if stopped:
            assert not actual and z==n
        category = 0 if not d else 1 if d<3 else 2
        yield a,z,category,mask,hint,stopped,(tag>>2)!=age


def opportunity(group,rows):
    group["events"]+=len(rows)
    group["raw"]+=sum(z-a for a,z,*_ in rows)
    group["covered"]+=union(rows)
    group["zeros"]+=sum(a==z for a,z,*_ in rows)
    group["censored"]+=sum(v[5] for v in rows)
    group["roots"]+=bool(rows)


def decision(bag,stats,raw,age,n):
    """Intervals from different calls can overlap, never across decisions."""
    rows = list(events(raw,age,n))
    assert len(rows)==stats["bound"]+stats["hint"] and sum(v[4] for v in rows)==stats["hint"]
    bag["counts"].update(stats)
    bag["counts"].update(nodes=n,searches=1,forced=int(n==1))
    opportunity(bag["all"],rows)
    opportunity(bag["PASS"],[])
    for name,test in (("bound",lambda r:not r[4]),("hint",lambda r:r[4]),
                      ("q",lambda r:not r[2]),("ab",lambda r:bool(r[2])),("old",lambda r:r[6])):
        opportunity(bag[name],[r for r in rows if test(r)])
    for i,w in enumerate(WRITERS):
        subset = [r for r in rows if r[3]&(1<<i)]
        for j,r in enumerate(READERS):
            selected = [v for v in subset if v[2]>=j]
            assert len(selected)<=sum(stats[w+"_"+k] for k in CLASSES[j:])
            opportunity(bag[w+r],selected)


def prices(name,c):
    if name=="PASS":
        return dict(lookup=0,hits=0,copy=0,fees=0)
    w = name[:2]
    js = CLASSES[READERS.index(name[-1]):]
    missed = c["skipped"]+sum(c[k] for k in CLASSES)
    look = sum(c[k] for k in js)
    hits = sum(c[w+"_"+k] for k in js)
    copies = c["evict"] if w[1]=="0" else c["copied2"]
    fees = missed*16+88*look+96*hits+80*c["evict"]+104*copies
    if w[0]=="X":
        fees+=24*(look+c["evict"])
    return dict(lookup=look,hits=hits,copy=copies,fees=fees)


def summarize(group):
    c = group["counts"]
    n = c["nodes"]
    assert n>0 and group["all"]["covered"]<=n
    assert group["all"]["events"]==c["bound"]+c["hint"]
    assert group["all"]["raw"]==group["bound"]["raw"]+group["hint"]["raw"]
    assert group["all"]["covered"]<=group["bound"]["covered"]+group["hint"]["covered"]
    out = {"counts":dict(c)}
    for k,v in group.items():
        if k=="counts":
            continue
        assert 0<=v["covered"]<=min(v["raw"],group["all"]["covered"])
        obj = dict(v,gross=100*v["covered"]/n)
        if k in FIELD:
            bill = prices(k,c)
            net = v["covered"]*14000-bill["fees"]
            obj.update(bill,net_clocks=net,net=100*net/(14000*n),
                       double=100*(net-bill["fees"])/(14000*n))
        out[k] = obj
    assert out["PASS"]["events"]==out["PASS"]["covered"]==out["PASS"]["fees"]==0
    return out


def block(which):
    file = DATA/(which+".json")
    path = DATA/(which+".gz")
    r = load(file)
    assert r["inputs"]==pins() and r["fields"]==FIELDS and r["data"]==digest(path)
    assert r["build"]["source"]==SOURCE and r["build"]["flags"]==CC
    assert len(bytes.fromhex(r["build"]["binary"]))==32
    if which=="transfer":
        assert r["seal"]==digest(SEAL) and r["build"]==load(DATA/"design.json")["build"]
    sections = ("early","middle")
    by_opening = {}
    overall = {s:{} for s in sections}
    names = ["counts","all","bound","hint","q","ab","old",*FIELD]
    with gzip.open(path,"rb") as stream:
        for job,rec in zip(jobs(which),r["records"],strict=True):
            raw = stream.read(rec["bytes"])
            for i,color,ply,age,n,d,data in verify(job,rec,raw):
                s = "middle" if ply>=40 else "early"
                g = overall[s].setdefault(str(i),{k:Counter() for k in names})
                decision(g,d,data,age,n)
        assert not stream.read()
    summary = {}
    for s in sections:
        sets = overall[s]
        assert len(sets)==16
        pooled = {k:Counter() for k in names}
        by_opening[s] = {}
        for i,v in sets.items():
            for k in names:
                pooled[k].update(v[k])
            by_opening[s][i] = {k:v[k]["covered"] for k in names[1:]}|dict(nodes=v["counts"]["nodes"])
        summary[s] = summarize(pooled)
    pools = [summary[k]["counts"] for k in sections]
    assert sum(c["nodes"] for c in pools)==(171578160 if which=="design" else 167902578)
    return dict(capture=digest(file),events=r["data"],openings=by_opening,**summary)


def selection():
    design = block("design")
    def best(metric):
        return max(FIELD,key=lambda k:design["middle"][k][metric])
    return dict(design=design,frequency=best("events"),priced=best("net_clocks"),
                scorer=digest(Path(__file__)),union=digest(HERE/"census.py"))


def result():
    sel = selection()
    assert sel==load(SEAL)
    transfer = block("transfer")
    f,p = sel["frequency"],sel["priced"]
    mid,early = transfer["middle"],transfer["early"]
    top = max(FIELD,key=lambda k:mid[k]["net_clocks"])
    regret = {k:mid[top]["net"]-mid[k]["net"] for k in FIELD}
    lead = {s:transfer[s][p]["net"]-transfer[s][f]["net"] for s in ("middle","early")}
    checks = []
    for r in (sel["design"],transfer):
        m,e = r["middle"][p],r["early"][p]
        checks.append(dict(gross=m["gross"]>=1,net=m["net"]>=.25,double=m["double"]>=0,
                           combined=m["net_clocks"]+e["net_clocks"]>0))
    fund = p!="PASS" and all(all(d.values()) for d in checks)
    return dict(seal=digest(SEAL),transfer=transfer,frequency=f,priced=p,best=top,regret=regret,
                uniform=sum(regret.values())/len(FIELD),lead=lead,checks=checks,fund=fund,
                keep_priced=lead["middle"]>=.10 and lead["early"]>=0)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["seal"],["result"]):
        raise SystemExit("spill_score.py [seal|result] with assertions")
    t = time.monotonic()
    if sys.argv[1:]==["seal"]:
        assert not (DATA/"transfer.json").exists()
        r = selection()
        save(SEAL,r)
        print(r["frequency"],r["priced"],digest(SEAL))
        section = r["design"]
    else:
        r = result()
        if sys.argv[1:]:
            save(RESULT,r)
        assert load(RESULT)==r
        section = r["transfer"]
        print({k:v for k,v in r.items() if k!="transfer"},digest(RESULT))
    for name in ("early","middle"):
        s = section[name]
        print(name,s["counts"])
        print([(k,s[k]["events"],round(s[k]["gross"],5),round(s[k].get("net",0),5))
               for k in ("all","bound","hint","old",*FIELD)])
    print(round(time.monotonic()-t,3),"s")
