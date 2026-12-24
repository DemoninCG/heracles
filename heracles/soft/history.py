"""Compile exact replacements across H64/I1 history producers and consumers."""
from functools import lru_cache
from itertools import product
from pathlib import Path
import subprocess as sp
import tempfile

from joins import IDENTITY, MC68, Library, pareto
from player import HERE, OUT, edit, guarded, restore, save


def instruction(token):
    if token in ("swap", "ext", "add"):
        return {"swap": "swap %0", "ext": "ext.l %0", "add": "add.l %0,%0"}[token]
    op = dict(A="asr", U="lsr", S="lsl", L="rol", R="ror")[token[0]]
    return f"{op}.l #{token[1:]},%0"


@lru_cache(None)
def quotient(shift, bound, uses):
    """Push an exact power of two through a signed product, then reopen
    two levels of the shift tree. The low word is the only live output.
    The outside move+shift is paid once, the inside sequence per cell.
    """
    lib = Library(MC68, 2)
    pool = {}
    for scale in range(17-shift):
        if bound << scale > 32767:
            continue
        amount = shift+scale
        goal = IDENTITY[amount:amount+16]
        # A nominal four-bit shift followed by two more immediate shifts.
        # The first join can feed a new instruction into the second.
        tree = (("A4", "A4"), f"A{amount-8}")
        for window in (0, 1, 2):
            # Preserve every repair the remaining ancestors can reach.
            # Repricing the archived arithmetic menu must still reproduce
            # the original nominations byte for byte.
            for code in lib.tree(tree, window, policy="depth"):
                assert lib.effect(code)[:16] == goal
                inner, size = lib.price(code)
                prepare = 0 if not scale else 4 + (4 if scale == 1 else 6+2*scale)
                pool[scale, window, code] = (prepare+uses*inner, size*uses+(4 if scale else 0))
        direct = min(lib.generate(goal, 16), key=lib.price)
        assert min(lib.price(c) for s, k, c in pool if s == scale and k == 2) == lib.price(direct)

    def unpack(key):
        scale, window, code = key
        return dict(scale=scale, k=window, code=code, price=pool[key])

    def best(options):
        return unpack(next(pareto(options, pool.get)))

    return dict(shift=shift, bound=bound, uses=uses,
                rigid=best(p for p in pool if p[0] == p[1] == 0),
                soft=best(p for p in pool if p[0] == 0),
                lift=best(pool), frontier=[unpack(i) for i in pareto(pool, pool.get)])


def helper(name, plan):
    code = "\\n\\t".join(["muls.w %1,%0", *map(instruction, plan["code"])])
    shift = plan["shift"]+plan["scale"]
    return f"""static inline int16_t {name}(int16_t h, int16_t factor)
{{
#ifdef __m68k__
    /* Scratch Dn only. MULS consumes the low word and defines all 32
     * bits. The C result observes only the low word; CCR is dead. */
    __asm__ ("{code}" : "+d"(h) : "d"(factor) : "cc");
    return h;
#else
    return (int16_t)(((int32_t)h * factor) >> {shift});
#endif
}}
"""


def install_math(src, mode):
    """History uses 2^13. Correction reuses the grammar with a 2^10 denominator."""
    search, cont, corr = (src/"engine"/name for name in ("search.c", "continuation.h", "correction.h"))
    plans = {}
    for name, shift, bound, uses in (("h_decay", 13, 1200, 3), ("c_decay", 10, 256, 2)):
        plan = quotient(shift, bound, uses)[mode]
        plans[name] = dict(shift=shift, **plan)
    h, c = plans.values()
    # Signs are known at the call sites. Positive updates can only
    # saturate at +8000, negative ones at -8000. The differential build
    # checks each cell with the original code, even after a collision.
    text = search.read_text()
    original = text[text.index("static inline void update_history"):text.index("static int is_insufficient")]
    replacement = helper("h_decay", h)+"""
static inline void history_cell(int16_t *cell, int16_t bonus, int16_t factor, int reward)
{
    int16_t value = (int16_t)(*cell + bonus - h_decay(*cell, factor));
    if (reward) {
        if (value > 8000) value = 8000;
    } else if (value < -8000) value = -8000;
#ifdef SOFT_CHECK
    int16_t expected = *cell;
    update_history(&expected, bonus);
    if (value != expected) abort();
#endif
    *cell = value;
}

"""
    edit(search, original, "#ifdef SOFT_CHECK\n"+original+"#endif\n"+replacement)
    edit(search, "update_history(&g_ctx.cap_hist[moved_pc][MV_TO64(m)][cap_vic], bonus);",
         f"history_cell(&g_ctx.cap_hist[moved_pc][MV_TO64(m)][cap_vic], bonus, bonus << {h['scale']}, 1);")
    edit(search, "update_history(&g_ctx.cap_hist[tacts_att[q]][MV_TO64(tacts_tried[q])][tacts_vic[q]], (int16_t)(-bonus));",
         "history_cell(&g_ctx.cap_hist[tacts_att[q]][MV_TO64(tacts_tried[q])][tacts_vic[q]], "
         f"-bonus, bonus << {h['scale']}, 0);")
    edit(cont, "uint16_t one, uint16_t two)", "uint16_t one, uint16_t two, int16_t factor, int reward)")
    for cell in ("g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)]", "continuation[0][one ^ k]",
                 "continuation[1][two ^ k]"):
        edit(cont, f"update_history(&{cell}, bonus);", f"history_cell(&{cell}, bonus, factor, reward);")
    edit(cont, "reward_quiet(b, winner, bonus, one, two);",
         f"int16_t factor = bonus << {h['scale']};\n    reward_quiet(b, winner, bonus, one, two, factor, 1);")
    edit(cont, "reward_quiet(b, tried[i], -bonus, one, two);",
         "reward_quiet(b, tried[i], -bonus, one, two, factor, 0);")
    edit(corr, "static inline void gravity", helper("c_decay", c)+"\nstatic inline void gravity")
    edit(corr, "*cell += bonus - (((int32_t)*cell * magnitude) >> 10);", """int16_t value = *cell + bonus - c_decay(*cell, magnitude);
#ifdef SOFT_CHECK
    if (value != *cell + bonus - (((int32_t)*cell * abs(bonus)) >> 10)) abort();
#endif
    *cell = value;""")
    edit(corr, "int16_t magnitude = bonus < 0 ? -bonus : bonus;",
         f"int16_t magnitude = (bonus < 0 ? -bonus : bonus) << {c['scale']};")
    return plans


def hand(src):
    """Obvious high-word control. Leave signs, clamps and hoisting to GCC."""
    for file, term, shift in (("search.c", "hv * abs_b", 13),
                              ("correction.h", "*cell * magnitude", 10)):
        site = f"(((int32_t){term}) >> {shift})"
        a, b = term.split(" * ")
        tag = f"high{shift}"
        path = src/"engine"/file
        marker = "static inline void "+("gravity" if shift == 10 else "update_history")
        edit(path, marker, f"""static inline int16_t {tag}(int16_t value, int16_t mag)
{{
#ifdef __m68k__
    int16_t factor = mag << {16-shift};
    __asm__ ("muls.w %1,%0\\n\\tswap %0" : "+d"(value) : "d"(factor) : "cc");
    return value;
#else
    return (int16_t)(((int32_t)value * mag) >> {shift});
#endif
}}

"""+marker)
        edit(path, site, f"{tag}({a}, {b})")


def square(i):
    return (i & 7) + 2*(i & 56)


@lru_cache(None)
def addresses():
    """Synthesize a source for the history key, a don't-care row for
    missing predecessors and a disjoint subtable in the quiet decoder.
    Enumerate a superset of pieces (any nonzero nibble).
    """
    events = list(product(range(1, 16), range(64)))
    dest = [(pc << 6) | to for pc, to in events]
    need = [(pc << 11) | (to << 5) for pc, to in events]
    shifts = [n for n in range(16) if [d << n for d in dest] == need]
    shift, = shifts
    # Every write to either continuation bank has this form. Reads of
    # never-written cells are guaranteed zero, including between games.
    written = {a ^ b for a in need for b in dest}
    assert max(written) < 32768
    missing = next(n for n in range(32768) if all((n ^ b) not in written for b in dest))

    # Centered raw move table. Include all flags written by board_init_tables,
    # even when the move could never be generated. Try an additive base for
    # the BE adjacent byte pair (piece, 0x88 destination).
    used = {(square(t) << 8) | square(f) | flags | promo
            for f, t, flags in product(range(64), range(64), (0, 8, 2048, 2056))
            for promo in ((0, 128) if t < 8 or t >= 56 else (0,))}
    packed = [(pc << 8) | square(t) for pc, t in events]
    bad = []
    for base in range(0, 0x4000-max(packed), 128):
        clash = next((p for p in packed if base+p in used), None)
        if clash is None:
            break
        bad.append([base, clash])
    else:
        raise ValueError("no placement")
    assert len(set(packed)) == len(packed) and max(packed)+base < 0x4000
    return dict(shift=shift, events=len(dest), writes=len(written), missing=missing,
                used=len(used), base=base, rejected=bad)


def install_keys(src, share, zero, table):
    plan = addresses()
    cont, corr, board = (src/"engine"/name for name in ("continuation.h", "correction.h", "board.c"))
    if share:
        # Both consumers use a real, post-promotion destination, or zero
        # for a null/missing predecessor. A ply can have no accumulator
        # of its own. correction.dest, unlike b->acc, is indexed by ply.
        text = cont.read_text()
        old = text[text.index("static inline uint16_t previous_key"):text.index("static inline uint16_t move_key")]
        edit(cont, old, "#ifdef SOFT_CHECK\n"+old.replace("void previous_keys", "void old_keys")+
             f"""#endif
static inline void previous_keys(const Board *b, int ply, uint16_t *one, uint16_t *two)
{{
    (void)b;
    *one = correction.dest[ply+1] << {plan['shift']};
    *two = correction.dest[ply] << {plan['shift']};
#ifdef SOFT_CHECK
    uint16_t x, y;
    old_keys(b, ply, &x, &y);
    if (x != *one || y != *two) abort();
#endif
}}

""")
    if zero:
        assert plan["missing"] == 0
        edit(cont, "if (quiet_mid && one && two)", "if (quiet_mid)")
        edit(cont, "if (one) value +=", """#ifdef SOFT_CHECK
        if ((!one && continuation[0][key]) || (!two && continuation[1][key])) abort();
#endif
        if (one) value +=""")
    if table:
        offset = plan["base"]
        edit(board, "quiet_mid = raw + 0x4000;", f"""quiet_mid = raw + 0x4000;
        for (pc=1; pc<16; ++pc)
            for (s=0; s<64; ++s)
                quiet_mid[{offset} + (pc << 8) + SQ88_TBL[s]] = (pc << 6) | s;""")
        store = "correction.dest[ply+2] = (a->mv_to_pc << 6) | SQ64_TBL[a->mv_to];"
        edit(corr, store, f"""#ifdef __m68k__
    _Static_assert(offsetof(NnueAcc, mv_to) == offsetof(NnueAcc, mv_to_pc)+1 &&
                   !(offsetof(NnueAcc, mv_to_pc) & 1), "aligned BE key");
    if (quiet_mid) {{
        uint16_t packed;
        __builtin_memcpy(&packed, &a->mv_to_pc, sizeof packed);
        correction.dest[ply+2] = quiet_mid[{offset} + packed];
        return;
    }}
#endif
    {store}""")


def install(src, mode=None, *, share=False, zero=False, table=False):
    plans = install_math(src, mode) if mode else {}
    install_keys(src, share, zero, table)
    return plans


def verify():
    guarded()
    record = dict(addresses=addresses(), arithmetic=[])
    for shift, bound, uses in ((13, 1200, 3), (10, 256, 2)):
        record["arithmetic"].append(quotient(shift, bound, uses))
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        src = restore(Path(tmp))
        install(src, "lift", share=True, zero=True, table=True)
        exe = Path(tmp)/"verify"
        sp.run(["gcc", "-O3", "-std=c99", "-DSOFT_CHECK", "-DC3=3", "-DHERACLES_V33",
                "-DQ_MARGIN=32", "-I", src/"engine", HERE/"cells.c", "-o", exe], check=True)
        record["cells"], record["predecessors"] = map(int, sp.check_output([exe]).split())
        assert record["predecessors"] == (record["addresses"]["events"]+1)**2
    save(OUT/"history.json", record)
    print("Verified cells", record["cells"], "predecessors", record["predecessors"])


if __name__ == "__main__":
    verify()
