#!/usr/bin/env python3
"""D42. Seal review ranks on the unchanged search; verify all repeated cutoffs."""
from collections import Counter
import gzip
import hashlib
from pathlib import Path
import statistics
import sys
import time

import chess

import bridge
import orbit_score
from cash_data import uci
from census import union
from wake_data import (BASE, CC, DATA, GRANT, HERE, PILOT, PRIOR, SETS, STATS, digest,
                       fixtures, load, orbit_keys, pins, save, short_roots)

COST = dict(denied=32,direct=72,eligible=100,tested=56,lookups=88,D=84,grants=60)


def prior(name):
    return load(PRIOR/("result.json" if name=="transfer" else "seal.json"))[name]


def read_build(active):
    d = load(DATA/("active.json" if active else "baseline.json"))
    assert d["inputs"]==pins() and (d["stats"],d["base"],d["grant"])==(STATS,BASE,GRANT)
    assert d["reach"]==hashlib.sha256(orbit_keys.read()[0].tobytes()).hexdigest()
    builds = d["builds"]
    if active:
        assert d["seal"]==digest(DATA/"seal.json") and list(builds)==["live","compact"]
        assert builds["live"]["sources"]==load(DATA/"baseline.json")["builds"]["baseline"]["sources"]
        for s in SETS:
            assert builds["compact"][s]["lines"]==builds["live"][s]["lines"]
            assert builds["compact"][s]["events"] is None
    else:
        assert d["boundary"]=="28 predicate and 7 call-site cases" and list(builds)==["baseline"]
    for arm,b in builds.items():
        flags = [] if arm=="compact" else ["-DAUDIT_PROOF","-DWAKE_LIVE="+str(int(active))]
        assert b["flags"]==CC+flags
        for s in SETS:
            assert b[s]["work"]==sum(int(l.split()[-1]) for l in b[s]["lines"])
            if not active:
                assert b[s]["lines"]==fixtures()[s]["host"]
    return builds["live" if active else "baseline"]


def positions(name):
    for line in fixtures()[name]["lines"]:
        if line.startswith("+"):
            b.push_uci(line[1:])
        elif line.startswith("?"):
            yield b
        else:
            b = chess.Board(line.removeprefix("!"))
            if not line.startswith("!"):
                yield b


def answer(b,line,forced):
    *completed,m,s,d,n = line.split()
    assert chess.Move.from_uci(m) in b.legal_moves
    assert forced==(int(n)==1)
    if forced:
        assert not completed and int(d)==1 and b.legal_moves.count()==1
    else:
        assert len(completed)==int(d)
    turns = []
    for i,text in enumerate(completed,1):
        depth,score,work,word = text.split(":")
        move = uci(int(word,16))
        assert int(depth)==i and 0<int(work)<=int(n) and chess.Move.from_uci(move) in b.legal_moves
        assert not turns or turns[-1][0]<int(work)
        turns.append((int(work),int(score),move))
    return dict(move=m,score=int(s),depth=int(d),nodes=int(n),turns=turns)


def read(name,block,active):
    forced = short_roots.check(fixtures())[name]
    path = DATA/f"{'live' if active else 'baseline'}-{name}.gz"
    assert digest(path)==block["events"]
    with gzip.open(path,"rb") as src:
        for j,(board,line) in enumerate(zip(positions(name),block["lines"],strict=True)):
            a = answer(board,line,j in forced)
            assert a["nodes"]<=fixtures()[name]["nodes"]
            events,snapshots = [],[]
            for row in src:
                mark,data = row.split(b" ",1)
                if mark in (b"I",b"R"):
                    d,n,*v = map(int,data.split())
                    bill = dict(zip(STATS,v,strict=True))
                    assert min(v)>=0 and bill["denied"]>=bill["direct"]>=bill["eligible"]>=bill["grants"]
                    assert bill["grants"]==len(events)
                    assert not snapshots or all(bill[k]>=snapshots[-1][k] for k in STATS)
                    if mark==b"R":
                        assert d==0 and n==a["nodes"] and len(snapshots)==len(a["turns"])
                        if j in forced:
                            assert not any(v) and forced[j][1]==line
                        break
                    assert d==len(snapshots)+1 and n==a["turns"][d-1][0]
                    snapshots.append(bill)
                elif active:
                    assert mark==b"A"
                    left,right = data.split(b" :")
                    fields = list(map(int,left.split()))
                    events.append((fields[:len(GRANT)],fields[len(GRANT):],list(map(int,right.split()))))
                else:
                    assert mark==b"B"
                    events.append(tuple(map(int,data.split())))
            else:
                raise ValueError("missing end of root")
            yield a,events,snapshots,bill
        footer = src.read().decode().splitlines()
        assert len(footer)==8 and footer[0].startswith("depth:") and footer[4].startswith("draw:")
        if not active:
            assert footer==load(PILOT/"parcel/B-trace.json")["suites"][name]["footer"]


def offers(name):
    """Join D41 grant bits and writer stamps with D35's cutoff and interval."""
    route = prior(name)
    meta = PRIOR/f"{name}.json"
    assert digest(meta)==route["record"] and digest(meta.with_suffix(".gz"))==load(meta)["events"]
    old,_ = bridge.parse(name)
    with gzip.open(meta.with_suffix(".gz"),"rb") as src:
        for i,events in enumerate(old,1):
            selected = []
            for line in src:
                if line.startswith(b"R "):
                    assert int(line.split()[1])==i
                    break
                fields = line.split(b" :",1)[0].split()
                if int(fields[7])<12288 and int(fields[12])&2:
                    selected.append(tuple(map(int,fields[:3])))
            else:
                raise ValueError("missing D41 root")
            cols = bridge.COLUMNS
            selected_rows = events[events[:,0].searchsorted([e[0] for e in selected])]
            expected = []
            for (start,slot,serial),z in zip(selected,selected_rows.tolist(),strict=True):
                v = dict(zip(cols,z,strict=True))
                assert start==v["start"] and v["depth"]>0 and v["span"]<=2
                assert v["beta"]-v["alpha"]==1
                expected.append((start,v["end"],v["stop"],slot,serial,v["beta"],v["score"]))
            yield expected
        assert not src.read()


def rank(name,block):
    seal = load(PRIOR/"seal.json")
    j = seal["programs"].index("KD2:1")
    rows = []
    source = prior(name)
    for (a,events,_,bill),fixed,expected in zip(read(name,block,False),source["roots"],offers(name),strict=True):
        assert a["nodes"]==fixed["n"]
        prices = dict(zip(seal["fields"],fixed["prices"][j],strict=True))
        assert all(bill[k]==fixed[k] for k in ("denied","direct"))
        assert all(bill[k]==prices[k] for k in ("eligible","tested","lookups","D","grants","coarse"))
        assert not any(bill[k] for k in ("linked_stores","linked_imports","regrants","visited"))
        assert [e[:-1] for e in sorted(events)]==expected
        completed = [e for e in events if not e[2]]
        assert union(completed)==prices["covered"] and len(events)-len(completed)==prices["stopped"]
        disagree = [e for e in completed if (e[-1]>=e[-3])!=(e[-2]>=e[-3])]
        rows.append(dict(covered=prices["covered"],offers=len(events),stopped=prices["stopped"],
                         scores=sum(e[-1]!=e[-2] for e in completed),disagree=len(disagree),
                         witness=list(min(disagree)) if disagree else None))
    limit = len(rows)//4
    assert limit==(14 if name=="ordinary" else 24)
    base = sorted(range(len(rows)),key=lambda i:-rows[i]["covered"])
    extra = sorted(base,key=lambda i:-rows[i]["disagree"])
    summary = {k:sum(row[k] for row in rows) for k in ("covered","offers","stopped","scores","disagree")}
    return dict(rows=rows,volume=base[:limit],contradiction=extra[:limit],summary=summary)


def seal():
    b = read_build(False)
    scripts = (Path(__file__),HERE/"orbit_score.py",HERE/"bridge.py",HERE/"cash_data.py",HERE/"census.py")
    return dict(inputs=pins(),scripts={f.name:digest(f) for f in scripts},
                baseline=digest(DATA/"baseline.json"),cost=COST,blocks={s:rank(s,b[s]) for s in SETS})


def audit():
    r = seal()
    assert r==load(DATA/"seal.json")
    return r


def check_grants(events,bill,board,root,n,arrays):
    index,edges = arrays
    prev = old = linked = coarse = visited = 0
    for fields,past,tree in events:
        (at,slot,serial,age,link,ply,depth,stored,flag,raw,score,alpha,beta,key,side,castle,
         rights,game,barrier,clock,source,word,span,hit,known) = fields
        assert 0<prev+1<=at<=n and slot//2==key%65536 and serial>=1 and 0<=age<=root
        assert link in (0,1) and hit in (0,1) and 0<=key<=orbit_score.LOW
        assert (side^(ply%2),rights)==board and not castle&~rights
        assert 0<ply<64 and 1<=depth<=stored and alpha+1==beta
        assert score==raw+(ply if raw < -28872 else -ply if raw>28872 else 0)
        assert flag==1 or (flag==2 and score>=beta) or (flag==3 and score<=alpha)
        assert 0<=barrier<=game<512 and known==min(clock,game-barrier)==len(past)
        assert all(0<=k<=orbit_score.LOW for k in past)
        assert (span==1 and 0<word<4096) or (span==2 and 8192<=word<12288)
        assert 0<=source<100 and 0<clock<100-span
        def bit(h):
            return word & (1<<(h%16%12))
        collisions = []
        for d,k in enumerate(past,1):
            for i in range(1,span+1):
                if (d+i)%2 or d+i<4 or not bit(k):
                    continue
                collisions.append(d)
                if i==1:
                    assert not index[int(bool(castle)),side,(key^k)%65536]
                else:
                    assert not rights and min(clock,ply)>=3 and d==2
                    assert key^past[0] in edges[0][1-side] and past[0]^past[1] in edges[0][side]
                    assert not bit(key^past[0]^past[1])
        assert collisions
        conflicts,_ = orbit_score.proof(tree,side,castle,key,past,word,span,edges)
        assert not conflicts
        prev = at
        old += int(age>0)
        linked += link
        coarse += hit
        visited += len(tree)
    assert (old,linked,coarse,visited)==tuple(bill[k] for k in ("old_grants","regrants","coarse","visited"))
    assert bill["imports"]>=max(len(events),bill["old_imports"],bill["linked_imports"])
    assert bill["stores"]>=bill["linked_stores"] and bill["linked_imports"]>=linked


def milestone(a,b,steps,depth,unit):
    if depth<=0:
        return None
    g,gs,gm = a["turns"][depth-1]
    new,ns,nm = b["turns"][depth-1]
    toll = sum(v*steps[depth-1][k] for k,v in COST.items())
    return dict(depth=depth,g=g,new=new,fee=toll,move=gm!=nm,score=gs!=ns,
                net=100*(g-new-toll/unit)/g)


def compare(rows,label,unit):
    used = [row[label] for row in rows if row[label]]
    base,new,fee = (sum(row[k] for row in used) for k in ("g","new","fee"))
    gross = 100*(base-new)/base
    toll = 100*fee/unit/base
    values = [row["net"] for row in used]
    return dict(roots=len(used),base=base,new=new,fee=fee,gross=gross,toll=toll,net=gross-toll,
                double=gross-2*toll,median=statistics.median(values),
                signs=[sum(x>0 for x in values),values.count(0),sum(x<0 for x in values)],
                moves=sum(r["move"] for r in used),scores=sum(r["score"] for r in used))


def study(name,block,plan,arrays):
    fixed = prior(name)
    unit = fixed["clocks"]/fixed["work"]
    assert fixed["clocks"]==123728*sum(load(PILOT/"threshold/G-jit.json")["ticks"][name])
    rows,stats = [],Counter()
    baseline = fixtures()[name]["host"]
    inputs = zip(read(name,block,True),baseline,orbit_score.positions(name),positions(name),strict=True)
    for i,((b,events,steps,bill),g,board,pos) in enumerate(inputs):
        check_grants(events,bill,board,i,b["nodes"],arrays)
        stats.update(bill)
        a = answer(pos,g,b["nodes"]==1)
        d = min(len(a["turns"]),len(b["turns"]))
        assert d or a["nodes"]==b["nodes"]==1
        rows.append(dict(depth=b["depth"]-a["depth"],move=a["move"]!=b["move"],
                         score=a["score"]!=b["score"],base=a["nodes"],new=b["nodes"],bill=bill,
                         last=milestone(a,b,steps,d,unit),previous=milestone(a,b,steps,d-1,unit)))
    last = compare(rows,"last",unit)
    depth = [r["depth"] for r in rows]
    assert sum(r["base"] for r in rows)==fixed["work"]
    changes = [i for i,r in enumerate(rows) if r["move"]]
    yields = {k:len(set(plan[k])&set(changes)) for k in ("volume","contradiction")}
    yields.update(uniform=len(changes)/4,lead=yields["contradiction"]-yields["volume"])
    gates = dict(median=last["median"]>0,pooled=last["net"]>=(1 if name=="late" else .25),
                 double=last["double"]>=0,depth=20*sum(depth)>=-len(rows))
    return dict(stats=dict(stats),work=block["work"],baseline=fixed["work"],changes=changes,
                scores=sum(r["score"] for r in rows),depth=sum(depth),
                depth_signs=[sum(x>0 for x in depth),depth.count(0),sum(x<0 for x in depth)],
                forced=[i for i,r in enumerate(rows) if not r["last"]],last=last,
                previous=compare(rows,"previous",unit),review=yields,gates=gates,rows=rows)


def result():
    plan = audit()
    live = read_build(True)
    index,_,plain = orbit_keys.read()
    wide = [set(),set()]
    for side,_,delta in orbit_keys.calculate()[-1]:
        wide[side].add(delta)
    arrays = (index,(plain,wide))
    blocks = {s:study(s,live[s],plan["blocks"][s],arrays) for s in SETS}
    counts = sum(v["baseline"]+2*v["work"] for v in blocks.values())
    assert counts<=65000000 and sum(b["stats"]["linked_imports"] for b in blocks.values())>0
    leads = [blocks[k]["review"]["lead"] for k in SETS]
    return dict(seal=digest(DATA/"seal.json"),active=digest(DATA/"active.json"),counts=counts,
                keep_contradictions=leads[2]>=2 and sum(leads[:2])>=0,
                advance=all(all(b["gates"].values()) for b in blocks.values()),blocks=blocks)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("use wake_score.py [select|result] with assertions")
    start = time.monotonic()
    if sys.argv[1:]==["select"]:
        assert not list(DATA.glob("live-*")) and not (DATA/"active.json").exists()
        r = seal()
        path = DATA/"seal.json"
        save(path,r)
    else:
        r = result()
        path = DATA/"result.json"
        if sys.argv[1:]:
            save(path,r)
        else:
            assert load(path)==r
        print({k:v for k,v in r.items() if k!="blocks"})
    for name,b in r["blocks"].items():
        print(name,{k:v for k,v in b.items() if k not in ("rows","volume","contradiction")})
    print(digest(path),round(time.monotonic()-start,3),"s")
