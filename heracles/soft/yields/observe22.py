"""Check the original move-picker stream and the observations that reach its consumers."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"filters"))
import traffic21 as t
from traffic21 import PLAYER, KEY, b, control, digest, lab, load, parent
sys.path.insert(0, str(HERE.parent/"regions"))
import p6_resume as resume
import restore_regions as region

OUT = t.OUT.parent/"yields"


def reference():
    path = region.RECORDS/(PLAYER+"-native.json")
    assert digest(region.RECORDS/"hashes.json") == region.HASH
    assert digest(path) == load(region.RECORDS/"hashes.json")[path.name]
    r = load(path)
    assert digest(region.HERE/"p6_resume.py") == r["generator"]
    return r


def instrument(src, states):
    path = src/"engine/search.c"
    text = path.read_text()
    for i, s in enumerate(states[:-1]):
        marker = f"        P6_{s}: {{\n"
        assert text.count(marker) == 1
        text = text.replace(marker, marker+resume.event(i, states, True))
    head, tail = text.split(resume.AFTER)
    assert tail.count("have_hist ? m_hist :") == 2 and tail.count("is_bad_cap &&") == 1
    for site in (1, 2):
        tail = tail.replace("have_hist ? m_hist :", f"p22({site}, have_hist, P6_IN_QUIET) ? m_hist :", 1)
    tail = tail.replace("is_bad_cap &&", "p22(3, is_bad_cap, stage == &&P6_STG_BAD_TACT) &&")
    path.write_text("""#include <stdio.h>
#include <stdlib.h>
static int p22(int site, int value, int decoded) {
    if (value != decoded || fputc(site, stderr) == EOF) abort();
    return value;
}
"""+resume.LOG+head+resume.event(99, states, True)+resume.AFTER+tail)


def observe():
    ref, pc = reference(), t.pc_log()
    labels = ref["graph"]["states"]
    quiet, bad = (labels.index(s) for s in ("STG_QUIET", "STG_BAD_TACT"))
    clears = {p for p, (s, ins, _) in pc["code"].items()
              if s == "ab_entry" and ins == "clrl %fp@(-450)"}
    results = {}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        src, flags = parent.extract(PLAYER, KEY, root/"source")
        instrument(src, labels)
        exe = root/"probe"
        sp.run(["gcc", "-O3", "-std=gnu11", "-DRELEASE_PROBE", "-DP6_NATIVE", *flags,
                "-I", src/"engine", lab.LAB/"trials/probe.c", "-o", exe], check=True)
        for suite, n, lines in lab.panel():
            run = sp.run([exe, str(n)], input=("\n".join(lines)+"\n").encode(), cwd=root,
                         capture_output=True, check=True)
            trace = lab.hash_rows(run.stdout.decode().splitlines())
            assert trace == control(PLAYER)["panel"]["suites"][suite]["trace"]
            path = root/"transitions.bin"
            old = ref["traces"][suite]
            assert digest(path) == old["sha"]
            rows = np.memmap(path, dtype=np.uint16, mode="r").reshape(-1, 15)
            exits = rows[rows[:, 0] == 99]
            assert len(exits) == old["outer"] and len(rows)-len(exits) == old["inner"]
            actual = exits[exits[:, 3] != 0]
            successor, move, history, deferred = actual[:, [1, 3, 5, 6]].T
            assert (deferred == (successor == bad)).all()
            assert ((move[deferred != 0] & 0x8080) != 0).all()
            mismatch = history != (successor == quiet)
            assert (deferred[mismatch] == 1).all()
            uses = [run.stderr.count(i) for i in (1, 2, 3)]
            assert sum(uses) == len(run.stderr)
            prices = [v for p, v in pc["suites"][suite]["counts"].items() if p in clears]
            assert sum(v[1] for v in prices) == len(exits)
            clocks = sum(v[2] for v in prices)
            assert clocks == 24*len(exits)
            results[suite] = dict(trace=trace, stream=old["sha"], entries=old["inner"], exits=len(exits),
                                  nonempty=len(actual), bad=int(deferred.sum()), stale=int(mismatch.sum()),
                                  consumers=uses, clear_clocks=clocks)
            print(suite, results[suite], flush=True)
            del rows
            path.unlink()
        return dict(parent=parent.HASH, reference=region.HASH, prices=t.cost19.HASH,
                    probe=digest(exe), suites=results)


if __name__ == "__main__":
    b.weave.guarded()
    OUT.mkdir(parents=True, exist_ok=True)
    t.fixed(OUT/"observations.json", observe())
