"""Finite-context coverage, including a second join that can reopen a prior repair.

This is a separate, completely enumerable 68000 sublanguage. All 32 bits
are live, the CCR is dead, and the only data operations are rotations and
SWAP. Thus all 32 semantic groups have direct representatives of length <=2.
"""
from collections import defaultdict
from functools import lru_cache
from itertools import product
import time

from joins import MC68, Library, pareto
from oracles import POLICIES, replay
from player import OUT, guarded, save

OPS = {name: op for name, op in MC68.items() if name == "swap" or name[0] in "LR"}


def cover(masks, marks):
    """Fewest children covering every (continuation, *whole* cost vector).

    Branch on a mark every solution must cover. Equal masks are interchangeable
    for this finite list of terminal contexts only.
    """
    first = {}
    for code, mask in masks.items():
        if mask:
            first.setdefault(mask, code)
    options = {1 << i: [m for m in first if (1 << i) & m] for i in range(marks)}

    @lru_cache(None)
    def visit(left):
        if not left:
            return ()
        choices = min((v for bit, v in options.items() if left & bit), key=len)
        return min(((first[m],)+visit(left & ~m) for m in choices), key=lambda s: (len(s), s))

    full = (1 << marks)-1
    selection = visit(full)
    for item in selection:
        full &= ~masks[item]
    assert not full
    return selection


def study(lib, children, k):
    children = sorted(children, key=lambda c: (lib.price(c), c))
    kept = {p: lib.retain(children, p, k) for p in (*POLICIES, "suffix")}
    kept["short"] = children[:len(kept["suffix"])]
    reached = dict.fromkeys(children, 0)
    marks = direct_misses = 0
    witness = None
    for op in OPS:
        right = (op,)
        target = lib.effect(children[0]+right)
        direct = list(pareto(lib.generate(target, 32), lib.price))
        prices = defaultdict(list)
        for code in children:
            for result in lib.join(code, right, k, 32):
                assert lib.effect(result) == target
                prices[lib.price(result)].append((code, result))
        frontier = list(pareto(prices, lambda p: p))
        direct_misses += frontier != list(map(lib.price, direct))
        for point in frontier:
            for c, _ in prices[point]:
                reached[c] |= 1 << marks
            marks += 1
        if witness is None:
            kept_code = children[0]
            slow = lib.join(kept_code, right, k, 32)[0]
            discarded, fast = prices[frontier[0]][0]
            if lib.price(slow) > lib.price(fast):
                witness = dict(kept=kept_code, discarded=discarded, right=right,
                               from_kept=slow, from_discarded=fast)
                replay(lib, witness, k, 32, 32)
    kept["cover"] = cover(reached, marks)
    missing = {}
    for policy, codes in kept.items():
        bits = 0
        for code in codes:
            bits |= reached[code]
        missing[policy] = marks-bits.bit_count()
    assert all(missing[p] == 0 for p in ("all", "cover", "ends", "suffix"))
    return dict(rotation=lib.effect(children[0])[0], k=k, marks=marks, direct_misses=direct_misses,
                retained={p: len(c) for p, c in kept.items()}, missing=missing,
                cover=kept["cover"], eviction=witness)


def nested(lib):
    """No precomputed children: regrow them from two leaves, then append a third."""
    failures = dict.fromkeys((*POLICIES, "suffix"), 0)
    direct_misses = 0
    example = None
    for x, y, z in product(OPS, repeat=3):
        tree = ((x, y), z)
        target = lib.effect((x, y, z))
        direct = list(pareto(lib.generate(target, 32), lib.price))
        best = lib.tree(tree, 1, 32, "all")
        direct_misses += list(map(lib.price, direct)) != list(map(lib.price, best))
        for policy in failures:
            frontier = lib.tree(tree, 1, 32, policy)
            assert all(lib.effect(c) == target for c in frontier)
            if list(map(lib.price, frontier)) != list(map(lib.price, best)):
                failures[policy] += 1
                if policy == "one" and example is None:
                    example = dict(tree=tree, one=frontier, all=best, direct=direct)
    return dict(trees=len(OPS)**3, misses=failures, direct_misses=direct_misses, example=example)


def run():
    lib = Library(OPS, 2)
    groups = defaultdict(list)
    for n in range(4):
        for code in product(OPS, repeat=n):
            groups[lib.effect(code)].append(code)
    assert len(groups) == 32
    report = {}
    for k in (1, 2):
        rows = [study(lib, children, k) for children in groups.values()]
        summary = {key: {p: sum(r[key][p] for r in rows) for p in rows[0][key]}
                   for key in ("retained", "missing")}
        report[str(k)] = dict(rows=rows, summary=summary, marks=sum(r["marks"] for r in rows),
                              direct_misses=sum(r["direct_misses"] for r in rows))
    report["nested"] = nested(lib)
    return report


def audit_ties(report):
    """Independent cyclic arithmetic cross-check of k=1, keeping *every* tie.

    Equal-price evictions need not imply a failure of strict dominance.
    Work in right-rotation amounts, independently of the wire model.
    """
    turn = {op: 16 if op == "swap" else int(op[1:])*(1 if op[0] == "R" else -1) for op in OPS}

    def angle(code):
        return sum(turn[op] for op in code) % 32

    def cost(code):
        return sum(4 if op == "swap" else 8+2*abs(turn[op]) for op in code), 2*len(code)

    groups = defaultdict(list)
    for n in range(4):
        for c in product(OPS, repeat=n):
            groups[angle(c)].append(c)
    # Each group has one cost point that attains both coordinate minima.
    # Its implementers may have different orders or different instructions.
    best = {a: tuple(map(min, zip(*map(cost, cs)))) for a, cs in groups.items()}
    assert all(p in map(cost, groups[a]) and p[1] <= 4 for a, p in best.items())

    def price(c, op):
        body = cost(c[:-1])
        end = best[angle(c[-1:]+(op,))]
        return body[0]+end[0], body[1]+end[1]

    misses = kept = 0
    for row in report["1"]["rows"]:
        a = row["rotation"]
        tied = sorted(c for c in groups[a] if cost(c) == best[a])
        kept += len(tied)
        first = 0
        for op in OPS:
            target = best[(a+turn[op]) % 32]
            assert any(price(tuple(c), op) == target for c in row["cover"])
            first += price(tied[0], op) != target
            misses += not any(price(c, op) == target for c in tied)
        assert first == row["missing"]["one"]
    # Even the *entire* cheaper tied set cannot recover this one.
    assert sorted(c for c in groups[15] if cost(c) == best[15]) == [("L1", "swap"), ("swap", "L1")]
    assert cost(("R7", "R8")) == (46, 4) and best[15] == (14, 4)
    assert min(price(c, "L8") for c in groups[15] if cost(c) == best[15]) == (30, 6)
    assert price(("R7", "R8"), "L8") == best[7] == (22, 2)
    return dict(retained=kept, missing=misses)


if __name__ == "__main__":
    guarded()
    t = time.process_time()
    result = run()
    print(result["1"]["summary"], result["2"]["summary"], result["nested"], audit_ties(result),
          "CPU seconds", round(time.process_time()-t, 2))
    save(OUT/"reuse.json", result)
