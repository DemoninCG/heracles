"""Consolidate D1 and D1b: game intervals by stage, grader forecasts, departures.

Use: python3 -B report.py results.json
"""
import gzip
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from analyze import digest_free_reduce  # noqa: E402


def load(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def forecasts(name):
    f = load(HERE/name)
    mode = f["mode"]
    t = f["turns"]
    out = {}
    for k, v in f["results"][mode].items():
        a = [x[0] for x in t[k+"+"]]
        x = [y[0] for y in t[k+"-"]]
        out[k] = dict(grade=round(v["mean"], 4), se=round(v["se"], 4),
                      departures=round(float(np.mean([i != j for i, j in zip(a, x)])), 4))
    return mode, out


def spearman(x, y):
    rx, ry = np.argsort(np.argsort(x)), np.argsort(np.argsort(y))
    return float(np.corrcoef(rx, ry)[0, 1])


def main(dest):
    stages = {s: digest_free_reduce(HERE/f"{s}.json.gz")
              for s in ("short", "mid", "deep", "calib-short", "calib-mid", "calib-deep")}
    grades = {}
    for name in ("forecast-native.json.gz", "forecast-blend.json.gz",
                 "forecast-calib-native.json.gz", "forecast-calib-blend.json.gz"):
        mode, vals = forecasts(name)
        grades.setdefault(mode, {}).update(vals)
    short = {**stages["short"]["arms"], **stages["calib-short"]["arms"]}
    arms = sorted(short)
    agree = {m: spearman([grades[m][a]["grade"] for a in arms], [short[a]["mean"] for a in arms])
             for m in grades}
    agree["departures (fewer is better)"] = spearman([-grades["native"][a]["departures"] for a in arms],
                                                     [short[a]["mean"] for a in arms])
    out = dict(stages=stages, grades=grades, spearman_with_short_games=agree, arms=arms,
               ledgers={p.name: __import__("hashlib").sha256(p.read_bytes()).hexdigest()
                        for p in sorted(HERE.glob("*.json.gz"))})
    Path(dest).write_text(json.dumps(out, indent=1))
    print(json.dumps(agree, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
