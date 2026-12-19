"""Paired grading rules. No game outcome enters these calculations."""
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"validation"
FILES = ("panel", "directions", "turns", "native", "exam", "sf", "pat")
MODES = ("flash", "cold", "warm")


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data():
    ledgers = {k: load(HERE/(k+".json.gz")) for k in FILES}
    hashes = {k+".json.gz": digest(HERE/(k+".json.gz")) for k in FILES}
    for ledger in ledgers.values():
        for file, code in ledger["pins"].items():
            if file in hashes:
                assert code == hashes[file]
    return ledgers


def prob(cp, scale=628):
    return 100/(1+10**(-np.asarray(cp, float)/scale))


def huber(x, at=5):
    # Absolute cost in the tails, quadratic at the origin.
    return np.where(abs(x) <= at, x*x/(2*at), abs(x)-at/2)


def ballots(t):
    # A forced move has no iterations. Salvage can overrule the last one.
    return [t[0]]+[e[0] for e in t[4:]]


def prices(d):
    raw = d["native"]["prices"]
    p = {k: {h: 100*t[1] for h, t in rows.items()} for k, rows in raw.items()}
    for who in ("sf", "pat"):
        cache = d[who]["prices"]
        assert cache.keys() == p["16384"].keys()
        p[who] = {h: (100*t[1] if t[0] is None else float(prob(-t[0], 400)))
                  for h, t in cache.items()}
    p["wdl"] = {h: 100*t[1] for h, t in d["sf"]["prices"].items()}
    return p


def fixed_forks(d, p, roots, name):
    """All candidates price exactly the same children. Ties elsewhere are zero."""
    tests = d["exam"]["tests"]
    keep = np.array([h in tests for h in roots])
    pairs = [tests[h] for h in roots if h in tests]
    def gap(f):
        return np.array([f(a)-f(b) for a, b in pairs])
    def own(k):
        scored = d["exam"]["scores"][k]
        return gap(lambda key: prob(-scored[key][1]))
    out = {}
    score, x = own(name), own("X")
    targets = {"N": gap(p["16384"].get),
               "E": (gap(p["sf"].get)+gap(p["pat"].get))/2}
    for k, goal in targets.items():
        for label, v in (("rank", np.sign(goal)*(np.sign(score)-np.sign(x))),
                         ("gap", huber(x-goal)-huber(score-goal)),
                         ("push", np.clip(goal, -4, 4)*np.clip(score-x, -4, 4))):
            y = np.zeros(len(roots))
            y[keep] = v
            out["fork."+label+k] = y
    return out


def move_values(roots, turns, p):
    """Price only non-unanimous histories. Missing unanimous terms cancel."""
    out = {}
    keys = [[h+" "+m for m in ballots(t)] for h, t in zip(roots, turns, strict=True)]
    for who, cache in p.items():
        out[who] = np.array([cache.get(row[0], 0) for row in keys])
        if who in ("16384", "sf", "pat"):
            out["tape"+who] = np.array([sum(cache.get(m, 0) for m in row)/len(row)
                                         for row in keys])
    return out


def metrics(d):
    """Return [method][player] => paired per-opening values vs X, larger better."""
    rows = d["panel"]["forecast"]
    assert all(a[:2] == [b[0], 0] and b[1] == 1 for a, b in zip(rows[::2], rows[1::2]))
    roots = [r[2] for r in rows]
    native = d["native"]["roots"]
    p = prices(d)
    goal = {
        "N": prob([native[h][1] for h in roots]),
        "E": (prob([d["sf"]["roots"][h][0] for h in roots], 400)
              + prob([d["pat"]["roots"][h][0] for h in roots], 400))/2,
        "future": prob([r[4] if r[4] is not None else np.nan for r in rows]),
    }
    result = {}
    def store(k, player, arr):
        result.setdefault(k, {})[player] = arr.reshape(-1, 2).mean(1)
    records = d["turns"]["turns"]
    high = np.array([native[h][0] for h in roots])
    low = np.array([t[0] for t in records["flash"]["X"]])
    for name in records["cold"]:
        for k, v in fixed_forks(d, p, roots, name).items():
            store(k, name, v)
    for mode in MODES:
        x = records[mode]["X"]
        moves = np.array([t[0] for t in x])
        xc = prob([t[1] for t in x])
        base = move_values(roots, x, p)
        for name, turns in records[mode].items():
            submitted = np.array([t[0] for t in turns])
            a = move_values(roots, turns, p)
            v = {k: a[k]-base[k] for k in a}
            v["external"] = (v["sf"]+v["pat"])/2
            v["tapeE"] = (v["tapesf"]+v["tapepat"])/2
            v["blend"] = (v["16384"]+v["external"])/2
            v["tape"] = (v["tape16384"]+v["tapeE"])/2
            v["robust"] = np.clip(v["blend"], -3, 3)
            v["binary"] = np.sign(v["blend"])
            v["capN"] = np.clip(v["16384"], -3, 3)
            v["rise"] = v["16384"]-v["512"]
            v["agree"] = (submitted == moves)*1.-1
            v["hit"] = (submitted == high)*1.-(moves == high)
            v["escape"] = v["hit"]-((submitted == low)*1.-(moves == low))
            v["depth"] = np.array([a[2]-b[2] for a, b in zip(turns, x)])
            score = prob([t[1] for t in turns])
            for label, y in goal.items():
                v["loss"+label] = np.nan_to_num(huber(xc-y)-huber(score-y))
                v["squared"+label] = np.nan_to_num((xc-y)**2-(score-y)**2)
            for label, values in v.items():
                store(mode+"."+label, name, values)
    for values in result.values():
        assert np.all(values["X"] == 0)
    return result


def dev(metrics, names):
    """Descriptive discrimination on M4, for choosing what to take to M8."""
    from itertools import combinations
    games = load(OLD/"ranking.json")
    edited = sorted(games["played"])
    edges = list(combinations(edited, 2))
    target = np.array([games["played"][k]["vs_others"] for k in edited])
    returns = np.array([games["matchup_pp"][a+" v "+b] for a, b in edges])
    ans = {}
    for label, x in metrics.items():
        gaps = np.array([x[a]-x[b] for a, b in edges])
        m = np.array([x[k].mean() for k in edited])
        pay = np.sign(gaps.mean(1))@returns/len(edges)
        r = np.corrcoef(m, target)[0, 1] if np.ptp(m) else 0.
        halves = np.split(gaps, 2, axis=1)
        same = (halves[0].mean(1)*halves[1].mean(1) > 0).sum()
        easy = np.array([x[k+"+"]-x[k+"-"] for k in names])
        se = easy.std(1, ddof=1)/np.sqrt(easy.shape[1])
        z = np.divide(easy.mean(1), se, out=np.zeros(len(names)), where=se > 0)
        ans[label] = dict(pp=round(float(pay), 4), r=round(float(r), 4), same=int(same),
                          hard_rms_z=round(float(np.sqrt(np.mean(z*z))), 4))
    return ans


if __name__ == "__main__":
    ledgers = data()
    names = sorted(k[:-1] for k in ledgers["directions"]["arms"] if k.endswith("+"))
    for k, result in dev(metrics(ledgers), names).items():
        print(k, *result.values())
