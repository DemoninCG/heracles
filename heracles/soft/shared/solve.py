"""Exact body sharing with caller-dependent preference orders.

A state is used only if another body will be installed. Terminate on
each INSTALL before forgetting any price. For all nonempty suffixes a
prefix price <= min suffix can be paid immediately. A prefix price >=
max suffix can't affect any later decision. Keep only intermediate bids.
"""
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path
import sys
from time import process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"paths"))
from front import frontier

INF = 1 << 62
STOP = 20_000_000_000
CAP = 250_000


def compress(menu):
    """Callers with equal preference order choose a common argmin on any subset."""
    groups = defaultdict(list)
    for i, column in enumerate(zip(*(v for _, _, v in menu), strict=True)):
        groups[tuple(sorted(range(len(menu)), key=column.__getitem__))].append(i)
    return [(k, b, tuple(sum(v[i] for i in ids) for ids in groups.values())) for k, b, v in menu]


def order_menu(menu, order):
    def total(row):
        return sum(row[2]), row[1], row[0]
    if order == "total":
        return sorted(menu, key=total)
    # Approximate a common ranking by the sum of ordinal positions.
    assert order == "rank"
    ranks = defaultdict(int)
    for i in range(len(menu[0][2])):
        for j, row in enumerate(sorted(menu, key=lambda r: (r[2][i], r[0]))):
            ranks[row[0]] += j
    return sorted(menu, key=lambda r: (ranks[r[0]], total(r)))


def bounds(menu):
    n = len(menu[0][2])
    lo, hi = (INF,)*n, (0,)*n
    limits = []
    for _, _, costs in reversed(menu):
        limits.append((lo, hi))
        lo = tuple(map(min, lo, costs))
        hi = tuple(map(max, hi, costs))
    return limits[::-1]


def fold(v, lo, hi):
    paid, residual = 0, []
    for x, a, b in zip(v, lo, hi, strict=True):
        if x <= a:
            paid += x
            residual.append(0)  # settled; zero survives future minima
        else:
            residual.append(INF if x >= b else x)
    return tuple(residual), paid


def witness(front, ordered, menu):
    book = {k: (b, v) for k, b, v in menu}
    result = []
    for cost, size, bits in front:
        installed = [r[0] for i, r in enumerate(ordered) if bits >> i & 1]
        assert sum(book[k][0] for k in installed) == size
        best = [min(col) for col in zip(*(book[k][1] for k in installed), strict=True)]
        assert sum(best) == cost
        result.append([cost, size, installed])
    return result


def solve(menu, method="suffix", order="total", timed=True):
    start = process_time_ns()
    assert method in ("naive", "suffix")
    plain = method == "naive"
    ordered = order_menu(menu, order)
    rows = ordered if plain else compress(ordered)
    n = len(rows[0][2])
    waiting = {(INF,)*n: [(0, 0, 0)]}
    answers = []
    stats = dict(method=method, order=order, width=n, peak=1, keys=0, joins=0, layers=[])

    def finish(status):
        front = witness(answers, ordered, menu) if status == "ok" else None
        return dict(status=status, front=front, cpu_ns=process_time_ns()-start, **stats)

    for j, ((_, size, v), (lo, hi)) in enumerate(zip(rows, bounds(rows), strict=True)):
        bit = 1 << j
        todo = defaultdict(list)
        final = j+1 == len(rows)
        best = {}
        for i, (prefix, prices) in enumerate(waiting.items()):
            if not i % 512:
                if len(todo) >= CAP:
                    return finish("cap")
                if timed and process_time_ns()-start > STOP:
                    return finish("time")
            # Skipping and installing may merge, but price and pay only
            # the endpoints whose future is independent of the suffix.
            if not final:
                nxt, extra = (prefix, 0) if plain else fold(prefix, lo, hi)
                todo[nxt].extend((c+extra, b, p) for c, b, p in prices)
            current = tuple(map(min, prefix, v))
            if current == prefix:
                continue
            stats["joins"] += len(prices)
            cost = sum(current)
            for c, b, p in prices:
                candidate = c+cost, p | bit
                if candidate < best.get(b+size, (INF, 0)):
                    best[b+size] = candidate
            if not final:
                nxt, extra = (current, 0) if plain else fold(current, lo, hi)
                if any(nxt):
                    todo[nxt].extend((c+extra, b+size, p | bit) for c, b, p in prices)
        stats["layers"].append(len(waiting))
        stats["peak"] = max(stats["peak"], len(todo))
        stats["keys"] += len(waiting)
        answers = list(frontier(answers+[(c, b, p) for b, (c, p) in best.items()]))
        if len(todo) >= CAP:
            return finish("cap")
        waiting = {k: list(frontier(prices)) for k, prices in todo.items()}
    return finish("time" if timed and process_time_ns()-start > STOP else "ok")


def partition(menu):
    """Independent oracle. Split callers into groups, one body per group.

    Installing a duplicate is harmless in this relaxation: a partition
    merging all its uses costs less space. The reverse inequality holds
    by assigning each site to the cheapest body in an installation.
    """
    start = process_time_ns()
    n = len(menu[0][2])

    @lru_cache(None)
    def split(mask):
        if not mask:
            return [(0, 0, ())]
        ids = [i for i in range(n) if mask >> i & 1]
        results = list(frontier((sum(v[i] for i in ids), b, (k,)) for k, b, v in menu))
        for m in range(1, len(ids)):
            for side in combinations(ids[1:], m):
                left = sum(1 << i for i in side)
                results.extend((x+c, y+b, p+q) for x, y, p in split(left)
                               for c, b, q in split(mask ^ left))
        return list(frontier(results))

    result = split((1 << n)-1)
    assert all(len(p) == len(set(p)) for _, _, p in result)
    return dict(front=[list(t[:2]) for t in result], cpu_ns=process_time_ns()-start)
