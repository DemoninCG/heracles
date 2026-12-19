#!/usr/bin/env python3
"""D07: fresh public profiles and a controlled inventory of current work."""
import argparse
import json
from pathlib import Path
import re
import tempfile

from history import REVS, ROOT, control
from packets import CARD, CONTROL, FREE, MACHINE
from round import batch

REVS.update(E="c990605fe7e7e5c69aa5359315ba44cb204172d6",
            F="5c2ae93ab18925469ec9ccfda12a4d088f90bb77")

COMMON = """Current implementation inventory:
- Board: byte squares with 0x80 off-board holes and 64 sentinel bytes on
  either side, ordered pawn/nonpawn lists, kings first in nonpawn lists,
  and a square-to-list index. Moves are 16-bit, from and to in different
  bytes masked by 0x77. Incremental 48-bit position hash, pawn hash,
  phase, castling, EP, halfmove clock and a stack of position keys.
- Attack and generation: assembly attack queries use pawn probes, nonpawn
  list and displacement masks, then step along candidate slider rays.
  Tactical generation and least-valuable-attacker scan also have assembly
  paths. After make, own legality and then giving check have separate
  geometric filters before full attack tests. They account for specials
  and uncovered rays. Illegal moves roll back with the same unmake.
- Main search: two 8-byte entries per transposition bucket. Table move
  first, good tacticals, killers and countermove, quiets, bad tacticals.
  C selection scans remaining scores for first strict maximum, swaps it
  with the front, then returns that move. There are depth-limited margins,
  improving tests, late-move pruning, history and threshold exchange tests.
  Quiescence uses stand pat when not checked and handles evasions."""

DETAIL = {
    "E": """- Implementation: C make/unmake. The moving piece's table row gives
  incremental packed midgame/endgame material plus positional scores and
  hash keys at each square. Undo retains scores, keys and capture indices.
- Evaluation: 4,096 direct pawn entries (32 bytes each) store pawn score,
  file masks, best passed squares and king shield by king file. Bishop
  counts are incremental. Before full nonpawn assembly scoring, lazy calls
  can exit on the partial score vs the window. Phase-tapered result,
  pawnless recognizer, KPK table and endgame scaling. Quiescence scores
  generated moves including a table-move bonus before selection.""",
    "F": """- Implementation: assembly make/unmake. A move pushes metadata for
  the two accumulators. Each view mirrors by its own king; a crossing
  dirties that view for refresh. Sync uses forward updates, inverse
  backfill after refresh, and a fused assembly quiet/capture update of
  both views per ordinary step. Undo pops the slot.
- Evaluation: lazy material cutoffs, KPK table, pawnless recognizer,
  endgame scaling, 65,536-entry score cache before synchronization. On
  readout, two doubled signed lanes per long index 64-entry tables of
  already squared and weighted contributions. Four pairs per loop: test
  low, clamp if positive and add a signed word; add 0x8000 to the long,
  swap, test high, clamp if positive and add a signed word. One shift at
  the end, then material. Quiescence can try the table capture directly.""",
}


def text(case, inventory):
    data = json.loads((CONTROL/f"{case}.json").read_text())
    assert data["revision"] == REVS[case]
    profile = data["profile"]
    total = sum(profile.values())
    rows = ", ".join(f"{k} {100*v/total:.2f}%" for k,v in profile.items() if v >= total*.005)
    sheet = (f"Free installed bytes: {data['free']}. Guest PC sample shares on the "
             f"public bench plus a warm line ({total} samples; not removable time): {rows}.")
    machine, goal = MACHINE, FREE
    if case=="E":
        machine = MACHINE.replace("256 KiB evaluation", "128 KiB pawn")
        goal = FREE.split("an incremental two-view")[0]+(
            "a classical scorer with incremental piece-square terms,\n"
            "lazy evaluation and hand-coded assembly hot paths.")
    parts = [machine, sheet, goal]
    if inventory:
        parts.append(COMMON+"\n"+DETAIL[case])
    prompt = "\n\n".join(parts+[CARD])
    assert not re.search("heracles|/home/|c990605|5c2ae93|make_move_search",prompt,re.I)
    return prompt


def writers(dst):
    prompts, jobs = {}, []
    for restart in range(2):
        for i, case in enumerate("EF"):
            for j, arm in enumerate("SL"):
                inventory = bool(restart ^ i ^ j)
                key = case+("-inventory" if inventory else "-survey")
                prompts[key] = text(case,inventory)
                jobs.append((key+"-"+arm,arm,key))
    batch(dst,prompts,jobs,"D07. Free choice by snapshot and inventory. See followups.md.")


def profile(case, dst):
    if case == "F":
        return control(case, dst, None, True)
    # This pre-neural engine has only a pawn cache. Its initializer also
    # reinstates the historical invalid key (all ones) on each cold reset.
    text = (ROOT/"heracles/trials/probe.c").read_text()
    old = "memset(g_eval_tt, 0, sizeof g_eval_tt);"
    assert text.count(old) == 1
    with tempfile.TemporaryDirectory() as d:
        probe = Path(d)/"classical.c"
        probe.write_text(text.replace(old, "eval_init_tables();"))
        control(case, dst, None, True, probe)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=["E", "F", "writers"])
    p.add_argument("dst", type=Path)
    args = p.parse_args()
    if args.case == "writers":
        writers(args.dst)
    else:
        profile(args.case, args.dst.resolve())
