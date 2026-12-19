"""Text-only development packets. An author sees one string, never either tree."""
import json
import re

from history import HERE, REVS, source

CONTROL = HERE / "pilot" / "controls"

MACHINE = """Target: one bootable 800 KiB System 6 chess application on a 4 MiB
Macintosh Plus, 7.8336 MHz MC68000, no cache, 16-bit bus, big endian.
Preserve UI, book, endgames, 2 MiB transposition and 256 KiB evaluation
caches. Count new code, packed data, boot workspace and expanded RAM.
Base 68000: even addresses for words/longs, indexed mode d8(An,Dn.W)
uses signed byte displacement and unscaled sign-extended word index.
No 020 addressing. Retro68 C helpers can clobber D0-D2/A0-A1; preserve
other live state and check the actual ABI. This is a one-turn paper
exercise; you have no tools. Mark estimates and missing evidence honestly."""

CARD = """Return one design or PASS, under 550 words. Specify work removed or
error reduced, old-to-new state relation, exact expressions and all affected
sites, validity and restoration, overhead even on misses, a simpler rival,
a counterexample to a partial edit, a prediction and a test that could
kill the design. Give enough detail to implement without inventing a rule."""

FREE = """Improve expected tournament score at repeated 40 moves in two hours
with clock surplus carried forward. Choose where to work. Rank two opportunities
and say what each would buy and what observation would make you abandon it.
Then give one design. Identify any intentional changes to decisions.
Both colors, legal opening prefix, no book during matches.
The engine uses 0x88, staged move picking, tactical exchange filtering,
iterative deepening, aspiration, transpositions, null move, reductions,
quiescence, an incremental two-view 48-unit clipped-square scorer exported
from floats, lazy updates and hand-coded assembly hot paths."""

GOAL = {
    "A": """Improve how faithfully the deployed position scorer reproduces the
floating scorer without materially increasing search time. Keep the learned
model and search rules fixed. Float score before endgame routing is material
from side to move plus 628*(b1 + sum(w1*clip(b0+sum(w0),0,1)^2)).
Two views of 48 units; eight phase buckets; current QA=64, EVAL_SCALE=400,
scale=1.57, unipolar. Unchanged data: 736 active rows; current Huffman
compressed input is 25,678 bytes plus 207 decoder bytes and 1,648 bytes for
remaining weights. Cost estimates may assume a maximum of 32 live pieces.""",
    "B": """Reduce guest ticks from trying a move through returning to its parent,
including caller work. Preserve every observable result, fixed-work search
trace, ordering, hashes used for play, history, and exact list restoration.
There is a host C reference and a handwritten 68000 implementation. All
pseudo-legal moves including promotions, castling and en passant are in scope.
The 16-bit move carries from and to in different bytes with mask 0x77;
flags mask 0x8888, including capture bit 15 and promotion bit 7."""
}

# Hand-selected from the corresponding *old* revision only. Keep a common
# anchor; spend the rest of the context on neighbours or nonlocal uses.
CORE = {
    "A": [("engine/nnue.c", [(5, 17), (137, 156), (167, 175), (527, 565)]),
          ("mac/m68k_hot.S", [(1199, 1266)])],
    "B": [("engine/board.h", [(15, 59)]), ("engine/search.c", [(271, 285), (815, 828)]),
          ("mac/m68k_hot.S", [(1786, 1800), (1973, 1998), (2147, 2181), (2267, 2333)])]
}
EXTRA = {
    ("A", "near"): [("engine/nnue.c", [(22, 48), (91, 136), (179, 225), (475, 498)]),
                    ("mac/m68k_hot.S", [(1271, 1329)])],
    ("A", "uses"): [("tuner/export_nnue_kpk.py", [(311, 338)]),
                    ("engine/nnue.h", [(10, 27)]),
                    ("engine/nnue.c", [(286, 316), (350, 376), (407, 455)]),
                    ("engine/board.c", [(785, 801), (938, 940)]),
                    ("engine/eval.c", [(319, 338)]), ("mac/m68k_hot.S", [(1271, 1275)])],
    ("B", "near"): [("mac/m68k_hot.S", [(1801, 1832), (1999, 2065), (2182, 2266)])],
    ("B", "uses"): [("engine/board.c", [(692, 752), (903, 927), (937, 948)]),
                    ("engine/movegen.c", [(564, 574)]),
                    ("engine/search.c", [(346, 354), (398, 408), (850, 859)]),
                    ("mac/m68k_hot.S", [(2091, 2098), (2335, 2375)])]
}


def excerpts(case, sections):
    out = []
    for path, spans in sections:
        lines = source(case, path).decode().splitlines()
        for start, end in spans:
            text = "\n".join(lines[start-1:end])
            out.append(f"{path}:{start}-{end}\n{text}")
    return "\n\n".join(out)


def packet(case, view):
    data = json.loads((CONTROL / f"{case}.json").read_text())
    assert data["revision"] == REVS[case]
    profile = data["profile"]
    total = sum(profile.values())
    rows = ", ".join(f"{k} {100*v/total:.2f}%" for k, v in profile.items() if v >= total*.005)
    sheet = (f"Free installed bytes: {data['free']}. Guest PC sample shares on the "
             f"public bench plus a warm line ({total} samples; not removable time): {rows}.")
    parts = [MACHINE, sheet]
    if view == "free":
        parts.append(FREE)
    else:
        parts.extend([GOAL[case], excerpts(case, CORE[case]+EXTRA[case, view])])
    text = "\n\n".join(parts + [CARD])
    # B postdates A; never concatenate them. No old code excerpts for free choice.
    blocked = r"heracles|/home/|/tmp/|\.git|4744689|b2c2295|make_move_search"
    if case == "A":
        blocked += r"|qa128|ne_pair_q|interleav|codebook"
    if re.search(blocked, text, re.I) or len(text.encode()) > 21000:
        raise ValueError(f"check masking and size: {case} {view}")
    return text
