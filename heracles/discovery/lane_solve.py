#!/usr/bin/env python3
"""D31: joint search over condition codes, fall-throughs, neuron orientation and matching."""
from collections import Counter
from functools import lru_cache
import itertools
import json
from pathlib import Path
import random
import subprocess
import sys
import time

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from lane_data import DATA, PILOT, digest, fetch, load, save

FIXED = [(i,i+1) for i in range(0,48,2)]
BINS = (-1,0,1,128)
# Bytes and nominal MC68000 clocks including effective addresses.
OPS = dict(load=(2,12), sign=(2,4), word=(2,4), long=(2,6), swap=(2,4),
           low=(4,18), high=(4,18), borrow=(4,18), satL=(4,16), satH=(4,16), step=(2,8))
INVERT = dict(mi="pl",le="gt",gt="le",hi="ls")


def graph(mask):
    """Each block has (operations, predicate, true target, false target).
    A second branch with no operations consumes flags from the first CMP.
    """
    g = {}
    def add(name,ops,yes,cond="",no=""):
        g[name] = (ops.split(),cond,yes,no)
    if mask&1:
        add("in","load long","outside","hi","upper")
        add("outside","","clipped","gt","lower")
        add("clipped","satH","lower")
    else:
        add("in","load","lower","mi","upper")
    if mask&2:
        add("lower","word","lowerOut","hi","one")
        add("lowerOut","","oneSat","gt","end")
    else:
        add("lower","sign","end","le","check")
        add("check","word","oneSat","gt","one")
    add("one","low","end")
    add("oneSat","satL","end")
    if mask&4:
        add("upper","word","upperOut","hi","two")
        add("upperOut","","twoSat","gt","only")
    else:
        add("upper","sign","only","mi","check2")
        add("check2","word","twoSat","gt","two")
    add("two","low","both")
    add("twoSat","satL","both")
    if mask&1:
        add("both","swap high","end")
        add("only","swap borrow","end")
    else:
        add("both","swap word","hiSat","gt","hi")
        add("only","swap word","hiSat","gt","hiBorrow")
        add("hi","high","end")
        add("hiBorrow","borrow","end")
        add("hiSat","satH","end")
    add("end","step","")
    return g


def orders(g):
    """Choose successor edges forming disjoint paths. The graph is acyclic.
    Permuting interior chains cannot hurt a chosen fall-through; an incidental
    extra fall-through can only dominate the placement without it.
    """
    def visit(i):
        if i==len(keys):
            chains = []
            for k in keys:
                if k in incoming:
                    continue
                chain = [k]
                while k in after:
                    k = after[k]
                    chain.append(k)
                chains.append(chain)
            chains.sort(key=lambda c:(c[0]!="in",c[-1]=="end"))
            order = tuple(itertools.chain.from_iterable(chains))
            if order[-1]=="end":
                assert order[0]=="in" and len(order)==len(g)
                yield order
            return
        k = keys[i]
        _,cond,yes,no = g[k]
        for target in (yes,no) if cond else (yes,):
            if target and target not in incoming:
                after[k] = target
                incoming.add(target)
                yield from visit(i+1)
                incoming.remove(target)
                del after[k]
        if not cond:
            yield from visit(i+1)
    keys = list(g)
    after,incoming = {},set()
    yield from visit(0)


def program(g,order):
    for k,nxt in zip(order,order[1:]+("",),strict=True):
        ops,cond,yes,no = g[k]
        if cond:
            assert nxt in (yes,no)
            branch = (cond,yes) if nxt==no else (INVERT[cond],no)
        else:
            branch = ("ra",yes) if nxt!=yes else None
        yield k,ops,branch


def paths(g):
    """Evaluate once per input cell. The graph never branches inside a bin."""
    visits = {k:np.zeros(16,dtype=int) for k in g}
    calls = {k:np.zeros(16,dtype=int) for k in g}
    for i,(l,h) in enumerate(itertools.product(BINS,repeat=2)):
        x = 4*h*65536+4*l
        conds = {}
        reads = []
        k = "in"
        while k:
            visits[k][i] += 1
            ops,test,yes,no = g[k]
            for op in ops:
                if op=="swap":
                    x = (x>>16)&65535
                w = ((x+32768)&65535)-32768
                if op=="load":
                    conds = dict(mi=x<0)
                elif op=="long":
                    conds = dict(hi=(x&0xffffffff)>0x1fcffff,gt=x>0x1fcffff)
                elif op=="sign":
                    conds = dict(mi=w<0,le=w<=0)
                elif op=="word":
                    conds = dict(hi=(w&65535)>508,gt=w>508)
                elif op in ("low","high","borrow","satL","satH"):
                    reads.append(dict(low=w,high=w+2,borrow=w+3,satL=508,satH=510)[op])
            if not test or conds[test]:
                calls[k][i] += 1
                k = yes
            else:
                k = no
        assert all(0<=a<=510 and not a%2 for a in reads)
        assert sorted(x for x in reads if x>2)==sorted(
            4*min(v,127)+d for v,d in ((l,0),(h,2)) if v>0)
    return visits,calls


def variants(mask):
    g = graph(mask)
    visits,calls = paths(g)
    nominal = sum(visits[k]*sum(OPS[op][1] for op in ops) for k,(ops,*_) in g.items())
    raw = sum(OPS[op][0] for ops,*_ in g.values() for op in ops)
    for order in sorted(set(orders(g))):
        clocks = nominal.copy()
        size = raw
        for k,_,br in program(g,order):
            if not br:
                continue
            size += 2
            if br[0]=="ra":
                clocks += 10*visits[k]
            else:
                taken = calls[k] if br[1]==g[k][2] else visits[k]-calls[k]
                clocks += 8*visits[k]+2*taken
        if size<=120:
            yield dict(mask=mask,order=list(order),bytes=size,cost=clocks.tolist())


def rotation():
    out = []
    for lo,hi in itertools.product(BINS,repeat=2):
        h = hi>0 or (hi==0 and lo>=0)
        l = lo>0 or (lo==0 and h)
        out.append([42,82,84,120][2*h+l]+2*(hi>127)+2*(lo>127))
    return dict(mask=-1,bytes=54,cost=out)


@lru_cache
def catalog():
    counts = {}
    book = {"Q":rotation()}
    for mask in range(8):
        # Retain each graph's own frontier for restricted controls.
        choices = list(variants(mask))
        unique = {}
        for x in sorted(choices,key=lambda x:(x["bytes"],x["order"])):
            unique.setdefault(tuple(x["cost"]),x)
        vectors = np.array(list(unique))
        ids = 0
        for c,x in unique.items():
            if np.count_nonzero((vectors<=c).all(axis=1))==1:
                book[f"{mask}:{ids}"] = x
                ids += 1
        counts[str(mask)] = [len(choices),len(unique),ids]
        assert ids
    return book,counts


I,J = np.triu_indices(48,1)
INCIDENCE = np.zeros((48,len(I)),dtype=int)
INCIDENCE[I,np.arange(len(I))] = INCIDENCE[J,np.arange(len(J))] = 1


def matching(edges,confirm=False):
    costs = np.minimum(edges[I,J],edges[J,I])
    res = milp(costs,integrality=1,bounds=Bounds(0,1),constraints=LinearConstraint(INCIDENCE,1,1),
               options=dict(mip_rel_gap=0.0))
    assert res.success and res.mip_gap==0
    take = res.x>.5
    assert (INCIDENCE[:,take].sum(1)==1).all() and abs(costs[take].sum()-res.fun)<.01
    if confirm:
        # Independent integer blossom implementation in the system Python.
        script = """import json,networkx as nx,sys
g=nx.Graph()
g.add_weighted_edges_from(json.load(sys.stdin))
m=nx.min_weight_matching(g)
assert len(m)==24
print(sum(g[u][v]['weight'] for u,v in m))"""
        payload = np.stack([I,J,costs],axis=1).tolist()
        check = subprocess.check_output(["/usr/bin/python3","-c",script],input=json.dumps(payload),text=True)
        assert int(check)==costs[take].sum()
    return list(zip(I[take].tolist(),J[take].tolist()))


def best_pairs(a,keys,mode="optimal",confirm=False):
    book,_ = catalog()
    cost = np.array([book[k]["cost"] for k in keys])
    cube = a.reshape(48,48,16) @ cost.T
    edges = cube.min(2)
    if mode=="optimal":
        pairs = matching(edges,confirm)
    elif mode=="greedy":
        pairs,used = [],set()
        for _,i,j in sorted((min(edges[i,j],edges[j,i]),int(i),int(j)) for i,j in zip(I,J)):
            if not used.intersection((i,j)):
                pairs.append((i,j))
                used.update((i,j))
    else:
        assert mode in ("same","orient")
        pairs = FIXED
    plan = []
    for i,j in pairs:
        if mode!="same" and edges[j,i]<edges[i,j]:
            i,j = j,i
        plan.append([i,j,keys[int(cube[i,j].argmin())]])
    return plan


def price(a,plan,unroll=True):
    book,_ = catalog()
    assert sorted(v for i,j,_ in plan for v in (i,j))==list(range(48))
    bodies = [book[k] for _,_,k in plan]
    setup = 12*any(b["mask"]>=0 and b["mask"]&1 for b in bodies)
    fixed = (240 if unroll else 340)+setup
    evals = int(a[0,1].sum())//2
    variable = sum(int(a[i,j].ravel()@b["cost"]) for (i,j,_),b in zip(plan,bodies,strict=True))
    return dict(clocks=fixed*evals+variable,per_eval=fixed+variable/evals,
                fixed=fixed,pair_bytes=sum(b["bytes"] for b in bodies) if unroll else 8*54)


def better(a,options):
    def rank(p):
        w = price(a,p)
        return w["clocks"],w["pair_bytes"],p
    return min(options,key=rank)


def locked(a):
    book,_ = catalog()
    def preset(p):
        return [[i,j,"Q"] for i,j in p]
    p = list(range(48))
    random.Random(321231).shuffle(p)
    active = sorted(range(48),key=lambda i:(-a[i,0,2:].sum(),i))
    candidates = dict(Q=preset(FIXED),random=preset(zip(p[::2],p[1::2])),
                      active=preset(zip(active[:24],active[:23:-1])),
                      orient=best_pairs(a,["Q"],"orient"),greedy=best_pairs(a,["Q"],"greedy"),
                      match=best_pairs(a,["Q"]),unroll=preset(FIXED))
    # A program used everywhere needs only one schedule; after matching,
    # separate per-edge programs need pay the long immediate at most once.
    shared = {k:best_pairs(a,[k]) for k in book if k!="Q"}
    for group,limit in (("G",0),("plus",7)):
        keys = [k for k in shared if book[k]["mask"]<=limit]
        options = [keys]
        if limit:
            options.append([k for k in keys if not book[k]["mask"]&1])
        candidates[group+"_shared"] = better(a,(shared[k] for k in keys))
        candidates[group+"_same"] = better(a,(best_pairs(a,ks,"same") for ks in options))
        candidates[group] = better(a,(best_pairs(a,ks,confirm=True) for ks in options))
    return candidates


def score(a,plans):
    simple = ("Q","random","active","orient","greedy","match")
    prices = {k:price(a,p,k not in simple) for k,p in plans.items()}
    for r in prices.values():
        r["saved"] = prices["Q"]["clocks"]-r["clocks"]
    return prices


def nominate():
    a = fetch("design")
    book,counts = catalog()
    plans = locked(a)
    p = score(a,plans)
    assert p["plus"]["clocks"]<=p["G"]["clocks"]<=p["G_shared"]["clocks"]
    assert all(p["match"]["clocks"]<=p[k]["clocks"] for k in ("Q","random","orient","greedy","active"))
    return dict(design=digest(DATA/"design.json"),solver=digest(Path(__file__)),graphs=counts,
                book=book,plans=plans,prices=p)


def result(n):
    base = load(PILOT/"edges/nomination.json")["suites"]
    info = {}
    for s in ("ordinary","late","transfer"):
        a = fetch(s)
        t = score(a,n["plans"])
        for r in t.values():
            r["percent"] = 100*r["saved"]/(123728*base[s]["Q"]["ticks"])
        info[s] = t
    gain = {s:t["plus"]["percent"]-t["G"]["percent"] for s,t in info.items()}
    keep = all(p>=(0 if s=="late" else .1) for s,p in gain.items())
    winner = "plus" if keep else "G"
    advance = all(t[winner]["percent"]>=(.1 if s=="late" else .5) for s,t in info.items())
    return dict(nomination=digest(DATA/"nomination.json"),checks=digest(DATA/"checks.json"),
                reference=digest(PILOT/"edges/nomination.json"),suites=info,delta=gain,
                keep_flags=keep,choice=winner,build=advance)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("lane_solve.py [select|result]")
    t0 = time.monotonic()
    n = nominate()
    print(n["graphs"],"elapsed",round(time.monotonic()-t0,3))
    for k,v in n["prices"].items():
        print(k,v,dict(Counter(t for _,_,t in n["plans"][k])))
    if sys.argv[1:]==["select"]:
        assert not (DATA/"checks.json").exists()
        save(DATA/"nomination.json",n)
    else:
        assert n==load(DATA/"nomination.json")
        r = result(n)
        if sys.argv[1:]:
            save(DATA/"result.json",r)
        else:
            assert r==load(DATA/"result.json")
        print({k:v for k,v in r.items() if k!="suites"})
        for s,t in r["suites"].items():
            print(s,{k:round(v["percent"],5) for k,v in t.items()})
