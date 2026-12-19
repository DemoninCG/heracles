#!/usr/bin/env python3
"""D41. Reconstruct mask vetoes, path conflicts, interval unions and prices."""
from collections import Counter
from pathlib import Path
import sys
import time

import chess
import numpy as np

import bridge
from census import union
from orbit_data import DATA, FIELDS, PILOT, SETS, digest, fixtures, load, orbit_keys, pins, read, save

STEPS = ("1","2","D2","D3","T3","T4")
PROGRAMS = ["pass"]+[f"{k}{s}:{m}" for s in STEPS for k in "OK" for m in (1,2,3)]
PRICES = "eligible scanned tested lookups D T grants stopped covered coarse".split()
LOW = (1<<48)-1


def positions(name):
    for line in fixtures()[name]["lines"]:
        if line.startswith("+"):
            b.push_uci(line[1:])
            continue
        if not line.startswith("?"):
            b = chess.Board(line.removeprefix("!"))
            if line.startswith("!"):
                continue
        squares = (chess.H1,chess.A1,chess.H8,chess.A8)
        rights = sum(1<<i for i,s in enumerate(squares) if b.castling_rights & (1<<s))
        yield int(not b.turn),rights


def proof(tree,side,castle,now,past,word,span,edges):
    # Decode preorder independently, check every transition, and query
    # exact predecessor sets by future distance instead of hash bins.
    stack = [now]
    queries = {i:{h:d for d,h in enumerate(past,1) if d+i>=4 and (d+i)%2==0}
               for i in range(1,span+1)}
    hits = 0
    example = None
    for event in tree:
        i,key = event>>48,event&LOW
        assert 1<=i<=min(len(stack),span) and word & (1<<((key&15)%12))
        del stack[i:]
        color = side^((i-1)&1)
        assert stack[-1]^key in edges[bool(castle)][color]
        stack.append(key)
        if key in queries[i]:
            # Preserve multiplicity even when several eligible previous
            # positions share a key.
            hits += sum(h==key and d+i>=4 and (d+i)%2==0 for d,h in enumerate(past,1))
            if example is None:
                example = dict(d=queries[i][key],future=stack[1:])
    return hits,example


def check(record,board,old,arrays,edges,examples,tally,row):
    _,_,_,v,head,hist,tree,hits = record
    index,pair,plain = arrays
    keep = v["span"]<=4
    z = {k:a[keep] for k,a in v.items() if k!="suffix"}
    suffixes = np.split(v["suffix"],np.cumsum(v["known"])[:-1])
    suffixes = [a.tolist() for a,short in zip(suffixes,keep) if short]
    items = np.array(head,dtype=np.int64).reshape(-1,len(FIELDS))
    x = dict(zip(FIELDS,items.T,strict=True))
    for k in ("start","slot","serial","known"):
        assert np.array_equal(x[k],z[k])
    assert np.array_equal(x["word"],z["saved"])
    plys = old[np.searchsorted(old[:,0],x["start"]),bridge.COLUMNS.index("ply")]
    assert np.array_equal(x["ply"],plys) and np.all(x["root"]==board[1])
    assert np.array_equal(x["side"],board[0]^(plys&1))
    assert not (x["rights"]&~x["root"]).any()
    for j,(prefix,short,walk,count) in enumerate(zip(hist,suffixes,tree,hits,strict=True)):
        start,slot,serial,ply,side,castle,root,word,n,ones,twos,threes,flags = head[j]
        key,span,hm = (int(z[k][j]) for k in ("key","span","target"))
        assert len(prefix)==n and [h&4095 for h in prefix]==short
        assert all(0<=h<=LOW for h in prefix)
        joint = not root and min(ply,hm)>=3
        if joint:
            assert key^prefix[0] in plain[1-side]
            if n>=2:
                assert prefix[0]^prefix[1] in plain[side]
        def bit(h):
            return (word>>(h%16%12))&1
        due = {d for d in range(1,n+1)
               if any(i+d>=4 and (i+d)%2==0 for i in range(1,span+1))}
        assert len(due)==z["scan"][j]
        veto = {d for d in due if bit(prefix[d-1])}
        assert veto
        odd = {d for d in veto if d%2}
        missing = {d for d in odd if not index[int(castle!=0),side,(key^prefix[d-1])&65535]}
        naive = not (veto-missing)
        assert ones==(len(odd) if span<=2 else 0)
        if span<=2:
            veto -= missing
        basic = not veto
        assert twos==(joint and 2 in veto and span<=3)
        if twos and not bit(key^prefix[0]^prefix[1]):
            veto.remove(2)
        double = not veto
        assert threes==(joint and 1 in veto)
        if threes and not (pair[word&4095] & (1<<((key^prefix[0])%16))):
            veto.remove(1)
        full = not veto
        assert flags==basic+2*double+4*full+8*naive
        assert full==(full and (span<3 or joint))
        conflicts,example = proof(walk,side,castle,key,prefix,word,span,edges)
        assert conflicts==count and not (full and conflicts)
        assert not conflicts or not z["wide"][j]
        false_alarm = full and not z["wide"][j]
        false_grant = naive and conflicts>0
        tally.update(probes=1,edges=len(walk),retained_hits=int(conflicts>0),naive=int(naive),
                     false_grant=int(false_grant),full=int(full),coarse=int(false_alarm))
        for k,active in (("unsafe",false_grant),("coarse",false_alarm)):
            if active and k not in examples:
                examples[k] = dict(root=row,start=start,slot=slot,writer=serial,ply=ply,side=side,
                                   rights=castle,root_rights=root,key=key,word=word,span=span,
                                   previous=prefix,tree=walk,match=example,flags=flags)
    return z,x


def price(program,v,x):
    if program=="pass":
        return [0]*len(PRICES)
    spec,depth = program.split(":")
    mode = 2 if "T" in spec else 1 if "D" in spec else 0
    eligible = (v["stored_depth"]>=int(depth)) & (v["span"]<=int(spec[-1]))
    guards = ((x["root"]==0)&(x["ply"]>=3)&(v["target"]>=3)) | (v["span"]<=2)
    if spec[0]=="O":
        guards &= x["rights"]==0
    scanned = eligible & guards
    grant = scanned & ((x["grants"] & (1<<mode))!=0)
    done = grant & (v["stop"]==0)
    intervals = list(zip(v["start"][done].tolist(),v["end"][done].tolist()))
    effective = union(intervals)
    end = count = 0
    for a,z in intervals:
        if a<end:
            assert z<=end
        else:
            count += z-a
            end = z
    assert count==effective
    return list(map(int,[eligible.sum(),scanned.sum(),v["scan"][scanned].sum(),
                         x["O"][scanned].sum(),x["D"][scanned].sum() if mode else 0,
                         x["T"][scanned].sum() if mode==2 else 0,grant.sum(),(grant&~done).sum(),
                         effective,(grant&~v["wide"]).sum()]))


def study(name):
    arrays = orbit_keys.read()
    # A later edge can also follow a loss of rights, so give a tree
    # starting with rights every legal rights-mask transition.
    wide = [set(),set()]
    for side,rights,delta in orbit_keys.calculate()[-1]:
        wide[side].add(delta)
    edges = (arrays[-1],wide)
    tally,examples,roots = Counter(),{},[]
    old,_ = bridge.parse(name)
    for i,(record,board,prior) in enumerate(zip(read(name),positions(name),old,strict=True)):
        n,bill,ab = record[:3]
        v,x = check(record,board,prior,arrays,edges,examples,tally,i)
        prices = [price(k,v,x) for k in PROGRAMS]
        roots.append(dict(n=n,denied=bill["denied"],direct=ab,prices=prices))
    work = sum(r["n"] for r in roots)
    clocks = 123728*sum(load(PILOT/"threshold/G-jit.json")["ticks"][name])
    denied = sum(r["denied"] for r in roots)
    direct = sum(r["direct"] for r in roots)
    table = {}
    for j,k in enumerate(PROGRAMS):
        rows = [r["prices"][j] for r in roots]
        bill = dict(zip(PRICES,map(sum,zip(*rows,strict=True)),strict=True))
        fees = dict(base=32*denied+72*direct if j else 0,guards=100*bill["eligible"],
                    scan=56*bill["tested"],one=88*bill["lookups"],two=84*bill["D"],
                    three=96*bill["T"],finish=60*bill["grants"])
        gross = 100*bill["covered"]/work
        toll = 100*sum(fees.values())/clocks
        active = sum(r[8]>0 for r in rows)
        table[k] = dict(**bill,roots=active,fees=fees,gross=gross,toll=toll,net=gross-toll,double=gross-2*toll)
    assert tally["full"]==table["KT4:1"]["grants"] and tally["coarse"]==table["KT4:1"]["coarse"]
    return dict(record=digest(DATA/f"{name}.json"),work=work,denied=denied,direct=direct,clocks=clocks,
                tally=dict(tally),examples=examples,table=table,roots=roots)


def plan():
    a,b = study("ordinary"),study("late")
    def rank(k):
        x,y = a["table"][k]["net"],b["table"][k]["net"]
        return (x+y)/2,x
    picks = dict(primary=max(PROGRAMS,key=rank),simple=max(PROGRAMS[:13],key=rank))
    return dict(inputs=pins(),checker=digest(Path(__file__)),ordinary=a,late=b,picks=picks,
                programs=PROGRAMS,fields=PRICES)


def audit():
    d = plan()
    assert d==load(DATA/"seal.json")
    return d


def result():
    d = audit()
    transfer = study("transfer")
    blocks = d["ordinary"],d["late"],transfer
    assert sum(b["work"] for b in blocks)==20695976
    best,other = d["picks"]["primary"],d["picks"]["simple"]
    leads = [b["table"][best]["net"]-b["table"][other]["net"] for b in blocks]
    gates = {}
    for name,b in zip(SETS,blocks,strict=True):
        t = b["table"][best]
        gates[name] = dict(net=t["net"]>=(1.25 if name=="late" else .4),
                           double=t["double"]>=0,spread=t["roots"]>=20)
    keep = all(blocks[i]["tally"][k]>0 for i in (0,2) for k in ("false_grant","coarse"))
    return dict(seal=digest(DATA/"seal.json"),transfer=transfer,picks=d["picks"],leads=leads,
                keep_paths=leads[-1]>=.1 and leads[1]>=0,keep_checker=keep,gates=gates,
                advance=all(all(v.values()) for v in gates.values()))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("use orbit_score.py [select|result] with assertions")
    t0 = time.monotonic()
    if sys.argv[1:]==["select"]:
        assert not (DATA/"transfer.gz").exists()
        r = plan()
        save(DATA/"seal.json",r)
        print(r["picks"])
    else:
        r = result()
        if sys.argv[1:]:
            save(DATA/"result.json",r)
        else:
            assert r==load(DATA/"result.json")
        print({k:v for k,v in r.items() if k!="transfer"})
    for name in SETS:
        if name in r:
            print(name,r[name]["tally"],r[name]["table"][r["picks"]["primary"]])
    print(round(time.monotonic()-t0,3),"s")
