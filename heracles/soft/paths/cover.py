"""One installed body may serve several different incoming contracts.

Each entry already dispatches to an address. No branch displacement,
placement, partial tail sharing or fall-through assumptions. Each body
has 0..3 address instructions and RTS. Forgetting which *other* tasks
the same bytes solve can now lose the unique feasible installation.
"""
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
from time import process_time_ns

from forks import effect, language, prices, retain, row
from front import frontier

X = (1, 0)
B, S, P, Q = [(0, n) for n in (0, 64, 2, 66)]
STARTS = ((B, X), (X, S), (P, B), (S, P), (B, S), (Q, X))
GOALS = ((S, None), (None, B), (P, None), (None, Q), (S, B), (P, Q))
TASKS = [(start, goal) for goal in GOALS for start in STARTS]


def library():
    menu = []
    for p in language(3):
        values = {s: effect(s, p) for s in STARTS}
        mask = sum(1 << i for i, (s, goal) in enumerate(TASKS)
                   if all(y is None or x == y for x, y in zip(values[s], goal)))
        if mask:
            c, b, _ = row(p)
            menu.append((mask, (c+16, b+2, p)))
    return menu


def per_edge(menu, i):
    start, _ = TASKS[i]
    rows = [r for m, r in menu if m & (1 << i)]
    best = list(frontier(rows))
    points = set(prices(best))
    return dict(one=best, ties=[r for r in rows if r[:2] in points],
                **{f"k{k}": retain(rows, lambda p: (effect(start, p[:-k]), p[-k:])) for k in (1, 2)})


def pair(a, b, one, two, shared):
    # The two singletons may be private or dispatch to one common
    # program. Charging duplicates twice cannot lower a frontier.
    private = [(a*c+b*x, n+y, (p, q)) for c, n, p in one for x, y, q in two]
    return list(frontier(private+[((a+b)*c, n, (p,)) for c, n, p in shared]))


def solve(menu, ids, weights):
    """DP by remaining contracts. Factor out one block containing the
    lowest numbered uncovered edge. Other blocks may also be legal at
    that edge, but every partition assigns it to exactly one of them.
    """
    assert len(ids) == len(set(ids)) == len(weights) and min(weights) > 0
    masks = defaultdict(list)
    for m, r in menu:
        bits = sum(1 << j for j, i in enumerate(ids) if m >> i & 1)
        if bits:
            masks[bits].append(r)
    programs = [(m, r) for m, rs in masks.items() for r in frontier(rs)]
    counts = dict(classes=len(masks), rows=len(programs), splits=0, combos=0)

    @lru_cache(None)
    def single(bits):
        n = sum(w for i, w in enumerate(weights) if bits >> i & 1)
        return list(frontier((c*n, b, p) for m, (c, b, p) in programs if bits & m == bits))

    @lru_cache(None)
    def recurse(bits):
        if not bits:
            return [(0, 0, ())]
        first = bits & -bits
        free = bits ^ first
        subset = free
        choices = []
        while True:
            group = subset | first
            counts["splits"] += 1
            for c, b, p in single(group):
                tail = recurse(bits ^ group)
                counts["combos"] += len(tail)
                choices.extend((c+x, b+y, ((group, p),)+q) for x, y, q in tail)
            if not subset:
                break
            subset = (subset-1) & free
        return list(frontier(choices))

    answers = recurse((1 << len(ids))-1)
    for c, b, witness in answers:
        cost = size = seen = 0
        used = set()
        for group, p in witness:
            assert not seen & group and p not in used
            seen |= group
            used.add(p)
            size += row(p)[1]+2
            for j, i in enumerate(ids):
                if group >> j & 1:
                    start, goal = TASKS[i]
                    assert all(y is None or x == y for x, y in zip(effect(start, p), goal))
                    cost += (row(p)[0]+16)*weights[j]
        assert seen == (1 << len(ids))-1 and (c, b) == (cost, size)
    return answers, counts


def experiment():
    start = process_time_ns()
    menu = library()
    tasks = [per_edge(menu, i) for i in range(len(TASKS))]
    assert all(t["one"] for t in tasks)
    kept = {k: [set(map(tuple, t[k])) for t in tasks] for k in tasks[0]}
    work = {k: dict(retained=sum(map(len, sets)), missed=0, caps=0, infeasible=0, example=None)
            for k, sets in kept.items()}
    counts = dict(pairs=0, decisions=0, shared=0, programs=len(menu), tasks=len(TASKS))
    for i, j in combinations(range(len(tasks)), 2):
        counts["pairs"] += 1
        a, b = tasks[i]["one"], tasks[j]["one"]
        both = [r for m, r in menu if m >> i & 1 and m >> j & 1]
        # Independent Cartesian alternative: assign the same body or
        # optimal different bodies. No partition DP or coverage grouping.
        truth = pair(63, 37, a, b, both)
        exact, _ = solve(menu, [i, j], [63, 37])
        assert prices(exact) == prices(truth)
        counts["shared"] += any(len(p) == 1 for c, n, p in truth)
        limits = range(truth[0][1], 29, 2)
        counts["decisions"] += len(limits)
        for policy, sets in kept.items():
            # Generous: nomination by either edge suffices for reuse.
            options = [r for r in both if r in sets[i] or r in sets[j]]
            found = pair(63, 37, a, b, options)
            record = work[policy]
            if prices(found) == prices(truth):
                continue
            record["missed"] += 1
            for cap in limits:
                best = min(c for c, n, _ in truth if n <= cap)
                other = min((c for c, n, _ in found if n <= cap), default=None)
                if other != best:
                    record["caps"] += 1
                    record["infeasible"] += other is None
                    if not record["example"]:
                        record["example"] = dict(tasks=[TASKS[i], TASKS[j]], cap=cap, truth=truth, got=found)
    cpu = process_time_ns()-start
    scale = []
    for m in (2, 4, 6, 8, 10, 12):
        ids = [7*i % len(TASKS) for i in range(m)]
        t = process_time_ns()
        front, stats = solve(menu, ids, [63, 37]*(m//2))
        scale.append(dict(m=m, ids=ids, stats=stats, front=front, cpu_ns=process_time_ns()-t))
    return dict(counts=counts, policies=work, cpu_ns=cpu, scale=scale)


if __name__ == "__main__":
    from workshop import OUT, init, save
    init()
    data = experiment()
    print(data["counts"], {k: [v["missed"], v["caps"]] for k, v in data["policies"].items()})
    print([(r["m"], r["stats"], len(r["front"]), r["cpu_ns"]) for r in data["scale"]])
    save(OUT/"cover.json", data)
