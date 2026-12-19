"""Secondary diagnostics. Conditions on the panel, trained directions and short games."""
from collections import Counter
import json
import math
from pathlib import Path

import numpy as np

from reduce import BASELINES, HERE, digest, interval, load, rounds


def preference(scores, n):
    """Expected sign from a uniform sample of n reversed pairs, without replacement."""
    ways = Counter({(0, 0): 1})
    for unit, count in Counter(scores).items():
        keep = Counter()
        for (size, total), multiplicity in ways.items():
            for draw in range(0, min(n-size, count)+1):
                keep[size+draw, total+draw*unit] += multiplicity*math.comb(count, draw)
        ways = keep
    num = sum(v*((m > 0)-(m < 0)) for (size, m), v in ways.items() if size == n)
    den = sum(v for (size, m), v in ways.items() if size == n)
    assert den == math.comb(len(scores), n)
    return num/den


def multiple(q, margin, error):
    weights = np.unique(np.stack(list(q.values())), axis=0)
    coef = weights*error
    norm = np.linalg.norm(coef, axis=1)
    active = norm > 0
    standard = (coef[active].T/norm[active]).T
    z = margin/error
    observed = np.max(abs(standard@z))
    rng = np.random.default_rng(321950)
    maxima = []
    for _ in range(100):
        maxima.extend(np.max(abs(rng.normal(size=(1000, len(z)))@standard.T), axis=1))
    maximum = np.array(maxima)
    # Upper tail of a chi-square with eight df, via integer gamma shape.
    x = float(z@z)/2
    assert len(z) == 8
    return dict(distinct=len(weights), max_z=float(observed),
                critical95=float(np.quantile(maximum, .95)),
                max_p=float((1+np.sum(maximum >= observed))/(1+len(maximum))),
                chi_squared=2*x, omnibus_p=math.exp(-x)*sum(x**i/math.factorial(i) for i in range(4)))


def compare():
    files = ("short.json.gz", "deep.json.gz", "results.json", "forecast.json.gz",
             "competition.md", "competition.py")
    pins = {file: digest(HERE/file) for file in files}
    result = load(HERE/"results.json")
    f = load(HERE/"forecast.json.gz")
    names = f["names"]
    q = {k: np.sign(rule["gap"]) for k, rule in f["methods"].items()}
    mean = np.array(result["scope"]["pooled"])
    se = np.array(result["scope"]["se"])
    out = dict(pins=pins, multiple=multiple(q, mean, se))
    n = len(names)
    raw = {}
    for stage in ("short", "deep"):
        assert result[stage]["hash"] == pins[stage+".json.gz"]
        raw[stage] = {k: [] for k in names}
        counts = 0
        for a, b, _, _, pair in load(HERE/(stage+".json.gz"))["matches"]:
            if b == "X":
                continue
            assert a[:-1] == b[:-1] and a[-1]+b[-1] == "+-"
            raw[stage][a[:-1]].append(int(2*(pair[0][0]-pair[1][0])))
            counts += sum(t[3] for g in pair for t in g[2])
        if stage == "short":
            seconds = result[stage]["seconds"]/result[stage]["work"]*counts
    high = 25*np.array(list(raw["deep"].values()))
    assert high.shape == (8, 8)
    curves = {}
    controls = {k: q[k] for k in BASELINES}
    controls.update(all_short=np.sign(mean), negative=-np.ones(n))
    for size in (1, 2, 4, 8, 16, 32):
        v = np.array([preference(raw["short"][k], size) for k in names])
        curves[str(size)] = dict(seconds=seconds*size/32, picks=v.tolist(),
                                 transfer=interval(high, v/n),
                                 differences={k: interval(high, (w-v)/n) for k, w in controls.items()})
    np.testing.assert_array_equal(v, np.sign(result["scope"]["direct"]))
    out["direct"] = curves
    out["all_short"] = interval(high, controls["all_short"]/n)
    out["negative"] = dict(short=float(-mean.mean()), deep=interval(high, controls["negative"]/n))
    out["omit"] = {k: rounds((q[k]@mean-q[k]*mean)/(n-1))
                   for k in ("film.recent", "cold.blend")}
    return out


if __name__ == "__main__":
    stats = compare()
    path = HERE/"competition.json"
    if path.exists():
        assert stats == load(path)
    else:
        path.write_text(json.dumps(stats, allow_nan=False, indent=2)+"\n")
    print(stats["multiple"], stats["all_short"], stats["negative"])
    for k, v in stats["direct"].items():
        print(k, round(v["seconds"], 2), v["transfer"])
