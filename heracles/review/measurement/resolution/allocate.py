"""M11. Optimize measurement cost without changing the expected grade."""
import json
import random

import numpy as np

from meters import HERE, OLD, digest, load, prices


def assignments(policy, count, seed):
    """Draw once per family (reuse across all arms). S first, P last."""
    s, p, both = policy[:3]
    rng = random.Random(seed)
    for _ in range(count):
        u = rng.random()
        yield u < s, u < both or s <= u < s+p-both


def estimate(policy, use, native, sf=None, pat=None):
    s, p, _, a, b = policy
    z = (.5+.25*(a+b))*native
    if use[0]:
        z += .25*(sf-a*native)/s
    if use[1]:
        z += .25*(pat-b*native)/p
    return z


def moments(d, prices, names, section):
    histories = [r[2] for r in d["panel"]["forecast"][section]]
    records = d["turns"]["turns"]["cold"]
    seconds = d["turns"]["seconds"]["cold"]
    work, single, batch, differences = 0., 0, set(), []
    for k in names:
        left, right = k+"+", k+"-"
        work += (seconds[left]+seconds[right])*len(histories)/len(records[left])
        tasks = set()
        v = np.zeros((3, len(histories)//2))
        for i, (h, a, b) in enumerate(zip(histories, records[left][section],
                                         records[right][section], strict=True)):
            if a[0] != b[0]:
                x, y = h+" "+a[0], h+" "+b[0]
                tasks.update((x, y))
                for j, who in enumerate(("16384", "sf", "pat")):
                    v[j, i//2] += (prices[who][x]-prices[who][y])/2
        differences.append(v)
        single += len(tasks)
        batch.update(tasks)
    n, s, p = np.array(differences).transpose(1, 0, 2)
    goal = (2*n+s+p)/4
    rates = np.array([d["native"]["seconds"]["16384"],
                      d["sf"]["seconds"]["prices"], d["pat"]["seconds"]["prices"]])/len(prices["sf"])
    def timing(children, factor):
        cost = rates*children
        cost[0] += work
        return cost/factor
    costs = {"single": timing(single, len(names)), "batch": timing(len(batch), 1)}
    return n, s, p, goal, costs


def policies(train):
    n, sf, pat, *_ = train
    regression = [float((n*x).sum()/(n*n).sum()) for x in (sf, pat)]
    for i in range(2, 21):
        for j in range(2, 21):
            s, p = i/20, j/20
            for h in (max(0, i+j-20)/20, s*p, min(s, p)):
                for a, b in ((1., 1.), regression):
                    yield [s, p, h, a, b]


def evaluate(sample, policy, cost):
    n, sf, pat, goal, costs = sample
    s, p, h, a, b = policy
    # Average over orders in one family. V is across-family variation,
    # W is the extra, within-family, randomization variance.
    v = goal.var(1, ddof=1).mean()
    x, y = (sf-a*n)/4, (pat-b*n)/4
    w = np.mean(x*x*(1/s-1)+y*y*(1/p-1)+2*x*y*(h/(s*p)-1))
    c = costs[cost]
    time = c@np.array([1, s, p])
    return dict(policy=policy, seconds=float(time), fraction=float(time/c.sum()),
                full_se=float(np.sqrt(v/n.shape[1])), extra_se=float(np.sqrt(w/n.shape[1])),
                se=float(np.sqrt((v+w)/n.shape[1])), gain=float(c.sum()*v/(time*(v+w))))


def verify(sample, policy):
    n, sf, pat, goal, _ = sample
    s, p, h, *_ = policy
    # Exact enumeration, independently checking the inverse weights.
    weights = np.array([1-s-p+h, s-h, p-h, h])
    values = np.array([estimate(policy, use, n, sf, pat) for use in
                       ((False, False), (True, False), (False, True), (True, True))])
    np.testing.assert_allclose(np.einsum("i,ijk->jk", weights, values), goal, atol=1e-12)
    mse = np.einsum("i,ijk->jk", weights, (values-goal)**2).mean()
    np.testing.assert_allclose(mse, evaluate(sample, policy, "batch")["extra_se"]**2*n.shape[1],
                               atol=1e-12)


def run():
    src = ("turns", "panel", "native", "directions", "sf", "pat")
    d = {k: load(HERE/(k+".json.gz")) for k in src}
    book = load(HERE/"forecast.json.gz")
    assert all(digest(HERE/(k+".json.gz")) == book["pins"][k+".json.gz"] for k in src)
    cache = prices(d)
    old = sorted(k[:-1] for k in load(OLD/"menu.json.gz")["arms"] if k.endswith("+"))
    train = moments(d, cache, old, slice(0, 640))
    test = moments(d, cache, book["names"], slice(640, None))
    entire = moments(d, cache, book["names"], slice(None))
    result = {"pins": {k: digest(HERE/k) for k in ("M11.md", "allocate.py", "forecast.json.gz")}}
    for scope in ("single", "batch"):
        best = max(policies(train), key=lambda u: evaluate(train, u, scope)["gain"])
        strategies = {"full": [1., 1., 1., 1., 1.], "coin": [.5, .5, 0., 1., 1.],
                      "shared": [.5, .5, .5, 1., 1.], "independent": [.5, .5, .25, 1., 1.],
                      "fit": best}
        for policy in strategies.values():
            verify(test, policy)
        result[scope] = {key: {name: evaluate(sample, policy, scope)
                              for name, policy in strategies.items()} for key, sample in
                         (("train", train), ("test", test), ("full_panel", entire))}
    return result


if __name__ == "__main__":
    stats = run()
    for k in ("single", "batch"):
        for m, r in stats[k]["test"].items():
            print(k, m, r["policy"], round(r["gain"], 3), round(r["fraction"], 3))
    path = HERE/"allocate.json"
    if path.exists():
        assert load(path) == stats
    else:
        path.write_text(json.dumps(stats, allow_nan=False, indent=2)+"\n")
