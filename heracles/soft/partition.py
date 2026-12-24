"""S3. Compose the move decoder, two history addresses and the partition loop."""
from functools import lru_cache
from itertools import permutations, product

from player import edit


def shift_cost(n):
    return 0 if not n else 4 if n == 1 else 6+2*n


def rename(x, wires):
    return sum(((x >> i) & 1) << j for i, j in enumerate(wires))


def field_shifts(wires):
    """Collect adjacent or disjoint bits moving by the same signed distance."""
    masks = {}
    for i, j in enumerate(wires):
        masks[j-i] = masks.get(j-i, 0) | (1 << i)
    return masks


def fields(x, wires):
    return sum((x & m) << n if n >= 0 else (x & m) >> -n
               for n, m in field_shifts(wires).items())


def emit_fields(x, wires):
    def term(n, mask):
        part = f"({x} & {mask})"
        return part if not n else f"({part} {'<<' if n > 0 else '>>'} {abs(n)})"
    return " | ".join(term(n, m) for n, m in field_shifts(wires).items())


@lru_cache(None)
def encoding():
    """Solve for the byte displacement 2*C(to,piece), independent of origin.

    The load of the piece clobbers exactly the low byte. Every bit needed
    after the load must survive both shifts, in a distinct nonzero position.
    Complete this injection to a permutation of all 15 continuation bits.
    """
    menu = []
    for transpose, before, after in product((False, True), range(9), range(9)):
        t, f = (7, 1) if transpose else (1, 7)
        if t+before < 8 or t+5+before+after > 15 or not after:
            continue
        if any(8 <= i+before < 16-after for i in range(f, f+6)):
            continue
        live = [t+i+before+after-1 for i in range(6)] + [i+after-1 for i in range(4)]
        if len(set(live)) != 10:
            continue
        spare = sorted(set(range(15))-set(live))
        for order in permutations(spare):
            wires = live+list(order)
            # Break clock ties by the number of fields needed in the prefix LUT.
            menu.append((shift_cost(before)+shift_cost(after), len(field_shifts(wires[5:])),
                         transpose, before, after, wires))
    clocks, parts, transpose, before, after, wires = min(menu)
    assert sorted(wires) == list(range(15)) and transpose
    # The cheap C spelling below must agree with the chosen permutation.
    assert wires[:10] == [8, 9, 10, 11, 12, 13, 0, 1, 2, 3]
    return dict(tried=2*9*9, feasible=len(menu)//120, layouts=len(menu), clocks=clocks,
                parts=parts, transpose=transpose, before=before, after=after, wires=wires)


def verify_keys(plan):
    wires = plan["wires"]
    lut = [fields(d, wires[5:]) for d in range(1024)]
    perm = [rename(x, wires) for x in range(32768)]
    assert sorted(perm) == list(range(32768))
    for d in range(1024):
        assert lut[d] == perm[d << 5]
    for f, t, pc in product(range(64), range(64), range(1, 16)):
        offset = 2*(64*t+f)
        reg = ((offset << plan["before"]) & 0xff00) | pc
        assert (reg << plan["after"]) & 65535 == 2*perm[pc*64+t]
    for d, key in product(range(1024), range(64, 1024)):
        new = lut[d] ^ ((key >> 6) | ((key & 63) << 8))
        assert new == perm[(d << 5) ^ key]
        # A non-null predecessor still cannot write a missing-key cell.
        if d >= 64:
            assert new & 0x40f0
    return lut


# ASR.W #2 sets N and Z, clears V. The sign and whether there is another
# item are sufficient to determine every conditional branch in this grammar.
SIGNS = ("zero", "pos", "neg")
STATES = tuple(product(SIGNS, (False, True)))  # (sign, last)
CC = {"eq": {"zero"}, "ne": {"pos", "neg"}, "mi": {"neg"}, "pl": {"zero", "pos"},
      "gt": {"pos"}, "le": {"zero", "neg"}}


def branches(post):
    """Grow a forward decision chain. A DBcc can consume a zero item and
    loop directly, but only when the fetch has already advanced the pointer.
    On exhaustion the old flags are still live and the counter is -1.
    """
    def grow(left, prefix, fused):
        actions = set(left.values())
        if len(actions) == 1:
            action, = actions
            if action != "done":
                rest = set(SIGNS)-{action}
                if fused:
                    rest.discard("zero")
                for order in permutations(sorted(rest)):
                    yield prefix, (action, *order)
            return
        for cond, match in CC.items():
            taken = {s for s in left if s[0] in match}
            if not taken or len(taken) == len(left):
                continue
            goals = {left[s] for s in taken}
            if len(goals) == 1:
                action, = goals
                yield from grow({s: a for s, a in left.items() if s not in taken},
                                prefix+(("b"+cond, action),), fused)
            other = set(left)-taken
            if post and not fused and {left[s] for s in other} == {"zero"}:
                remain = {s: left[s] for s in taken}
                remain["zero", True] = "done"
                yield from grow(remain, prefix+(("db"+cond, "loop"),), True)
    yield from grow({s: s[0] for s in STATES}, (), False)


def execute(program, sign, count):
    """Execute one transition. Account for DBcc's three separate timings."""
    post, guards, blocks = program
    counter = count-1
    clocks = 0
    action = blocks[0]
    for ins, target in guards:
        if ins.startswith("db"):
            if sign in CC[ins[2:]]:
                clocks += 12
            else:
                counter -= 1
                if counter >= 0:
                    assert target == "loop" and post
                    return "zero", counter+1, clocks+10
                clocks += 14
        elif sign in CC[ins[1:]]:
            clocks += 10
            action = target
            break
        else:
            clocks += 8
    if action == "done":
        assert counter == -1 and post
        return "zero", 0, clocks
    # Include pointer corrections and stores; exclude common score instructions.
    costs = dict(zero=0, pos=44, neg=42) if post else dict(zero=8, pos=48, neg=34)
    clocks += costs[action]
    counter -= 1
    clocks += 10 if counter >= 0 else 14+(10 if action != blocks[-1] else 0)
    return action, counter+1, clocks


def body(program):
    post, guards, blocks = program
    code = [f"\t{ins}\t%d6,.Lch_{dest}" if ins.startswith("db")
            else f"\t{ins}.s\t.Lch_{dest}" for ins, dest in guards]
    for block in blocks:
        code.append(".Lch_"+block+":")
        if block == "neg":
            if post:
                code.append("\tsubq.l\t#2,%a0")
            code.extend(("\tmove.w\t-(%a2),(%a0)", "\tmove.w\t%d5,(%a2)",
                         "\tmove.w\t%d2,-32768(%a2)"))
        if block == "pos":
            # Also correct when i == pos: the two writes simply restore m.
            code.extend(("\tmove.w\t(%a1),"+("-2(%a0)" if post else "(%a0)"),
                         "\tmove.w\t%d5,(%a1)", "\tmove.w\t%d2,-32768(%a1)",
                         "\taddq.l\t#2,%a1"))
        if block != "neg" and not post:
            code.append("\taddq.l\t#2,%a0")
        code.append("\tdbra\t%d6,.Lch_loop")
        if block != blocks[-1]:
            code.append("\tbra.s\t.Lch_done")
    return "\n".join(code)+"\n"


def choose(weights):
    programs = {}
    for post in (False, True):
        for guards, blocks in branches(post):
            program = post, guards, blocks
            prices = []
            for sign, last in STATES:
                n = 1 if last else 2
                action, left, clocks = execute(program, sign, n)
                assert (action, left) == (sign, n-1)
                prices.append(clocks)
            clocks = sum(a*b for a, b in zip(prices, weights, strict=True))
            programs[program] = clocks, prices
    def best(fused):
        allowed = [p for p in programs if any(g[0].startswith("db") for g in p[1]) == fused]
        p = min(allowed, key=lambda p: (programs[p][0], p))
        clocks, costs = programs[p]
        return dict(program=p, tried=len(allowed), clocks=clocks, costs=costs)
    split, fused = best(False), best(True)
    return dict(weights=weights, split=split, fused=fused,
                winner="fused" if fused["clocks"] < split["clocks"] else "split")


def keys(src, asm, plan):
    search, cont, board = (src/"engine"/name for name in ("search.c", "continuation.h", "board.c"))
    wires = plan["wires"]
    edit(board, "static int tables_ready = 0;", """uint16_t ch_prefix[1024];
static int tables_ready = 0;""")
    edit(board, "    tables_ready = 1;", f"""    tables_ready = 1;
    /* Permute the previous-move XOR contribution once at startup. */
    for (i = 0; i < 1024; ++i)
        ch_prefix[i] = {emit_fields('i', wires[5:])};""")
    for m in ("0x4000", "0x4080"):
        edit(board, f"raw[m ^ {m}] = 128*f + 2*t;", f"raw[m ^ {m}] = 128*t + 2*f;")
    for file, side in ((cont, "b->side"), (search, "us"), (search, "b->side"), (search, "b->side ^ 1u")):
        edit(file, f"g_ctx.history[{side}][MV_FROM64(m)][MV_TO64(m)]",
             f"g_ctx.history[{side}][MV_TO64(m)][MV_FROM64(m)]")
    edit(cont, "2*hist[(MV_FROM64(m) << 6) | MV_TO64(m)]",
         "2*hist[(MV_TO64(m) << 6) | MV_FROM64(m)]")
    edit(cont, "static inline void previous_keys", """extern uint16_t ch_prefix[1024];
static inline void previous_keys""")
    for name, offset in (("one", "ply+1"), ("two", "ply")):
        edit(cont, f"*{name} = correction.dest[{offset}] << 5;",
             f"*{name} = ch_prefix[correction.dest[{offset}]];")
    edit(cont, "if (x != *one || y != *two) abort();",
         "if (ch_prefix[x >> 5] != *one || ch_prefix[y >> 5] != *two) abort();")
    edit(cont, "return (b->sq[MV_FROM88(m)] << 6) | MV_TO64(m);",
         "return b->sq[MV_FROM88(m)] | (MV_TO64(m) << 8);")
    assert plan["before"] == plan["after"] == 1
    edit(asm, """\tmove.w\t(%a4,%d0.w),%d0\t\t| 128*from64 + 2*to64
\tmove.w\t(%a3,%d0.w),%d2
\tadd.w\t%d2,%d2
\tandi.w\t#126,%d0
\tmove.w\t%d5,%d1
\tand.w\t%d7,%d1
\tmove.b\t(%a5,%d1.w),%d1
\tlsl.w\t#7,%d1
\tor.w\t%d1,%d0\t\t\t| 128*piece + 2*to64""",
         """\tmove.w\t(%a4,%d0.w),%d0\t\t| 128*to64 + 2*from64
\tmove.w\t(%a3,%d0.w),%d2
\tadd.w\t%d2,%d2
\tadd.w\t%d0,%d0\t\t\t| destination in high byte
\tmove.w\t%d5,%d1
\tand.w\t%d7,%d1
\tmove.b\t(%a5,%d1.w),%d0\t\t| overwrite origin with piece
\tadd.w\t%d0,%d0\t\t\t| 512*to64 + 2*piece""")


def loop(src, asm, program):
    search = src/"engine/search.c"
    edit(search, """    HMove        mv_buf[MAX_PLY][MV_STRIDE];
    int16_t      sc_buf[MAX_PLY][MV_STRIDE];
} SearchCtx;""", """    int16_t      sc_buf[MAX_PLY][MV_STRIDE];
    HMove        mv_buf[MAX_PLY][MV_STRIDE];
} SearchCtx;
_Static_assert(offsetof(SearchCtx, mv_buf) - offsetof(SearchCtx, sc_buf) == 32768,
               "partition_ch signed score displacement");""")
    edit(src/"engine/continuation.h", """    previous_keys(b, ply, &one, &two);
#ifdef __m68k__""", """    previous_keys(b, ply, &one, &two);
#ifdef SOFT_CHECK
    if (count <= 0 || count > MV_STRIDE || (uintptr_t)moves - (uintptr_t)scores != 32768) abort();
#endif
#ifdef __m68k__""")
    edit(asm, """\tmove.l\t52(%sp),%d6
\tsub.l\t%a0,%d6
\tmove.w\t58(%sp),%d0""", """\tmove.w\t58(%sp),%d6\t\t| count > 0; scores = moves - 32768
\tmove.w\t%d6,%d0
\tsubq.w\t#1,%d6""")
    edit(asm, """.Lch_loop:
\tcmpa.l\t%a2,%a0
\tbhs.s\t.Lch_done
\tmove.w\t(%a0),%d5""", ".Lch_loop:\n\tmove.w\t(%a0)"+("+" if program[0] else "")+",%d5")
    text = asm.read_text()
    edit(asm, text[text.index("\tbmi.s\t.Lch_negative"):text.index(".Lch_done:")], body(program))


def install(src, arm, report):
    asm = src/"mac/m68k_hot.S"
    edit(asm, "| Two real predecessors and the quiet decoder are available. Arguments:",
         "| Quiet decoder available. Absent keys address zero cells. Arguments:")
    if arm in ("quiet-keys", "quiet-joint"):
        keys(src, asm, report["address"])
    if arm in ("quiet-loop", "quiet-joint"):
        branch = report["branch"]
        loop(src, asm, branch[branch["winner"]]["program"])
