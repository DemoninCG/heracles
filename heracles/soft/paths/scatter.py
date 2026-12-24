"""Synthesize small, simultaneous word assignments at a multi-exit cut.

Locations are disjoint, writable words and Dn lows. An input *origin*
can be in several locations. Search backwards for a writer of a required
value. An earlier write is allowed to clobber that location, but not any
other outstanding requirement. Never store to a cell that wasn't an
output. There are no hidden address updates or live flags.
"""
from functools import lru_cache

from front import frontier


def copy_front(initial, target, operands, limit, zero_result=False):
    """EA tuples: assembly, extra clocks, extension bytes, memory?"""
    counts = dict(states=0, attempts=0)
    assert len(initial) == len(target) == len(operands)

    @lru_cache(None)
    def visit(need, depth, high):
        counts["states"] += 1
        if all(x is None or x == initial[i] for i, x in enumerate(need)) and not high:
            return [(0, 0, ())]
        # At least one instruction for every wrong location. The high
        # clear is attached to the last MOVE.W into output register 0.
        if depth < sum(x is not None and x != initial[i] for i, x in enumerate(need)) or not depth:
            return []
        paths = []
        for dst, want in enumerate(need):
            if want is None:
                continue
            y, yc, yb, mem = operands[dst]
            if mem and target[dst] is None:
                continue
            clear = high and dst == 0
            for src, (x, xc, xb, _) in enumerate(operands):
                counts["attempts"] += 1
                if src == dst or need[src] not in (None, want):
                    continue
                before = list(need)
                before[dst] = None
                before[src] = want
                for clocks, size, code in visit(tuple(before), depth-1, high and not clear):
                    paths.append((clocks+4+xc+yc+4*clear, size+2+xb+yb+2*clear,
                                  code+((src, dst, clear),)))
        return list(frontier(paths))

    choices = visit(target, limit, zero_result)
    results = []
    for clocks, size, path in choices:
        state = list(initial)
        code = []
        cleared = False
        for src, dst, clear in path:
            if clear:
                cleared = True
                state[dst] = "zero"
                code.append("moveq #0,"+operands[dst][0])
            state[dst] = state[src]
            code.append("move.w "+operands[src][0]+","+operands[dst][0])
        assert all(x is None or x == state[i] for i, x in enumerate(target))
        assert cleared == zero_result
        results.append((clocks, size, tuple(code)))
    return results, counts


def loc(addr, offset):
    assert -32768 <= offset <= 32767, (addr, offset)
    return ((str(offset) if offset else "")+"("+addr+")", 8 if offset else 4, 2 if offset else 0, True)


def shifts(source, cells):
    """All cost classes of a single LEA, ADDQ/SUBQ or identity rebase.

    The destination must cover every subsequent access by signed d16.
    Within the feasible interval a cost changes only at a zero displacement,
    the current base, or a quick adjustment. Include endpoints for a
    nonempty interior class with all displacements nonzero.
    """
    low = max([source-32768]+[p-32767 for p in cells])
    high = min([source+32767]+[p+32768 for p in cells])
    for n in sorted({low, high, *cells, *range(source-8, source+9)}):
        if low <= n <= high:
            yield n


def rebase(reg, delta):
    if not delta:
        return 0, 0, ()
    if abs(delta) <= 8:
        op = "addq" if delta > 0 else "subq"
        return 8, 2, (f"{op}.l #{abs(delta)},{reg}",)
    assert -32768 <= delta <= 32767
    return 8, 4, (f"lea {delta}({reg}),{reg}",)


def solve(gap, zero):
    """Registers r,c are the old best and dead loop counter. m points
    to the first move, s just beyond the winning score. When independent,
    b points to the first score and w is the unsigned byte difference
    between s and b. Address temporaries are not in the copy alphabet.
    """
    start = ("Si", "unknown", "M0", "S0", "Mi", "Si")
    target = ("Mi", None, "Mi", "Si", "M0", "S0")
    regs = [(n, 0, 0, False) for n in ("@r", "@c")]
    opts = []
    attempts = []
    if gap is None:
        mem = [loc("@m", 0), loc("@b", 0), ("-2(@m,@w.w)", 10, 2, True), loc("@s", -2)]
        opts.append(((8, 2, ("sub.l @b,@w",)), mem))
    else:
        # Source addresses are measured relative to the corresponding
        # score. Enumerate the two materializations independently.
        cells = [gap, 0]
        for a in shifts(gap, cells):
            for b in shifts(2, cells):
                x, y, left = rebase("@m", a-gap)
                u, v, right = rebase("@s", b-2)
                mem = [loc(reg, p-bias) for reg, bias in (("@m", a), ("@s", b)) for p in cells]
                opts.append(((x+u, y+v, left+right), mem))
    # Equal addressing prices have the same symbolic copy problem. Retain
    # all nondominated setup prices; keep concrete operand spellings paired.
    groups = {}
    for (c, n, setup), mem in opts:
        shape = tuple(v[1:] for v in mem)
        groups.setdefault(shape, []).append((c, n, (setup, mem)))
    swap = []
    for variants in groups.values():
        for c, n, (setup, mem) in frontier(variants):
            arm, stats = copy_front(start, target, regs+mem, 6, zero)
            attempts.append(dict(setup=setup, operands=[a[0] for a in mem], **stats, front=arm))
            swap.extend((x+c, y+n, setup+q) for x, y, q in arm)
    assert swap
    # The other two exits do not read a winning pointer or even a score.
    keep, counts = copy_front(("?", "M0"), ("M0", None), [regs[0], loc("@m", 0)], 2, zero)
    return list(frontier(swap)), keep, dict(addresses=len(opts), shapes=len(groups),
                                             searches=attempts, no_swap=counts)
