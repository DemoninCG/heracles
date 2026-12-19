#!/usr/bin/env python3
"""D46. Test giving routers realized repeated-use prices before buying transfer."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

from audit import verify_request
import footprint_score as score
from footprint_data import ACTIVE, ARMS, DATA, HERE, digest, load, save
from parcel_route import IDS, ROUTERS
from round import MODELS, generate, sha

MODES = ("forecast","live")
ORDERS = ("BJGHP","PGJBH")
TASK = "Choose the ID with the largest expected realized net percentage saving on 96 new histories."
DESCRIPTIONS = dict(G="original, no new permission or cost",
                    H="all known predecessors, can reuse from previous turn",
                    P="only possible blockers, can reuse from previous turn",
                    B="all speculative predecessors, same turn only",
                    J="only possible speculative blockers, same turn only")


def design():
    b = score.block("design")
    m = score.metrics(b)
    picks = {k:max(ARMS,key=lambda a:m[a][k]) for k in MODES}
    files = [Path(__file__),HERE/"round.py",HERE/"audit.py",HERE/"parcel_route.py"]
    return dict(sources=score.inputs(),routing={p.name:digest(p) for p in files},prices=score.COST,
                extra_scan=64,clocks=score.UNIT,block=b,picks=picks)


def jobs(d):
    if sum(x["target"]["live"]["roots"]>0 for x in d["block"]["arms"].values())<2:
        return []
    return [[a,i,m] for i in range(2) for j,a in enumerate(ROUTERS)
            for m in (MODES if (i+j)%2==0 else MODES[::-1])]


def menu(d,i,mode):
    ids = dict(zip(IDS,ORDERS[i],strict=True))
    text = ["""Predict net work saved by a chess search policy on 96 new middlegame
histories. Objective: total counts to deepest iteration BOTH original
and new policy finished per target, after estimated extra instruction
cost, relative to original, higher % saved better. Separate warm-up two
plies earlier, force both supplied moves. Each policy has the same 128
KiB directory indexed by physical transposition-table slot except the
cost-free original. On an otherwise rejected direct score cutoff,
require equal clock and matching histories at all distances relevant
to a stored draw proof. Four exact predecessor keys fit. Filtering for
possible blockers saves space but costs work. Same-turn plans can omit
the shared played prefix when anchored at the same ply. All plans pass
the safety audit. All charges below are included, 14,000 clocks/count.

96 design targets sampled the same way. Forecast credits the union of
completed subtrees skipped on the original tree, less all overhead.
Taking a cached selective result can change later pruning, ordering,
table entries and moves. A contradiction means the fresh search and
cached score are on different sides of the window. It need not be a
mistake. Predict search work only, not game points.
ID: policy | original-tree offers, contradictions, overhead %, forecast net %"""]
    if mode=="live":
        text.append("Extra columns after | from actual repeated use on design: realized pooled net %, median root net %, pooled net at double overhead %, total change in plies finished at cap, submitted moves changed.")
    for tag,a in ids.items():
        row = f"{tag}: {DESCRIPTIONS[a]} | "
        if a=="G":
            row += "0 0 0 0"+(" | 0 0 0 0 0" if mode=="live" else "")
        else:
            x = d["block"]["arms"][a]["target"]
            f,r = x["forecast"],x["live"]
            row += f'{f["traffic"]["grants"]} {f["contradictions"]} {f["toll"]:.3f} {f["net"]:.3f}'
            if mode=="live":
                y = r["last"]
                row += f' | {y["net"]:.3f} {y["median"]:.3f} {y["double"]:.3f} {r["plies"]} {r["moves"]}'
        text.append(row)
    return "\n".join(text),ids


def path(job):
    return DATA/("-".join(map(str,job))+".json")


def issue():
    assert not any(DATA.glob("transfer*")) and not (DATA/"seal.json").exists()
    d = design()
    run = jobs(d)
    start = time.monotonic()
    if run:
        save(DATA/"routes.plan",dict(jobs=run,design=d,models=MODELS,started=datetime.now(timezone.utc).isoformat(),
                                     client=subprocess.check_output(["opencode","--version"],text=True).strip()))
        def one(job):
            arm,i,m = job
            prompt,ids = menu(d,i,m)
            log = generate(arm,prompt,list(ids),TASK)
            save(path(job),dict(input=prompt,ids=ids,question=TASK,response=log))
            print(job,log.get("text",log.get("error")),log["seconds"],flush=True)
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(one,run))
    r = seal(d)
    save(DATA/"seal.json",r)
    print(r["choices"],r["errors"],round(time.monotonic()-start,3),"s",digest(DATA/"seal.json"))


def seal(d):
    r = dict(design=d,choices={},files={},errors=[],costs={})
    p = DATA/"routes.plan"
    if not jobs(d):
        assert not p.exists()
        return r
    plan = load(p)
    assert plan["jobs"]==jobs(d) and plan["design"]==d and plan["models"]==MODELS
    r["files"][p.name] = digest(p)
    r["choices"] = {m:{a:[] for a in ROUTERS} for m in MODES}
    for job in jobs(d):
        arm,i,m = job
        f = path(job)
        s = load(f)
        r["files"][f.name] = digest(f)
        text,ids = menu(d,i,m)
        assert s["ids"]==ids and s["input"]==text and s["question"]==TASK
        log = s["response"]
        pick = log.get("text")
        if arm in ("D","G2") and pick not in ids:
            raw = json.dumps(dict(model=MODELS[arm],input=[dict(type="text",text=text)],
                                  questions=[dict(name="pick",type="choice",instructions=TASK,
                                                  choices=[dict(value=k) for k in ids])]),ensure_ascii=False)
            assert log["arm"]==arm and log["seconds"]>=0
            assert sha(raw)==log["request_sha"] and len(raw.encode())==log["input_bytes"]
        else:
            verify_request(MODELS,arm,log,text,list(ids),TASK)
        cost = r["costs"].setdefault(arm,dict(attempts=0,errors=0,seconds=0,bytes=0,usd=None if arm=="L" else 0))
        cost["attempts"]+=1
        cost["bytes"]+=log["input_bytes"]
        cost["seconds"]=round(cost["seconds"]+log["seconds"],3)
        if cost["usd"] is not None:
            cost["usd"]+=log.get("usd") or 0
        if pick not in ids or "error" in log:
            r["errors"].append(f.name)
            cost["errors"]+=1
            pick = None
        r["choices"][m][arm].append(ids.get(pick,"G"))
    return r


def audit():
    r = seal(design())
    assert r==load(DATA/"seal.json")
    return r


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"]):
        raise SystemExit("footprint_route.py [issue] with assertions")
    if sys.argv[1:]:
        issue()
    else:
        r = audit()
        print(r["design"]["picks"],r["choices"],r["costs"])
