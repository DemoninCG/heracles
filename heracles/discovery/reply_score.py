#!/usr/bin/env python3
"""D27. Rank sibling defenses with and without buying one more ply."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys
import time

from audit import verify_request
from reply_data import DATA, HERE, LANES, LOCK, digest, load, read, save
from round import MODELS, generate, sha

SINGLES = [*LANES,""]
RULES = [*SINGLES,*map("".join,permutations(LANES,2))]
CONTROL = ["","F","K","FK","KF"]
MODES = ("immediate","enhanced")
ARMS = ("D","G2","L")
# D25 orders, inserting pass in different positions.
ORDERS = ((2,4,5,0,3,1),(1,3,4,2,5,0))
IDS = ["p7","p3","p1","p9","p5","p4"]
DESCRIPTIONS = ["first rejected quiet","move the victim","cover the victim",
                "attack the capturer's origin","threaten enemy king","do nothing"]
TASK = "Choose one ID for highest expected net on the new roots with two extra plies of verification."


def price(row,indices,extra):
    c = Counter()
    for e in row["events"]:
        for i in indices:
            m = e["lanes"][i]
            if m:
                break
        else:
            continue
        t = e["trials"][m]
        c["actions"] += 1
        c["see"] += t["see"]
        c["legal"] += bool(t["mk"])
        c["checks"] += t["mk"]==2
        calls = t["calls"]
        if not calls:
            continue
        c["trial"] += calls[0][1]
        c["timeout"] += calls[0][2]
        if len(calls)!=3:
            continue
        c["cuts"] += 1
        if e["stopped"] or e["score"]>=e["beta"]:
            c["already_or_stopped"] += 1
            continue
        c["new"] += 1
        sc,_,stopped = calls[extra]
        c["caps"] += stopped
        c["confirmed"] += not stopped and sc>=e["beta"]
    c["contradicted"] = c["new"]-c["confirmed"]
    c["net"] = 100*(c["confirmed"]-c["contradicted"])-c["trial"]
    return c


def pooled(prices):
    c = Counter()
    for root in prices:
        c.update(root)
    result = {k:c[k] for k in ("actions see legal checks trial timeout cuts already_or_stopped "
                               "new confirmed contradicted caps net").split()}
    assert c["new"]+c["already_or_stopped"]==c["cuts"]
    assert c["checks"]<=c["legal"]<=c["see"]<=c["actions"]
    return dict(**result,roots=len(prices),active=sum(r["actions"]>0 for r in prices),
                positive=sum(r["net"]>0 for r in prices),contributors=sum(r["confirmed"]>0 for r in prices),
                top5=sum(sorted((r["confirmed"] for r in prices),reverse=True)[:5]))


def table(rows,extra):
    n = sum(r["work"] for r in rows)
    out = {}
    for rule in RULES:
        indices = [LANES.index(c) for c in rule]
        prices = [price(r,indices,extra) for r in rows]
        summary = pooled(prices)
        for label,warm in (("warm",True),("cold",False)):
            subset = [p for r,p in zip(rows,prices,strict=True) if bool(r["warm"])==warm]
            summary[label] = pooled(subset)
        summary.update(score=1000*summary["net"]/n,cost_pct=100*summary["trial"]/n)
        out[rule] = summary
    assert len(out)==26 and out[""]["net"]==0
    assert all(out["F"+s]==out["F"] for s in LANES[1:])
    return out


def choose(t,options=RULES):
    return min(options,key=lambda k:(-t[k]["net"],len(k),k))


def inventory(rows):
    events = [e for r in rows for e in r["events"]]
    calls = [t["calls"] for e in events for t in e["trials"].values()]
    counts = [sum(r["costs"][i] for r in rows) for i in range(3)]
    n,w = (sum(r[k] for r in rows) for k in ("work","warm"))
    assert n+w+sum(counts)==rows[-1]["stats"]["count"]
    return dict(work=n,warm=w,trial_counts=counts,charged=n+w+sum(counts),roots=len(rows),
                discards=sum(r["stats"]["discards"] for r in rows),
                offers=len(events),sources=dict(Counter(e["source"] for e in events)),
                d1=sum(e["depth"]==1 for e in events),lmp=sum(e["lmp"] for e in events),
                suffix=sum(len(e["suffix"]) for e in events),distinct=len(calls),
                trials=sum(bool(t) for t in calls),probed=sum(len(t)==3 for t in calls),
                stopped=sum(e["stopped"] for e in events),
                stock_cuts=sum(not e["stopped"] and e["score"]>=e["beta"] for e in events))


def design():
    rows = read("design")
    now,plus = table(rows,0),table(rows,1)
    nominations = dict(immediate=choose(now),enhanced=choose(plus),restricted=choose(plus,CONTROL))
    return dict(nominations=nominations,immediate=now,enhanced=plus,
                work=sum(r["work"] for r in rows),offers=sum(len(r["events"]) for r in rows),
                lock=digest(LOCK),design=digest(DATA/"design.json"),
                scripts={p.name:digest(p) for p in (Path(__file__),HERE/"round.py",HERE/"audit.py")})


def jobs(d):
    n = d["nominations"]
    if n["immediate"]==n["enhanced"]:
        return []
    return [[a,i,m] for i in range(2) for j,a in enumerate(ARMS)
            for m in (MODES if (i+j)%2==0 else MODES[::-1])]


def prompt(d,idx,mode):
    options = {k:SINGLES[i] for k,i in zip(IDS,ORDERS[idx],strict=True)}
    text = f"""Predict the best chess search policy for a new block of 128 roots.
At a shallow zero-window node (depth 1 or 2) we are about to discard the
remaining ordinary quiet moves. An earlier sibling was actually refuted
by a capture. Its target still holds our knight, bishop, rook or queen
after undo. The attack might depend on the sibling. We may try one move
from this suffix or do nothing. Targeted rules use highest history; attack
shapes from the new square ignore blockers. No fallback. Require static
exchange >= 0 and legality. Test the child at normal depth in isolation.
Count only NEW cutoffs (stock parent finished below beta). Then verify
those moves two plies deeper, no transposition table and no pruning or
reductions at the first opponent node. Each new cutoff worth +100 if it
survives verification, -100 otherwise (including timeout). Subtract the
normal trial counts for all attempts. Do nothing = zero. Maximize this
net, not the number of cutoffs. Deeper verification cost is for research
only. Design block: 128 roots, {d['work']} search counts, {d['offers']} opportunities.
ID: rule | attempts legal checks normal_trial_counts new_cutoffs"""
    if mode=="enhanced":
        text += " survived_1_extra_ply failed_1_extra_ply (same verification but only ONE extra ply)"
    lines = [text]
    for k,i in zip(IDS,ORDERS[idx],strict=True):
        v = d[mode][options[k]]
        cols = ["actions","legal","checks","trial","new"]
        if mode=="enhanced":
            cols.extend(["confirmed","contradicted"])
        lines.append(f"{k}: {DESCRIPTIONS[i]} | "+" ".join(str(v[c]) for c in cols))
    return "\n".join(lines),options


def issue(d):
    assert not any((DATA/k).exists() for k in ("transfer.json","transfer.gz","seal.json","routes.plan"))
    run = jobs(d)
    if run:
        save(DATA/"routes.plan",dict(design=d,jobs=run,models=MODELS,started=datetime.now(timezone.utc).isoformat(),
                                     client=subprocess.check_output(["opencode","--version"],text=True).strip()))
        def one(job):
            arm,i,mode = job
            text,options = prompt(d,i,mode)
            reply = generate(arm,text,IDS,TASK)
            save(DATA/f"{arm}-{i}-{mode}.json",dict(input=text,ids=options,question=TASK,response=reply))
            print(job,reply.get("text",reply.get("error")),reply["seconds"],flush=True)
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(one,run))
    save(DATA/"seal.json",seal(d))


def seal(d):
    result = dict(design=d,choices={},files={},errors=[])
    if not jobs(d):
        return result
    cfg = load(DATA/"routes.plan")
    assert cfg["design"]==d and cfg["jobs"]==jobs(d) and cfg["models"]==MODELS
    result["files"]["routes.plan"] = digest(DATA/"routes.plan")
    choices = {m:{a:[] for a in ARMS} for m in MODES}
    for arm,i,mode in jobs(d):
        path = DATA/f"{arm}-{i}-{mode}.json"
        result["files"][path.name] = digest(path)
        r = load(path)
        text,options = prompt(d,i,mode)
        assert text==r["input"] and options==r["ids"] and r["question"]==TASK
        log = r["response"]
        name = log.get("text")
        if arm in ("D","G2") and name not in options:
            raw = json.dumps(dict(model=MODELS[arm],input=[dict(type="text",text=text)],
                                  questions=[dict(name="pick",type="choice",instructions=TASK,
                                                  choices=[dict(value=k) for k in IDS])]),ensure_ascii=False)
            assert log["arm"]==arm and log["seconds"]>=0
            assert sha(raw)==log["request_sha"] and len(raw.encode())==log["input_bytes"]
        else:
            verify_request(MODELS,arm,log,text,IDS,TASK)
        if name not in options or "error" in log:
            result["errors"].append(path.name)
            name = None
        choices[mode][arm].append(options.get(name,""))
    result["choices"] = choices
    return result


def audit():
    locked = seal(design())
    assert locked==load(DATA/"seal.json")
    return locked


def routing(choices,target):
    if not choices:
        return None
    best = choose(target,SINGLES)
    gap = {k:target[best]["score"]-target[k]["score"] for k in SINGLES}
    means = {}
    for mode,values in choices.items():
        means[mode] = {a:sum(gap[k] for k in pair)/2 for a,pair in values.items()}
    old,new = (means[k] for k in MODES)
    keep = sum(old.values())>sum(new.values()) and all(new[k]<=old[k] for k in ARMS)
    return dict(best=best,uniform=sum(gap.values())/len(gap),regret=means,keep=keep)


def result():
    plan = audit()
    d = plan["design"]
    picks = d["nominations"]
    rows = read("transfer")
    target = table(rows,2)
    facts = dict(design=inventory(read("design",False)),transfer=inventory(rows))
    base,primary,restricted = (picks[k] for k in (*MODES,"restricted"))
    keep = (target[primary]["net"]>target[base]["net"] and
            target[primary]["contradicted"]<=target[base]["contradicted"])
    gates = dict(coordinates=bool(set(primary)&set("EDX")))
    for half,t in (("design",d["enhanced"]),("transfer",target)):
        n,v = facts[half]["work"],t[primary]
        gates[half] = dict(lead=1000*(v["net"]-t[restricted]["net"])>=n,score=1000*v["net"]>=2*n,
                           price=200*v["trial"]<=3*n,spread=v["positive"]>=20)
    advance = gates["coordinates"] and all(all(gates[h].values()) for h in facts)
    return dict(inventory=facts,target=target,nominations=picks,keep_ply=keep,
                routing=routing(plan["choices"],target),gates=gates,advance=advance,
                seal=digest(DATA/"seal.json"),transfer=digest(DATA/"transfer.json"))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"],["result"]):
        raise SystemExit("use reply_score.py [issue | result] with assertions enabled")
    start = time.monotonic()
    if sys.argv[1:]==["issue"]:
        d = design()
        print(d["nominations"],len(jobs(d)),"requests",flush=True)
        issue(d)
        print(load(DATA/"seal.json")["choices"])
    else:
        r = result()
        path = DATA/"result.json"
        if len(sys.argv)==2:
            save(path,r)
        else:
            assert r==load(path)
        print({k:v for k,v in r.items() if k!="target"})
        print("transfer: rule, new, confirmed, contradicted, trial counts, positive roots, score")
        for k in dict.fromkeys([*SINGLES,*r["nominations"].values(),choose(r["target"])]):
            v = r["target"][k]
            print(k or "pass",*(v[f] for f in ("new","confirmed","contradicted","trial","positive","score")))
    print(round(time.monotonic()-start,3),"s")
