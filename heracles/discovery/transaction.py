#!/usr/bin/env python3
"""D10 author packet. Only the shared current source and contract go to writers."""
from pathlib import Path
import subprocess
import sys

from history import ROOT
from packets import CARD
from round import batch


def packet():
    subprocess.run(["sha256sum", "-c", "--quiet", "heracles/trials/golden/sources.sha256"],
                   cwd=ROOT, check=True)
    parts = ["""Find an exact speedup to a chess engine's real move application.
Which cost is imposed by a contract another component could change?
You may change the two make entries and their entire shared assembly
body, plus boot-produced tables. Preserve the host C oracle. No new
search policy, calling convention or public structure layout. No work
may be omitted from timing. Preserve all live data, move order, rejection
and rollback, child check result and boolean entry, keys, history, book
and lazy evaluation. Preserve behavior of other consumers of the tables.
The target is a stock 7.8336 MHz MC68000 Mac Plus, 4 MiB RAM, one 800 KiB
bootable System 6 disk, 10,240 installed bytes free of which retain 4,096.
No change to caches. Budget at most 64 KiB additional resident data.
Base 68000, big endian, even word/long alignment, unscaled d8(An,Dn.W),
Retro68 C calls can clobber D0-D2/A0-A1. Source below. Tool-free design.

Inventory: 0x88 padded squares. Ordered piece lists by kind and color;
the reverse index identifies a slot within its list, king first. The
generated or validated pseudo-legal mover belongs to the side to move.
Both entries use the same snapshot and rollback. Capture paths rejoin
the main move. Only the search entry reports check, after legality and
EP history. The C promotion/castle helpers are included. TT_TRAIL off.
Unmake uses the original Undo and list indices. Null and setup use C.
Table generation is deterministic and idempotent. Valid 0x88 row entries
are used by insertion, make, helpers, book and repetition handling as
well as search. Keep the random sequences and all existing valid keys.
Routine names, comments and nominal cycle claims are not measurements."""]
    for path, spans in [
        ("engine/types.h", [(7, 41), (60, 95)]),
        ("engine/board.h", [(8, 70)]),
        ("engine/board.c", [(47, 52), (60, 95), (162, 185), (235, 252), (753, 792)]),
        ("mac/m68k_hot.S", [(2230, 2766)]),
    ]:
        lines = (ROOT/"heracles"/path).read_text().splitlines()
        for start,end in spans:
            parts.append(path+"\n"+"\n".join(lines[start-1:end]))
    text = "\n\n".join(parts+[CARD])
    assert len(text.encode()) < 32000 and "/home/" not in text
    return text


if __name__ == "__main__":
    jobs = [(arm+str(i),arm,"current") for i in range(2) for arm in "SL"]
    batch(Path(sys.argv[1]), {"current": packet()}, jobs,
          "D10. Current make transaction. Four slots, no retries.")
