"""A small behavior-changing grammar across main search and quiescence."""
import gzip
from itertools import combinations, product

import numpy as np

from player import OUT, digest, edit, guarded, load, raw_channel, save

BASE = ("corrected", 32)
RAW = ("raw", 32)


def programs(leaves):
    yield from leaves
    raw, corrected = ([p for p in leaves if p[0] == s] for s in ("raw", "corrected"))
    for a, b in product(raw, corrected):
        yield ("and", a, b)
        yield ("or", a, b)
    for left, right in ((raw, corrected), (corrected, raw)):
        for low, high in combinations(left, 2):
            for b in right:
                yield ("or", high, ("and", low, b))


def compile_rule(p):
    if p[0] in ("raw", "corrected"):
        src = "-raw_parent[ply-1]" if p[0] == "raw" else "score"
        return f"{src} >= beta + {p[1]}"
    op = {"and": "&&", "or": "||"}[p[0]]
    return f"({compile_rule(p[1])} {op} {compile_rule(p[2])})"


def install(src, p):
    expr = compile_rule(p)
    if "raw_parent" in expr:
        raw_channel(src)
    edit(src/"engine/quiet.h", "if (score >= beta + Q_MARGIN) return beta;",
         f"if ({expr}) return beta;")


def observations(p, bins):
    """A boolean truth table is also a composable implementation signature."""
    op = p[0]
    if op in ("raw", "corrected"):
        return bins[op] > p[1]//4
    a, b = (observations(x, bins) for x in p[1:])
    return (a & b) if op == "and" else (a | b)


def cost(v):
    return int(v[1])+9*int(v[2])


def metrics(v):
    return dict(skips=int(v[0]), wrong=int(v[1]), severe=int(v[2]), loss=cost(v))


def choose(rows):
    assert rows.shape == (64, 26, 26, 3)
    fit = rows[:32].sum(axis=0, dtype=np.int64)
    check = rows[32:].sum(axis=0, dtype=np.int64)
    raw, corr = np.indices((26, 26))
    bins = dict(raw=raw, corrected=corr)

    def count(p, table=fit):
        return table[observations(p, bins)].sum(axis=0)

    floor = count(BASE)[0]
    leaves = [(s, v) for s in ("raw", "corrected") for v in range(0, 97, 4)]
    values = {p: count(p) for p in leaves}
    # This is deliberately heuristic. Complementary errors may be lost.
    def dominates(a, b):
        return a[0] >= b[0] and cost(a) <= cost(b) and (a[0] > b[0] or cost(a) < cost(b))

    frontier = [p for p, v in values.items() if not any(dominates(u, v) for u in values.values())]

    def search(menu):
        best = winner = None
        for n, p in enumerate(programs(menu), 1):
            v = count(p)
            key = cost(v), compile_rule(p).count(">="), -int(v[0])
            if v[0] >= floor and (best is None or key < best):
                best, winner = key, p
        return winner, n

    winner, total = search(leaves)
    local, retained = search(frontier)
    assert winner and local
    # All choices above are frozen before consulting check.
    controls = dict(current=BASE, raw32=RAW, local=local, full=winner)
    for channel in ("raw", "corrected"):
        controls[channel] = search([p for p in leaves if p[0] == channel])[0]
    scores = {k: dict(rule=p, c=compile_rule(p), fit=metrics(count(p)), check=metrics(count(p, check)))
              for k, p in controls.items() if p is not None}
    a, b = (scores[k]["check"] for k in ("full", "current"))
    return dict(programs=total, local_programs=retained, leaves=len(leaves),
                local_leaves=len(frontier), fit=int(fit[..., 0].sum()), check=int(check[..., 0].sum()),
                rules=scores, passes=a["loss"]*10 <= b["loss"]*9 and a["skips"]*100 >= b["skips"]*98)


def fit(folder):
    counts = folder/"visits.gz"
    obs = load(folder/"observer.json")
    assert obs["counts"] == digest(counts)
    rows = np.frombuffer(gzip.decompress(counts.read_bytes()), dtype="<u4").reshape(64, 26, 26, 3)
    assert int(rows[..., 0].sum()) == obs["visits"]
    assert (rows[..., 0] >= rows[..., 1]).all() and (rows[..., 1] >= rows[..., 2]).all()
    return dict(counts=obs["counts"], **choose(rows))


if __name__ == "__main__":
    guarded()
    result = fit(OUT)
    save(OUT/"policy.json", result)
    print(result)
