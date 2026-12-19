#!/usr/bin/env python3
"""D48. Open invention, with and without a backward observability question."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time

from audit import verify_request
from edge_write import JOBS
from round import MODELS, generate, sha, start
from threshold_write import HERE, HOME, PILOT, digest, load, save

LOCK = PILOT/"bargain.md"
DATA = PILOT/"bargain"
WRITERS = DATA/"writers"


def pins():
    assert digest(LOCK)=="423314ef7f0d67fced40b7373b361e0ce2b5892759f405a45eb9f52b10ed140f"
    assert digest(PILOT/"stride/result.json")=="c583b27aa909b69d9543d7fa22e905b2aa718875ced4309ed6816175599368b1"
    files = (Path(__file__),LOCK,PILOT/"stride/result.json",PILOT/"threshold/G.json",
             HERE/"round.py",HERE/"audit.py",HERE/"edge_write.py")
    return {str(f.relative_to(HOME)):digest(f) for f in files}


def packet(extra):
    text = """Invent one exact coupled speedup for this exchange-test subsystem
in a chess engine. Stock cacheless big-endian MC68000, no scaled indexing,
7.83 MHz, Retro68 C with hand assembly. No tools. Co-design both routines;
internal interfaces are yours. Current 982 bytes, can grow by 512 bytes.
No new persistent state; up to 128 bytes temporary stack incl. saved regs.
Callers require exactly 0/1 and every board byte restored. Preserve D2-D7,
A2-A6, SP. Small scratch registers D0/D1/A0/A1. One C tester repeatedly
calls an assembly attacker scan with 5 stack parameters and an output byte
by address. The nonpawn path saves/restores seven registers per call.

Types P N B R Q K in increasing value: 100 320 330 500 950 20000.
Each occupied byte is type 1..6 plus 8 for Black. Empty=0. Square=rank*16
+file (0..7 each); +16 is white forward. Board has occupied bytes incl.
0x80 offboard and guard sentinels, ordered nonpawn square lists per side
(king first, up to 16), and side to move. No attack bitboard. scan(side)
asks for the least valuable current attacker of destination. It first
tests pawns in order to-17,to-15 (White), to+17,to+15 (Black). First
pawn wins. Otherwise loop nonpawns in original list order. Read geometry
by (square-to), skip zero masks, check actual occupancy, type and any
intervening blockers on slider rays. Removed pieces stay listed but count
as empty. Strictly smaller type replaces best. An attacking knight ends
the scan. Preserve first among ties. Ignore pins. The destination itself
is never a blocker or attacker, even though still occupied on a capture.

Only these calls: nonpromotion ordinary captures of a cheaper man, margin
0 or -80,-160,-240,-320; ordinary quiets incl. pawn doubles or castles
at -50,-100,-150,-200. No EP, no promotions. Pseudo-legal, not necessarily
legal. An attacking king is possible even on the first call. Algorithm:

  if castle: return 1
  swap = value(mover) - (value(victim or empty=0) - margin)
  if swap <= 0: return 1
  save and clear origin; n_saved=1
  side = opponent; res = 1
  repeat:
      a = scan(side)
      if absent: break
      res ^= 1
      save and clear a.square; n_saved++
      if a.type == king:
          if scan(opposite side) present: res ^= 1
          break
      swap = value(a.type) - swap
      if swap < res: break
      side ^= 1
      if n_saved >= 18: break
  undo all clears in reverse order; return res
"""
    if extra:
        text += """
Work backward from the one bit the caller observes. For each intermediate
answer or state change, when could two different versions be impossible
for that caller to tell apart? Use such cases to eliminate real work.
"""
    return text+"""
Give precise pseudocode or dataflow and the correctness argument, including
boundary cases, what work it removes, and one discriminating test. Up to
450 words. No general tuning list or changes to the search policy."""


def packets():
    return {k:packet(k=="plus") for k in ("F","plus")}


def seal():
    texts = packets()
    m = load(WRITERS/"manifest.json")
    assert m["models"]==MODELS and m["inputs"]["jobs"]==[list(j) for j in JOBS]
    assert m["inputs"]["prompts"]=={k:sha(t) for k,t in texts.items()}
    assert all(digest(HERE/f)==h for f,h in m["files"].items())
    logs = {}
    for name,arm,k in JOBS:
        assert (WRITERS/f"{k}.txt").read_text()==texts[k]
        logs[name]=verify_request(MODELS,arm,load(WRITERS/f"{name}.json"),texts[k])
    return dict(inputs=pins(),files={f.name:digest(f) for f in sorted(WRITERS.iterdir())},
                bytes=sum(r["input_bytes"] for r in logs.values()),
                seconds=round(sum(r["seconds"] for r in logs.values()),3),
                errors=[k for k,r in logs.items() if "error" in r])


def issue():
    pins()
    texts = packets()
    t0 = time.monotonic()
    start(WRITERS,"D48. Open co-design, backward question intervention.",
          dict(jobs=JOBS,prompts={k:sha(t) for k,t in texts.items()}))
    for k,text in texts.items():
        (WRITERS/f"{k}.txt").write_text(text)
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
        raise SystemExit("bargain_write.py [issue] with assertions")
    if sys.argv[1:]:
        issue()
    r = seal()
    assert r==load(DATA/"calls.json")
    print({k:v for k,v in r.items() if k not in ("inputs","files")})
