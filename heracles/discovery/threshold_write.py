#!/usr/bin/env python3
"""D40: seek executable frame layouts, with and without bad-wire witnesses."""
import sys
import time
from pathlib import Path

from audit import verify_request
from edge_write import JOBS
from parcel_build import DATA as PREVIOUS, HERE, HOME, PILOT, digest, load, save
from round import MODELS, batch, sha

LOCK = PILOT/"threshold.md"
DATA = PILOT/"threshold"
WRITERS = DATA/"writers"


def pins():
    assert digest(LOCK)=="47c7b519455c908eabaac121a4237837015aca777d6a70798784b430be20506b"
    assert digest(PREVIOUS/"result.json")=="82ee0729954bf84f73f90f7b8d3b0f2c3f567b6df1fe5b3956bc434afcf94e20"
    assert digest(PREVIOUS/"B-trace.json")=="dda329fb1a8432c380be701edb08d5b88f5cb44eee07e3fd44bd7862414f4dac"
    files = [LOCK,PREVIOUS/"result.json",PREVIOUS/"B-trace.json",Path(__file__),
             HERE/"round.py",HERE/"audit.py",HERE/"edge_write.py"]
    return {str(f.relative_to(HOME)):digest(f) for f in files}


def packet(extra):
    s = load(PREVIOUS/"B-trace.json")["suites"]
    ab,q = (sum(x["counts"][k] for x in s.values()) for k in ("ab","q"))
    text = f"""Design the exact argument formats for two C search functions on a
cacheless big-endian 7.83MHz MC68000 (Retro68 -O3). A 4-byte return
address is followed in memory by the parameters in declared order
with NO padding. Caller cleans up. AB entered {ab} times and Q {q}
times. At some AB calls we can avoid an entire extra frame. AB callers
place only AB arguments on the stack, then call a tiny assembly stub:
TST.L offset(SP); if zero jump to Q, otherwise jump to AB. No rewriting
the stack, moving arguments, pushing a tag, second test or extra return.
At the jump Q reads its parameters directly. Leftover bytes at the end
are fine. Offset even, in bytes from the initial SP. Only test in bounds.

Each signature is a string of field letters, exactly once per field.
AB fields: B board pointer (4 bytes), A alpha and Z beta (signed scores
2 bytes each), P ply 0..63, D depth 0..127, I in_check 0..1, N allow_null
0..1. Q fields: B A Z P as in AB, and M (4-byte mode). P D I N uppercase
means signed 32 bits, lowercase 16 bits. No other fields or encodings.
Use the same width for ply in both. All fields independent; any legal
pointer or scores. The test must select Q iff depth is zero AND the side
is not in check, regardless of the rest. Q then needs B A Z P unchanged
and a constant mode distinguishing that special horizon entrance from its
two ordinary recursive entrances. On recursive Q calls the mode must be
the raw successful return of make_move: 1 if unchecked, 2 if checked.

Minimize expected elapsed time. AB: many (ply+1) calls, pointers to
move buffers at base + 512*ply, depth-1 and depth-1-reduction (int
math), depth/ply range comparisons, 16-bit negated score comparisons,
N tested once, I tested repeatedly. Q uses the same indexing and scores,
does not need remaining depth or N. 32-bit intermediates may cost extra,
but narrower parameters can cost extension to index. Both functions push
their children's arguments right to left. No cached argument registers."""
    if extra:
        text += """
Try falsifying your format on these mistakes before you answer:
* D=0, I=1, N=0: a claimed test returned zero, losing a check extension.
* D=1, I=0, P=0: a test saw only the zero half of a positive integer.
* D=I=0, N=1, A=-30000, Z=29999, P=63: changing one field width
  shifted a later Q load by two bytes, silently changing a score.
* A mode that varies with N on the special jump can be mistaken for
  the ordinary recursive result 1, and skip the first accounting step."""
    return text+"""
Return exactly one JSON object, no markdown, explanation or extra keys.
Keys: "ab" and "q" (case-sensitive signatures), "offset" (integer),
"modes" (array of 3 integers in order horizon, unchecked, checked)."""


def seal():
    texts = {k:packet(k=="plus") for k in ("F","plus")}
    m = load(WRITERS/"manifest.json")
    assert m["models"]==MODELS and m["inputs"]["jobs"]==[list(j) for j in JOBS]
    assert m["inputs"]["prompts"]=={k:sha(t) for k,t in texts.items()}
    assert all(digest(HERE/k)==v for k,v in m["files"].items())
    logs = {}
    for name,arm,key in JOBS:
        t = texts[key]
        assert (WRITERS/f"{key}.txt").read_text()==t
        logs[name] = verify_request(MODELS,arm,load(WRITERS/f"{name}.json"),t)
    return dict(inputs=pins(),calls={f.name:digest(f) for f in sorted(WRITERS.iterdir())},
                bytes=sum(r["input_bytes"] for r in logs.values()),
                seconds=round(sum(r["seconds"] for r in logs.values()),3),
                errors=[k for k,r in logs.items() if "error" in r])


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"]):
        raise SystemExit("use threshold_write.py [issue] with assertions")
    if sys.argv[1:]:
        pins()
        t0 = time.monotonic()
        try:
            batch(WRITERS,{k:packet(k=="plus") for k in ("F","plus")},JOBS,
                  "D40. Bad-wire witnesses vs field contract alone.")
        finally:
            save(DATA/"calls.json",seal())
            print(round(time.monotonic()-t0,3),"s")
    assert seal()==load(DATA/"calls.json")
    print({k:v for k,v in seal().items() if k not in ("calls","inputs")})
