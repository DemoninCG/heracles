#!/usr/bin/env python3
"""D62. Archive and reconstruct the four scheduling designs independently of scoring."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import time

from audit import verify_request
from edge_write import JOBS
from round import MODELS, generate, sha
from threshold_write import HERE, HOME, PILOT, digest, load, save

DATA = PILOT/"dial"
PLAN = DATA/"writers.plan"
CALLS = DATA/"calls.json"


def packet(extra):
    text = """Invent ONE exact coupled speedup for search scheduling in a chess
engine. Stock big-endian MC68000. C plus hand assembly. No tools. Do
not change search or when it checks time. We can change the private
representation of the count, readers and control flow. No dedicated
register, up to 8 extra bytes of global state, no change to public
callbacks or the other data. Single-threaded, no reentrant callbacks.

Logical state: nodes unsigned 32-bit (wraps), stopped initially false.
Each search starts at zero. A counted entry, ~21 million in the sample:
  nodes++;
  initialize current proof (keep this, may move before count);
  if ((nodes & 63)==0) slow();
  if (stopped) return 0;
slow: on reaching a nonzero count limit set stopped and return;
else check hard time if enabled and set stopped and return if reached;
else at (nodes & 511)==0 only, call abort hook if any, set stopped on
abort. Nothing else sets stopped. Time and abort hooks can observe
the logical count. No interrupt writes to these globals.

Two mutually recursive functions. Each enters like this; a combined
frame can charge twice with possible exit in between. After a child
returns, recursive re-searches are gated on !stopped, and normal
unwinding and stopped checks propagate to the outer loop before any
new counted entry. Keep those post-child checks. Root reads nodes at
arbitrary times before and after moves to track effort, at iteration
boundaries, for info callbacks, stop policy, and reports. No other
observers. Recursive non-root siblings never need a count between
polls. Forced, terminal and book moves that bypass search keep their
original handling.

Current common path loads a long from absolute memory, increments,
stores, masks and tests, conditionally branches, then tests stopped
in memory and branches. Work backward from what each consumer can
observe. Minimize ordinary non-poll cost, then extra work per poll.
"""
    if extra:
        text += """
Which machine predicate could come free from the operation that
updates the state? Change coordinates so the operation's own condition
codes already answer a control question.
"""
    return text+"""
Give the representation, actual fast instructions, initialization,
poll and other reads, exactness argument (including boundary cases),
and a discriminating test. Up to 400 words, no tuning list."""


def plan():
    lock = PILOT/"dial.md"
    assert digest(lock)=="72adcf8ddb478815db10f7baab463f509e564b50a8b452f2de2c9428d6a8bc5e"
    prior = PILOT/"residue/result.json"
    assert digest(prior)=="1f17252a8395f499f72a46651df105c142d828ab9e3251b892e0ade202daa2da"
    files = [Path(__file__),lock,prior,HERE/"round.py",HERE/"audit.py",HERE/"edge_write.py"]
    return dict(inputs={str(f.relative_to(HOME)):digest(f) for f in files},
                models=MODELS,jobs=[list(j) for j in JOBS],
                prompts={k:sha(packet(k=="plus")) for k in ("F","plus")})


def seal():
    assert load(PLAN)["plan"]==plan()
    files = [PLAN]
    logs = {}
    for k in ("F","plus"):
        files.append(DATA/f"{k}.txt")
        assert files[-1].read_text()==packet(k=="plus")
    for name,arm,k in JOBS:
        files.append(DATA/f"{name}.json")
        logs[name] = verify_request(MODELS,arm,load(files[-1]),packet(k=="plus"))
    return dict(files={f.name:digest(f) for f in files},errors=[k for k,v in logs.items() if "error" in v],
                bytes=sum(r["input_bytes"] for r in logs.values()),
                seconds=round(sum(r["seconds"] for r in logs.values()),3))


def issue():
    config = plan()
    DATA.mkdir()
    save(PLAN,dict(plan=config,started=datetime.now(timezone.utc).isoformat(),
                   client=subprocess.check_output(["opencode","--version"],text=True).strip()))
    for k in config["prompts"]:
        with (DATA/f"{k}.txt").open("x") as f:
            f.write(packet(k=="plus"))
    def one(job):
        name,arm,k = job
        log = generate(arm,packet(k=="plus"))
        save(DATA/f"{name}.json",log)
        print(name,log["seconds"],log.get("error",len(log.get("text",""))),flush=True)
    with ThreadPoolExecutor(2) as pool:
        for group in (JOBS[:2],JOBS[2:]):
            list(pool.map(one,group))
    save(CALLS,seal())


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"]):
        raise SystemExit("dial_write.py [issue] with assertions")
    start = time.monotonic()
    if sys.argv[1:]:
        issue()
    s = seal()
    assert s==load(CALLS)
    print(s,digest(CALLS),round(time.monotonic()-start,3),"s")
