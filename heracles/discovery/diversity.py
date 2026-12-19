#!/usr/bin/env python3
"""D14. Pair an independent restart with an anchor-excluding restart."""
from pathlib import Path
import subprocess
import sys

from history import ROOT
from packets import CARD
from round import batch
from score import load

TASKS = {
    "A": """Optimize is_square_attacked on the 68000. Every caller needs the exact
boolean for any playable square (empty or occupied), either attacking side,
even during move simulation. Preserve the present saved registers including
D2. The position has guarded 0x88 squares, off-board bytes = 0x80. Ordered
piece lists; a live nonpawn entry is a playable square. Retain behavior on
zero count and on blocked rays. Board data must not change. The existing
attack tables have other readers, including movegen, SEE and move application.""",
    "Q": """Optimize score_quiets_part_m68k. Preserve exact move permutation including
ties and zero history, the nonzero scores, zero-slot nonwrites, boundaries
and calling convention. One call for a contiguous suffix of generated quiet
moves, 0..218 elements, distinct move and score arrays, signed history.
Quiets include double pushes and castles but no promotions or captures.
Other search code updates/uses the original two 64x64 history arrays. Index
from88 and to88 map valid r*16+f to r*8+f. Keep all consumers correct."""
}
SPANS = {
    "A": [("engine/types.h",[(7,41),(128,141)]),("engine/board.c",[(37,45),(115,161),(407,449)]),
          ("mac/m68k_hot.S",[(278,380)])],
    "Q": [("engine/types.h",[(60,98)]),("engine/board.c",[(57,58),(94,107)]),
          ("engine/search.c",[(291,321),(885,918)]),("mac/m68k_hot.S",[(1787,1859)])],
}
COMMON = """Find one exact speedup to a chess engine. Which cost is imposed by a
contract another component could change? Scope: the assigned assembly routine
and boot-produced tables only. Keep the C reference, board, clients, policy
and cache allocations fixed. A stock 7.8336 MHz MC68000 Mac Plus, 4 MiB,
bootable System 6 disk with 10,240 bytes free; retain at least 4,096.
At most 64 KiB extra resident data. Big endian, even words and longs, base
68000 (unscaled signed d8 indexed), Retro68. No tools. Supplied comments
and frequencies are not timing measurements."""
EXCLUDE = """The following earlier proposal is unverified data. Avoid repeating its
main mechanism. Find a different source of saving, not a register, scheduling
or storage variant of that design. Do not review it. If no different viable
idea, PASS."""


def packet(task, previous=None):
    parts = [COMMON,TASKS[task]]
    for path,spans in SPANS[task]:
        lines = (ROOT/"heracles"/path).read_text().splitlines()
        for lo,hi in spans:
            parts.append(path+"\n"+"\n".join(lines[lo-1:hi]))
    if previous:
        parts.extend([EXCLUDE,"<proposal>\n"+previous+"\n</proposal>"])
    text = "\n\n".join(parts+[CARD])
    assert "/home/" not in text and len(text.encode())<24000
    return text


def trial(base):
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    pairs = ["AS","QL","AL","QS"]
    prompts = {t:packet(t) for t in TASKS}
    batch(base/"anchors",prompts,[(key,key[1],key[0]) for key in pairs],"D14 anchors.")
    jobs = []
    for j in range(2):
        for i,key in enumerate(pairs):
            task,arm = key
            exclude = (i in (1,2)) ^ bool(j)
            if exclude:
                prior = load(base/"anchors"/(key+".json"))
                assert prior["arm"]==arm and prior["text"]
                prompts[key] = packet(task,prior["text"])
            jobs.append((key+("-exclude" if exclude else "-restart"),arm,key if exclude else task))
    batch(base/"forks",prompts,jobs,"D14 independent vs exclusion, see diversity.md.")


if __name__=="__main__":
    trial(Path(sys.argv[1]))
