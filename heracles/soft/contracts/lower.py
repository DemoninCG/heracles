"""Realize verified entry contracts as inline decisions and MC68000 loops."""
import json
from itertools import product

from arena import edit
from language import expr, parse, prove


def scan_program(t):
    """Compare all primary fields and pointer-update schedules allowed by t.

    A word DBEQ exits with the last comparison's Z. SUBQ on An preserves
    CCR; SUBQ on Dn would not. Stride 1 can use predecrement addressing.
    """
    kind, _, _, step, primary = t
    both = kind == "scan"
    planes = ("hi", "lo") if primary == "auto" else (primary,)
    # body, key load, pointer scaling, displacement update, second compare.
    # The static ranking prices a mismatch (over 99.8% of observed visits).
    options = []
    for plane, pre in product(planes, (False, True) if step == 1 and not both else (False,)):
        cmp = (8 if plane == "hi" else 14)+2*pre
        control = (8+10 if both else 10)+(0 if pre else 8*(1+both))
        setup = (12 if plane == "hi" else 16)+(4 if plane == "hi" else 8)
        if both:
            setup = 40
        options.append((setup*375273+(cmp+control)*3933272, plane, pre))
    _, plane, pre = min(options)
    fields = [plane]+(["hi" if plane == "lo" else "lo"] if both else [])
    declarations, operands, keys, steps, compares = [], [], [], [], []
    for j, part in enumerate(fields):
        typ, width, suffix, stride = ("uint16_t", "w", "_hi", 2) if part == "hi" else ("uint32_t", "l", "", 4)
        declarations.append(f"const {typ} *v{j} = &brd->hist_hash{suffix}[first]+{int(pre)};")
        operands.append(f'[v{j}] "+&a"(v{j})')
        keys.append(f'[k{j}] "d"(brd->hash{suffix})')
        compares.append(f"cmp.{width} "+("-" if pre else "")+f"(%[v{j}]),%[k{j}]")
        if not pre:
            steps.append(f"subq.l #{step*stride},%[v{j}]")
    # For two-plane predecrement, an early miss would also need to
    # bump the skipped pointer. Use explicit updates for exact scans.
    assert not (both and pre)
    ins = [".K%=next:", compares[0]]
    if both:
        ins += ["bne.s .K%=skip", compares[1], "beq.s .K%=hit", ".K%=skip:", *steps,
                "dbra %[cnt],.K%=next", ".K%=hit:"]
    else:
        ins += [*steps, "dbeq %[cnt],.K%=next"]
    ins.append("seq %[found]")
    body = '\\n\\t"\n        "'.join(ins)
    value = "!!found" if both else "found && p3_again(brd)"
    return f"""uint16_t first = {expr(t[1])};
    uint16_t cnt = (uint16_t)({expr(t[2])}-1);
    uint8_t found;
    {' '.join(declarations)}
    __asm__ volatile (
        "{body}"
        : [found] "=&d"(found), [cnt] "+&d"(cnt), {', '.join(operands)}
        : {', '.join(keys)}
        : "cc", "memory");
    return {value};"""


def branch(task, t):
    if t[0] == "if":
        a, b = (branch(task, x) for x in t[2:])
        return f"if ({expr(t[1])}) {{\n{a}\n}} else {{\n{b}\n}}"
    if task == "R":
        if type(t) is str:
            return "return "+dict(yes="1", no="0", slow="p3_again(brd)")[t]+";"
        return scan_program(t)
    if t == "keep":
        return "return 0;"
    if t == "slow":
        return """Score lo = (Score)(d-29000), hi = (Score)(28999-d);
    if (*pa < lo) *pa = lo;
    if (*pb > hi) *pb = hi;
    return *pa >= *pb;"""
    if t[0] == "exit":
        return f"*pa = (Score){expr(t[1])}; return 1;"
    return f"""*pa = (Score){expr(t[1])};
    *pb = (Score){expr(t[2])};
    return *pa >= *pb;"""


def block(task, tree):
    if task == "R":
        return """_Static_assert(MAX_GAME_HIST == 512, "P3 history");
static int __attribute__((noinline)) p3_again(const Board *brd)
{
    return is_repetition_or_fifty(brd);
}
static inline __attribute__((always_inline)) int p3_rep(const Board *brd)
{
    uint16_t h = brd->halfmove, p = brd->ply;
    """+branch(task, tree)+"\n}\n"
    return """_Static_assert(MAX_PLY == 64 && SCORE_MATE == 29000 && sizeof(Score) == 2, "P3 limits");
static inline __attribute__((always_inline)) int p3_window(Score *pa, Score *pb, uint16_t d)
{
    uint16_t a = (uint16_t)*pa, b = (uint16_t)*pb;
    """+branch(task, tree)+"\n}\n"


def helper(op):
    cast = "(int16_t)" if op[0] == "s" else ""
    cond = "<" if op[1:] == "min" else ">"
    return f"""static inline __attribute__((always_inline)) uint16_t p3_{op}(uint16_t x, uint16_t y)
{{ return {cast}x {cond} {cast}y ? x : y; }}
"""


def verified(trees):
    for task, tree in trees.items():
        assert tree == parse(task, json.dumps(tree, separators=(",", ":")))
        assert prove(task, tree)["proof"] == "unsat"
    bodies = "".join(block(k, trees[k]) for k in sorted(trees))
    functions = "".join(helper(op) for op in ("smin", "smax", "umin", "umax") if "p3_"+op in bodies)
    return functions+bodies


def install(src, trees):
    functions = verified(trees)
    s = src/"engine/search.c"
    if "R" in trees:
        text = s.read_text()
        assert text.count("is_repetition_or_fifty(b)") == 3
        s.write_text(text.replace("is_repetition_or_fifty(b)", "p3_rep(b)"))
    if "W" in trees:
        for n in (8, 12):
            pad = " "*n
            original = "\n".join(pad+line for line in (
                "Score mate_lo = (Score)(-SCORE_MATE + ply);",
                "Score mate_hi = (Score)(SCORE_MATE - ply - 1);",
                "if (alpha < mate_lo) alpha = mate_lo;",
                "if (beta > mate_hi) beta = mate_hi;",
                "if (alpha >= beta) return alpha;"))
            edit(s, original, "#ifdef __m68k__\n"+pad+"if (p3_window(&alpha, &beta, ply)) return alpha;\n"
                 "#else\n"+original+"\n#endif")
    alias = "#define p3_rep is_repetition_or_fifty\n" if "R" in trees else ""
    edit(s, '#include "quiet.h"', '#include "quiet.h"\n#ifdef __m68k__\n'+functions+"#else\n"+alias+"#endif")
