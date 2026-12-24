"""Host check of the working tree: perft and every iteration of every suite search against the reference."""
import json
from pathlib import Path
import subprocess as sp
import sys
import time

import build
import lab

t = time.time()
dest = build.OUT / ("out/host-" + build.TREE.name)
dest.mkdir(parents=True, exist_ok=True)
build.host(build.TREE / "heracles", dest, sys.argv[1:])
ps = []
for s in lab.suites():
    ps.append((s, sp.Popen([str(dest / "probe"), str(s["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, text=True)))
n = 0
for s, p in ps:
    # Small inputs: writing everything before reading cannot fill the pipe.
    out = p.communicate("\n".join(s["lines"]) + "\n")[0].splitlines()
    got, want = out, s["expected"]
    bad = [i for i, (a, b) in enumerate(zip(got, want)) if a != b]
    assert len(got) == len(want) and not bad, (s["key"], len(got), len(want), bad[:5])
    n += len(got)
print(f"host: perft 11/11, {n} searches exact [{time.time() - t:.0f}s]")
