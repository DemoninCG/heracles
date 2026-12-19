"""M8 portable reduction (Python + NumPy). No fitting to the new outcomes."""
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

from freeze import HERE, all_metrics, digest, load, measure, read

BASELINES = ("film.recent", "cold.blend", "warm.16384", "warm.agree",
             "warm.equal16384", "cold.16384", "cold.agree")


def rounds(v):
    return np.round(v, 5).tolist()


def ledger(stage, f):
    path = HERE/(stage+".json.gz")
    r = load(path)
    assert r["pins"]["forecast.json.gz"] == digest(HERE/"forecast.json.gz")
    assert r["stage"] == stage and r["builds"] == load(HERE/"turns.json.gz")["builds"]
    assert r["count"] == (2048 if stage == "short" else 98304)
    seen, ends = set(), Counter()
    turns, work = 0, 0
    games = iter(r["matches"])
    y, penalty = {}, {}
    raw = {}
    for a, b, n in f[stage]:
        margins, caps, points = [], [], []
        for _ in range(n):
            u, v, i, moves, pair = next(games)
            assert (u, v) == (a, b) and i not in seen and len(moves) == 10 and len(pair) == 2
            seen.add(i)
            margins.append(50*(pair[0][0]-pair[1][0]))
            caps.append(25*sum(g[1] == "CAP" for g in pair))
            points.extend((pair[0][0], 1-pair[1][0]))
            for w, reason, trace in pair:
                ends[reason] += 1
                turns += len(trace)
                work += sum(t[3] for t in trace)
        assert (a, b) not in y and sum(margins) == 50*(sum(points)-n)
        y[a, b] = np.array(margins)
        penalty[a, b] = np.array(caps)
        raw[a+" v "+b] = dict(pp=interval(y[a, b][None, :], np.ones(1)),
                              wdl=[points.count(x) for x in (1, .5, 0)],
                              points=sum(points), pairs=n)
    assert next(games, None) is None
    meta = dict(hash=digest(path), ends=dict(ends), turns=turns, work=work, pairs=len(seen),
                seconds=r["seconds"], total=r["total"], prep=r["preparation"],
                replayed=r["replayed"], parity=r["parity"], results=raw)
    return y, penalty, seen, meta


def interval(samples, weights):
    """Dot product of weights with stratum means (independent openings)."""
    est = weights @ samples.mean(1)
    h = 1.96*np.sqrt(weights**2 @ samples.var(1, ddof=1)/samples.shape[1])
    return rounds(np.array([est, est-h, est+h]))


def strata(y, keys):
    return np.stack([y[k] for k in keys])


def combine(x, direct, q, test="pooled", caps=None, adjust=0):
    n = len(q)
    cf = np.column_stack((q, -q)).ravel()/(2*n)
    cd = q/n
    if test == "pooled":
        cf, cd = .75*cf, .25*cd
    elif test == "direct":
        cf *= 0
    elif test == "coin":
        cd *= 0
    elif test == "stay":
        cf += 1/(2*n)
        cd *= 0
    else:
        raise ValueError(test)
    val, var = 0., 0.
    for j, (z, coef) in enumerate(((x, cf), (direct, cd))):
        if adjust:
            z = z + adjust*np.sign(coef[:, None])*caps[j]
        val += coef@z.mean(1)
        var += coef**2 @ z.var(1, ddof=1)/z.shape[1]
    h = 1.96*np.sqrt(var)
    return rounds(np.array([val, val-h, val+h]))


def correlation(x, y):
    return round(float(np.corrcoef(x, y)[0, 1]), 5) if np.ptp(x) and np.ptp(y) else None


def repeat(gap, se, split):
    """Scale-free characterization of dispersion, without game outcomes."""
    signal = gap@gap
    noise = se@se
    return dict(half_same=int((split[0]*split[1] > 0).sum()),
                resolve=int((abs(gap) > 1.96*se).sum()),
                reliability=round(1-noise/signal, 5) if signal else None)


def subsamples(count):
    rng = np.random.default_rng(321948)
    for n in (40, 80, 160, 320):
        yield n, np.array([rng.choice(count, n, replace=False) for _ in range(512)])


def sampling(raw, names, responses):
    # Keep all methods paired on the same subsets. Recompute the conditional
    # means themselves for equal-rate scores, not their linear approximations.
    players = [k+s for k in names for s in "+-"]
    draws = list(subsamples(640))
    halves = np.arange(640).reshape(2, 320)
    for key, v in raw.items():
        mode, method = key.split(".")
        a, b = v, None
        if method.startswith("equal"):
            a = raw[mode+"."+method[5:]]
            b = raw[mode+".agree"]
        scores = np.stack([a[k] for k in players])
        rates = -np.stack([b[k] for k in players]) if b else None

        def gaps(ix):
            z = scores[:, ix].mean(2)
            if rates is not None:
                r = rates[:, ix].mean(2)
                z = np.divide(z, r, out=np.zeros_like(z), where=r > 0)
            return (z[::2]-z[1::2]).T
        curve = {}
        for n, ix in draws:
            picks = np.sign(gaps(ix))
            expected = picks.mean(0)
            curve[str(n)] = dict(pp=round(float(expected@responses/len(names)), 5),
                                 agreement=round(float(np.mean(expected**2)), 5))
        yield key, gaps(halves), curve


def analyze(deep):
    f = load(HERE/"forecast.json.gz")
    assert all(digest(HERE/k) == v for k, v in f["pins"].items())
    d = read()
    recomputed = measure(d)
    assert recomputed.keys() == f["methods"].keys()
    for label, rule in f["methods"].items():
        for field in ("gap", "se", "z"):
            np.testing.assert_allclose(rule[field], recomputed[label][field], atol=1e-9)
        for k, value in rule["values"].items():
            np.testing.assert_allclose(value, recomputed[label]["values"][k], atol=1e-9)
    y, caps, seen, meta = ledger("short", f)
    assert not seen.intersection(r[0] for r in d["panel"]["forecast"]+d["panel"]["fit"])
    result = dict(forecast=digest(HERE/"forecast.json.gz"), script=digest(Path(__file__)),
                  short=meta, names=f["names"])
    if deep:
        z, fee, check, result["deep"] = ledger("deep", f)
        assert not check.intersection(seen) and len(check) == 64
    names = f["names"]
    n = len(names)
    ref = [(k+s, "X") for k in names for s in "+-"]
    duels = [(k+"+", k+"-") for k in names]
    x, direct = strata(y, ref), strata(y, duels)
    limits = (strata(caps, ref), strata(caps, duels))
    coin = (x.mean(1)[::2]-x.mean(1)[1::2])/2
    pooled = .75*coin+.25*direct.mean(1)
    noise = .75**2*x.var(1, ddof=1).reshape(n, 2).sum(1)/(4*x.shape[1])
    noise += .25**2*direct.var(1, ddof=1)/direct.shape[1]
    result["scope"] = dict(center=interval(x, np.ones(2*n)/(2*n)), coin=rounds(coin),
                           direct=rounds(direct.mean(1)), pooled=rounds(pooled),
                           se=rounds(np.sqrt(noise)), rms2=float(np.mean(pooled**2)),
                           noise2=float(noise.mean()), signal2=float(np.mean(pooled**2-noise)))
    baselines = {k: np.sign(f["methods"][k]["gap"]) for k in BASELINES}
    methods = {}
    for label, split, curve in sampling(all_metrics(d), names, pooled):
        rule = f["methods"][label]
        gap, se = np.array(rule["gap"]), np.array(rule["se"])
        q = np.sign(gap)
        ci = combine(x, direct, q)
        assert abs(ci[0]-q@pooled/n) < .00001
        unfavorable = combine(x, direct, q, caps=limits, adjust=-1)
        favorable = combine(x, direct, q, caps=limits, adjust=1)
        row = dict(pick="".join("+" if i > 0 else "-" if i < 0 else "." for i in q),
                   pooled=ci, adverse=unfavorable, favorable=favorable,
                   direct=combine(x, direct, q, "direct"), coin=combine(x, direct, q, "coin"),
                   stay=combine(x, direct, q, "stay"),
                   difference={k: combine(x, direct, q-v) for k, v in baselines.items()},
                   r=correlation(np.array([rule["values"][a] for a, b in ref]), x.mean(1)),
                   repeat=repeat(gap, se, split), curve=curve,
                   linear=combine(x, direct, gap/np.sqrt(np.mean(gap**2))) if gap@gap else None)
        if deep:
            high = strata(z, duels)
            row["deep"] = interval(high, q/n)
            row["deep_adverse"] = interval(high-strata(fee, duels)*q[:, None], q/n)
            row["deep_linear"] = (interval(high, gap/(n*np.sqrt(np.mean(gap**2))))
                                  if gap@gap else None)
        if label in ("film.recent", "cold.blend"):
            row["verdict"] = ("pass" if min(ci[1], unfavorable[1]) > 0 else
                              "drop" if max(ci[2], favorable[2]) < 0 else "unresolved")
        methods[label] = row
    result["methods"] = methods
    return result


if __name__ == "__main__":
    full = sys.argv[1:] != ["short"]
    result = analyze(full)
    for k in BASELINES:
        r = result["methods"][k]
        print(k, r["pick"], r["pooled"], r["r"], r.get("deep"))
    if full:
        out = HERE/"results.json"
        if out.exists():
            assert load(out) == result
            print("Reproduced", digest(out))
        else:
            with out.open("x") as stream:
                json.dump(result, stream, allow_nan=False, indent=2)
                stream.write("\n")
