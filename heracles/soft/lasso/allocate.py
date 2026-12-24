"""A bounded allocator for the two related private scan loops.

The algorithm and the D6/D1/A3 inputs are fixed. Allocate the list square,
counter and scratch word. Either pay for a stack spill, borrow the dead
high half of a register, or use a free one. The attack result replaces
D0 *after* the loop. A2 restoration can move outward to the next user.
"""
from collections import Counter
from itertools import permutations, product
import time

from pilot import OUT, init, load, save


def choices(d):
    if d in (0, 7):
        return ("free",)
    if d == 4:  # sign selector and packed move both live
        return ("long",)
    return ("long", "word", "swap")


def solve(c):
    deep = sum(c[k+"_ask"]-c.get(k+"_pawn", 0) for k in ("own", "enemy"))
    gives = c["calls"]-c["illegal"]
    start = time.process_time_ns()
    candidates = []
    histogram = Counter()
    for regs in permutations((0, 2, 3, 4, 5, 7), 3):
        for methods in product(*(choices(d) for d in regs)):
            # Compare only varying terms. CLR.W and MOVEQ both take four
            # clocks. Use independent pushes, not a multi-register save.
            steps = sum(dict(free=0, long=24, word=16, swap=8)[m] for m in methods)
            for address in ("spill", "remake"):
                price = steps*deep + (24*deep if address == "spill" else 8*gives)
                histogram[price] += 1
                candidates.append((price, regs, methods, address))
    best, regs, methods, address = min(candidates)
    return dict(deep=deep, gives=gives, attempts=len(candidates), price=best,
                histogram=sorted([k, v] for k, v in histogram.items()),
                regs=list(regs), methods=list(methods), address=address,
                cpu_ns=time.process_time_ns()-start)


def glue(plan):
    before, after = [], []
    for d, m in zip(plan["regs"], plan["methods"], strict=True):
        assert m in choices(d)
        if m == "free":
            continue
        if m == "swap":
            before.append(f"swap %d{d}")
            after.append(before[-1])
        else:
            w = "l" if m == "long" else "w"
            before.append(f"move.{w} %d{d},-(%sp)")
            after.append(f"move.{w} (%sp)+,%d{d}")
    if plan["address"] == "spill":
        before.append("move.l %a2,-(%sp)")
        after.append("move.l (%sp)+,%a2")
    return "".join("\t"+s+"\n" for s in before), "".join("\t"+s+"\n" for s in reversed(after))


if __name__ == "__main__":
    init()
    selection = solve(load(OUT/"traffic.json")["price"]["all"])
    print(selection)
    save(OUT/"allocation.json", selection)
