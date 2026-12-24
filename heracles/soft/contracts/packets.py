"""Stateless structured authors. Untrusted JSON only, no code or tools."""
from datetime import datetime, timezone
import hashlib
import json
import subprocess as sp
import time

MODEL = dict(providerID="openai", id="gpt-6.3-astra", variant="medium")

COMMON = """Design ONE faster exact decision contract for the Heracles 7.83 MHz 68000 chess engine.
Return ONLY a single compact JSON value: the tree itself, no object wrapper, no markdown or prose.
The verifier rejects any counterexample (including unobserved inputs). Codegen uses inline C and
an optimizing GCC backend, with fixed machine scan templates. Avoid extra work in frequent cases.
Big-endian, no cache, 16-bit math cheaper than long. Whole H64 panel: 154313 guest ticks,
123728 clocks/tick. Need >=309 ticks saved and faster in each subset. H112 diagnostic has
126 available bytes before any savings. Large decision trees risk spills and code growth.

Grammar: tree = ["if",test,treeTrue,treeFalse] or one terminal below. test = [op,x,y] where
op is "eq" "ne" "ult" "ule" "slt" "sle" (u unsigned, s signed), or ["all",test,test] or
["any",test,test]. x,y are words. A word is a quoted variable, integer -32768..65535 or
[op,x,y] with op "add" "sub" "and" "or" "xor" "shr" "shl" "umin" "umax" "smin" "smax".
Shifts are logical by literal 1..15, all word results wrap mod 65536. No other operators or
names. Limit 128 expression nodes, 10 leaves, depth 14 and 2400 characters. A terminal "slow"
performs the unmodified reference decision; use it for rare cases if useful.
"""

SPEC = {
    "R": """R: repetition over arbitrary histories. Variables "h" (unsigned halfmove 0..255)
and "p" (unsigned recorded ply 0..65535) are independent. Return true if h>=100 OR if any
history slot i (0..511) at distance p-i = 4,6,8,... <= h has the exact current 48-bit key.
No other slot may affect the answer. Separate arrays of 16-bit hi and 32-bit lo; collisions
in either part possible. Terminals "yes", "no", "slow", ["scan",first,count,stride,plane],
["filter",first,count,stride,plane]. first and count are words, count is the number of
slots (at least 1). Visit first, first-stride, ...; stride literal 1 or 2. Every index must
be in 0..511. plane = "hi", "lo" or "auto" for primary comparison. At most two scan/filter
leaves. scan checks both fields for equality and requires the exact set. filter tests just
the primary field, falls back to slow on any hit and returns false otherwise; the scanned
set may be a superset. Both use DBcc templates, stride 2 filter costs ~26 clocks/miss,
exact scan ~44 when high first. "slow" can cost 60+ clocks of call and repeats the reference loop.
Original: unsigned 32-bit promoted h>=100, h<4, compute limit=max(0,p-h), i=p-4, reduce
i by twos while >=512. Then walk both pointers comparing low long first, ~58 clocks/slot.
""",
    "W": """W: mate-distance bounds on every non-root search entry. Variables "a" and "b" are
arbitrary SIGNED 16-bit alpha and beta (also allow a>=b); "d" is unsigned search ply 0..63.
Reference: x=max_signed(a,d-29000), y=min_signed(b,28999-d); if x>=y return x and stop,
else continue with updated a=x and b=y. Terminal "keep" means continue unchanged with NO test.
["exit",value] stops immediately and returns that word. ["bounds",v,w] applies the two
words simultaneously as x,y, then performs the mandatory signed x>=y check, stopping with
x or continuing with both. "slow" is the exact reference, inline. GCC currently materializes
both clamps separately with spills and reloads in AB and multiple stack accesses in horizon Q.
Try replacing the decisions, proving fast routes and exploiting the common distribution.
""",
}


def packet(task, trace, prior=None):
    fields = ("rep", "brief", "fifty", "no_index", "p_under_h", "p_over", "scans", "visited",
              "hi_match", "lo_match", "true_rep") if task == "R" else (
                  "window", "change_lo", "change_hi", "cut", "wide", "tight")
    counts = {k: {f: v.get(f, 0) for f in fields} for k, v in trace["counts"].items()}
    data = COMMON+SPEC[task]+"\nMeasured counts by caller (brief=h<4, tight=b-a==1; not preconditions):\n"
    data += json.dumps(counts, sort_keys=True)
    if prior:
        data += """
Second and final attempt. Your previous contract and diagnostic are below. Witness words
are unsigned bit patterns; i is an arbitrary history slot. Fix the rejection if any.
If correct, target a DIFFERENT, cheaper common route or representation. No explanation.
"""+json.dumps(prior, sort_keys=True)
    return data


def body(prompt):
    return json.dumps(dict(model=MODEL, prompt=prompt), ensure_ascii=False)


def send(prompt):
    raw = body(prompt)
    row = dict(model=MODEL, started=datetime.now(timezone.utc).isoformat(),
               sha=hashlib.sha256(raw.encode()).hexdigest())
    start = time.monotonic()
    try:
        reply = sp.run(["opencode", "api", "post", "/api/experimental/generate/text", "--data", raw],
                       capture_output=True, text=True, timeout=180)
        if reply.returncode:
            raise ValueError(f"status {reply.returncode}: {(reply.stdout or reply.stderr)[:200]}")
        data = json.loads(reply.stdout)["data"]
        if not isinstance(data["text"], str):
            raise ValueError("non-text response")
        row.update(raw=data["text"], tokens=data.get("tokens"), usd=data.get("cost"))
    except (KeyError, ValueError, TypeError, sp.TimeoutExpired) as e:
        row["error"] = "timeout" if isinstance(e, sp.TimeoutExpired) else str(e)
    row["seconds"] = time.monotonic()-start
    return row
