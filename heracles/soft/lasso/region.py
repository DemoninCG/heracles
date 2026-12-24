"""A second, related pilot: does assigning the cut change the proposal?"""
import json
import sys

from ask import send
from pilot import OUT, PLAYER, folder, init, load


def packet(src, c, key):
    region = src[src.index("unmake_move:\n"):src.index("\t.size\tmake_move_fast,")]
    task = {
        "assigned": "Improve the edge from the illegal result of make to unmake and return.",
        "open": "Pick the highest value group of operations anywhere in this region to reconnect.",
    }[key]
    return f"""Propose ONE exact, implementable optimization for a 7.83 MHz stock Motorola
68000 chess program. {task} Leave the attack queries and their call sites
unchanged, including direct check and all legality filters. No changes outside
this assembly excerpt. Optimize total program clocks, <=440 extra code bytes.
Preserve all external ABIs, complete board bytes, undo bytes, accumulator and
hash effects even on rejection. At entry board has a king first in each nonpawn
list; don't assume that after attempted captures. 0x88 map, empty=0, offboard=$80,
WP..WK=1..6, black +8. C3 defined. Stack arguments: after 40B save, board pointer
at 44(SP), packed move word at 48, Undo pointer at 50, in-check at 56.w.
Public unmake(B*,U*) has pointers at 4/8(SP). D2-D7/A2-A6 preserved.

Measured fixed search: total 19,928,868,960 clocks. These are counts (own=legality,
enemy=gives check, *_ask=actual is_square_attacked calls, checked=in check):
{json.dumps(c, sort_keys=True)}.
Every rejected move currently calls unmake internally; every accepted move does
one public unmake after recursion (which may be deep); all these calls matter.
BSR 18, JSR abs 20, RTS 16, MOVEM.L push/pop 8+8n/12+8n, push long 12, move
reg 4, byte indexed load 14, d16(An) long load 16 clocks. Public unmake may
be called independently of this make. A gain >=40 million clocks pays.

{region}
At most 500 words. Give one coordinated rewrite with real assembly snippets,
including entry, every exit, live registers, incremental gain after charging
all callers, and a specific counterexample to test. No alternative proposals."""


def compact(src, c, parent):
    return packet(src, c, "assigned")+"""

Follow-up: here is a proposed specialization, not yet accepted:
"""+parent+"""
New constraints supersede the above. You have only 100 bytes net growth.
At the rejection edge A2 is now DEAD and not necessarily b+256 because
we may later compose with a private attack scanner. A3=squares, A4=Undo,
A5=Board, D2.w=from, D3.w=to, D4.w=move; D5-D7 are dead on rejection.
D0/D1/A0/A1 scratch. The existing 40-byte make frame is intact on entry.
Don't modify the attack code or assume which attack implementation is
present. A plain shared BSR/RTS wrapper, redecoding the move, projects
~58M clocks saved. Keep as much of the specialized gain as possible.
Give ONE strictly 68000 solution; price all paths including public unmake.
"""


if __name__ == "__main__":
    assert len(sys.argv) == 3 and sys.argv[1] in ("send", "show")
    init()
    key = sys.argv[2]
    src = (folder(PLAYER, "base")/"heracles/mac/m68k_hot.S").read_text()
    counts = load(OUT/"traffic.json")["price"]["all"]
    prompt = (compact(src, counts, load(OUT/"requests/open.json")["text"])
              if key == "compact" else packet(src, counts, key))
    if sys.argv[1] == "send":
        assert "text" in send(key, prompt)
    else:
        print(prompt)
