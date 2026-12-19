#!/usr/bin/env python3
"""D38. Compare perfect reconstruction with what the slot owners really retained."""
from collections import Counter
import sys
import time

import numpy as np

from weft_data import DATA, DEPTHS, PILOT, SETS, digest, load, pins, read, save

RULES = ["pass"]+[c+str(m) for c in "NLIXY" for m in DEPTHS]
MODES = ("ideal","actual")
PRICES = "tested resident inspected returns stopped covered stack stores imports probes".split()


def verify(v,bill):
    assert np.all((v["scan"]>=1)&(v["scan"]<=v["target"]))
    assert np.all((v["serial"]>0)&(v["slot"]<131072))
    assert np.array_equal((v["key"]&65535)*2,v["slot"]&~1)
    assert np.all((v["known"]>=v["scan"])&(v["known"]<=v["target"]))
    # Any future distance of matching parity with total length >=4
    # could complete a cycle. Reconstruct the three tests from scratch.
    owner = np.repeat(np.arange(len(v["known"])),v["known"])
    assert len(owner)==len(v["suffix"]) and np.all((v["suffix"]>=0)&(v["suffix"]<4096))
    d = np.arange(1,len(owner)+1)-(np.cumsum(v["known"])-v["known"])[owner]
    first = np.maximum(4-d,2-d%2)
    scan = first<=v["span"][owner]
    history,owner = v["suffix"][scan],owner[scan]
    assert np.array_equal(np.bincount(owner,minlength=len(v["scan"])),v["scan"])
    def bins(a):
        result = np.zeros_like(v["start"])
        np.bitwise_or.at(result,owner,a)
        return result
    main = 1<<((history%16)%12)
    assert np.array_equal(bins(main),v["bits"])
    clash = (main&v["saved"][owner])!=0
    for k,shift in zip("NIY",(0,4,7),strict=True):
        bits = 1<<((history>>shift)&31)
        assert np.array_equal(bins(bits),v["all"+k])
        if k!="N":
            assert np.array_equal(bins(bits*clash),v["both"+k])
    folded = v["exactN"]|(v["exactN"]>>16)
    assert np.array_equal((folded&4095)|((folded>>12)&15),v["saved"]&4095)
    expected = {mode:np.zeros_like(v["start"]) for mode in MODES}
    for j,m in enumerate(DEPTHS):
        def get(k):
            return v[k+str(m)]
        def cost(k):
            return bill[k+str(m)]
        assert 0<=cost("pub")<=bill["stores"]
        assert cost("collision")<=cost("miss") and cost("collision")<=cost("load")<=bill["imports"]
        applicable = v["stored_depth"]>=m
        assert np.array_equal(get("owner")>0,applicable)
        hit = get("owner")==v["slot"]+1
        assert np.all(get("write")[hit]==v["serial"][hit])
        assert np.all((get("owner")[applicable]-1-v["slot"][applicable])%16384==0)
        assert not (get("L")&~get("N")).any()
        for i,c in enumerate("NLIXY"):
            kind = {"X":"I","L":"N"}.get(c,c)
            ref = v["exact"+kind]
            stored = get("I" if c=="X" else c)
            target = v[("both" if c in "XY" else "all")+kind]
            assert not (ref[hit]&~stored[hit]).any()
            for mode,bits in zip(MODES,(ref,stored),strict=True):
                take = hit&((bits&target)==0)
                assert np.all(v["wide"][take])
                expected[mode][take] |= 1<<(5*j+i)
    for mode,x in expected.items():
        assert np.array_equal(v[mode],x)
    assert not (v["actual"]&~v["ideal"]).any()


def prices(v,b,ab,rule,mode):
    if rule=="pass":
        return [0]*len(PRICES)
    c,level = rule
    m = int(level)
    extra = {"N":0,"L":0,"I":14,"X":14,"Y":20}[c]
    tested = int((v["stored_depth"]>=m).sum())
    hit = v["owner"+level]==v["slot"]+1
    seen = int(hit.sum())
    scan = int(v["scan"][hit].sum())
    take = (v[mode]&(1<<(5*DEPTHS.index(m)+"NLIXY".index(c))))!=0
    count = int(take.sum())
    stop = int(v["stop"][take].sum())
    selected = take&(v["stop"]==0)
    start,end = v["start"][selected],v["end"][selected]
    left = np.maximum(start,np.maximum.accumulate(np.r_[0,end])[:-1])
    covered = int(np.maximum(0,end-left).sum())
    # Independent sweep: a later interval can only be nested or wholly
    # after its ancestor. Zero work at an outer probe is legitimate.
    right = plain = 0
    for a,z in zip(start.tolist(),end.tolist(),strict=True):
        if a>=right:
            plain += z-a
            right = z
        else:
            assert z<=right
    assert plain==covered
    stack = 24*(b["starts"]+b["draws"]+b["nulls"])+20*b["edges"]+(48+extra)*b["reversible"]
    stores = 28*b["stores"]+104*b["pub"+level]
    imports = 52*b["imports"]+92*b["load"+level]+(56*b["miss"+level] if c=="L" else 0)
    probes = 32*b["denied"]+72*ab+96*tested+(56+extra+40*(c in "XY"))*scan+60*count
    return [tested,seen,scan,count,stop,covered,stack,stores,imports,probes]


def study(name):
    roots = []
    total = Counter()
    for n,bill,ab,v in read(name):
        verify(v,bill)
        total.update(bill)
        results = {k:[prices(v,bill,ab,r,k) for r in RULES] for k in MODES}
        roots.append(dict(n=n,ab=ab,bill=bill,**results))
    work = sum(r["n"] for r in roots)
    clocks = 123728*load(PILOT/"joint/result.json")["suites"][name]["J"]["ticks"]
    table = {}
    for mode in MODES:
        table[mode] = {}
        for i,r in enumerate(RULES):
            rows = [root[mode][i] for root in roots]
            values = dict(zip(PRICES,map(sum,zip(*rows,strict=True)),strict=True))
            cost = sum(values[k] for k in PRICES[-4:])
            gross = 100*values["covered"]/work
            toll = 100*cost/clocks
            active = sum(row[5]>0 for row in rows)
            table[mode][r] = dict(**values,gross=gross,toll=toll,net=gross-toll,
                                  double=gross-2*toll,roots=active)
    for r in RULES:
        assert table["actual"][r]["covered"]<=table["ideal"][r]["covered"]
    return dict(record=digest(DATA/f"{name}.json"),work=work,clocks=clocks,bill=dict(total),
                table=table,roots=roots)


def plan():
    a,b = study("ordinary"),study("late")
    def select(mode,choices):
        def rank(k):
            x = a["table"][mode][k]["net"]
            y = b["table"][mode][k]["net"]
            return ((x+y)/2,x)
        return max(choices,key=rank)
    picks = {m:select(m,RULES) for m in MODES}
    picks["restricted"] = select("actual",[k for k in RULES if k[0] not in "XY"])
    return dict(inputs=pins(),ordinary=a,late=b,picks=picks,fields=PRICES,rules=RULES)


def audit():
    d = plan()
    assert d==load(DATA/"seal.json")
    return d


def result():
    d = audit()
    second = study("transfer")
    suites = [d["ordinary"],d["late"],second]
    assert sum(s["work"] for s in suites)==20695976
    primary = d["picks"]["actual"]
    tests = {}
    for name in ("ideal","restricted"):
        old = d["picks"][name]
        deltas = [s["table"]["actual"][primary]["net"]-s["table"]["actual"][old]["net"] for s in suites]
        tests[name] = dict(lead=deltas,keep=deltas[2]>=.1 and deltas[1]>=0)
    gates = {}
    for name,s in zip(SETS,suites,strict=True):
        price = s["table"]["actual"][primary]
        gates[name] = dict(net=price["net"]>=(1.25 if name=="late" else .4),
                           double=price["double"]>=0,spread=price["roots"]>=20)
    return dict(seal=digest(DATA/"seal.json"),picks=d["picks"],transfer=second,tests=tests,gates=gates,
                advance=all(all(v.values()) for v in gates.values()))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("use weft_score.py [select|result] with assertions")
    start = time.monotonic()
    if sys.argv[1:]==["select"]:
        assert not (DATA/"transfer.gz").exists()
        v = plan()
        save(DATA/"seal.json",v)
        print(v["picks"])
    else:
        v = result()
        if sys.argv[1:]:
            save(DATA/"result.json",v)
        else:
            assert v==load(DATA/"result.json")
        print({k:t for k,t in v.items() if k!="transfer"})
    for name in SETS:
        if name in v:
            t = v[name]["table"]
            print(name,"actual net",{k:round(s["net"],4) for k,s in t["actual"].items()})
    print(round(time.monotonic()-start,3),"s")
