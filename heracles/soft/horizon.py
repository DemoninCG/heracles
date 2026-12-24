"""R: all pairs of right consumers, then mixed-side trees on the history shifts."""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import product

from joins import Library, MC68, pareto
from player import OUT, guarded, save
from reuse import OPS


def repairs(lib, children, x, y):
    """Expand both joins literally, including the unpruned first repair."""
    paths = ((last, mid, c) for c in children
             for mid in lib.join(c, (x,), 1, 32, terminal=False)
             for last in lib.join(mid, (y,), 1, 32))
    last, mid, c = min(paths, key=lambda p: (lib.price(p[0]), p))
    assert lib.effect(last) == lib.effect(c+(x, y))
    return dict(child=c, first=mid, second=last, price=lib.price(last))


def rotations():
    # Independent cost oracle: the only transformations are cyclic shifts.
    turns = {op: 16 if op == "swap" else int(op[1:])*(1 if op[0] == "R" else -1) for op in OPS}
    inverse = {op: next(x for x in OPS if (turns[x]+a) % 32 == 0) for op, a in turns.items()}

    def angle(c):
        return sum(turns[op] for op in c) % 32

    def cost(c):
        return sum(4 if op == "swap" else 8+2*abs(turns[op]) for op in c), 2*len(c)

    groups, windows = defaultdict(list), defaultdict(list)
    for n in range(5):
        for c in product(OPS, repeat=n):
            groups[angle(c)].append(c)
            if n <= 2:
                windows[angle(c)].append(c)
    best = {a: min(cs, key=lambda c: (cost(c), c)) for a, cs in windows.items()}
    prices = {a: cost(c) for a, c in best.items()}
    assert len(prices) == 32
    for a, cs in groups.items():
        cs.sort(key=lambda c: (cost(c), c))
        assert prices[a] == tuple(map(min, zip(*map(cost, cs))))

    # Mark the y's for which the entire direct cost vector can be attained.
    # With k=1 the final repair can only replace the last op and y.
    @lru_cache(None)
    def finish(a, clocks, size, last):
        mask = 0
        for j, t in enumerate(turns.values()):
            c, b = prices[(last+t) % 32]
            if (clocks+c, size+b) == prices[(a+t) % 32]:
                mask |= 1 << j
        return mask

    @lru_cache(None)
    def nonempty(a, clocks, size, window):
        mask = 0
        for r in windows[window]:
            if r:
                c, b = cost(r[:-1])
                mask |= finish(a, clocks+c, size+b, turns[r[-1]])
        return mask

    def covers(c, a, x):
        # In a permutation-only language, window equivalence is independent
        # of the prefix. Include unchanged concatenation (length <= 2).
        goal = (a+turns[x]) % 32
        turn = angle(c[-1:]+(x,))
        mask = nonempty(goal, *cost(c[:-1]), turn)
        if turn == 0:
            mask |= finish(goal, *cost(c[:-2]), angle(c[-2:-1]))
        return mask

    lib = Library(OPS, 2)
    retained, missed = Counter(), Counter()
    full = (1 << len(OPS))-1
    for a, cs in sorted(groups.items()):
        for c in cs:
            assert lib.effect(c)[0] == a and lib.price(c) == cost(c)
        keep = {k: lib.retain(cs, k, 1) for k in ("one", "suffix", "ends")}
        keep["depth"] = lib.retain_exposed(cs, 0, 2)
        keep["beam"] = cs[:len(keep["depth"])]
        for x in OPS:
            # Constructively certify the unpruned frontier for every pair.
            for y in OPS:
                goal = best[(a+turns[x]+turns[y]) % 32]
                child = goal+(inverse[y], inverse[x])
                assert len(child) <= 4 and angle(child) == a
                assert child[:-1] in lib.join(child, (x,), 1, 32, terminal=False)
                assert goal in lib.join(child[:-1], (y,), 1, 32, terminal=False)
            keep["known"] = lib.retain_pair(cs, x)
            keep["short"] = cs[:len(keep["known"])]
            retained["all"] += len(cs)
            for method, subset in keep.items():
                retained[method] += len(subset)
                marks = 0
                for c in subset:
                    marks |= covers(c, a, x)
                    if marks == full:
                        break
                missed[method] += len(OPS)-marks.bit_count()
                assert method not in ("known", "depth") or marks == full

    # This producer can shed R1 and then R8. Re-execute all alternatives
    # retained by the one-join key with the actual wire-map implementation.
    x, y = "L1", "L8"
    cs = groups[14]
    witness = ("R5", "R8", "R1")
    suffix = lib.retain(cs, "suffix", 1)
    assert witness not in suffix and witness in lib.retain_pair(cs, x)
    bad = repairs(lib, suffix, x, y)
    good = repairs(lib, [witness], x, y)
    assert bad["price"] > good["price"] == prices[5]
    assert all(not (covers(c, 14, x) & (1 << list(OPS).index(y))) for c in suffix)
    return dict(groups=len(groups), consumers=len(OPS), marks=len(groups)*len(OPS)**2,
                children=sum(map(len, groups.values())), retained_over_first=retained,
                missing=missed, example=dict(x=x, y=y, suffix=bad, exposed=good))


def shifts():
    """All five shapes of four-leaf ASR trees, with both left and right exposure."""
    lib = Library(MC68, 2)
    outcomes = Counter()
    for amount in range(10, 17):
        a, b, c, d = "A4", "A4", "A1", f"A{amount-9}"
        trees = ((((a, b), c), d), ((a, (b, c)), d), ((a, b), (c, d)),
                 (a, ((b, c), d)), (a, (b, (c, d))))
        target = lib.effect((a, b, c, d))[:16]
        direct = list(map(lib.price, pareto(lib.generate(target, 16), lib.price)))
        for tree, k in product(trees, (1, 2)):
            all_codes = lib.tree(tree, k, policy="all")
            costs = list(map(lib.price, all_codes))
            outcomes["trees"] += 1
            outcomes[f"direct_misses_k{k}"] += costs != direct
            for method in ("depth", "one", "suffix", "ends"):
                result = lib.tree(tree, k, policy=method)
                assert all(lib.effect(c)[:16] == target for c in result)
                missed = list(map(lib.price, result)) != costs
                outcomes[f"{method}_misses_k{k}"] += missed
                assert method != "depth" or not missed
    return outcomes


def run():
    return dict(rotations=rotations(), shifts=shifts())


if __name__ == "__main__":
    guarded()
    report = run()
    print(report)
    save(OUT/"horizon.json", report)
