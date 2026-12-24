"""Canonical cost of all nonempty suffixes, modulo an additive constant."""
from collections import Counter, defaultdict
from itertools import combinations
from random import Random
from time import process_time_ns

from compare import prices
from library import HERE, OUT, PLAYER, WIDE, guarded, key, load, nominations, save, tag
from solve import CAP, STOP, frontier, order_menu, solve, witness


def encode(ordered):
    """Pay the minimum. Each price increase is owed iff all lower bids are absent."""
    base = 0
    weights = Counter()
    for bids in zip(*(r[2] for r in ordered), strict=True):
        floor = min(bids)
        base += floor
        mask = 0
        for i in sorted(range(len(bids)), key=bids.__getitem__):
            if bids[i] > floor:
                weights[mask] += bids[i]-floor
                floor = bids[i]
            mask |= 1 << i
    return base, tuple(sorted(weights.items()))


def split(steps, bit, suffix):
    """INSTALL first, testing termination *before* dropping the full mask."""
    installed, skipped = [], Counter()
    end, extra = 0, 0
    for m, weight in steps:
        if not m & bit:
            end += weight
            if m != suffix:
                installed.append((m, weight))
        left = m & suffix
        if not left:
            extra += weight
        elif left != suffix:
            skipped[left] += weight
    return end, tuple(installed), extra, tuple(sorted(skipped.items()))


def canonical(menu):
    start = process_time_ns()
    ordered = order_menu(menu, "total")
    floor, steps = encode(ordered)
    waiting = {steps: [(floor, 0, 0)]}
    stats = dict(initial=len(steps), peak=1, layers=[], keys=0, joins=0, terms=0)
    answers = []
    suffix = (1 << len(ordered))-1
    for j, (_, size, _) in enumerate(ordered):
        bit = 1 << j
        suffix ^= bit
        future = defaultdict(list)
        result = list(answers)
        for k, (state, rows) in enumerate(waiting.items()):
            assert len(future) < CAP and (k % 128 or process_time_ns()-start < STOP)
            end, installed, extra, skipped = split(state, bit, suffix)
            stats["terms"] += len(state)
            stats["joins"] += len(rows)
            result.extend((c+end, b+size, p | bit) for c, b, p in rows)
            if suffix:
                future[skipped].extend((c+extra, b, p) for c, b, p in rows)
                # An empty installed key may still have improved the
                # final price by dropping a full-mask term.
                if installed or end:
                    future[installed].extend((c, b+size, p | bit) for c, b, p in rows)
        stats["layers"].append(len(waiting))
        stats["keys"] += len(waiting)
        stats["peak"] = max(stats["peak"], len(future))
        answers = list(frontier(result))
        waiting = {s: list(frontier(rows)) for s, rows in future.items()}
    front = witness(answers, ordered, menu)
    assert process_time_ns()-start < STOP
    return dict(cpu_ns=process_time_ns()-start, front=front, **stats)


def brute(menu):
    """Exhaust all nonempty final subsets without a prefix DP or shared frontier code."""
    floor, steps = encode(menu)
    best = {}
    for n in range(1, len(menu)+1):
        for ids in combinations(range(len(menu)), n):
            mask = sum(1 << i for i in ids)
            size = sum(menu[i][1] for i in ids)
            cost = sum(min(v) for v in zip(*(menu[i][2] for i in ids), strict=True))
            assert floor+sum(w for m, w in steps if not mask & m) == cost
            best[size] = min(cost, best.get(size, cost))
    return [[c, b] for b, c in sorted(best.items()) if not any(x < b and y <= c for x, y in best.items())]


def challenge():
    rng = Random(31)
    example = [("x", 2, [1, 9]), ("y", 2, [9, 1]), ("z", 2, [2, 2])]
    assert nominations(example) == {"x", "y"} and brute(example) == [[4, 2], [2, 4]]
    cases = [example]
    for n in range(1, 9):
        for m in range(1, 11):
            for scale in (1, 2, 5, 31):
                cases.append([(str(j), 2*rng.randint(1, 4), [rng.randrange(scale) for _ in range(n)])
                              for j in range(m)])
    misses = 0
    for rows in cases:
        truth = brute(rows)
        assert truth == prices(canonical(rows)) == prices(solve(rows)) == prices(solve(rows, order="rank"))
        names = nominations(rows)
        misses += truth != brute([r for r in rows if r[0] in names])
    return dict(cases=len(cases), menus=key(cases), local_misses=misses, example=example)


def measure(root):
    results = {}
    for player in (PLAYER, WIDE):
        for extra in (False, True):
            name = tag(player, extra)
            data = load(root/(name+".json"))
            reference = load(root/(name+"-result.json"))["trials"]["suffix"]
            trial = canonical(data["menu"])
            assert prices(trial) == prices(reference)
            print(name, trial["initial"], trial["keys"], trial["peak"], trial["terms"],
                  round(trial["cpu_ns"]/1e6, 2), flush=True)
            results[name] = trial
    return results


if __name__ == "__main__":
    guarded()
    tests = challenge()
    print(tests, flush=True)
    assert not (OUT/"steps.json").exists()
    save(OUT/"steps.json", dict(tests=tests, runs=measure(OUT)))
