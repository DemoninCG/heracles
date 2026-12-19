"""D1 reduction: per-family pair scores, intervals, paired contrasts, forecasts.

Use: python3 -B analyze.py [short.json.gz] [mid.json.gz] [deep.json.gz]
"""
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent


def load(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def elo(pp):
    p = min(max(.5 + pp/100, 1e-6), 1-1e-6)
    return -400*math.log10(1/p - 1)


def pair_points(rec, caps_lose=False):
    a_white, x_white = rec[4]
    pts = []
    for g, a_is_white in ((a_white, True), (x_white, False)):
        p = g[0] if a_is_white else 1 - g[0]
        if caps_lose and g[1] == "CAP":
            p = 0.
        pts.append(p)
    return pts


def summary(values):
    v = np.asarray(values, float)
    m, se = v.mean(), v.std(ddof=1)/math.sqrt(len(v))
    return dict(n=len(v), mean=round(m, 3), se=round(se, 3), lo=round(m-1.96*se, 3),
                hi=round(m+1.96*se, 3), elo=round(elo(m), 1),
                elo_lo=round(elo(m-1.96*se), 1), elo_hi=round(elo(m+1.96*se), 1))


def reduce(path):
    d = load(path)
    by_arm, adverse = defaultdict(dict), defaultdict(dict)
    wdl, penta, ends = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    for rec in d["matches"]:
        arm, row = rec[0], rec[2]
        pts = pair_points(rec)
        by_arm[arm][row] = 100*(sum(pts)/2 - .5)
        adverse[arm][row] = 100*(sum(pair_points(rec, True))/2 - .5)
        penta[arm][int(2*sum(pts))] += 1
        for p in pts:
            wdl[arm]["W" if p == 1 else "L" if p == 0 else "D"] += 1
        for g in rec[4]:
            ends[arm][g[1]] += 1
    out = {}
    for arm, rows in by_arm.items():
        out[arm] = dict(summary(list(rows.values())),
                        caps_lose=summary(list(adverse[arm].values())),
                        wdl=dict(wdl[arm]), penta=[penta[arm][i] for i in range(5)],
                        endings=dict(ends[arm]))
    contrasts = {}
    arms = sorted(by_arm)
    for a, b in (("G8", "A8"), ("G16", "G8"), ("G8", "G4"), ("S8", "G8"), ("G16", "G4")):
        if a in by_arm and b in by_arm:
            common = sorted(set(by_arm[a]) & set(by_arm[b]))
            contrasts[f"{a}-{b}"] = summary([by_arm[a][r] - by_arm[b][r] for r in common])
    return dict(stage=d["stage"], count=d["count"], arms=out, contrasts=contrasts,
                seconds=round(d["seconds"]), replayed=d["replayed"], arm_order=arms)


def digest_free_reduce(path):
    """reduce() without the timing fields, for the consolidated report."""
    r = reduce(path)
    return {k: v for k, v in r.items() if k not in ("seconds", "arm_order")}


def forecasts():
    out = {}
    for mode in ("native", "blend"):
        p = HERE/f"forecast-{mode}.json.gz"
        if p.exists():
            r = list(load(p)["results"].values())[-1]
            out[mode] = {k: dict(mean=round(v["mean"], 4), se=round(v["se"], 4)) for k, v in r.items()}
    return out


if __name__ == "__main__":
    report = dict(forecasts=forecasts(), stages=[reduce(Path(p)) for p in sys.argv[1:]])
    print(json.dumps(report, indent=1))
