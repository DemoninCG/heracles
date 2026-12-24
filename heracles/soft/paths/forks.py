"""One fork and m independently repairable exits, with an exhaustive 2-way oracle.

A3 = board, (A2) = board+64 (a read-only, aligned long). A0 originally
holds board and A1 an independent opaque input. All instructions preserve
CCR. Equality is symbolic, modulo 2**32. Only the 'output' address
register is promised at each leaf; the consumer defines both live-outs.
"""
from collections import defaultdict
from functools import lru_cache
from itertools import product
from math import prod
from time import process_time_ns

from front import compose, frontier

ENTRY = ((0, 0), (1, 0))  # (origin, displacement)
GOAL = ((0, 64), (0, 0))
ISA = {"X": (6, 2)}    # EXG
for r in "01":
    for op, price in (("B", (4, 2)), ("C", (4, 2)), ("R", (12, 2)), ("Q", (8, 2)),
                      ("L", (8, 4)), ("P", (8, 4)), ("M", (8, 4))):
        ISA[op+r] = price
PREP = [(), ("X",), ("L0",), ("L1",), ("B1",), ("R0",), ("R1",)]


def step(state, ins):
    if ins == "X":
        return state[::-1]
    op, i = ins[0], int(ins[1])
    if op == "B":  # MOVEA.L A3,Ai
        value = (0, 0)
    elif op in "LR":  # LEA 64(A3),Ai vs MOVEA.L (A2),Ai
        value = (0, 64)
    else:
        src, displacement = state[i if op == "Q" else 1-i]
        # ADDQ.L #2,Ai or MOVEA.L / LEA +/-64 from the *other* register
        value = src, (displacement+dict(Q=2, C=0, P=64, M=-64)[op]) % 2**32
    return (state[0], value) if i else (value, state[1])


@lru_cache(None)
def effect(state, code):
    return step(effect(state, code[:-1]), code[-1]) if code else state


@lru_cache(None)
def row(code):
    return sum(ISA[x][0] for x in code), sum(ISA[x][1] for x in code), code


def language(depth):
    return [p for n in range(depth+1) for p in product(ISA, repeat=n)]


def consumers(i):
    return [(op+str(1-i),)+extra for op in "CPM" for extra in
            ((), ("Q"+str(i),), ("Q"+str(1-i),), ("X",))]


def retain(rows, key):
    groups = defaultdict(list)
    for x in rows:
        groups[key(x[2])].append(x)
    return [r for group in groups.values() for r in frontier(group)]


@lru_cache(None)
def direct(start, limit):
    """Independent whole-arm rebuild: state DP at each exact length."""
    by_state = {start: [(0, 0, ())]}
    all_rows = defaultdict(list, by_state)
    for _ in range(limit):
        more = defaultdict(list)
        for s, rows in by_state.items():
            for ins, (c, b) in ISA.items():
                dest = step(s, ins)
                more[dest].extend((x+c, y+b, p+(ins,)) for x, y, p in rows)
        by_state = {s: list(frontier(rs)) for s, rs in more.items()}
        for s, rs in by_state.items():
            all_rows[s].extend(rs)
    return {s: list(frontier(rs)) for s, rs in all_rows.items()}


def prices(rs):
    return [(c, b) for c, b, _ in rs]


def compile_arms(k, policy):
    children, recipes = language(3), language(min(3, 2*k))
    work = defaultdict(int)
    memo = {}

    def repair(cut, suffix, target):
        key = cut, suffix, target
        if key not in memo:
            work["repair_trials"] += len(recipes)
            memo[key] = list(frontier(row(p) for p in recipes if effect(effect(cut, p), suffix) == target))
        return memo[key]

    tables = {}
    for shared in PREP:
        state = effect(ENTRY, shared)
        for i in range(2):
            if policy != "direct":
                valid = [row(p) for p in children if effect(state, p)[i] == GOAL[i]]
                work["raw"] += len(valid)
                if policy == "union":
                    valid = [r for r in valid if effect(state, r[2]) == GOAL]
                if policy == "hot" and i or policy == "plain":
                    valid = list(frontier(valid))
                elif policy != "all":
                    valid = retain(valid, lambda p: (effect(state, p[:-k]), p[-k:]))
                work["held"] += len(valid)
                work["max_arm"] = max(work["max_arm"], len(valid))
            for tail in consumers(i):
                target = effect(GOAL, tail)
                if policy == "direct":
                    opts = direct(state, 3+len(tail))[target]
                else:
                    acc = []
                    for _, _, p in valid:
                        prefix, suffix = p[:-k], tail[k:]
                        work["joins"] += 1
                        acc.append(row(p+tail))
                        acc.extend(row(prefix+q+suffix)
                                   for _, _, q in repair(effect(state, prefix), suffix, target))
                    assert all(effect(state, p) == target for _, _, p in acc)
                    opts = list(frontier(acc))
                tables[shared, i, tail] = opts
    return tables, dict(work)


def solve(tables, tails, counts, stats=None):
    return list(frontier(r for shared in PREP for r in compose(
        row(shared), [tables[shared, i % 2, t] for i, t in enumerate(tails)], counts, stats=stats)))


def compare(optimum, results):
    misses = caps = feasible = 0
    example = None
    for tails, truth in optimum.items():
        got = results[tails]
        # Every cap at which the reference has an answer through the
        # largest legal (one shared, two depth-five) program.
        for limit in range(truth[0][1], 45, 2):
            best = min(c for c, b, _ in truth if b <= limit)
            other = min((c for c, b, _ in got if b <= limit), default=None)
            feasible += 1
            if other != best:
                assert other is None or other > best
                caps += 1
                if example is None:
                    example = dict(tails=tails, cap=limit, optimum=truth, found=got)
        misses += prices(got) != prices(truth)
    return dict(fronts=misses, cap_misses=caps, feasible=feasible, example=example)


def independent(k):
    """Check unreduced child tuples without using the compose recurrence.

    For a fixed (shared, continuation) use each *distinct* attainable
    price from every child. No Pareto deletion before the Cartesian join.
    """
    children = language(3)
    options, counts = {}, defaultdict(int)
    for shared in PREP:
        state = effect(ENTRY, shared)
        for i in range(2):
            left = [p for p in children if effect(state, p)[i] == GOAL[i]]
            counts[shared, i] = len(left)
            for tail in consumers(i):
                goal = effect(GOAL, tail)
                result = {row(p+tail)[:2] for p in left}
                for head in {p[:-k] for p in left}:
                    # Independent of 'repair': exact-length DP from each
                    # frozen state. Dominated routes to an identical state
                    # cannot matter. Leave the prefix and suffix intact.
                    for s, paths in direct(effect(state, head), min(3, 2*k)).items():
                        if effect(s, tail[k:]) == goal:
                            result.update(row(head+q+tail[k:])[:2] for _, _, q in paths)
                options[shared, i, tail] = result
    oracle = {}
    for h, t in product(consumers(0), consumers(1)):
        oracle[h, t] = list(frontier((100*row(s)[0]+63*a+37*c, row(s)[1]+b+d, ())
                                    for s in PREP for a, b in options[s, 0, h] for c, d in options[s, 1, t]))
    return oracle, counts


def experiment(k):
    tables, answers, effort = {}, {}, {}
    for policy in ("all", "union", "hot", "plain", "path", "direct"):
        effect.cache_clear()
        row.cache_clear()
        direct.cache_clear()
        start = process_time_ns()
        tables[policy], work = compile_arms(k, policy)
        answers[policy] = {tails: solve(tables[policy], tails, (63, 37))
                           for tails in product(consumers(0), consumers(1))}
        effort[policy] = dict(work, cpu_ns=process_time_ns()-start)
    truth = answers["all"]
    answers["clocks_only"] = {tails: [front[-1]] for tails, front in answers["path"].items()}
    oracle, sizes = independent(k)
    assert all(prices(truth[t]) == prices(oracle[t]) for t in truth)
    errors = {key: compare(truth, out) for key, out in answers.items() if key not in ("direct", "all")}
    assert not errors["path"]["fronts"]
    errors["reach"] = compare(answers["direct"], truth)
    scale = {}
    for m in (2, 3, 4, 8, 16, 32, 64):
        stats = dict(pairs=0, peak=0)
        # Continue the same asymmetric 63:37 pairs; vary continuation
        # tuples deterministically. Count candidate tuples algebraically.
        raw = sum(prod(sizes[s, i % 2] for i in range(m)) for s in PREP)
        start = process_time_ns()
        lengths = []
        for a in range(12):
            tails = [consumers(i % 2)[(i+a) % 12] for i in range(m)]
            counts = [(63, 37)[i % 2] for i in range(m)]
            lengths.append(len(solve(tables["path"], tails, counts, stats)))
        scale[m] = dict(stats, raw=raw, front=lengths, cpu_ns=process_time_ns()-start)
    return dict(k=k, tasks=len(truth), effort=effort, errors=errors, scale=scale,
                optima=[dict(tails=t, front=rs) for t, rs in truth.items()])


if __name__ == "__main__":
    from workshop import OUT, init, save
    init()
    for k in (1, 2):
        data = experiment(k)
        print(k, data["effort"], {key: (v["fronts"], v["cap_misses"]) for key, v in data["errors"].items()},
              flush=True)
        save(OUT/f"forks{k}.json", data)
