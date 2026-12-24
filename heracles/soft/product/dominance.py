"""Worst-case byte substitution for nested alignments, tested on real P13 forks."""
from itertools import product
from math import prod
import sys
import time

import frontier as f
from frontier import KEYS, WORK, c, grid, load


def compare(a, b, q):
    return c.up(a["text"]-b["text"], q)+a["rel"]-b["rel"]


def prune(menu, q):
    """All entries must vary in the same open object (or be closed)."""
    def replaces(j, k):
        if menu[j]["cost"] > menu[k]["cost"]:
            return False
        gap = compare(menu[j], menu[k], q)
        return gap <= 0 and (menu[j]["cost"], gap, j) < (menu[k]["cost"], 0, k)
    return {k: v for k, v in menu.items() if not any(replaces(j, k) for j in menu if j != k)}


def check_bound(a, q):
    """Independent of signed division in the optimizer; include both extremes of d."""
    assert q % a == 0
    def pack(t, y):
        block = t + (-t) % a + y
        return block + (-block) % q
    for d in range(-2*q, 2*q+1):
        worst = max(pack(t+d, y)-pack(t, y) for t in range(q) for y in range(0, q, a))
        assert worst == c.up(d, q)
    return (4*q+1)*q*(q//a)


def sparse(train):
    """Remove all mixed prices before deriving layout, per-axis deltas and unit."""
    rows = {k: r for k, r in train["callers"].items() if "0" in k}
    assert len(rows) == 15
    options = f.axes(dict(train, callers=rows))
    layout = c.learn(rows)
    anchor = rows["00"]
    unit = rows["70"]["clocks"]+rows["07"]["clocks"]-anchor["clocks"]
    for axis, choices in enumerate(options):
        cost0 = choices["0"]["cost"]
        for item in choices.values():
            item["cost"] = (item["cost"]-cost0)*(train["panel"] if axis < 2 else unit)
    return dict(axes=options, layout=layout, origin=[anchor["text"], train["asm"]],
                base=dict(code=anchor["code"], rel=anchor["reloc"], cost=anchor["clocks"]*train["panel"]),
                denominator=unit)


def close(x, y, start, a):
    """Return a closed object with its inner alignment already charged once."""
    return {j+k: dict(text=c.up(start+u["text"]+v["text"], a)-c.up(start, a),
                      rel=u["rel"]+v["rel"], cost=u["cost"]+v["cost"])
            for j, u in x.items() for k, v in y.items()}


def finish(model, left, right):
    layout, base = model["layout"], model["base"]
    result = {}
    for j, u in left.items():
        for k, v in right.items():
            code = base["code"]+u["text"]+v["text"]
            gap = layout["residue"]-code-layout["low"]
            total = code+layout["low"]+gap % layout["q"]+base["rel"]+u["rel"]+v["rel"]+layout["fixed"]
            result[j+k] = (base["cost"]+u["cost"]+v["cost"], total)
    return result


def solve(model, frozen, level):
    menus = [{k: opt[k]} if k else opt for k, opt in zip(frozen, model["axes"], strict=True)]
    effort = dict(pairs=0, closed=0)
    def reduce(menu):
        effort["pairs"] += len(menu)*(len(menu)-1)//2
        return prune(menu, model["layout"]["q"])
    if level:
        menus = [reduce(axis) for axis in menus]
    groups = []
    for i, start in enumerate(model["origin"]):
        group = close(*menus[2*i:2*i+2], start, model["layout"]["a"])
        effort["closed"] += len(group)
        groups.append(reduce(group) if level == 2 else group)
    results = finish(model, *groups)
    effort["scored"] = len(results)
    return results, effort, [list(g) for g in groups]


def frontier(data):
    best = None
    out = {}
    for k in sorted(data, key=lambda k: (data[k][1], data[k][0], k)):
        cost, size = data[k]
        if best is None or best > cost:
            best = cost
            out[size] = k
    return out


def brute(data):
    """Check at every true price; between adjacent prices the optimum is constant."""
    out = {}
    last = None
    for cap in sorted({size for cost, size in data.values()}):
        win = min((cost, size, k) for k, (cost, size) in data.items() if size <= cap)[2]
        if win != last:
            out[cap] = last = win
    return out


def evaluate(train, pred, rows):
    start = time.process_time_ns()
    model = sparse(train)
    q, a = model["layout"]["q"], model["layout"]["a"]
    assert model["layout"] == pred["layout"] and model["denominator"] == pred["denominator"]
    axes = ["".join(prune(opt, q)) for opt in model["axes"]]
    print("Sparse model and leaf pruning ns", time.process_time_ns()-start, flush=True)
    actual, _ = f.prices(train, pred, rows)
    reference = {k: (row["cost"], actual[k]) for k, row in pred["cells"].items()}
    full = solve(model, [None]*4, 0)[0]
    assert set(reference) == set(full)
    errors = {k: [v, reference[k]] for k, v in full.items() if reference[k] != v}
    print("Reconstruction errors", len(errors), list(errors)[:4], flush=True)
    assert not errors
    counts = check_bound(a, q)
    outputs = f.experiment(train, pred, rows, dict(universal=axes))
    selected = {k: outputs[k]["universal"] for k in ("joint", "fixed")}
    sizes, detail = {}, {}
    for index in range(3):
        result, prices, groups = solve(model, [None]*4, index)
        detail[str(index)] = dict(work=prices, objects=groups if index else None)
        print("Join", index, prices, "group lengths", list(map(len, groups)), flush=True)
    # Generate the exact domains by independently distributing each product
    # to the 16 possible patterns of frozen/free dimensions.
    domains = {}
    for key, v in reference.items():
        for mask in range(16):
            ctx = tuple(k if mask & (1 << i) else None for i, k in enumerate(key))
            domains.setdefault(ctx, {})[key] = v
    assert len(domains) == prod(len(axis)+1 for axis in model["axes"])
    for ctx, domain in domains.items():
        expected = brute(domain)
        report = sizes.setdefault(str(ctx.count(None)), dict(tasks=0, all=0, single=0, nested=0, prices=0))
        report["tasks"] += 1
        report["all"] += len(domain)
        report["prices"] += len(expected)
        for i, name in enumerate(("single", "nested"), 1):
            reduced, _, _ = solve(model, ctx, i)
            assert frontier(reduced) == expected, (ctx, i)
            report[name] += len(reduced)
    print("Axis menus", axes, "bounds checked", counts, selected, flush=True)
    print("Any subset", sizes, flush=True)
    return dict(checks=counts, axes=axes, selection=selected, levels=detail, domains=sizes,
                calibrated=15+len(train["kernels"]), exact=len(reference))


if __name__ == "__main__":
    assert not sys.argv[1:]
    grid.o.guarded()
    evaluate(*grid.predictions(WORK), load(WORK/"cells.json")["rows"])
