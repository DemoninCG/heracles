"""Compare price and retention rules against real fork sizes on a fixed objective."""
from collections import Counter
from itertools import product
import sys
import time

import grid
from grid import KEYS, MAKE, SEE, WORK, c, load


def prices(train, pred, records):
    """Keep the calibration rows in the menu, not in the held-out error counts."""
    actual = {k+"00": v["total"] for k, v in train["callers"].items()}
    errors, fields = {}, {}
    assert set(actual).isdisjoint(records) and set(actual) | set(records) == set(c.ALL)
    for key, row in records.items():
        actual[key] = row["parts"]["total"]
    for f in ("local", "sum", "aligned"):
        deltas = [actual[k]-pred["cells"][k][f] for k in records]
        errors[f] = dict(min=min(deltas), max=max(deltas), matches=deltas.count(0),
                         false_fit=sum(max(v, 0) for v in deltas),
                         false_reject=sum(max(-v, 0) for v in deltas))
    for name in ("code", "data", "reloc"):
        wrong = {k: r["parts"][name]-pred["cells"][k][name] for k, r in records.items()
                 if pred["cells"][k][name] != r["parts"][name]}
        fields[name] = dict(misses=len(wrong), errors=dict(Counter(map(str, wrong.values()))),
                            example=min(wrong, default=None))
    return actual, dict(held_out=errors, components=fields)


def axes(train):
    choices = []
    for pos, letters in enumerate(("01234567", "01234567", MAKE, SEE)):
        options = {}
        for k in letters:
            name = k+"0" if not pos % 2 else "0"+k
            data = train["callers" if pos < 2 else "kernels"]
            row = data[name]
            options[k] = dict(size=row["total"], text=row["text"]-data["00"]["text"],
                              rel=row["reloc"]-data["00"]["reloc"],
                              cost=row["clocks" if pos < 2 else "ticks"])
        choices.append(options)
    return choices


def keep(choices, q):
    def dominates(a, b):
        return ((not q or (a["text"]-b["text"]) % q == 0)
                and a["cost"] <= b["cost"] and a["size"] <= b["size"]
                and (a["cost"], a["size"]) != (b["cost"], b["size"]))
    return ["".join(k for k, b in axis.items() if not any(dominates(a, b) for a in axis.values()))
            for axis in choices]


def retained(axes, fixed=None):
    if fixed is not None:
        axes = [*fixed, *axes[2:]]
    return ["".join(t) for t in product(*axes)]


def sweep(keys, cost, size, lo, hi):
    """Each change is the first feasible cap of a strictly cheaper choice."""
    best, step = None, {}
    for k in sorted(keys, key=lambda k: (size[k], cost[k], k)):
        assert lo <= size[k] <= hi
        if best is None or cost[k] < cost[best]:
            best = step[size[k]] = k
    return step


def contrast(keys, costs, predicted, actual, lo, hi, target):
    events = sweep(keys, costs, predicted, lo, hi)
    counts, worst = Counter(), 0
    first = None
    best = chosen = None
    # At an optimum/nomination breakpoint compare once until the next
    # event; the nomination can itself become feasible inside this interval.
    cuts = sorted({lo, hi+1, *events, *target, *(actual[k] for k in events.values())})
    for left, right in zip(cuts, cuts[1:]):
        chosen = events.get(left, chosen)
        best = target.get(left, best)
        if not chosen:
            status = "missed" if best else "empty"
        elif actual[chosen] > left:
            status = "infeasible"
        elif chosen == best:
            status = "same"
        else:
            assert best and costs[chosen] >= costs[best]
            diff = costs[chosen]-costs[best]
            worst = max(worst, diff)
            status = "lost" if diff else "tie"
        counts[status] += right-left
        if first is None and status in ("missed", "lost", "infeasible"):
            first = dict(cap=left, expected=best, selected=chosen, status=status)
    assert sum(counts.values()) == hi-lo+1
    return counts, worst, first


def experiment(train, pred, records, extra=None):
    actual, accuracy = prices(train, pred, records)
    q = pred["layout"]["q"]
    options = axes(train)
    menus = dict(eager=keep(options, 0), residue=keep(options, q), **(extra or {}))
    fields = {f: {k: item[f] for k, item in pred["cells"].items()}
              for f in ("local", "sum", "aligned")}
    costs = {k: item["cost"] for k, item in pred["cells"].items()}
    lower = min(min(table.values()) for table in [actual, *fields.values()])
    upper = max(max(table.values()) for table in [actual, *fields.values()])
    def select(contexts):
        out = {}
        for ctx in contexts:
            cells = c.ALL if ctx is None else [ctx+s for s in c.PAIRS]
            optimal = sweep(cells, costs, actual, lower, upper)
            candidates = {k: (cells, v) for k, v in fields.items()}
            candidates.update({k: (retained(v, ctx), actual) for k, v in menus.items()})
            for name, (keys, sizes) in candidates.items():
                hits, worst, first = contrast(keys, costs, sizes, actual, lower, upper, optimal)
                item = out.setdefault(name, dict(menu=len(keys), counts=Counter(), max_loss=0, first=None))
                assert item["menu"] == len(keys)
                item["counts"].update(hits)
                item["max_loss"] = max(item["max_loss"], worst)
                if first and not item["first"]:
                    item["first"] = first
        return out
    return dict(accuracy=accuracy, axes=menus, low=lower, high=upper, denominator=pred["denominator"],
                joint=select([None]), fixed=select(KEYS),
                frontier={str(cap): k for cap, k in sweep(c.ALL, costs, actual, lower, upper).items()})


def describe(result):
    print(result["accuracy"], result["axes"], result["low"], result["high"], result["frontier"])
    for field in ("joint", "fixed"):
        for k, v in result[field].items():
            print(field, k, v["menu"], dict(v["counts"]), round(v["max_loss"]/result["denominator"], 3),
                  v["first"] or "")


if __name__ == "__main__":
    grid.o.guarded()
    assert not sys.argv[1:]
    train, pred = grid.predictions(WORK)
    rows = load(WORK/"cells.json")["rows"]
    t0 = time.process_time_ns()
    result = experiment(train, pred, rows)
    print("CPU ns", time.process_time_ns()-t0)
    describe(result)
