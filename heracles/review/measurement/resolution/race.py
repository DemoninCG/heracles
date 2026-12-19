"""Grade pairs of readout heads in one process, paying only for disputes.

Example: python -B ../../../recursive/caller/guard.py race.py audit \
    directions.json.gz /tmp/opencode/check.json.gz --seed 321952
"""
import argparse
from pathlib import Path
import tempfile
from time import monotonic

import numpy as np

from allocate import assignments, estimate
from judges import Judges, policy
from meters import HERE, digest, load


def pairs(path):
    arms = load(path)["arms"]
    axes = sorted({k[:-1] for k in arms if k != "X"})
    assert axes and set(arms)-{"X"} == {k+s for k in axes for s in "+-"}
    for name, v in arms.items():
        head = np.asarray(v["head"])
        assert name and head.shape == (8, 97) and head.dtype.kind in "iu"
        assert head.max() <= 30000 and head.min() >= -30000
    return arms, axes


def choose_all(folder, panel, arms):
    from searches import compile_seats, forced, setup
    from screen import board

    seats, hashes = compile_seats(folder)
    legal = [{m.uci() for m in board(h.split()).legal_moves} for h in panel]
    lines = [[m.encode() for m in h.split()] for h in panel]
    records = {}
    tic = monotonic()
    for name in sorted(set(arms)-{"X"}):
        seat = setup(seats, arms, name)
        turns = [forced(seat, h, 2048, 0)[0][:4] for h in lines]
        assert all(t[0] in ok and 0 < t[3] <= 2048 for t, ok in zip(turns, legal, strict=True))
        records[name] = turns
    return records, hashes, monotonic()-tic


def score(panel, trials, axes, judges, plan, seed):
    draws = list(assignments(plan, len(panel)//2, seed))
    stats = {}
    for name in axes:
        rows = []
        for i, h in enumerate(panel):
            a, b = (trials[name+s][i][0] for s in "+-")
            if a == b:
                rows.append(0.)
                continue
            def diff(k):
                return judges.value(k, h+" "+a)-judges.value(k, h+" "+b)
            use = draws[i//2]
            n = diff(judges.judges[0])
            rows.append(estimate(plan, use, n, diff("sf") if use[0] else None,
                                 diff("pat") if use[1] else None))
        gap = np.array(rows).reshape(-1, 2).mean(1)
        stats[name] = dict(mean=float(gap.mean()), se=float(gap.std(ddof=1)/np.sqrt(len(gap))),
                           by_family=gap.tolist())
    return stats


def run(args, folder):
    from searches import inputs, MENU, PANEL
    bench = args.mode == "benchmark"
    files = ["forecast.json.gz", "race.py", "judges.py", "allocate.py", "allocate.json"]
    if bench:
        files.append("timing.md")
        assert digest(args.menu) == digest(MENU)
    locks, _ = inputs(*(HERE/k for k in files))
    locks["candidate_menu"] = digest(args.menu)
    arms, axes = pairs(args.menu)
    book = load(HERE/"forecast.json.gz")
    assert all(digest(HERE/k) == v for k, v in book["pins"].items())
    panel = [r[2] for r in load(PANEL)["forecast"]]
    tic = monotonic()
    trials, builds, seconds = choose_all(folder, panel, arms)
    timing = dict(prepare=monotonic()-tic-seconds, choose=seconds)
    mode = args.mode
    seed = 321952 if bench else args.seed
    prices, results = {}, {}
    work = 4096 if mode == "quick" else 16384
    with Judges(book, mode not in ("quick", "native"), fresh=bench, work=work) as judges:
        if bench:
            # One set of judge processes shared by all three measurements.
            t = monotonic()
            for k in judges.judges:
                judges.engine(k)
            timing["engines"] = monotonic()-t
        for key in (("native", "audit", "blend") if bench else (mode,)):
            plan = ([0., 0., 0., 1., 1.] if key in ("native", "quick") else
                    policy({"audit": "fit", "coin": "coin", "blend": "full"}[key]))
            t = monotonic()
            results[key] = score(panel, trials, axes, judges, plan, seed)
            timing[key] = monotonic()-t
            prices[key] = {k: len(v) for k, v in judges.added.items()}
            print(key, timing[key], prices[key], flush=True)
        if bench:
            assert axes == book["names"]
            old = load(HERE/"turns.json.gz")["turns"]["cold"]
            assert all(x == [t[:4] for t in old[k]] for k, x in trials.items())
            for k, items in judges.added.items():
                frozen = judges.archive[k]["prices"]
                if k.isdigit():
                    frozen = frozen[k]
                assert all(frozen[h] == v for h, v in items.items()), k
            for key, label in (("native", "cold.16384"), ("blend", "cold.blend")):
                for field, target in (("mean", "gap"), ("se", "se")):
                    np.testing.assert_allclose([v[field] for v in results[key].values()],
                                               book["methods"][label][target], atol=1e-10)
    assert locks["candidate_menu"] == digest(args.menu)
    out = dict(pins=locks, mode=mode, seed=seed, builds=builds, seconds=timing,
               prices=prices, results=results)
    if not bench:
        out.update(turns=trials, added=judges.added)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("quick", "native", "audit", "coin", "blend", "benchmark"))
    parser.add_argument("menu", type=Path, help="JSON arms with name+ and name- head pairs")
    parser.add_argument("out", type=Path)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    if (args.mode in ("audit", "coin")) != (args.seed is not None):
        parser.error("supply --seed for audit and coin only")
    if args.out.exists() or not args.out.name.endswith((".json", ".json.gz")):
        parser.error("choose an unused .json or .json.gz output path")
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        d = run(args, Path(tmp))
    from panel import save
    save(args.out, d)
    for k, v in list(d["results"].values())[-1].items():
        print(k, f"{v['mean']:+.5f} ± {v['se']:.5f} (SE)")
