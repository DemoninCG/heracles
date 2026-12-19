"""D1 games: readout packages against unchanged X01 on fresh R05-continuation families.

Same rules as M8 (resolution/matches.py): fresh start per game, ten free
opening plies, persistent state within a game, colours reversed, draw
claims, no evaluation adjudication, 400 searched plies -> draw.

Use: python -B ../../../recursive/caller/guard.py play.py STAGE OUT.json.gz [ARM]
     STAGE in short | mid | deep (plan.md) or calib-short | calib-mid | calib-deep
     (plan-b.md). The calib-mid and calib-deep arm is chosen by plan-b.md's rule
     from the calib-short ledger and must be named on the command line.
"""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import tempfile
from time import monotonic

import numpy as np

HERE = Path(__file__).resolve().parent
RES = HERE.parent/"resolution"
sys.path.insert(0, str(RES))
import chess  # noqa: E402
from searches import compile_seats, forced, setup  # noqa: E402
from games import check  # noqa: E402
from matches import independent, play  # noqa: E402

STAGES = {  # arms, counts per move, rows of starts.json.gz, heads, plan
    "short": (("G8", "A8", "G4", "G16", "S8"), 2048, range(0, 400), "packages.json.gz", "plan.md"),
    "mid": (("G8",), 16384, range(400, 700), "packages.json.gz", "plan.md"),
    "deep": (("G8",), 98304, range(700, 860), "packages.json.gz", "plan.md"),
    "calib-short": (("K90", "K80", "T8", "T16", "K90T8"), 2048, range(0, 400), "calib.json.gz", "plan-b.md"),
    "calib-mid": (None, 16384, range(860, 1160), "calib.json.gz", "plan-b.md"),
    "calib-deep": (None, 98304, range(1160, 1320), "calib.json.gz", "plan-b.md"),
}


def selected():
    """plan-b.md rule: highest calib-short mean; ties go to the smaller static change."""
    d = load(HERE/"calib-short.json.gz")
    score = {}
    for rec in d["matches"]:
        a_white, x_white = rec[4]
        score.setdefault(rec[0], []).append(a_white[0] + 1 - x_white[0])
    rms = load(HERE/"calib.json.gz")["meta"]["report"]
    return max(score, key=lambda k: (np.mean(score[k]), -rms[k]["static_rms_cp"]))


def load(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def digest(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def guarded():
    line = Path("/proc/self/cgroup").read_text().strip()
    assert line.startswith("0::"), line
    cg = Path("/sys/fs/cgroup"+line[3:])
    assert cg.parent.name == "heracles-recursive.slice", cg
    assert (cg/"cpu.max").read_text().split() == ["12000", "20000"], "run under guard.py"


def run(stage, dest, folder, named=None):
    assert not dest.exists()
    guarded()
    arms_used, n, rows, heads, plan = STAGES[stage]
    if arms_used is None:
        assert named == selected(), (named, selected())
        arms_used = (named,)
    pins = {k: digest(HERE/k) for k in (plan, "play.py", heads, "starts.json.gz")}
    arms = load(HERE/heads)["arms"]
    starts = load(HERE/"starts.json.gz")["rows"]
    tic = monotonic()
    seats, builds = compile_seats(folder)
    # 1. The X seat reproduces archived M7 cold submissions on the forecast panel.
    panel = load(RES/"panel.json.gz")["forecast"]
    recorded = load(RES/"turns.json.gz")["turns"]["cold"]["X"]
    x = setup(seats, arms, "X")
    for i in range(0, len(panel), 64):
        r, _ = forced(x, [m.encode() for m in panel[i][2].split()], 2048, 0)
        assert r == recorded[i], (i, r, recorded[i])
    # 2. Determinism: identical seats and opening give identical games.
    probes = {k: independent(folder, k, arms) for k in ("X", *arms_used)}
    witness = starts[rows[0]]["moves"]
    for k in arms_used:
        pair = tuple(setup(seats, arms, k, s) for s in (0, 1))
        first = play(pair, witness, (n, n))
        assert first == play(pair, witness, (n, n)) == play(pair[::-1], witness, (n, n))
    print(stage, "checks passed; preparation", round(monotonic()-tic, 1), "s", flush=True)
    matches, seconds, replayed = [], 0.0, 0
    log = dest.with_suffix(".partial.jsonl")
    with log.open("x") as stream:
        for j, row in enumerate(rows):
            moves = starts[row]["moves"]
            for k in arms_used:
                pair = []
                for colors in ((k, "X"), ("X", k)):
                    t0 = monotonic()
                    live = [setup(seats, arms, a, c) for c, a in enumerate(colors)]
                    g = play(live, moves, (n, n))
                    seconds += monotonic()-t0
                    if j == 0:  # 3. Standalone probes with compiled-in heads replay both seats.
                        for c, a in enumerate(colors):
                            replayed += check(moves, g, n, c, probes[a])
                    pair.append(g)
                rec = [k, "X", row, moves, pair]
                matches.append(rec)
                stream.write(json.dumps(rec)+"\n")
                stream.flush()
            if (j+1) % 25 == 0:
                print(stage, j+1, "families", round(seconds), "s", flush=True)
    ends = Counter(g[1] for m in matches for g in m[4])
    print(stage, "game seconds", round(seconds), "endings", dict(ends), flush=True)
    with gzip.open(dest, "wt") as f:
        json.dump(dict(stage=stage, count=n, rows=[rows.start, rows.stop], pins=pins,
                       builds=builds, chess=chess.__version__, replayed=replayed,
                       seconds=seconds, total=monotonic()-tic, matches=matches), f)
    log.unlink()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        run(sys.argv[1], Path(sys.argv[2]), Path(tmp), *sys.argv[3:])
