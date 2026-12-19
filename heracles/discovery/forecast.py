#!/usr/bin/env python3
"""D60. Features at completed depths, labels from the later chronological trace."""
from collections import namedtuple
import gzip
import json
from pathlib import Path

from cash_data import uci
import dividend
from dividend import BLOCKS, HERE, HOME, PILOT, digest, hard, load, save, spill

LOCK = PILOT/"forecast.md"
DATA = PILOT/"forecast"
PRIOR = dividend.DATA/"result.json"
FIELDS = "xabcusghd"
DOMAIN = dict(zip(FIELDS,[65535]*5+[8,96,96,63],strict=True))
PRICE = 409600
G = ["x","u",["+","x","a"],*[["+","x",["*",n,"a"]] for n in (2,3,4)],
     ["+","x",["*",2,"b"]],["+","x",["+","a","b"]],
     ["+","x",["*",2,["max","a","b"]]],["+","x",["max","a",["*",2,"b"]]]]
Event = namedtuple("Event","turn opening black ply facts credit lost change successor")


def pins():
    assert digest(LOCK)=="3301a5d18c2849b2783c599ae8caa7176bea8ca1d8f856c566ac87a9e175a0aa"
    assert digest(PRIOR)=="79b9f5d4f6dad6b95eab6b1a2e41752013d41981d5c0f03aac6d65baa23ce134"
    r = load(PRIOR)
    assert r["fund"] and r["require_two"] and digest(dividend.RECORD)==r["capture"]
    assert load(dividend.RECORD)["inputs"]==dividend.pins() and digest(dividend.OUT)==r["lines"]
    sources = [Path(__file__),HERE/"forecast_write.py",LOCK,PRIOR,dividend.RECORD,dividend.OUT,
               HERE/"edge_write.py",HERE/"audit.py",HERE/"round.py",HERE/"dividend_score.py"]
    assert digest(sources[-1])==r["scorer"]
    return {str(p.relative_to(HOME)):digest(p) for p in sources}


def validate(expr):
    """Bound every intermediate. Only scalar constants may multiply a score."""
    if type(expr)==int and -16<=expr<=16:
        return 0,abs(expr)
    if type(expr)==str and expr in DOMAIN:
        return 0,DOMAIN[expr]
    if type(expr)!=list or not expr or expr[0] not in ("+","-","min","max","abs","*"):
        raise ValueError("operator")
    op,*children = expr
    if len(children)!=(1 if op=="abs" else 2) or (op=="*" and type(children[0])!=int):
        raise ValueError("arity or multiplier")
    sizes,bounds = zip(*(validate(c) for c in children))
    bound = sum(bounds) if op in ("+","-") else bounds[0]*bounds[1] if op=="*" else max(bounds)
    if sum(sizes)>=10 or bound>=2**31:
        raise ValueError("expression too large")
    return 1+sum(sizes),bound


def evaluate(expr,f):
    if type(expr)!=list:
        return f[expr] if type(expr)==str else expr
    op = expr[0]
    x = evaluate(expr[1],f)
    if op=="abs":
        return abs(x)
    y = evaluate(expr[2],f)
    if op=="+":
        return x+y
    if op=="-":
        return x-y
    if op=="*":
        return x*y
    assert op in ("min","max")
    return min(x,y) if op=="min" else max(x,y)


def rate(previous):
    if previous is None or previous["nodes"]==1 or not previous["ticks"]:
        return 144
    return max(96,min(224,16*previous["nodes"]//previous["ticks"]))


def clipped(v):
    return max(-96,min(v,96))


def prefix(levels,hard_ticks,previous):
    """Second derivation. No current turn record or unreached level is in scope."""
    moves,scores,counts = zip(*levels,strict=True)
    stable = 0
    for move in reversed(moves[:-1]):
        if move!=moves[-1]:
            break
        stable+=1
    units = [256*x//(hard_ticks*9) for x in [counts[-1]]+
             [counts[i]-counts[i-1] for i in (-1,-2,-3)]]
    u = (counts[-1]<<12)//(hard_ticks*rate(previous))
    return dict(zip(FIELDS,units+[u,min(8,stable),clipped(scores[-1]-scores[-2]),
                                  clipped(scores[-2]-scores[-3]),len(moves)],strict=True))


def histories(which):
    """Resolve opportunities against D59 only after producing each prefix."""
    played = json.loads(gzip.decompress(spill.LEDGER.read_bytes()))
    traces = load(spill.DATA/(which+".json"))["records"]
    control = load(PRIOR)["blocks"][which]
    later = {(r["idx"],r["black"],r["ply"]):r for r in control["rows"]}
    count = work = 0
    events = []
    for job,record in zip(spill.jobs(which),traces,strict=True):
        i,c,_,steps = job
        assert record["index"]==i and record["black"]==c
        game, = [g for g in played[i]["games"] if g["white"]==c]
        previous = None
        for j,(step,line) in enumerate(zip(steps,record["lines"][::2],strict=True)):
            ply,cap,ref,moves,_ = step
            t = game["turns"][ply-11]
            assert list(spill.inherit.answer(line,moves,cap))==ref
            assert [t[k] for k in ("move","score","depth","nodes")]==ref and 0<t["soft"]<=t["hard"]
            turns = line.split()[:-4]
            finish = int(turns[-1].split(":")[2]) if turns else 1
            assert hard(step)==(finish<t["nodes"])
            paired = later.get((i,c,ply))
            assert (paired is not None)==(hard(step) and j+1<len(steps))
            levels = []
            costs = []
            stable = 0
            for d,entry in enumerate(turns,1):
                _,score,n,m = entry.split(":")
                n,score,m = int(n),int(score),uci(int(m,16))
                costs.append(n-(levels[-1][2] if levels else 0))
                stable = min(8,stable+1) if levels and levels[-1][0]==m else 0
                levels.append((m,score,n))
                if d<5 or abs(score)>28872 or n==t["nodes"]:
                    continue
                # The stock loop has just decided to continue. Only the cap
                # and past levels are visible; current duration is not.
                h = t["hard"]
                x,a,b,z = (v*256//(9*h) for v in (n,*costs[-3:][::-1]))
                facts = dict(x=x,a=a,b=b,c=z,u=4096*n//(h*rate(previous)),s=stable,
                             g=clipped(score-levels[-2][1]),h=clipped(levels[-2][1]-levels[-3][1]),d=d)
                assert facts==prefix(levels,h,previous)
                assert all(abs(v)<=DOMAIN[k] for k,v in facts.items())
                change = int(m!=ref[0])
                hit = n==finish and paired is not None and not change
                if n==finish and paired:
                    assert paired["W"]==t["nodes"]-n and paired["salvage"]==bool(change)
                events.append(Event(count,i,c,ply,facts,t["nodes"]-n if hit else 0,
                                    finish-n,change,paired if hit else None))
            work+=t["nodes"]
            count+=1
            previous = t
    assert work==control["chronological"] and count==(1655 if which=="design" else 1606)
    assert sum(e.credit for e in events)<=control["primary"]["W"]
    return events,count,work


def value(e):
    return e.credit-e.lost-PRICE*e.change


def key(rule):
    if not rule:
        return (0,0)
    return (rule["robust"],-rule["alarms"],-rule["index"],-rule["stable"],
            rule["swing"],rule["threshold"])


def fit(events,expr,index,filtered=True):
    """Lower the threshold, replacing a trigger only if an earlier one now fires."""
    if expr is None:
        return None
    validate(expr)
    scores = {}
    for e in events:
        scores.setdefault(evaluate(expr,e.facts),[]).append(e)
    levels = sorted(scores,reverse=True)
    best = None
    for s in range(4 if filtered else 1):
        for g in ((96,24,8) if filtered else (96,)):
            active = {}
            grouped = [0]*16
            net = 0
            for threshold in levels:
                updated = False
                for e in scores[threshold]:
                    if e.facts["s"]<s or abs(e.facts["g"])>g:
                        continue
                    old = active.get(e.turn)
                    if old and old.facts["d"]<e.facts["d"]:
                        continue
                    diff = value(e)-(value(old) if old else 0)
                    grouped[e.opening]+=diff
                    net+=diff
                    active[e.turn] = e
                    updated = True
                if updated:
                    robust = net-max(0,max(grouped))
                    candidate = dict(expr=expr,index=index,stable=s,swing=g,threshold=threshold,
                                     robust=robust,alarms=len(active))
                    if key(candidate)>key(best):
                        best = candidate
    return best


def first(events,rule):
    picked = set()
    if rule:
        for e in events:
            f = e.facts
            if e.turn in picked or f["s"]<rule["stable"] or abs(f["g"])>rule["swing"]:
                continue
            if evaluate(rule["expr"],f)>=rule["threshold"]:
                picked.add(e.turn)
                yield e


def price(chosen):
    rows = list(chosen)
    by_opening = [0]*32
    for e in rows:
        by_opening[e.opening]+=value(e)
    n = len(rows)
    net = sum(by_opening)
    return dict(alarms=n,hits=sum(bool(e.credit) for e in rows),credit=sum(e.credit for e in rows),
                lost=sum(e.lost for e in rows),changes=sum(e.change for e in rows),net=net,
                robust=net-max(0,max(by_opening)))


def replay(events,rule):
    result = price(first(events,rule))
    assert (result["robust"],-result["alarms"])==key(rule)[:2]
    return result
