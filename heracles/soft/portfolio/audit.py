"""Check P14 nominations by subset enumeration and price them on actual stock screens."""
from itertools import combinations
from pathlib import Path
import shutil
import sys
import tempfile

import portfolio as p
from portfolio import (BUDGETS, CONTEXTS, HERE, KEYS, NEW, OUT, PAIRS, PLAYER, bundle, digest,
                       grid, lab, load, o, read, seal_relink)
import seal_grid as installs
from seal_grid import hashes, player

LOCK = "a08312c1dc3ecad4aabff8590245babe5bee9ba63f3224968ba2e26b52af6d36"
RECORDS = HERE/"evidence"
HASH = "10710c86d529265ee527c466e181fe836606c6cb8951cedfd6495099e9fe5767"


def panels(root, records, collect):
    fresh = {}
    if collect:
        shutil.copyfile(OUT/"protocol.json", root/"protocol.json")
        for k in NEW:
            d = grid.GRID/k[2:]/k[:2]
            seal_relink.check_disk(d, records[k]["record"])
            fresh[k] = load(OUT/(k+".json"))
        o.save(root/"screens.json", fresh)
    assert digest(root/"protocol.json") == LOCK
    fresh = load(root/"screens.json")
    assert list(fresh) == NEW
    old = {ctx+"00": p.baseline(ctx) for ctx in CONTEXTS}
    old["77rv"] = read(player, PLAYER+"-checked")["panel"]
    data = {k: p.check(k, t, records, LOCK) for k, t in fresh.items()}
    for k, t in old.items():
        if k == "77rv":
            record = records[k]["record"]
        else:
            record = read(seal_relink, "report")["joined"]["rows"][k[:2]]
        assert record["application"] == t["build"]["application"]
        assert record["resource_bytes"] == t["build"]["bytes"]
        data[k] = t
    assert set(data) == set(KEYS)
    for k, t in data.items():
        assert t["ticks"] == sum(v["ticks"] for v in t["suites"].values())
        assert t["suites"] == {s: dict(v, ticks=t["suites"][s]["ticks"])
                              for s, v in old["7700"]["suites"].items()}
    return data


def brute(data, baseline, menu):
    """Enumerate all subsets, weighting each distinct price by its span of integer caps."""
    sizes = sorted({s for _, s in data.values()})
    steps = [(s, nxt-s) for s, nxt in zip(sizes, sizes[1:]+[sizes[-1]+1])]
    best = (data[baseline][0]*sum(n for _, n in steps), 0, ())
    results = {}
    for limit in BUDGETS:
        for chosen in combinations(sorted(set(menu)-{baseline}), limit):
            prices = [data[k] for k in (baseline, *chosen)]
            total = sum(n*min(t for t, size in prices if size <= cap) for cap, n in steps)
            order = tuple(sorted(chosen, key=lambda k: (data[k][1], k)))
            best = min(best, (total, limit, order))
        results[str(limit)] = dict(keys=list(best[2]), sum=best[0])
    return results


def compare(ctx, plan, proxy, actual):
    base = ctx+"00"
    lo, hi = actual[base][1], max(s for _, s in actual.values())
    assert all(actual[k][1] == proxy[k][1] for k in actual)
    caps = range(lo, hi+1)
    candidates = dict(plan["panels"])
    for name in ("all", "nested", "eager"):
        menu = actual if name == "all" else plan["eligible"][name]
        assert candidates[name] == brute(proxy, base, menu)
    candidates["oracle"] = brute(actual, base, actual)
    assert candidates["oracle"] == p.schedule(actual, base, actual)
    def choose(data, keys, cap):
        return min((data[k][0], data[k][1], k) for k in keys if data[k][1] <= cap)[2]
    truth = [choose(actual, actual, cap) for cap in caps]
    projected = [choose(proxy, proxy, cap) for cap in caps]
    optimum = sum(actual[k][0] for k in truth)
    room = len(caps)*actual[base][0]-optimum
    assert room > 0
    def score(keys):
        picks = [choose(actual, [base, *keys], cap) for cap in caps]
        loss = [actual[q][0]-actual[t][0] for q, t in zip(picks, truth, strict=True)]
        assert min(loss) >= 0
        return dict(keys=keys, regret=sum(loss), worst=max(loss), misses=sum(v > 0 for v in loss),
                    captured=round(100*(1-sum(loss)/room), 5))
    scores = {name: {n: score(v["keys"]) for n, v in plan.items()} for name, plan in candidates.items()}
    for n, v in candidates["oracle"].items():
        assert v["sum"]-optimum == scores["oracle"][n]["regret"]
        assert all(s[n]["regret"] >= v["sum"]-optimum for s in scores.values())
    def rank(data, j, k):
        return (*data[j], j) < (*data[k], k)
    changes = [[j, k] for j, k in combinations(sorted(actual), 2)
               if rank(actual, j, k) != rank(proxy, j, k)]
    missed = sum(a != b for a, b in zip(truth, projected, strict=True))
    front = {str(cap): k for i, (cap, k) in enumerate(zip(caps, truth, strict=True))
             if i == 0 or k != truth[i-1]}
    print(ctx, lo, hi, room, "front", front, "ranking changes", changes, "changed cap picks", missed)
    for name, rows in scores.items():
        print(name, [r["regret"] for r in rows.values()], "max", [r["worst"] for r in rows.values()],
              "miss", [r["misses"] for r in rows.values()])
    return dict(low=lo, high=hi, opportunity=room, frontier=front, scores=scores, changed_caps=missed,
                reversals=changes, retained={k: score(v) for k, v in plan["eligible"].items()})


def errors(data, forecast):
    """One residual after scaling the caller price and one after knowing that baseline."""
    unit = forecast["denominator"]
    parent = read(bundle.ports, PLAYER+"-three-panel")["panel"]["suites"]
    deltas = {}
    for choices, source in ((grid.MAKE, bundle.exits), (grid.SEE, bundle.virtual)):
        for k, tag in choices.items():
            v = read(source, PLAYER+"-"+tag+"-panel")["panel"]["suites"] if tag else parent
            deltas[k] = {s: v[s]["ticks"]-parent[s]["ticks"] for s in parent}
    rows = {}
    for k, p0 in data.items():
        baseline = data[k[:2]+"00"]
        residuals = {s: v["ticks"]-baseline["suites"][s]["ticks"]-deltas[k[2]][s]-deltas[k[3]][s]
                     for s, v in p0["suites"].items()}
        raw = p0["ticks"]*unit-forecast["cells"][k]["cost"]
        assert sum(residuals.values())*unit == raw-baseline["ticks"]*unit+forecast["cells"][k[:2]+"00"]["cost"]
        interaction = p0["ticks"]+baseline["ticks"]-data[k[:3]+"0"]["ticks"]-data[k[:2]+"0"+k[3]]["ticks"]
        rows[k] = dict(ticks=p0["ticks"], scaled_numerator=raw, anchored=sum(residuals.values()),
                       subsets=residuals, interaction=interaction)
    stats = {}
    for field in ("scaled_numerator", "anchored", "interaction"):
        values = [rows[k][field] for k in NEW]
        div = unit if field == "scaled_numerator" else 1
        stats[field] = dict(low=round(min(values)/div, 5), high=round(max(values)/div, 5),
                            mae=round(sum(map(abs, values))/len(values)/div, 5))
    print("Errors on 27 new cells", stats, flush=True)
    return dict(denominator=unit, rows=rows, new=stats)


def evaluate(root, collect=False):
    assert digest(installs.RECORDS/"hashes.json") == installs.HASH
    assert hashes(installs.RECORDS) == load(installs.RECORDS/"hashes.json")
    train, forecast = grid.predictions(installs.RECORDS)
    records = installs.raw(installs.RECORDS)["rows"]
    data = panels(root, records, collect)
    lock = load(root/"protocol.json")
    assert p.protocol(train, forecast, records, digest(installs.RECORDS/"grid-lock.json")) == lock
    results = {}
    for ctx in CONTEXTS:
        proxy, actual = {}, {}
        for tag in PAIRS:
            key = ctx+tag
            pred = forecast["cells"][key]
            size = records[key]["parts"]["total"] if tag != "00" else train["callers"][ctx]["total"]
            proxy[key] = (pred["cost"], pred["aligned"])
            actual[key] = (data[key]["ticks"], size)
        results[ctx] = compare(ctx, lock["plans"][ctx], proxy, actual)
    wall = sum(data[k]["wall"] for k in NEW)
    print("New panel wall seconds", round(wall, 2), flush=True)
    return dict(protocol=LOCK, grid=installs.HASH, player=player.HASH, results=results,
                errors=errors(data, forecast), seconds=wall)


if __name__ == "__main__":
    o.guarded()
    if sys.argv[1:] == ["freeze"]:
        assert not RECORDS.exists()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            o.save(root/"report.json", evaluate(root, True))
            o.save(root/"hashes.json", hashes(root))
            root.rename(RECORDS)
            print("Portfolio manifest", digest(RECORDS/"hashes.json"))
    else:
        assert not sys.argv[1:]
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        assert evaluate(RECORDS) == load(RECORDS/"report.json")
