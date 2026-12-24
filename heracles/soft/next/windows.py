"""Reachability versus eviction, with real stores, live flags and partial writes.

Tiny exhaustive tasks: save one register and prepare another packed pair
for the next lane. Both registers and the cell stay live. The next branch
can read a test, the reload's flags, or a comparison against the other
lane. A swap and the store commute on data, but *not* on flags.
"""
from collections import defaultdict
from functools import lru_cache
from itertools import product

from flow import (Contract, atoms, backward, cost, execute, frozen, render, satisfies, step)
from streams import Region, Streams


def pareto(seq):
    result = []
    for code in sorted(seq, key=lambda p: (cost(p), p)):
        if not result or cost(code)[1] < cost(result[-1])[1]:
            result.append(code)
    return result


def retain(left, k, start):
    # This subtree has one remaining right join. Its prefix is executed
    # from the completely symbolic entry, so its effect is standalone.
    groups = defaultdict(list)
    for code in left:
        cut = max(0, len(code)-k)
        groups[code[cut:], execute(start, code[:cut])].append(code)
    keep = [p for group in groups.values() for p in pareto(group)]
    ordered = sorted(left, key=lambda p: (cost(p), p))
    return dict(all=left, one=ordered[:1], pareto=pareto(left), exposed=keep, beam=ordered[:len(keep)])


def words(task, n):
    return (code for i in range(n+1) for code in product(atoms(task), repeat=i))


def replay():
    rows = []
    examples = {}
    for width, reg, rotate in product((2, 4), (0, 1), (False, True)):
        other = 1-reg
        task = Contract(width, 2, reg, reg, "")
        start = task.start
        goal = task.request()
        for r, pair in enumerate(start[0]):
            if rotate and r == other:
                pair = pair[::-1]
            for j, v in enumerate(pair):
                goal[r, j] = v
        left = [p for p in words(task, 3) if satisfies(execute(start, p), goal)]
        assert left
        stats = dict(repairs=0)

        @lru_cache(None)
        def repairs(state, required, limit):
            stats["repairs"] += 1
            need = dict(required)
            if satisfies(state, need):
                return ((),)
            if limit == 0:
                return ()
            candidates = []
            for ins in atoms(task):
                mid = step(state, ins)
                if mid is not None:
                    candidates.extend((ins,)+p for p in repairs(mid, required, limit-1))
            return tuple(pareto(candidates))

        reload = ("reload", -1, reg, width)
        test = ("test", reg, -1, width)
        cmp = ("cmp", other, reg, width)
        for tail in ((reload,), (reload, test), (test,), (reload, cmp), (cmp,)):
            # Derive the complete observable parent requirement, not just
            # a flags equality. Different scratch inputs are independent.
            end = execute(start, left[0]+tail)
            target = {**goal, **dict(zip("NZVC", end[2]))}
            assert all(satisfies(execute(start, p+tail), target) for p in left)
            direct = repairs(start, frozen(target), 3)
            assert direct
            for k in (0, 1, 2):
                survivors = retain(left, k, start)
                menu = {}
                for p in left:
                    frozen_left, frozen_right = p[:max(0, len(p)-k)], tail[k:]
                    choices = [p+tail]
                    if k:
                        required = target
                        for ins in reversed(frozen_right):
                            required = backward(task, required, ins)
                            assert required is not None
                        cut = execute(start, frozen_left)
                        choices.extend(frozen_left+q+frozen_right for q in
                                       repairs(cut, frozen(required), min(2*k, 3)))
                    assert all(satisfies(execute(start, q), target) for q in choices)
                    menu[p] = pareto(choices)
                best = {key: pareto(q for p in seq for q in menu[p]) for key, seq in survivors.items()}
                prices = {key: list(map(cost, front)) for key, front in best.items()}
                assert prices["exposed"] == prices["all"]
                row = dict(width=width, reg=reg, swap=rotate, tail=[x[0] for x in tail], k=k,
                           kept={key: len(seq) for key, seq in survivors.items()},
                           direct=list(map(cost, direct)), prices=prices)
                rows.append(row)
                for key in ("one", "pareto", "beam", "all"):
                    goal_price = row["direct"] if key == "all" else prices["all"]
                    if prices[key] == goal_price:
                        continue
                    wanted = direct if key == "all" else best["all"]
                    def asm(code):
                        return [render(ins, 0) for ins in code]
                    examples.setdefault(f"{key}-{k}", dict(
                        row=row, reachable=asm(wanted[0]), surviving=asm(best[key][0]),
                        consumer=asm(tail), evicted=next((asm(p) for p in left if wanted[0] in menu[p]), None),
                        rival=next(asm(p) for p in survivors[key] if best[key][0] in menu[p])))
        for row in rows[-15:]:
            row.update(subproblems=stats["repairs"], cache_hits=repairs.cache_info().hits)
        repairs.cache_clear()

    summary = {}
    for k in (0, 1, 2):
        group = [r for r in rows if r["k"] == k]
        summary[k] = {key: sum(r["prices"][key] != (r["direct"] if key == "all" else r["prices"]["all"])
                                for r in group) for key in group[0]["prices"]}
    return dict(summary=summary, examples=examples, rows=rows)


def rejects():
    """Small negative controls independent of the speed tasks."""
    t = Contract(4, 2, 0, 0, "N", protected=(1,))
    store = ("store", 0, -1, 4)
    def bad(*code):
        return not satisfies(execute(t.start, code), t.request())
    assert bad(store, store) and bad(("reload", -1, 0, 4), store)
    assert bad(("move", 0, 1, 2), store)
    assert bad(store, ("test", 0, -1, 2))
    # ADD.L #1,0xffffffff and MOVE.L of its result both have N=0, Z=1;
    # only the add has carry. A later BCS distinguishes them.
    x, y = 0xffffffff, 1
    add = ((x+y) & 0xffffffff, int(x+y > 0xffffffff))
    move = (add[0], 0)
    assert add[0] == move[0] and add[1] != move[1]
    checks = [
        lambda: Streams(4, a=Region("x", 0, 16, 4), b=Region("x", 8, 16, 4, True)),
        lambda: Streams(4, a=Region("x", 0, 12, 4)),
        lambda: Streams(2, a=Region("x", 1, 4, 2)).consume("a"),
        lambda: Streams(2, a=Region("x", 0, 4, 2)).edge(1),
    ]
    for check in checks:
        try:
            check()
        except AssertionError:
            continue
        raise AssertionError("accepted an unsupported stream")
    return dict(add=add, move=move, rejected=len(checks)+4)


if __name__ == "__main__":
    from lab_next import OUT, init, save
    init()
    result = dict(controls=rejects(), **replay())
    print(result["summary"])
    save(OUT/"windows.json", result)
