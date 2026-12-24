"""Replayable price and space tests, with a separate group-partition oracle."""
from itertools import combinations
import sys

from library import HERE, OUT, PLAYER, WIDE, catalog, guarded, key, load, problem, reduce, save, tag
from solve import partition, solve


def prices(r):
    return [v[:2] for v in r["front"]]


def project(menu, ids):
    return reduce([(k, b, [v[i] for i in ids]) for k, b, v in menu])[0]


def sample(menu, ids):
    subset = project(menu, ids)
    truth = partition(subset)
    actual = solve(subset)
    assert prices(actual) == truth["front"]
    return dict(ids=ids, options=len(subset), partition=truth["cpu_ns"], sweep=actual["cpu_ns"],
                front=truth["front"])


def costs(record):
    menu = record["menu"]
    n = record["count"]
    # Deterministic, even spread, no preference for cheap or hot sites.
    samples = [sample(menu, [j*n//m for j in range(m)]) for m in (2, 4, 6, 8, 10)]
    checks = 0
    for i, j in combinations(range(n), 2):
        # Check all one- and two-installation decisions directly.
        two = project(menu, (i, j))
        cap = {}
        for k, (_, b, (u, v)) in enumerate(two):
            cap[b] = min(cap.get(b, 1 << 62), u+v)
            for _, d, (x, y) in two[:k]:
                cap[b+d] = min(cap.get(b+d, 1 << 62), min(u, x)+min(v, y))
        truth = [[c, b] for b, c in sorted(cap.items()) if all(c < v for t, v in cap.items() if t < b)]
        assert truth == prices(solve(two))
        checks += 1
    return dict(samples=samples, pairs=checks)


def losses(exact, approx):
    def cost(r, size):
        return min(c for c, b in prices(r) if b <= size)

    lo, hi = prices(exact)[0][1], prices(exact)[-1][1]
    diffs = {}
    for size in range(lo, hi+1, 2):
        diff = cost(approx, size)-cost(exact, size)
        assert diff >= 0
        if diff:
            diffs[str(size)] = diff
    return dict(lo=lo, hi=hi, caps=1+(hi-lo)//2, missed=len(diffs), gaps=diffs)


def run(r, replay=None):
    trials = {}
    for name in ("suffix", "rank", "local", "naive"):
        if replay and replay["trials"][name]["status"] != "ok":
            trials[name] = replay["trials"][name]
            continue
        menu = [v for v in r["menu"] if name != "local" or v[0] in r["local"]]
        trial = solve(menu, method="naive" if name == "naive" else "suffix",
                      order="rank" if name == "rank" else "total", timed=not replay)
        trials[name] = trial
        print(name, trial["status"], trial["cpu_ns"]/1e9, trial["peak"], trial["keys"],
              trial["joins"], len(trial["front"] or []), flush=True)
    exact = trials["suffix"]
    for name in ("rank", "naive"):
        if trials[name]["status"] == "ok":
            assert prices(exact) == prices(trials[name])
    assert prices(exact)[-1][0] == r["minimum"]
    result = losses(exact, trials["local"])
    print("caps", result["lo"], result["hi"], "misses", result["missed"], "of", result["caps"],
          "max gap", max(result["gaps"].values(), default=0), flush=True)
    single = min(sum(v) for _, b, v in r["menu"])
    assert single == r["common"]
    return dict(trials=trials, **costs(r), local=result)


def stable(x):
    if type(x) is dict:
        return {k: stable(v) for k, v in x.items() if k not in ("partition", "cpu_ns", "sweep")}
    if type(x) is list:
        return [stable(v) for v in x]
    return x


def compare(root, replay):
    menu = catalog()
    for player in (PLAYER, WIDE):
        for extra in (False, True):
            name = tag(player, extra)
            path = root/(name+"-result.json")
            data = load(root/(name+".json"))
            # Hash handles JSON arrays vs tuples identically.
            assert key(stable(data)) == key(stable(problem(menu, player, extra)))
            print(name, "callers", data["count"], "orders", data["orders"], flush=True)
            old = load(path) if replay else None
            new = run(data, old)
            if replay:
                assert key(stable(old)) == key(stable(new))
            else:
                assert not path.exists()
                save(path, new)


if __name__ == "__main__":
    guarded()
    assert sys.argv[1:] in ([], ["replay"])
    compare(HERE/"evidence" if len(sys.argv) > 1 else OUT, len(sys.argv) > 1)
