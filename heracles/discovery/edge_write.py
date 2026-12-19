#!/usr/bin/env python3
"""D28. Test a priced-incumbent prompt against the same geometry inventory."""
import sys
import time

from audit import verify_request
from edge_data import DATA, HERE, LOCK, TYPES, audit, digest, domain, load, save
from round import MODELS, batch, sha

JOBS = [("SF","S","F"),("Lplus","L","plus"),("Splus","S","plus"),("LF","L","F")]
WRITERS = DATA/"writers"


def packet(s,plus):
    t = s["totals"]["ordinary"]
    n = s["best"]["P"]["ordinary"]["steps"]
    cells = domain().sum(axis=(1,2)).reshape(2,8).sum(0)
    rows = "\n".join(f"{c} {int(cells[i+1])} {t[c]}" for i,c in enumerate(TYPES))
    text = f"""Design one exact faster chess NNUE update for a stock 7.8336 MHz
MC68000, big endian, unscaled signed 8-bit displacement and word/long
index. No tools. We can add 614400 bytes of boot-derived RAM, about 5 KiB
code on disk. We already use a direct row-pointer table. Improve on
the strongest affordable whole-type directed precomputation below.
One demand updates 2 views. In each, 24 packed longs, independently:
A' = A - W[pc,from] + W[placed,to] - (capture ? W[victim,at] : 0)
modulo 2^32. Rows are arbitrary, immutable, 96 bytes each. No change to
make, search, hash, cache, dirty slots, mathematical model, or cold paths.
Lazy slot bytes 196..201: pc,from,placed,to,victim,at. pc=type 1..6
(P N B R Q K) plus 8 for Black. Square=16*rank+file, zero based 0..7.
Transform for White by XOR all squares with 0 or 7, for Black XOR all
squares with 112 or 119 AND XOR each piece code with 8. The king mirrors
are independent. No castles or mirror crossings here. Promotions (any
piece choice, including captures) change placed; use the direct path.
Otherwise pc=placed. Keep separate victim subtraction (EP at != to).
Direct table 4*4096 bytes indexes by transformed pc:0x88 word. On any miss
including allocation failure use direct. In addition the directed design
looks up a precomputed difference through 4 bytes for bank root, 4*4096
for origin pointers indexed by transformed pc:from, 512 shared zero bytes,
and per enabled type 32768 bytes for target pointers (two colors times
64 starts times 64 destinations, interleave two starts in the 0x88 holes)
plus one 96-byte row per directed geometry. A zero entry means miss.
Whole type includes both colors and all ordinary empty-board geometries,
even if unobserved. Pawns include pushes, doubles, diagonals ranks 2..7.
Type | directed geometries (both colors) | observed two-view steps excluding promos
{rows}
{n} steps total including {t['promotions']} promotions. Nominal incremental
saving vs direct: 672 clocks per covered two-view step (48 memory ALUs
removed, 14 each) minus 128 clocks per step hit or miss for all indexing
and dispatch. Price additional work above that separately. No other work
to spend; maximize net clocks saved. Assume no memory cache."""
    if plus:
        r = s["best"]["G"]
        missing = ", ".join(f"{c} costs {32768+96*int(cells[i+1])} bytes"
                            for i,c in enumerate(TYPES) if c not in r["types"])
        text += f"""
Solved rival: best directed subset is {r['types']}, {r['bytes']} bytes,
{614400-r['bytes']} bytes left. Omitted: {missing}. Covers {r['ordinary']['hits']}
steps; net {r['ordinary']['clocks']-s['best']['P']['ordinary']['clocks']} clocks vs direct."""
    return text+"""
Give ONE implementable improvement or PASS in <=450 words. New formulas
allowed. Specify exact representation, construction, address and dispatch,
both views, exceptions, RAM including indexing, clock arithmetic, and a
counterexample to a partial change. No essay or alternative list."""


def prompts(s):
    return {k:packet(s,k=="plus") for k in ("F","plus")}


def seal():
    s = audit()
    texts = prompts(s)
    m = load(WRITERS/"manifest.json")
    assert m["models"]==MODELS and m["inputs"]["jobs"]==[list(j) for j in JOBS]
    assert m["inputs"]["prompts"]=={k:sha(t) for k,t in texts.items()}
    assert m["files"]["edge_write.py"]==digest(HERE/"edge_write.py")
    logs = {}
    for name,a,k in JOBS:
        text = texts[k]
        assert text==(WRITERS/(k+".txt")).read_text()
        logs[name] = verify_request(MODELS,a,load(WRITERS/(name+".json")),text)
    return dict(lock=digest(LOCK),solve=digest(DATA/"solve.json"),
                calls={p.name:digest(p) for p in sorted(WRITERS.iterdir())},
                bytes=sum(r["input_bytes"] for r in logs.values()),
                seconds=round(sum(r["seconds"] for r in logs.values()),3),
                errors=[n for n,r in logs.items() if "error" in r])


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"]):
        raise SystemExit("edge_write.py [issue] with assertions")
    if sys.argv[1:]:
        start = time.monotonic()
        assert not (DATA/"P.json").exists()
        try:
            batch(WRITERS,prompts(audit()),JOBS,"D28. Priced incumbent vs geometry and demand only.")
        finally:
            save(DATA/"seal.json",seal())
            print(round(time.monotonic()-start,3),"s")
    r = seal()
    assert r==load(DATA/"seal.json")
    print(r)
