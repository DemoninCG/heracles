#!/usr/bin/env python3
"""D24. Execute the supplied class maps and compare with deterministic construction."""
from pathlib import Path
import sys
import time

from island_authors import results, parse
from islands import (DATA, PIECES, SUITES, WORK, Proxy, Replay, clears, digest, load,
                     pins, prices, save, verify_classes)

ARMS = ("G","F","F+","M")
BUDGETS = (1,3,6,10)


def field(info):
    calls = results()
    base = info["projection"]["balanced"]
    gain = [base-v["balanced"] for v in info["single"]]
    cost = [v["broken"] for v in info["single"]]
    order = sorted((i for i,x in enumerate(gain) if x>0),key=lambda i:(-gain[i]/max(1,cost[i]),i))
    limits = [b*info["toll"]["ordinary"]["eligible"]//100 for b in BUDGETS]
    def add(plan,limit=None):
        if plan is None:
            return None
        s = set(plan)
        charge = sum(cost[i] for i in s)
        if limit is None:
            limit = next((v for v in limits if v>charge),charge)
        for i in order:
            if i not in s and charge+cost[i]<=limit:
                charge += cost[i]
                s.add(i)
        return sorted(s)
    def from_calls(tag):
        return [row for arm in "SL" for row in parse(calls[f"{arm}-{tag}"])]
    direct = from_calls("base")
    measured = from_calls("table")
    plans = [[add([],v) for v in limits],direct,measured,list(map(add,measured))]
    return {f"{arm}{i}":p for arm,rows in zip(ARMS,plans,strict=True) for i,p in enumerate(rows)}


def prices_and_credit(info,record):
    inc = info["projection"]
    results = {}
    unique = set()
    for k,ids in field(info).items():
        row = record[k]
        assert row["ids"]==ids
        entry = dict(usable=False,credit=0.)
        if ids:
            assert verify_classes(ids)==info["checked_edges"]
            pay = prices(row["rows"])
            error = row["projection"]
            first = tuple(ids) not in unique
            unique.add(tuple(ids))
            entry.update(first=first,price=pay,error=error["balanced"],pooled=error["pooled"])
            entry["usable"] = clears(pay) and error["pooled"]<=inc["pooled"]
            if entry["usable"]:
                entry["credit"] = 100*(inc["balanced"]-error["balanced"])/inc["balanced"]
        results[k] = entry
    by_arm = {}
    for a in ARMS:
        rows = [results[f"{a}{i}"] for i in range(4)]
        v = dict(usable=sum(x["usable"] for x in rows),
                 best=max([0.]+[x["credit"] for x in rows]),
                 uniform=sum(x["credit"] for x in rows)/4)
        if a!="G":
            for author,start in (("S",0),("L",2)):
                pair = rows[start:start+2]
                v[author] = dict(usable=sum(x["usable"] for x in pair),
                                 best=max(0.,*(x["credit"] for x in pair)))
        by_arm[a] = v
    keep = all(by_arm["F+"][a]["best"]>by_arm["F"][a]["best"] and
               by_arm["F+"][a]["usable"]>=by_arm["F"][a]["usable"] for a in "SL")
    def key(k):
        r = results[k]
        return r["error"],-min(r["price"][s]["percent"] for s in ("ordinary","transfer"))
    nominee = min((k for k,r in results.items() if r["credit"]>=5),key=key,default=None)
    return dict(slots=results,unique=len(unique),arms=by_arm,keep_table=keep,nominee=nominee)


def evaluate(info):
    t0 = time.monotonic()
    assert all(digest(WORK/k)==info["events"]["traces"][k] for k in SUITES)
    replay,proxy = Replay(),Proxy()
    replay.check()
    assert replay.prices(())==info["rows"] and proxy.score(())==info["projection"]
    assert replay.broken()==[v["broken"] for v in info["single"]]
    # Re-execute duplicates too. Sharing an author response does not earn
    # a free candidate or additional independent evidence.
    outcomes = {}
    for k,ids in field(info).items():
        item = dict(ids=ids)
        if ids:
            item.update(projection=proxy.score(ids),rows=replay.prices(ids))
        outcomes[k] = item
    return dict(outcomes=outcomes,seconds=round(time.monotonic()-t0,3))


def check(run=False):
    exposure = DATA/"exposure.json"
    info = load(exposure)
    assert info["inputs"]==pins() and info["proceed"]
    assert prices(info["rows"],0)==info["base"] and prices(info["rows"])==info["toll"]
    assert clears(info["toll"]) and len(info["single"])==128
    refs = dict(exposure=digest(exposure),scorer=digest(Path(__file__)),
                replies={str(p.relative_to(DATA)):digest(p) for p in sorted(DATA.glob("*/*.json"))})
    path = DATA/"result.json"
    report = evaluate(info) if run else load(path)
    summary = prices_and_credit(info,report["outcomes"])
    if run:
        report.update(inputs=refs,summary=summary)
        save(path,report)
    else:
        assert report["inputs"]==refs and report["summary"]==summary
    return report


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["evaluate"]):
        raise SystemExit("use island_score.py [evaluate] with assertions enabled")
    r = check(len(sys.argv)>1)
    s = r["summary"]
    print("slot cells balanced pooled ordinary% late% transfer% credited_RMS_gain%")
    for k,v in s["slots"].items():
        ids = r["outcomes"][k]["ids"]
        cells = [PIECES[i//32]+str(i%32) for i in ids or []]
        if cells:
            print(k,len(cells),*(round(x,5) for x in (v["error"],v["pooled"],
                  *(v["price"][w]["percent"] for w in SUITES),v["credit"])))
        else:
            print(k,"invalid")
    print(s["arms"])
    print("unique",s["unique"],"keep_table",s["keep_table"],"nominee",s["nominee"])
