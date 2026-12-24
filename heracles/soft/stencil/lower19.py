"""Partial evaluation of the table-driven non-pawn scans in P13a."""
from fractions import Fraction
import gzip
import hashlib
import json
import re

from traffic19 import PROFILE, counts, lab

ARMS = ("direct", "eager", "search")
LIMIT = 1504
START, END = 0x13706, 0x137c0
ORDER = (6, 5, 3, 4, 2)
FIRST = "\tlea\t.mt_queen_off(%pc), %a3"
LAST = ".mt_done:"


def lift(src):
    asm = (src/"mac/m68k_hot.S").read_text()
    chunk = asm[asm.index(FIRST):asm.index(LAST)]
    tables = dict(re.findall(r"^(\.mt_\w+_off):\s*\.byte\s+([^\n]+)", asm, re.M))
    uses = re.findall(r"lea\s+(\.\w+)\(%pc\),\s*%a3\s+moveq\s+#(\d+),\s*%d4", chunk)
    assert len(uses) == len(ORDER)
    walks = {}
    c = (src/"engine/movegen.c").read_text()
    for p, (label, counter) in zip(ORDER, uses):
        steps = list(map(int, tables[label].split(",")))
        cname = label.removeprefix(".mt_").upper()
        reference, = re.findall(cname+r"\[\d+\]\s*=\s*\{([^}]+)\}", c)
        assert steps == list(map(int, reference.split(",")))
        assert len(steps) == int(counter)+1 and all(0 < abs(s) <= 127 for s in steps)
        walks[p] = steps
    assert chunk.count("dbra\t%d4,") == 3 and chunk.count("beq.s\t.mt_ray") == 1
    return walks, hashlib.sha256(chunk.encode()).hexdigest()


def bound(step):
    """Maximum number of reachable real cells; no observations in the proof."""
    cells = {i for i in range(128) if not i & 0x88}
    lengths = []
    for origin in cells:
        x = origin+step
        n = 0
        while x in cells:
            n += 1
            x += step
        assert -64 <= x < 192
        lengths.append(n)
    return max(lengths)


def width(op):
    if op.endswith(":"):
        return 0
    if op.startswith(("lea ", "dbra ", "cmp.b #", "and.b #", "or.w #")) or ".w ." in op:
        return 4
    return 4 if op.startswith("move.b ") and "(%a" in op and ")+" not in op else 2


def size(ops):
    return sum(map(width, ops))


def fragment(p, d, step, mask):
    """-1 = original target, -2 = displaced leaper. Other bits delay ray coordinates."""
    tag = f".Lr{p}_{d}_"
    out, test, color = tag+"out", tag+"test", tag+"color"
    leap = p in (2, 6)
    code, tails = [], []
    if mask == -1:
        if leap:
            code += [f"moveq #{step},%d2", "add.w %d6,%d2"]
        else:
            code += [f"moveq #{step},%d3", "move.w %d6,%d2", tag+"loop:", "add.w %d3,%d2"]
        code += ["move.b (%a1,%d2.w),%d1"]
        if not leap:
            code += ["beq.s "+tag+"loop"]
    elif leap:
        assert mask == -2
        code += [f"move.b {step}(%a4),%d1"]
    else:
        stop = bound(step)
        assert 0 <= mask < 1 << (stop-1)
        for k in range(1, stop+1):
            delta = k*step
            assert -128 <= delta <= 127
            carry = f"moveq #{delta},%d2"
            delayed = bool(mask & (1 << (k-1)))
            if not delayed:
                code += [carry]
            code += [f"move.b {delta}(%a4),%d1"]
            if k < stop:
                dest = tag+str(k) if delayed else test
                code += ["bne.s "+dest]
                if delayed:
                    # MOVEQ would kill the sign. Test it before materializing.
                    tails += [dest+":", "bmi.s "+out, carry, "bra.s "+color]
        code += [test+":"]
    code += ["ble.s "+out, color+":", "and.b %d4,%d1", "cmp.b %d5,%d1", "bne.s "+out]
    if mask == -2:
        code += [f"moveq #{step},%d2"]
    if mask != -1:
        code += ["add.w %d6,%d2"]
    code += ["lsl.w #8,%d2", "or.w %d0,%d2", "move.w %d2,(%a0)+"]
    return code+(["bra.s "+out]+tails if tails else [])+[out+":"]


def region(walks, mode, choices):
    code = ["moveq #8,%d4"]
    base = ["lea (%a1,%d6.w),%a4"] if mode != "direct" else []
    code += base
    for p, steps in walks.items():
        if p == 5:
            code += ["subq.w #2,%d7", "bmi.w .mt_done", ".mt_np_loop:",
                     "moveq #0,%d6", "move.b (%a2)+,%d6", "move.w %d6,%d0", "or.w #0x8000,%d0",
                     "move.b (%a1,%d6.w),%d1", "and.b #7,%d1"]+base
            for pt in (2, 3, 4):
                code += [f"cmp.b #{pt},%d1", f"beq.w .Lp19_{pt}"]
        code += [f".Lp19_{p}:"]
        for d, step in enumerate(steps):
            code += fragment(p, d, step, choices[f"{p}:{d}"])
        if p != 6:
            code += ["dbra %d7,.mt_np_loop"]
            if p != ORDER[-1]:
                code += ["bra.w .mt_done"]
    return code


def price(mask, limit, k, c):
    # k is the first contact, 1-based. c=sentinel, empty, own, enemy.
    if mask == -1:
        cost = 8+14 if not limit else 8+28*k-2
    elif mask == -2:
        cost = 12
    else:
        taken = min(k, limit)
        cost = 24*taken-4*(mask & ((1 << taken)-1)).bit_count()
        cost += 2 if taken < limit else -8
        if mask & (1 << (taken-1)) and c >= 2:
            cost += 14
    cost += 10 if c < 2 else 8+4+4+(10 if c == 2 else 8)
    if c == 3:
        cost += 22+4+8+{-2: 8, -1: 0}.get(mask, 4)
        if mask > 0:
            cost += 10
    return cost


def menus(walks, stats):
    options = {}
    for p, steps in walks.items():
        for d, step in enumerate(steps):
            rows = [(k, c, n) for (piece, i, k, c), n in stats.items() if (p, d) == (piece, i)]
            limit = 0 if p in (2, 6) else bound(step)
            masks = [-1, *range(1 << (limit-1))] if limit else [-1, -2]
            options[f"{p}:{d}"] = [(size(fragment(p, d, step, m)),
                                     sum(n*price(m, limit, k, c) for k, c, n in rows), m) for m in masks]
    return options


def frontier(paths):
    best = None
    for item in sorted(paths):
        if best is None or item[1] < best:
            best = item[1]
            yield item


def compose(options, room):
    # The caller buys the base unconditionally. Only rays can still choose the recurrence.
    choices = [list(frontier([r for r in menu if r[2] == -2] if len(menu) == 2 else menu))
               for menu in options.values()]
    dp = [(0, 0, ())]
    joins = 0
    for menu in choices:
        joins += len(dp)*len(menu)
        dp = list(frontier((a+x, b+y, path+(m,)) for a, b, path in dp for x, y, m in menu))
    y, x, path = min((y, x, p) for x, y, p in dp if x <= room)
    # Independent greedy control: best marginal clocks per byte, no backtracking.
    indices = [0]*len(choices)
    def greedy():
        return [c[i] for c, i in zip(choices, indices)]
    while True:
        current = greedy()
        left = room-sum(r[0] for r in current)
        bids = [(Fraction(b-y, x-a), -i, -j) for i, (a, b, _) in enumerate(current)
                for j, (x, y, _) in enumerate(choices[i]) if a < x <= a+left]
        if not bids:
            break
        _, i, j = max(bids)
        indices[-i] = -j
    loss = 0
    # Lower bound for individual-price heuristics: the unbudgeted optimum.
    for menu in choices:
        loss += min(r[1] for r in menu)
    return dict(choices=dict(zip(options, path)), size=x, clocks=y, room=room, floor=loss,
                greedy=dict(size=sum(r[0] for r in greedy()), clocks=sum(r[1] for r in greedy())),
                joins=joins, points=[[a, b] for a, b, _ in dp], candidates=sum(map(len, options.values())))


def design(src, data):
    walks, cut = lift(src)
    stats = counts(data)
    options = menus(walks, stats)
    simple = {key: -1 for key in options}
    eager = {key: -2 if len(v) == 2 else 0 for key, v in options.items()}
    extra = size(region(walks, "eager", eager))-sum(next(x for x, _, m in menu if m == eager[k])
                                                   for k, menu in options.items())
    dp = compose(options, END-START+LIMIT-extra)
    pc = json.loads(gzip.decompress(PROFILE.read_bytes()))
    hits = lambda addr: sum(s["counts"][str(addr)][1] for s in pc["suites"].values())
    old = sum(v[2] for s in pc["suites"].values() for a, v in s["counts"].items() if START <= int(a) < END)
    # Carry forward the unchanged subq/bmi, non-pawn dispatch through AND,
    # DBRA on pieces and the existing unconditional exit except for knight.
    same = sum(v[2] for s in pc["suites"].values() for a, v in s["counts"].items()
               if 0x1372c <= int(a) < 0x13744 or int(a) in (0x13790, 0x13794, 0x137bc))
    same += 4*hits(START)
    for a in (0x13748, 0x1374e, 0x13754):
        same += 8*hits(a)+10*(hits(a)-hits(a+2))+12*hits(a+2)
    plans = {}
    for mode, selectors in zip(ARMS, [simple, eager, dp["choices"]]):
        ops = region(walks, mode, selectors)
        growth = size(ops)-(END-START)
        assert growth <= LIMIT, (mode, growth)
        cost = sum(next(y for _, y, m in menu if m == selectors[k]) for k, menu in options.items())
        if mode == "search":
            assert size(ops) == extra+dp["size"] and cost == dp["clocks"] <= dp["greedy"]["clocks"]
        if mode != "direct":
            cost += 12*(hits(START)+hits(0x13732))
        plans[mode] = dict(choices=selectors, growth=growth, clocks=same+cost,
                           saved_ticks=round((old-same-cost)/lab.TICK, 3))
    return dict(walks={str(p): steps for p, steps in walks.items()}, cut=cut, previous=old, dp=dp, plans=plans)


def generate(src, plan, mode):
    walks, cut = lift(src)
    assert cut == plan["cut"] and plan["walks"] == {str(p): s for p, s in walks.items()}
    ops = region(walks, mode, plan["plans"][mode]["choices"])
    path = src/"mac/m68k_hot.S"
    text = path.read_text()
    path.write_text(text[:text.index(FIRST)]+"".join(("" if op.endswith(":") else "\t")+op+"\n"
                    for op in ops)+text[text.index(LAST):])
    return ops
