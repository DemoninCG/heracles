#!/usr/bin/env python3
"""D55. Add a reachability question to D48's backward one."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time

from audit import verify_request
from edge_write import JOBS
from round import MODELS, generate, sha, start
from threshold_write import HERE, HOME, PILOT, digest, load, save

LOCK = PILOT/"stamp.md"
DATA = PILOT/"stamp"
WRITERS = DATA/"writers"


def pins():
    assert digest(LOCK)=="25bdb42933beb91803dfdc57d7ccc2a616a39d01f7cac6fa2ef1f55801b2934a"
    prior = PILOT/"relay/result.json"
    assert digest(prior)=="635b90f5581f2caad589d5d4a83c2d94df91e69cfea3613ba8b31d322968e2b8"
    files = (Path(__file__),LOCK,prior,PILOT/"balance/Y.json",
             HERE/"round.py",HERE/"audit.py",HERE/"edge_write.py")
    return {str(f.relative_to(HOME)):digest(f) for f in files}


def packet(extra):
    text = """Invent one exact coupled speedup for a chess cache writer and
its callers. No tools. Stock big-endian MC68000. C plus hand assembly.
Five scratch registers D0-D2, A0-A1. No scaled indexing. Can change
internal call and temporary representations. No new allocations,
no change to resident bytes, replacement or search. Hot routine saves
five more registers and costs 574 bytes; can grow by 256. Four million
writes. Search also probes the same key before recursive calls which
can mutate ANY slot, even that same key. Probes cannot change the table.

The entire table is zeroed at initialization or clear. No other
transitions except these writes. Array of two-way buckets. On a
null base do nothing. Board contains halfmove U8 at +439, hash U32
at +440, hi U16 at +444, gamePly U16 +454, start U16 +3528. Index =
hash & global mask (2^k-1, k<=16), key = (hash & 0xffff0000)|hi.
All keys including zero possible. Each way in order: key U32, move U16,
score I16, depth I8, tag U8, proof U16. Flag = tag&3; zero flag means
empty; age = tag>>2. Current global age 0..63 wraps without clearing.
Arguments: board pointer, move U16 (zero means no move), score I16
[-30000,30000], depth int 0..64, flag U8 1..3, ply int 0..62. Q calls
use depth zero with flag 1 or 2; AB positive depths, all flags.

* Find first nonempty key match. On match, use stored move if
  incoming move is zero. If current age equals stored age and
  stored depth > incoming depth + (incoming flag==1 ? 0 : 2),
  write that resulting move alone and return. Else overwrite this way.
* No match: select first empty way, else if exactly one way has age
  different from current take that one, else take shallower (ties way 0).
* Full write: key, resulting move, score adjusted by +ply if >28872,
  by -ply if <-28872, depth, tag=(current age<<2)|flag, proof as follows:
  take global U16 proofs[ply]. If >0xf001 and halfmove==0, set 0xf001.
  If start>gamePly replace with 0xf200+halfmove. Finally if mask<65535
  or halfmove>=100 replace with 0xffff.

Work backward from what later readers and writers observe. Which
intermediate distinctions can be dropped while producing byte-identical
buckets, including both ways in order, after every write?
"""
    if extra:
        text += """
Also work forward from initialization. Which combinations of resident
fields or ways are unreachable? Prove the invariant inductively across
all transitions and exploit it to remove real work.
"""
    return text+"""
Give precise dataflow or pseudocode, why correct at the boundaries,
what work it removes including at the caller and one discriminating
test. Up to 500 words. No general tuning list or policy changes."""


def seal():
    m = load(WRITERS/"manifest.json")
    assert m["models"]==MODELS and m["inputs"]["jobs"]==[list(j) for j in JOBS]
    assert all(digest(HERE/f)==h for f,h in m["files"].items())
    logs = {}
    for name,arm,key in JOBS:
        t = packet(key=="plus")
        assert (WRITERS/f"{key}.txt").read_text()==t and sha(t)==m["inputs"]["prompts"][key]
        logs[name] = verify_request(MODELS,arm,load(WRITERS/f"{name}.json"),t)
    return dict(inputs=pins(),files={f.name:digest(f) for f in sorted(WRITERS.iterdir())},
                bytes=sum(r["input_bytes"] for r in logs.values()),
                seconds=round(sum(r["seconds"] for r in logs.values()),3),
                errors=[k for k,r in logs.items() if "error" in r])


def issue():
    pins()
    texts = {k:packet(k=="plus") for k in ("F","plus")}
    t0 = time.monotonic()
    start(WRITERS,"D55. Backward question with or without forward induction.",
          dict(jobs=JOBS,prompts={k:sha(t) for k,t in texts.items()}))
    for key,text in texts.items():
        (WRITERS/f"{key}.txt").write_text(text)
    def one(job):
        name,arm,key = job
        log = generate(arm,texts[key])
        save(WRITERS/f"{name}.json",log)
        print(name,log["seconds"],log.get("error",len(log.get("text",""))),flush=True)
    with ThreadPoolExecutor(2) as pool:
        for group in (JOBS[:2],JOBS[2:]):
            list(pool.map(one,group))
    save(DATA/"calls.json",seal())
    print(round(time.monotonic()-t0,3),"s",digest(DATA/"calls.json"))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"]):
        raise SystemExit("stamp_write.py [issue] with assertions")
    if sys.argv[1:]:
        issue()
    r = seal()
    assert r==load(DATA/"calls.json")
    print({k:v for k,v in r.items() if k not in ("inputs","files")})
