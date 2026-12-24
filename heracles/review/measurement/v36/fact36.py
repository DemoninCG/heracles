#!/usr/bin/env python3
"""S1: mirror-factorial games for the 3.6 strength switches at fixed counts.

Reuses method/factorial.py's design (16-line orthogonal blocks, each line
plays setting x against its mirror -x with both colours), game rules
(tune/match.py adjudication, Syzygy <= 5) and quasi-binomial analysis.
Differences: one prebuilt host binary per setting (build36.py s1_e*_*), and a
fresh engine process for every game, so a game depends only on its opening
and the two binaries.

  python -B fact36.py run DESIGN.json OUT.jsonl      (under mguard, P12)
  python -B fact36.py analyze DESIGN.json OUT.jsonl RESULT.json
"""
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
import time

LAB = Path("/home/corban/heracles/heracles")
sys.path.insert(0, str(LAB / "review/measurement/method"))
import factorial as F  # noqa: E402
from common import UCI, book, digest, guarded  # noqa: E402

BUILD = LAB / "build/v36"


def binary(design, x):
    f = dict(zip(design["factors"], x))
    e = int(f["EGOFF"] > 0)
    head = {(0, 0): "base", (1, 0): "tph", (0, 1): "gup", (1, 1): "tph_gup"}[(int(f["TPH"] > 0), int(f["GUP"] > 0))]
    return f"s1_e{e}_{head}"


class Eng(UCI):
    def go(self, fen, moves, nodes):
        return F.Seat.go(self, fen, moves, nodes)


def game(design, wname, bname, fen):
    n = design["nodes"]
    w, b = Eng(BUILD / wname / "uci"), Eng(BUILD / bname / "uci")
    try:
        for e in (w, b):
            e.send("ucinewgame")
            e.ready()
        return F.play(w, b, fen, n, n)
    finally:
        w.close()
        b.close()


def pair_job(args):
    design, line, fen, x = args
    c, cbar = binary(design, x), binary(design, [-v for v in x])
    out = []
    for g, (w, b) in enumerate(((c, cbar), (cbar, c))):
        t0 = time.monotonic()
        r, plies, reason = game(design, w, b, fen)
        out.append([line, x, g, r if g == 0 else 1. - r, plies, reason, w, b, round(time.monotonic() - t0, 3)])
    return out


def run(design_path, dest):
    design = json.loads(design_path.read_text())
    for k, sha in design["engines"].items():
        assert digest(BUILD / k / "uci") == sha, f"{k} differs from the design's pin"
    guarded()
    monitor = os.getppid()
    done = set()
    if dest.exists():
        by = {}
        for r in (json.loads(s) for s in dest.read_text().splitlines() if s.strip()):
            by.setdefault(r[0], []).append(r)
        done = {k for k, v in by.items() if len(v) == 2}
        dest.write_text("".join(json.dumps(r) + "\n" for k in sorted(done) for r in by[k]))
    lo, hi = design["lines"]
    fens = dict(zip(range(lo, hi), book(lo, hi)))
    todo = [(design, line, fens[line], x) for line, x in sorted(F.rows(design).items()) if line not in done]
    if todo:
        with mp.Pool(2) as pool:
            a, b = pool.map(pair_job, [todo[0], todo[0]])
        assert [r[:8] for r in a] == [r[:8] for r in b], (a, b)
    print(f"{design['name']}: {len(todo)} pairs to play ({len(done)} done); determinism check passed", flush=True)
    tic, n = time.monotonic(), 0
    with mp.Pool(design["workers"]) as pool, dest.open("a", buffering=1) as out:
        for recs in pool.imap_unordered(pair_job, todo, chunksize=1):
            for r in recs:
                out.write(json.dumps(r) + "\n")
            n += 1
            if n % 250 == 0:
                print(f"{design['name']}: {n}/{len(todo)} pairs, {time.monotonic() - tic:.0f} s", flush=True)
            if os.getppid() != monitor:
                pool.terminate()
                raise SystemExit("guard monitor exited; stopping")
    print(f"{design['name']}: finished {n} pairs in {time.monotonic() - tic:.0f} s", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    elif sys.argv[1] == "analyze":
        F.analyze(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
