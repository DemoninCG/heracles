"""Recreate the one-shot request. Only an explicit 'send' contacts a model."""
from datetime import datetime, timezone
import hashlib
import json
import subprocess as sp
import sys
import time

from pilot import OUT, PLAYER, folder, init, load

MODEL = dict(providerID="openai", id="gpt-6.3-astra", variant="medium")
RULES = {
    "R": "Reconnect only. Replace call argument/result glue. No change to attack core "
         "instructions after pawn check entry, preservation inside that core or test algorithms.",
    "M": "As well as reconnecting, you may specialize the primitive, including its internals, "
         "registers, save sets and layout, but keep the same attack algorithm and questions.",
    "F": "You may reconnect, modify or invent primitives, alter the algorithm, and change which "
         "questions are asked. Choose the most promising opportunity within this make/attack cut.",
}


def packet(text, counts, permission):
    attack = text[text.index("is_square_attacked:"):text.index("\t.size\tis_square_attacked,")]
    make = text[text.index(".mm_nohist:"):text.index("\t| ---- Out-of-line capture path")]
    return f"""Invent ONE exact coordinated rewrite for Heracles, a 7.83 MHz Motorola MC68000
chess engine. Permission: {permission}

Optimize WHOLE search time, not code size. Work at the join from make_move_fast /
make_move_search into is_square_attacked. This is the actual current code, not GCC pseudo.
Both public ABIs must remain. Private entries/labels OK. Maximum added code ~450 bytes,
RAM 4 KiB. No 68020 instructions. A move is pseudo-legal; may be illegal due to check.
in_chk is a real check indication, but can be conservatively 1; do not rely on
the opponent not already being attacked in a loaded position. Preserve all results,
all Board and Undo bytes including rejected moves and side effects, and saved registers.
make already saved D2-D7/A2-A5, caller A6 unchanged. At .mm_nohist:
A5=board, A4=undo, A3=square map, A2=nplist base, D1.w=original side 0/1,
D2=from, D3=to, D4=high sign bit search flag + move.w, D5=placed piece,
D6,D7 hashes already used and dead. Board.side already flipped. Square map is 0x88
with 64 guard bytes on each end, all offboard bytes $80, empty 0, WP..WK 1..6,
black +8. Each side's nonpawn list starts with king, count 1..16.
DELTA_ATK = pawn bits 1,2, knight 4, bishop 8, rook 16, queen 32, king 64.
PC_ATK_BIT is one-hot. Slider ray step is signed byte. Move flags mask $8888:
quiet 0, double $8, castle $800/$808, capture $8000, EP $8008, promotion
$80 with optional capture and either/both subtype bits $808.
Total panel 19,928,868,960 clocks. A 0.2% improvement is worth building.
Measured counts aggregated across move-making calls (own=legality, enemy=gives
check, ask=full scan requests, pawn=immediate pawn hits, pieces=list visits,
mask=nonzero geometry, match=piece match, ray=ray iterations,
ordinary=asks excluding special causes, direct=checks already proved):
{json.dumps(counts, sort_keys=True)}
Push long reg 12, d16(sp) load 12 word or 16 long, MOVEM.L push/pop
8+8n/12+8n, JSR abs 20, RTS 16, BSR 18, Bcc.s 10/8 taken/not,
indexed byte load 14, d16(An) byte load 12, reg MOVE 4 clocks.

{make}
{attack}
Answer in at most 550 words: specify the single proposal, exact pseudocode or key
instruction sequences, physical interfaces (including exits), preconditions, a
disproving case to test, and estimate net clocks. Include the primitive that remains
expensive. No full source listing or alternative proposals."""


def request(prompt):
    return json.dumps(dict(model=MODEL, prompt=prompt), ensure_ascii=False)


def residual(src, price, directed, parent):
    common = packet(src, price["all"], RULES["F"])
    task = """
Follow-up. Assume this private scanner is ALREADY implemented:
""" + parent + """
Propose one further, different rewrite over that parent. Target the geometry
and attack test itself. No change to timing of make, search or move order.
Retain exact results on the entire stated domain. You can use initialized
tables or new physical representations with a concrete update plan. Count
costs paid outside the loop. Honor the same space limits INCLUDING parent.
"""
    if directed:
        c = price["all"]
        deep = sum(c[k+"_ask"]-c.get(k+"_pawn", 0) for k in ("own", "enemy"))
        pieces, match = (sum(c[k+"_"+key] for k in ("own", "enemy")) for key in ("pieces", "match"))
        task += f"""
The parent already peels {deep} king tests. It still pays for {pieces-deep}
nonking list visits, {match} total matches including kings, and
{c['own_ray']+c['enemy_ray']} slider steps (~40 clocks each). A full 0.2%
needs ~40M clocks. Use these as a request for a new primitive: identify a
specific recurring expense in that residual, give its cheapest joint
producer/consumer encoding, then reprice the whole loop including misses.
Do not propose only another register allocation, call or king specialization.
"""
    return common+task


def repair(src, price, parent):
    return packet(src, price["all"], RULES["F"])+"""
The following design failed a diagnostic:
"""+parent+"""
Correction: a loaded position can already attack the opponent king. movegen_all
can then include an attempted capture of that king. AFTER a capture, count may
be zero, or first can be a swapped-in nonking. Even a later move may inherit
such a list. Keep the reference scan semantics on all counts 0..16, first
nonking permitted. Each occupied list slot points to some nonpawn of that side.
Operator fallback: drop king peeling entirely, enter a generic nonpawn loop
through DBRA; use SWAP on D2 to borrow the unused half word instead of a push.
Can you give a cheaper physical repair to the parent, exact over this wider
domain? Compare against that fallback and do not assume free input guards.
Count the parent costs; the proposed change must not slow every legal search
for a test that never fires. If no profitable specialization survives, say so.
"""


def send(name, prompt):
    """Fresh generation only, not a chat session. Never execute returned text."""
    body = request(prompt)
    dst = OUT/"requests"
    dst.mkdir(exist_ok=True)
    with (dst/(name+".txt")).open("x") as f:
        f.write(prompt)
    r = dict(model=MODEL, request_sha=hashlib.sha256(body.encode()).hexdigest(),
             started=datetime.now(timezone.utc).isoformat())
    start = time.monotonic()
    try:
        raw = sp.run(["opencode", "api", "post", "/api/experimental/generate/text",
                      "--data", body], capture_output=True, text=True, timeout=190)
        if raw.returncode:
            raise ValueError(f"status {raw.returncode}: {(raw.stdout or raw.stderr)[:200]}")
        data = json.loads(raw.stdout)["data"]
        r.update(text=data["text"], tokens=data.get("tokens"), usd=data.get("cost"))
    except (KeyError, ValueError, sp.TimeoutExpired) as e:
        r["error"] = "timeout" if isinstance(e, sp.TimeoutExpired) else str(e)
    r["seconds"] = round(time.monotonic()-start, 3)
    with (dst/(name+".json")).open("x") as f:
        json.dump(r, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(name, r["seconds"], r.get("error", len(r.get("text", ""))), flush=True)
    return r


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("show", "send") or sys.argv[2] not in (*RULES, "cold", "directed", "repair"):
        raise SystemExit("ask.py show|send R|M|F|cold|directed|repair")
    init()
    key = sys.argv[2]
    src = (folder(PLAYER, "base")/"heracles/mac/m68k_hot.S").read_text()
    price = load(OUT/"traffic.json")["price"]
    assert price["pct"]["attack_args"] >= .2 and price["panel_clocks"] == 19928868960
    if key in RULES:
        prompt = packet(src, price["all"], RULES[key])
    elif key == "repair":
        prompt = repair(src, price, load(OUT/"requests/M.json")["text"])
    else:
        prompt = residual(src, price, key=="directed", load(OUT/"requests/M.json")["text"])
    if sys.argv[1] == "show":
        print(prompt)
    else:
        assert "text" in send(key, prompt)
