#!/usr/bin/env python3
"""D46. Verify projected history equivalence and price actual play to common depths."""
from collections import Counter
import gzip
from pathlib import Path
import statistics

import footprint_panel as sample
from footprint_data import (ACTIVE, ARMS, AUDIT, CAPS, DATA, EVENT, FIELDS, HERE, HOME, PANEL,
                            PILOT, PROBE, RUNS, SIZE, digest, flags, load, panel, pins)
from census import union
import orbit_keys
from wake_score import answer

UNIT = 14000
COST = dict(clear=4096*24,writes=20,deep=112,tries=64,scan=56,keys=80,done=48,
            denied=28,direct=100,compare=124,grants=60)
LONG = 0xf000
LOW = (1<<48)-1


def price(arm,traffic):
    return sum(n*traffic[k] for k,n in COST.items())+(64*traffic["scan"] if arm in "PJ" else 0)


def inputs():
    paths = [Path(__file__),HERE/"wake_score.py",HERE/"cash_data.py",HERE/"orbit_keys.py",
             HERE/"census.py",PILOT/"orbit/keys.json"]
    return {str(f.relative_to(HOME)):digest(f) for f in paths}


def records(which):
    path = DATA/f"{which}.json"
    r = load(path)
    assert r["inputs"]==pins() and r["fields"]==list(COST)==FIELDS
    assert r["checks"]==AUDIT and r["event"]==EVENT and r["caps"]==list(CAPS)
    builds,runs = r["builds"],r["runs"]
    assert list(builds)==list(runs)==RUNS and len(set(b["binary"] for b in builds.values()))==len(RUNS)
    if which=="transfer":
        assert r["seal"]==digest(DATA/"seal.json") and builds==load(DATA/"design.json")["builds"]
    plain = builds["plain"]["sources"]
    assert plain["probe.c"]==digest(PROBE)
    assert plain["search.c"]==load(PILOT/"threshold/G.json")["changes"]["heracles/engine/search.c"]
    for arm,row in runs.items():
        b = builds[arm]
        assert b["flags"]==flags(arm)
        assert row["code"]==0 and len(row["lines"])==2*SIZE
        assert row["work"]==sum(int(l.split()[-1]) for l in row["lines"])
        if arm in ARMS:
            assert row["events"]==digest(DATA/f"{which}-{arm}.gz")
            assert b["sources"]==builds["G"]["sources"]
            assert row["lines"]==runs["plain" if arm=="G" else "fast"+arm]["lines"]
        else:
            assert row["events"] is None
            if arm!="plain":
                assert b["preflight"]==[ACTIVE.index(arm[-1]),30]
                assert b["sources"]==builds["fastH"]["sources"]
    assert r["work"]==sum(z["work"] for z in runs.values())<=SIZE*sum(CAPS)*len(RUNS)
    return r


def match(word,key):
    if 4096<=word<8192:
        return (key&4095)==(word&4095)
    return bool(word & (1<<((key&15)%12)))


def projection(arm,word,n,arr,p):
    base = p if arm in "BJ" and p<=len(arr) else 0
    cut = base-1 if base else len(arr)
    span = max(1,word>>12)
    def keep(d,key):
        if arm in "HB" or not word or word>=LONG or n+span>=100:
            return True
        first = 4-d if d<3 else 2-d%2
        return first<=span and match(word,key)
    return base,[(d,k) for d,k in enumerate(arr[:cut],1) if keep(d,k)]


def grant(parts,arm,board,leg,edges):
    left,right = parts.split(b" :")
    v = list(map(int,left.split()))
    (at,mask,slot,serial,age,link,p,w,depth,stored,flag,raw,score,beta,
     key,game,barrier,n,word,count) = v[:len(EVENT)]
    assert slot//2==key%65536 and serial>0 and 0<=age<=leg and link in (0,1)
    assert 0<=w<64 and 0<p<64 and game==board.ply()+p<448
    assert 0<=barrier<=game and 0<n<100 and count==min(n,game-barrier)
    assert 1<=depth<=stored and 2<=stored<=127
    assert score==raw+(p if raw < -28872 else -p if raw>28872 else 0)
    assert flag==1 or (flag==2 and score>=beta) or (flag==3 and score<beta)
    old,now = v[len(EVENT):len(EVENT)+count],v[len(EVENT)+count:]
    assert len(old)==len(now)==count and all(0<=k<=LOW for k in [key,*old,*now])
    assert 0<word<=65535 and not 0xf200<=word<0xf264
    # The normal test must actually have denied the candidate.
    span = max(1,word>>12)
    if word<=LONG:
        assert not (flag==2 and raw<=0 or flag==3 and raw>=0)
        assert word==LONG or n+span>=100 or any(
            match(word,k) and any((d+i)%2==0 and d+i>=4 for i in range(1,span+1))
            for d,k in enumerate(now,1))
    expected = 0
    for i,a in enumerate(ACTIVE):
        if arm!="G" and arm!=a or age and a in "BJ":
            continue
        x = projection(a,word,n,old,w)
        y = projection(a,word,n,now,p)
        if x==y and len(x[1])<=4:
            if x[0]:
                assert old[x[0]-1:]==now[x[0]-1:]
            expected |= 1<<i
    assert expected==mask and mask
    if old!=now:
        assert not mask&5 and word<LONG and span+n<100
    stack = [key]
    visited=0
    for item in map(int,right.split()):
        i,x = item>>48,item&LOW
        assert old!=now and 1<=i<=min(len(stack),span) and match(word,x)
        del stack[i:]
        assert stack[-1]^x in edges[int(not board.turn)^((p+i-1)%2)]
        stack.append(x)
        for d,(a,b) in enumerate(zip(old,now),1):
            if i+d>=4 and (i+d)%2==0:
                assert (x==a)==(x==b)
        visited+=1
    return (at,mask,score,beta),dict(events=1,different=int(old!=now),old=age,
                                     regrants=link,special=int(word>=LONG),visits=visited)


def turn(src,arm,board,leg,edges,line):
    a = answer(board,line,False)
    assert 1<a["nodes"]<=CAPS[leg] and a["turns"]
    choices = ACTIVE if arm=="G" else arm
    prev,at = None,0
    checks,counts,seen = Counter(),Counter(),{}
    pending,steps = [],[]
    for raw in src:
        tag,data = raw.split(b" ",1)
        if tag==b"A":
            event,info = grant(data,arm,board,leg,edges)
            start,mask,score,beta = event
            assert at<start<=a["nodes"]
            at = start
            checks.update(info)
            for i,k in enumerate(ACTIVE):
                if mask & (1<<i):
                    counts[k]+=1
            if arm=="G":
                pending.append(event)
            continue
        if tag==b"E":
            start,end,stop,returned = map(int,data.split())
            marker,mask,score,beta = pending.pop()
            assert arm=="G" and start==marker and start<=end<=a["nodes"] and stop in (0,1)
            assert start not in seen
            seen[start]=(end,stop,mask,score!=returned,(score>=beta)!=(returned>=beta))
            continue
        assert tag in (b"I",b"R") and not pending
        d,n,*v = map(int,data.split())
        assert at<=n and min(v)>=0 and (not prev or all(x>=y for x,y in zip(v,prev,strict=True)))
        prev = v
        facts = dict(zip(AUDIT,v[len(choices)*len(FIELDS):],strict=True))
        assert all(facts[k]==checks[k] for k in AUDIT[7:])
        assert facts["writes"]>=facts["linked_writes"] and facts["imports"]>=facts["linked_imports"]
        assert facts["denied"]>=facts["direct"]>=facts["events"]
        if arm=="G":
            assert facts["events"]==len(seen) and not facts["linked_writes"] and not facts["regrants"]
        else:
            assert facts["imports"]>=facts["events"]==counts[arm]
        bills = {}
        for j,k in enumerate(choices):
            w = len(FIELDS)
            r = bills[k] = dict(zip(FIELDS,v[w*j:w*(j+1)],strict=True))
            assert all(facts[t]==r[t] for t in ("writes","denied","direct"))
            assert r["clear"]==int(k in "BJ") and r["writes"]>=r["deep"]
            assert r["direct"]>=r["compare"]>=r["grants"]==counts[k]
            assert r["deep"]+r["direct"]>=r["tries"]>=r["done"]>=r["compare"]
            assert r["scan"]>=r["keys"] and r["keys"]<=4*r["tries"]
        if tag==b"R":
            assert d==0 and n==a["nodes"] and len(steps)==a["depth"]
            return a,steps,bills,facts,seen
        assert d==len(steps)+1 and n==a["turns"][d-1][0]
        steps.append(bills)
    raise ValueError("missing submission")


def read(which,arm,lines,positions,edges):
    out = []
    with gzip.open(DATA/f"{which}-{arm}.gz","rb") as src:
        for i,(line,b) in enumerate(zip(lines,positions,strict=True)):
            out.append(turn(src,arm,b,i%2,edges,line))
        rest = src.read().decode().splitlines()
        assert len(rest)==8 and rest[0].startswith("depth:") and rest[4].startswith("draw:")
    return out


def forecast(base,arm):
    events,traffic = Counter(),Counter()
    work=0
    bit=1<<ACTIVE.index(arm)
    for a,_,bills,_,seen in base:
        traffic.update(bills[arm])
        work+=a["nodes"]
        complete=[]
        for start,(end,stop,mask,diff,disagree) in seen.items():
            if mask&bit:
                if stop:
                    events["interrupted"]+=1
                    continue
                complete.append((start,end))
                events["scores"]+=diff
                events["contradictions"]+=disagree
        events["covered"]+=union(complete)
        events["roots"]+=int(bool(complete))
    assert events["covered"]<=work
    gross = 100*events["covered"]/work
    toll = 100*price(arm,traffic)/(work*UNIT)
    return dict(work=work,gross=gross,toll=toll,net=gross-toll,traffic=traffic,
                interrupted=events["interrupted"],roots=events["roots"],covered=events["covered"],
                scores=events["scores"],contradictions=events["contradictions"])


def milestone(g,a,steps,arm,d):
    if d<1:
        return None
    old,os,om=g["turns"][d-1]
    new,ns,nm=a["turns"][d-1]
    fee = price(arm,steps[d-1][arm])
    return dict(depth=d,g=old,new=new,fee=fee,net=100*(old-new-fee/UNIT)/old,
                move=om!=nm,score=os!=ns)


def compare(rows,level):
    v = [r[level] for r in rows if r[level]]
    if not v:
        return None
    old,new,fee = (sum(x[k] for x in v) for k in ("g","new","fee"))
    gross,toll = 100*(old-new)/old,100*fee/(UNIT*old)
    values = [x["net"] for x in v]
    return dict(roots=len(v),g=old,new=new,fee=fee,gross=gross,toll=toll,net=gross-toll,
                median=statistics.median(values),double=gross-2*toll,
                signs=[sum(x>0 for x in values),values.count(0),sum(x<0 for x in values)],
                moves=sum(r["move"] for r in v),scores=sum(r["score"] for r in v))


def live(base,actual,arm):
    rows,facts,traffic = [],Counter(),Counter()
    for (g,*_),(a,steps,bill,stats,_) in zip(base,actual,strict=True):
        facts.update(stats)
        traffic.update(bill[arm])
        d = min(a["depth"],g["depth"])
        rows.append(dict(last=milestone(g,a,steps,arm,d),prior=milestone(g,a,steps,arm,d-1),
                         move=g["move"]!=a["move"],score=g["score"]!=a["score"],
                         depth=a["depth"]-g["depth"],grants=bill[arm]["grants"]))
    assert len(rows)==SIZE
    return dict(last=compare(rows,"last"),prior=compare(rows,"prior"),traffic=traffic,
                facts=facts,rows=rows,roots=sum(r["grants"]>0 for r in rows),
                moves=sum(r["move"] for r in rows),scores=sum(r["score"] for r in rows),
                plies=sum(r["depth"] for r in rows))


def block(which):
    data = records(which)
    boards = [b for row in panel(which) for b in sample.positions(row["moves"])]
    orbit_keys.read()
    edges = [set(),set()]
    for c,_,delta in orbit_keys.population():
        edges[c].add(delta)
    def observations(arm):
        return read(which,arm,data["runs"][arm]["lines"],boards,edges)
    base = observations("G")
    info = {}
    for arm in ACTIVE:
        active = observations(arm)
        info[arm] = {k:dict(forecast=forecast(base[i::2],arm),live=live(base[i::2],active[i::2],arm))
                     for i,k in enumerate(("warm","target"))}
    return dict(record=digest(DATA/f"{which}.json"),work=data["work"],arms=info)


def metrics(b):
    result = {"G":dict(forecast=0.,live=0.,plies=0)}
    for k,v in b["arms"].items():
        x = v["target"]
        result[k] = dict(forecast=x["forecast"]["net"],live=x["live"]["last"]["net"],
                         plies=x["live"]["plies"])
    return result
