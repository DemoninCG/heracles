"""Exact shared terminals by a speed-ordered install/skip sweep."""
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
from time import process_time_ns

import cover
from dispatch import reduce_menu
from forks import prices
from front import frontier


def solve(menu, ids, weights, timed=True):
    start = process_time_ns()
    root = sum(1 << i for i in ids)
    assert len(set(ids)) == len(ids) == len(weights) and min(weights) > 0
    blocks = sorted(reduce_menu(menu, root), key=lambda row: (row[1], row[2], row[0]))
    future = [0]*(len(blocks)+1)
    for i in reversed(range(len(blocks))):
        future[i] = future[i+1] | blocks[i][0]
    traffic = {1 << i: w for i, w in zip(ids, weights)}

    @lru_cache(None)
    def count(mask):
        return 0 if not mask else traffic[mask & -mask]+count(mask & (mask-1))

    todo = {root: [(0, 0, 0)]}
    seen = {root}
    stats = dict(options=len(blocks), states=0, peak=0, joins=0, masks=0)
    for i, (mask, c, n, p) in enumerate(blocks):
        # Faster bodies are already installed or excluded. No later
        # block can make an earlier assignment cheaper.
        pending = defaultdict(list)
        for left, rows in todo.items():
            if not left & ~future[i+1]:
                pending[left].extend(rows)
            if left & mask:
                cost = c*count(left & mask)
                pending[left & ~mask].extend((x+cost, y+n, z | (1 << i)) for x, y, z in rows)
                stats["joins"] += len(rows)
        stats["states"] += len(todo)
        seen.update(pending)
        stats["peak"] = max(stats["peak"], len(pending))
        stats["masks"] = len(seen)
        if len(seen) > 250000 or (timed and process_time_ns()-start > 20_000_000_000):
            return dict(stats=stats, front=None, cpu_ns=process_time_ns()-start)
        todo = {k: list(frontier(rows)) for k, rows in pending.items()}
    assert set(todo) == {0}
    answers = []
    for clocks, size, selected in todo[0]:
        chosen = [b for i, b in enumerate(blocks) if selected >> i & 1]
        assert sum(n for _, _, n, _ in chosen) == size
        assert sum(w*min(c for mask, c, _, p in chosen if mask >> i & 1)
                   for i, w in zip(ids, weights)) == clocks
        left, code = root, []
        for mask, c, n, p in chosen:
            assert mask & left
            code.append((mask & left, p))
            left &= ~mask
        assert not left
        answers.append((clocks, size, code))
    return dict(stats=stats, front=answers, cpu_ns=process_time_ns()-start)


def experiment(previous, timed=True):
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
        ids = [7*i % len(cover.TASKS) for i in range(m)]
        result = solve(menu, ids, [63, 37]*(m//2), timed=timed)
        scale.append(dict(m=m, ids=ids, **result))
        for old in previous:
            if old["m"] == m and old["front"]:
                assert ids == old["ids"] and prices(result["front"]) == prices(old["front"])
        if result["front"] is None:
            break
    return dict(pairs=pairs, scale=scale)


if __name__ == "__main__":
    from workshop import OUT, init, load, save
    init()
    result = experiment(load(OUT/"dispatch.json")["scale"])
    for r in result["scale"]:
        print(r["m"], len(r["front"] or []), r["stats"], r["cpu_ns"])
    save(OUT/"ordered.json", result)
