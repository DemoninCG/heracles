#!/usr/bin/env python3
"""D60. Compare single-expression prices with the same prices plus matched conflicts."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import subprocess
import sys
import time

from audit import verify_request
from edge_write import JOBS
from forecast import (DATA, FIELDS, G, digest, fit, histories, key, load, pins, replay,
                      save, validate)
from round import MODELS, generate, sha

PLAN = DATA/"writers.plan"
SEAL = DATA/"seal.json"
AUTHORS = ("SF","LF","Splus","Lplus")


def conflicts(events):
    rows = []
    used = set()
    negative = [e for e in events if e.change or e.lost]
    for hit in sorted(events,key=lambda e:-e.credit):
        if not hit.credit or hit.opening in used:
            continue
        def distance(e):
            return tuple(abs(hit.facts[k]-e.facts[k]) for k in "xasgd")
        miss = min(negative,key=distance)
        for e in (hit,miss):
            rows.append([*(e.facts[k] for k in FIELDS),e.credit,e.lost,e.change])
        used.add(hit.opening)
        if len(used)==8:
            break
    assert len(rows)==16
    return rows


def packets(panel):
    events,n,work = panel
    table = []
    for i,expr in enumerate(G):
        rule = fit(events,expr,i,False)
        cost = replay(events,rule)
        threshold = rule["threshold"] if rule else "PASS"
        table.append(f"{json.dumps(expr,separators=(',',':'))} {threshold} "+
                     " ".join(str(v) for v in cost.values()))
    main = f"""Invent TWO integer scores to predict when a chess engine should NOT
start the next iterative deepening level. No tools. On a Mac Plus with
40 moves in 2 hours repeated, the engine already adjusts a soft time
limit for stability, best move effort and score drops. Consider ONLY
decisions at depth >=5 where it chose to continue. The hard deadline is
known. An iteration interrupted at that deadline may salvage a new move.
Work backward from the decision: can you identify a last finished level
immediately BEFORE an interruption without giving up useful completions?

Score each eligible prefix. First score >= threshold that meets filters
is an alarm, at most one per search. Credit only a HIT: the next level
gets interrupted, the chosen move is the same and there is another own
turn. Credit is work after that finish. Otherwise lose counts through
the last completed level. Also subtract 409600 per changed submission.
Maximize credit - lost - change penalty minus the largest positive
opening's net. Want good transfer, >=60% hit precision and credit >=1%
of all work. A high score should favor an alarm. We fit every integer
threshold observed and all filters s>=0/1/2/3, abs(g)<=8/24/96 on
design, or PASS for zero. Return new score expressions, not filters.

Inputs available NOW:
x = floor(256 * cumulative counts / (9 * hard deadline ticks)).
a,b,c = same units for the last three levels individually, newest first.
u = like x, replacing 9 counts/tick by previous own turn rate clipped
to [6,14]. s = same-move streak in transitions ending now, max 8.
g,h = signed score changes in centipawns, latest and one before,
clipped to +/-96. d = depth now, 5..63. The five work features are
nonnegative, each <=65535. No current elapsed time or future inputs.
Negative g, large effort or alternating winners may signal trouble.
An expensive level can also leave a table that makes the next cheap.

Design: 16 openings both colors, {n} searches {work} counts.
Unfiltered best design thresholds including PASS:
score threshold alarms hits credit lost changes net net_minus_best_opening
"""+"\n".join(table)+"\n"
    extra = """
Eight pairs of design prefixes: large useful tail then a false alarm
near it in x,a,s,g,d. Which relationships separate them? Avoid fitting
individual examples. Columns x a b c u s g h d credit lost changes:
"""+"\n".join(" ".join(map(str,row)) for row in conflicts(events))+"\n"
    output = """
Return ONLY a JSON list of two expressions in prefix form. An expression
is one input string, an integer -16..16, or an array ["+",E,E],
["-",E,E],["min",E,E],["max",E,E],["abs",E],["*",integer,E].
No other operators. Max 10 operators per expression. Absolute bound
by triangle inequality (max for min/max) must fit signed 32 bits.
No explanation or threshold. Example syntax: [["-","x","b"],"u"]."""
    return dict(F=main+output,plus=main+extra+output)


def parse(log):
    text = log.get("text","").strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.partition("\n")[2][:-3]
    try:
        slots = json.loads(text)
        if type(slots)!=list or len(slots)!=2:
            raise ValueError("slots")
    except (ValueError,RecursionError):
        return [None,None]
    for i,expr in enumerate(slots):
        try:
            validate(expr)
        except (ValueError,RecursionError):
            slots[i] = None
    return slots


def plan(texts):
    return dict(inputs=pins(),models=MODELS,jobs=[list(j) for j in JOBS],
                prompts={k:sha(v) for k,v in texts.items()})


def seal():
    panel = histories("design")
    events = panel[0]
    texts = packets(panel)
    stored = load(PLAN)
    assert stored["plan"]==plan(texts)
    paths = [PLAN]
    for k,text in texts.items():
        p = DATA/(k+".txt")
        assert p.read_text()==text
        paths.append(p)
    slots = {"G":G}
    errors = []
    costs = {}
    for name,arm,k in JOBS:
        p = DATA/(name+".json")
        paths.append(p)
        log = verify_request(MODELS,arm,load(p),texts[k])
        slots[name] = parse(log)
        if "error" in log:
            errors.append(name)
        costs[name] = [log["input_bytes"],log["seconds"]]
    picks = {"H":fit(events,"x",0,False)}
    field = {}
    offset = 0
    for source in ("G",*AUTHORS):
        rules = [fit(events,expr,j) for j,expr in enumerate(slots[source],offset)]
        field[source] = rules
        picks[source] = max(rules,key=key)
        offset+=len(rules)
        for rule in rules:
            replay(events,rule)
    primary = max(field,key=lambda k:key(picks[k]))
    return dict(plan=digest(PLAN),files={p.name:digest(p) for p in paths},slots=slots,
                errors=errors,costs=costs,field=field,picks=picks,primary=primary,
                design={k:replay(events,v) for k,v in picks.items()})


def issue():
    texts = packets(histories("design"))
    r = plan(texts)
    DATA.mkdir(exist_ok=False)
    save(PLAN,dict(plan=r,started=datetime.now(timezone.utc).isoformat(),
                   client=subprocess.check_output(["opencode","--version"],text=True).strip()))
    for k,text in texts.items():
        with (DATA/(k+".txt")).open("x") as f:
            f.write(text)
    def one(job):
        name,arm,k = job
        log = generate(arm,texts[k])
        save(DATA/(name+".json"),log)
        print(name,log["seconds"],log.get("error",parse(log)),flush=True)
    with ThreadPoolExecutor(2) as pool:
        for group in (JOBS[:2],JOBS[2:]):
            list(pool.map(one,group))
    save(SEAL,seal())


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"]):
        raise SystemExit("forecast_write.py [issue] with assertions")
    start = time.monotonic()
    if sys.argv[1:]:
        issue()
    result = seal()
    assert result==load(SEAL)
    print(result["primary"],result["picks"],result["costs"],result["errors"],
          digest(SEAL),round(time.monotonic()-start,3),"s")
