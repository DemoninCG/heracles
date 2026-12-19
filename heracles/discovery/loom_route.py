#!/usr/bin/env python3
"""D36. Reveal only three specified transpositions before the local solve."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

from loom import (DATA, HERE, MODELS, PROGRAMS, WRITERS, authors, digest, load,
                  price, save, sha, verify_request)
from reply_score import ARMS, IDS, ORDERS
from round import generate

SWAPS = ((0,1),(2,3),(4,5))
MODES = ("direct","probed")
TASK = "Choose the ID whose best packing after all 15 single transpositions (or none) saves the most bytes."


def swap(program,pair):
    if program is None or pair is None:
        return program
    i,j = pair
    p = list(program)
    p[i],p[j] = p[j],p[i]
    return "".join(p)


def design():
    programs = authors()
    scores = {k:[price(swap(p,x)) for x in (None,*SWAPS)] for k,p in programs.items()}
    h = max(PROGRAMS,key=lambda k:scores[k][0]["bytes"])
    extra = max(PROGRAMS,key=lambda k:max(v["bytes"] for v in scores[k]))
    valid = len(set(programs[k] for k in PROGRAMS[2:] if programs[k]))
    buy = valid>=2 and h!=extra
    files = [DATA/"inputs.json",*sorted(WRITERS.iterdir()),Path(__file__),HERE/"reply_score.py"]
    return dict(scores=scores,H=h,plus=extra,distinct_authors=valid,buy=buy,
                files={str(p.relative_to(HERE)):digest(p) for p in files})


def jobs(d):
    if not d["buy"]:
        return []
    return [[a,i,m] for i in range(2) for j,a in enumerate(ARMS)
            for m in (MODES if (i+j)%2==0 else MODES[::-1])]


def prompt(d,i,mode):
    text = """Pick one program to optimize. It sorts chess move rows for
first-fit packing. Each row is a type and starting square. Targets =
ordinary moves on empty board, White, no castles or promotions, pawn
diagonals included. Rows slide to earliest nonnegative offset such
that none of their targets collide with occupied cells. Target number
is rank*16+file. We save more bytes when maximum offset is smaller.
Program = type order (P pawn N knight B bishop R rook Q queen K king)
and signed sort keys in priority order (+ ascending, - descending).
T position in type order; N target count; S target span; L,H min,max
target; R,F origin rank,file; Y,X distance of rank,file to nearer edge;
C other rows with a common unshifted target; D number of distinct
positive differences within the row. Last tie by origin number.
One local search tries all 15 swaps of any two positions of the type
order, individually from the original, no changes to the sort keys.
Can also keep original. Invalid saves zero even after optimization.
ID: program | original_bytes_saved"""
    if mode=="probed":
        text += " swap_01_bytes_saved swap_23_bytes_saved swap_45_bytes_saved (zero-based)"
    options = {k:PROGRAMS[j] for k,j in zip(IDS,ORDERS[i],strict=True)}
    lines = [text]
    for label,k in options.items():
        offers = d["scores"][k]
        cells = offers if mode=="probed" else offers[:1]
        lines.append(f"{label}: {offers[0]['program'] or 'invalid'} | "+" ".join(str(v["bytes"]) for v in cells))
    return "\n".join(lines),options


def issue():
    d = design()
    assert not any((DATA/p).exists() for p in ("routes.plan","seal.json","result.json"))
    if jobs(d):
        save(DATA/"routes.plan",dict(design=d,jobs=jobs(d),models=MODELS,started=datetime.now(timezone.utc).isoformat(),
                                      client=subprocess.check_output(["opencode","--version"],text=True).strip()))
        def one(job):
            a,i,m = job
            text,options = prompt(d,i,m)
            r = generate(a,text,IDS,TASK)
            save(DATA/f"{a}-{i}-{m}.json",dict(input=text,ids=options,question=TASK,response=r))
            print(job,r.get("text",r.get("error")),r["seconds"],flush=True)
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(one,jobs(d)))
    save(DATA/"seal.json",seal(d))


def seal(d):
    out = dict(design=d,choices={},files={},errors=[])
    path = DATA/"routes.plan"
    if not jobs(d):
        assert not path.exists()
        return out
    cfg = load(path)
    assert cfg["design"]==d and cfg["models"]==MODELS and cfg["jobs"]==jobs(d)
    out["files"][path.name] = digest(path)
    out["choices"] = {m:{a:[] for a in ARMS} for m in MODES}
    for a,i,m in jobs(d):
        path = DATA/f"{a}-{i}-{m}.json"
        out["files"][path.name] = digest(path)
        rec = load(path)
        text,options = prompt(d,i,m)
        assert rec["input"]==text and rec["ids"]==options and rec["question"]==TASK
        r = rec["response"]
        name = r.get("text")
        if a in ("D","G2") and name not in options:
            raw = json.dumps(dict(model=MODELS[a],input=[dict(type="text",text=text)],
                                  questions=[dict(name="pick",type="choice",instructions=TASK,
                                                  choices=[dict(value=k) for k in IDS])]),ensure_ascii=False)
            assert r["arm"]==a and r["seconds"]>=0
            assert sha(raw)==r["request_sha"] and len(raw.encode())==r["input_bytes"]
        else:
            verify_request(MODELS,a,r,text,IDS,TASK)
        if name not in options or "error" in r:
            out["errors"].append(path.name)
            name = None
        out["choices"][m][a].append(options.get(name))
    return out


def audit():
    p = seal(design())
    assert p==load(DATA/"seal.json")
    return p


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"]):
        raise SystemExit("use loom_route.py [issue] with assertions")
    start = time.monotonic()
    if sys.argv[1:]:
        issue()
    r = audit()
    d = r["design"]
    print({k:d[k] for k in ("H","plus","distinct_authors","buy")},r["choices"],r["errors"])
    print(round(time.monotonic()-start,3),"s")
