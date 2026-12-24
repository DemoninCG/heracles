"""Close the remaining selection loops under four different contracts."""
from time import process_time_ns

from front import compose
import scatter

ARMS = ("stack", "dual", "pair", "local")
ENTRIES = {"stack": "pick_best_move_m68k", "pair": "p2_pick"}
DELTA = 32768
PRIVATE = dict(r="%d0", c="%d1", w="%d2", m="%a0", s="%a1", b="%a2")


def design(key, counts):
    t0 = process_time_ns()
    assert key in ARMS
    paired = key in ("local", "pair")
    stack = key == "stack"
    swap, keep, stats = scatter.solve(DELTA if paired else None, stack)
    counts = [counts["swap"], counts["single"]+counts["unchanged"]]
    # Singleton and no-improvement have identical terminal needs; fold
    # them before charging linked bytes. The optional frame pop is outside.
    fronts = compose((0, 0, ()), [swap, keep], counts)
    _, _, (_, changed, same) = min(fronts)
    body = []
    if stack:
        body.extend(("move.l 4(%sp),@m", "move.w 14(%sp),@c", "move.w 18(%sp),@r"))
    body.extend(("sub.w @r,@c", "add.w @r,@r", "adda.w @r,@m"))
    if not paired and not stack:
        body.append("adda.w @r,@s")
    body.extend(("subq.w #2,@c", "bmi.s .Pkeep"))
    if stack:
        body.extend(("movem.l @w/@b,-(%sp)", "move.l 16(%sp),@s", "adda.w @r,@s"))
    if paired:
        body.append(f"lea -{DELTA}(@m),@s")
    else:
        body.append("move.l @s,@b")
    body.extend(("move.w (@s)+,@r", "moveq #0,@w", ".Ploop:", "cmp.w (@s)+,@r",
                 "dblt @c,.Ploop", "bge.s .Pdone", "move.w -2(@s),@r", "move.l @s,@w",
                 "dbra @c,.Ploop", ".Pdone:", "tst.l @w"))
    if key in ENTRIES:
        body.append("beq.s "+(".Ppop" if stack else ".Pkeep"))
        body.extend(("move.l @w,@s", *changed))
        if stack:
            body.append("movem.l (%sp)+,@w/@b")
        body.append("rts")
        if stack:
            body.extend((".Ppop:", "movem.l (%sp)+,@w/@b"))
        body.extend((".Pkeep:", *same, "rts"))
    else:
        body.extend(("bne.s .Pchange", ".Pkeep:", *same, "bra.s .Pexit", ".Pchange:",
                     "move.l @w,@s", *changed, ".Pexit:"))
    return dict(key=key, stats=stats, front=fronts, body=body, cpu_ns=process_time_ns()-t0)


def render(plan, regs, suffix):
    text = "\n".join(("" if s.endswith(":") else "\t")+s for s in plan["body"])
    for name, reg in regs.items():
        text = text.replace("@"+name, reg)
    assert "@" not in text
    return text.replace(".P", ".P"+suffix)


def machine(plan):
    name = ENTRIES[plan["key"]]
    asm = render(plan, PRIVATE, plan["key"])
    return f"""\t.globl {name}
\t.type {name},@function
{name}:
{asm}
\t.size {name},.-{name}"""


def inline(plan):
    key = plan["key"]
    pair = key == "pair"
    independent = key == "dual"
    # Every mutated input is an early-clobber read/write operand. Do
    # not claim that a memory read is invariant across a selection.
    def var(kind, k, init=""):
        qualifier = "register " if pair else ""
        binding = f' __asm__("{PRIVATE[k][1:]}")' if pair else ""
        return f"    {qualifier}{kind} {k}{binding}{init};\n"
    decl = var("HMove *", "m", " = moves")+var("int16_t", "r", " = (int16_t)start")
    decl += var("int16_t", "c", " = (int16_t)n")+var("uint32_t", "w")
    decl += var("int16_t *", "s", " = scores" if independent else "")
    if independent:
        decl += var("int16_t *", "b")
    else:
        decl += "    (void)scores;\n"
    operands = ['[m] "+&a"(m)', '[r] "+&d"(r)', '[c] "+&d"(c)', '[w] "=&d"(w)']
    if independent:
        operands.extend(('[s] "+&a"(s)', '[b] "=&a"(b)'))
    else:
        operands.append('[s] "=&a"(s)')
    if pair:
        code = "jsr p2_pick"
    else:
        code = render(plan, {k: "%["+k+"]" for k in PRIVATE}, "%=")
        code = code.replace("\t", "").replace("\n", '\\n\\t"\n        "')
    return f"""/* P2: only the four SearchCtx sites. The public routine remains independent. */
static __inline__ __attribute__((always_inline))
HMove pick_best_move(HMove *moves, int16_t *scores, int n, int start)
{{
{decl}    __asm__ volatile (
        "{code}"
        : {', '.join(operands)}
        : : "cc", "memory");
    return (HMove)r;
}}"""


def install(src, plan):
    from workshop import edit
    key = plan["key"]
    hot, search = src/"mac/m68k_hot.S", src/"engine/search.c"
    text = hot.read_text()
    old = text[text.index("\t.globl\tpick_best_move_m68k"):text.index("\n", text.index("\t.size\tpick_best_move_m68k,"))]
    assert search.read_text().count("pick_best_move(moves, scores,") == 4
    assert "offsetof(SearchCtx, mv_buf) - offsetof(SearchCtx, sc_buf) == 32768" in search.read_text()
    if key == "stack":
        edit(hot, old, machine(plan))
    else:
        edit(search, "#define pick_best_move pick_best_move_m68k", inline(plan))
        if key == "pair":
            edit(hot, old, old+"\n"+machine(plan))


if __name__ == "__main__":
    from workshop import OUT, init, load, save
    init()
    counts = load(OUT/"demand.json")["price"]["counts"]
    results = {}
    for key in ARMS:
        plan = design(key, counts)
        print(key, plan["stats"]["addresses"], plan["cpu_ns"], plan["front"], flush=True)
        results[key] = plan
    save(OUT/"plans.json", results)
