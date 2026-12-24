"""Exact terminal sharing by ordering bodies, not partitioning edges."""
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
from time import process_time_ns

import cover
from forks import prices
from front import frontier


def reduce_menu(menu, bits):
    """A cheaper, smaller body covering MORE edges can always replace us."""
    classes = defaultdict(list)
    for mask, r in menu:
        if mask & bits:
            classes[mask & bits].append(r)
    opts = [(m, c, b, p) for m, rows in classes.items() for c, b, p in frontier(rows)]
    return [r for r in opts if not any(m != r[0] and m & r[0] == r[0] and c <= r[1] and b <= r[2]
                                        for m, c, b, p in opts)]


def solve(menu, ids, weights, timed=True):
    assert len(set(ids)) == len(ids) == len(weights) and min(weights) > 0
    start = process_time_ns()
    root = sum(1 << i for i in ids)
    candidates = reduce_menu(menu, root)
    tally = dict(options=len(candidates), states=0, arcs=0, joins=0, max_front=0)
    traffic = {1 << i: w for i, w in zip(ids, weights)}

    @lru_cache(None)
    def count(mask):
        return 0 if not mask else traffic[mask & -mask]+count(mask & (mask-1))

    @lru_cache(None)
    def best(left):
        if not left:
            return [(0, 0, ())]
        tally["states"] += 1
        if tally["states"] > 250000 or (timed and process_time_ns()-start > 20_000_000_000):
            raise TimeoutError
        choices = []
        for mask, c, n, p in candidates:
            group = mask & left
            if not group:
                continue
            tail = best(left ^ group)
            tally["arcs"] += 1
            tally["joins"] += len(tail)
            cost = c*count(group)
            choices.extend((cost+x, n+y, ((group, p),)+q) for x, y, q in tail)
        rows = list(frontier(choices))
        tally["max_front"] = max(tally["max_front"], len(rows))
        return rows

    try:
        answers = best(root)
    except TimeoutError:
        answers = None
    best.cache_clear()
    if answers:
        by_code = {p: (m, c, n) for m, (c, n, p) in menu}
        for clocks, size, code in answers:
            seen = total = space = 0
            for group, p in code:
                mask, c, n = by_code[p]
                assert group == mask & root & ~seen and group
                seen |= group
                total += c*count(group)
                space += n
            # Reassign edges independently to their fastest installed body.
            assert total == sum(w*min(by_code[p][1] for _, p in code if by_code[p][0] >> i & 1)
                                for i, w in zip(ids, weights))
            assert seen == root and total == clocks and space == size
    return dict(stats=tally, front=answers, cpu_ns=process_time_ns()-start)


def experiment(partitions, through=36):
    menu = cover.library()
    single = [list(frontier(r for mask, r in menu if mask >> i & 1)) for i in range(len(cover.TASKS))]
    pairs = 0
    for i, j in combinations(range(len(single)), 2):
        both = [r for mask, r in menu if mask >> i & 1 and mask >> j & 1]
        truth = cover.pair(63, 37, single[i], single[j], both)
        assert prices(truth) == prices(solve(menu, [i, j], [63, 37])["front"])
        pairs += 1
    scale = []
    for m in (2, 4, 6, 8, 10, 12, 16, 20, 24, 28, 32, 36):
        if m > through:
            break
        ids = [7*i % len(cover.TASKS) for i in range(m)]
        result = solve(menu, ids, [63, 37]*(m//2), timed=through == 36)
        scale.append(dict(m=m, ids=ids, **result))
        if m <= 12:
            old, = [r for r in partitions if r["m"] == m]
            assert ids == old["ids"] and prices(result["front"]) == prices(old["front"])
        if result["front"] is None:
            break
    return dict(pairs=pairs, scale=scale)


if __name__ == "__main__":
    from workshop import OUT, init, load, save
    init()
    result = experiment(load(OUT/"cover.json")["scale"])
    for r in result["scale"]:
        print(r["m"], len(r["front"] or []), r["stats"], r["cpu_ns"])
    save(OUT/"dispatch.json", result)
