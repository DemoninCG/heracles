"""Rao–Blackwellize a small work difference over a distribution of stops."""
from pathlib import Path
import tempfile
import sys
from time import monotonic

import numpy as np

from meters import HERE, digest, huber, load, prob

STOPS = tuple(range(1024, 3073, 64))


def collect(path):
    from searches import PANEL, inputs
    from panel import save
    from games import players
    from screen import probe
    from prices import value
    from arena import native

    locks, _ = inputs(Path(__file__), HERE/"M9.md", HERE/"turns.json.gz",
                      HERE/"prices.py", HERE/"native.json.gz")
    rows = load(PANEL)["forecast"]
    old = load(HERE/"turns.json.gz")["turns"]["cold"]
    cache = load(HERE/"native.json.gz")["prices"]["16384"]
    turns, missing, probes = [], {}, 0
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        s = players(Path(tmp))[0]
        tic = monotonic()
        for i, row in enumerate(rows):
            h = row[2]
            tape = [value(s, h, n) for n in STOPS]
            for j, k in ((0, "half"), (16, "X"), (32, "more")):
                assert tape[j] == old[k][i][:4]
            if i % 5 == 0:
                j = i % len(STOPS)
                assert tape[j] == probe(h, STOPS[j])
                probes += 1
            if len({t[0] for t in tape}) > 1:
                for m, *_ in tape:
                    key = h+" "+m
                    if key not in cache and key not in missing:
                        missing[key] = native(s, key)
            turns.append(tape)
        save(path, dict(pins=locks, turns=turns, missing=missing, probes=probes,
                        seconds=monotonic()-tic))


def interval(m, se):
    return [float(m), float(m-1.96*se), float(m+1.96*se)]


def compare(a):
    # Couple the stop across both legs and average *within* each family.
    panel = a.reshape(-1, 2, len(STOPS)).mean(1)
    steps = np.diff(panel, axis=1)
    full = (panel[:, -1]-panel[:, 0])/(len(STOPS)-1)
    np.testing.assert_allclose(steps.mean(1), full, atol=1e-12)
    fixed = steps[:, 16]
    # Law of total variance. Between-family sample variance of the
    # conditional expectations plus within-family population variance.
    between = full.var(ddof=1)
    within = steps.var(1).mean()
    n = len(panel)
    return dict(smooth=interval(full.mean(), np.sqrt(between/n)),
                random_se=float(np.sqrt((between+within)/n)),
                fixed=interval(fixed.mean(), fixed.std(ddof=1)/np.sqrt(n)),
                gain=float(1+within/between) if between > 0 else None)


def report():
    raw = load(HERE/"stops.json.gz")
    assert all(raw["pins"][p] == digest(HERE/p) for p in
               ("stops.py", "M9.md", "panel.json.gz", "native.json.gz", "turns.json.gz"))
    panel = load(HERE/"panel.json.gz")["forecast"]
    n = load(HERE/"native.json.gz")
    cache = n["prices"]["16384"] | raw["missing"]
    roots = [r[2] for r in panel]
    target = np.array([n["roots"][h][0] for h in roots])
    choices, cp, depth, _ = (np.array([[t[j] for t in tape] for tape in raw["turns"]])
                             for j in range(4))
    prices = np.zeros(cp.shape)
    for i, row in enumerate(choices):
        if len(set(row)) > 1:
            prices[i] = [100*cache[roots[i]+" "+m][1] for m in row]
    external = []
    for k in ("sf", "pat"):
        teacher = load(HERE/(k+".json.gz"))["roots"]
        external.append(prob([teacher[h][0] for h in roots], 400))
    a = {"hit": 100.*(choices == target[:, None]), "native": prices, "depth": depth,
         "lossN": -huber(prob(cp)-prob([n["roots"][h][1] for h in roots])[:, None]),
         "lossE": -huber(prob(cp)-np.mean(external, axis=0)[:, None])}
    r = load(HERE/"short.json.gz")
    legs = [np.array([50*(p[0][0]-p[1][0]) for left, right, _, _, p in r["matches"]
                      if (left, right) == (k, "X")]) for k in ("half", "more")]
    assert list(map(len, legs)) == [48, 48]
    m = (legs[1].mean()-legs[0].mean())/32
    se = np.sqrt(sum(v.var(ddof=1)/len(v) for v in legs))/32
    return dict(pins={k: digest(HERE/(k+".json.gz")) for k in ("sf", "pat", "short", "stops")},
                games=interval(m, se), fixed_changes=int((choices[:, 17] != choices[:, 16]).sum()),
                endpoint_changes=int((choices[:, -1] != choices[:, 0]).sum()),
                missing=len(raw["missing"]), methods={k: compare(v) for k, v in a.items()})


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        import json
        stats = report()
        print(json.dumps(stats, indent=2))
        path = HERE/"stops.json"
        if path.exists():
            assert load(path) == stats
        else:
            path.write_text(json.dumps(stats, indent=2, allow_nan=False)+"\n")
    else:
        collect(Path(sys.argv[1]))
