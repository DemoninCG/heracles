#!/usr/bin/env python3
"""D39. Freeze the size and short-search picks before opening the long runs."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

from audit import verify_request
from parcel_build import ARMS, DATA, HERE, HOME, PARENT, digest, load, pins, save
import parcel_check
import parcel_trace
from round import MODELS, generate, sha

ROUTERS = ("D","G2","L")
MODES = ("linked","short")
ORDERS = ((2,4,0,3,1),(3,0,1,4,2))
IDS = ("p7","p3","p1","p9","p5")
TASK = "Choose one ID for the lowest sum of ticks on 96 new roots at fixed work."
DESCRIPTIONS = (
    "per-ply array throughout; edge reads and updates array directly",
    "local accumulation; return proof in per-ply array",
    "local accumulation; return proof in a single global latch",
    "local accumulation; return one 32-bit value, proof high and score low",
    "local accumulation; return one 32-bit value, score high and proof low")


def design():
    files = [Path(__file__),HERE/"round.py",HERE/"audit.py"]
    ref = load(DATA/"B-trace.json")
    parcel_trace.short_roots.check(parcel_trace.fixtures())
    for k,suite in ref["suites"].items():
        parcel_trace.check_block(k,suite)
    rows = {}
    for arm in ARMS:
        build = DATA/f"{arm}.json"
        b = load(build)
        assert b["slot"]==arm and b["inputs"]==pins()
        files.append(build)
        if b["free"]<4096:
            continue
        path = DATA/f"{arm}-audit.json"
        files.extend([path,DATA/f"{arm}-trace.json"])
        a = load(path)
        if arm=="B":
            assert a["physical"]==load(PARENT/"audit.json")
            assert b["application"]==load(PARENT/"build.json")["application"]
        rows[arm] = parcel_check.verify(arm,a)
    assert "B" in rows
    picks = {m:min(rows,key=lambda a:rows[a][m]) for m in MODES}
    return dict(picks=picks,rows=rows,inputs={str(f.relative_to(HOME)):digest(f) for f in files})


def jobs(d):
    if len(set(d["picks"].values()))==1 or len(d["rows"])<3:
        return []
    return [[a,i,m] for i in range(2) for j,a in enumerate(ROUTERS)
            for m in (MODES if (i+j)%2==0 else MODES[::-1])]


def menu(d,i,mode):
    options = {key:ARMS[j] for key,j in zip(IDS,ORDERS[i],strict=True) if ARMS[j] in d["rows"]}
    lines = ["""Predict search speed for a chess engine on an emulated cacheless
7.83 MHz Motorola 68000, compiler -O3, 32-bit integer and stack arguments.
Same search tree and counters. Alpha-beta (AB) and quiescence (Q) return
a signed 16-bit score and an unsigned 16-bit history proof. Every node
starts a proof. Parents may try several searches, but need only the last
child proof for a move. Only checked Q merges proofs. The merge is a
handwritten assembly call. With local accumulation the caller supplies
the parent word (zero on cutoff) and child word and gets back a word.
All layouts still use the original array interface to publish to the
transposition table. No cache or speed benefit from small binaries alone.
The compiler can spill locals and change branch layouts. All fit on disk.
ID: layout | linked bytes AB Q merge total"""]
    if mode=="short":
        lines.append("Additional final column: measured total ticks for nine short searches (16384 counts each, same emulator).")
    for key,arm in options.items():
        v = d["rows"][arm]
        prices = [v["components"][k] for k in ("ab","q","join")]+[v["linked"]]
        if mode=="short":
            prices.append(v["short"])
        lines.append(f"{key}: {DESCRIPTIONS[ARMS.index(arm)]} | "+" ".join(map(str,prices)))
    return "\n".join(lines),options


def path(job):
    return DATA/("-".join(map(str,job))+".json")


def issue():
    assert not any(DATA.glob("*-jit.json")) and not any(DATA.glob("*-handoff.json"))
    assert not (DATA/"seal.json").exists()
    d = design()
    run = jobs(d)
    start = time.monotonic()
    print(d["rows"],d["picks"],len(run),"requests",flush=True)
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
    print(r["choices"],r["errors"],round(time.monotonic()-start,3),"s")


def seal(d):
    r = dict(design=d,choices={},files={},errors=[])
    if not jobs(d):
        assert not (DATA/"routes.plan").exists()
        return r
    p = DATA/"routes.plan"
    plan = load(p)
    assert plan["jobs"]==jobs(d) and plan["design"]==d and plan["models"]==MODELS
    r["files"][p.name] = digest(p)
    r["choices"] = {m:{a:[] for a in ROUTERS} for m in MODES}
    for job in jobs(d):
        arm,i,m = job
        f = path(job)
        r["files"][f.name] = digest(f)
        s = load(f)
        text,ids = menu(d,i,m)
        assert s["ids"]==ids and s["input"]==text and s["question"]==TASK
        log = s["response"]
        answer = log.get("text")
        if arm in ("D","G2") and answer not in ids:
            raw = json.dumps(dict(model=MODELS[arm],input=[dict(type="text",text=text)],
                                  questions=[dict(name="pick",type="choice",instructions=TASK,
                                                  choices=[dict(value=k) for k in ids])]),ensure_ascii=False)
            assert log["arm"]==arm and log["seconds"]>=0
            assert sha(raw)==log["request_sha"] and len(raw.encode())==log["input_bytes"]
        else:
            verify_request(MODELS,arm,log,text,list(ids),TASK)
        if answer not in ids or "error" in log:
            r["errors"].append(f.name)
            answer = None
        r["choices"][m][arm].append(ids.get(answer,"B"))
    return r


def audit():
    r = seal(design())
    assert r==load(DATA/"seal.json")
    return r


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"]):
        raise SystemExit("use parcel_route.py [issue] with assertions")
    if sys.argv[1:]:
        issue()
    else:
        print(audit()["design"]["picks"])
