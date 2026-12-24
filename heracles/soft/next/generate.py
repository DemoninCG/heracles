"""T and held-out Q. Grow the score/maximum loop into its actual caller.

Both 68000 generators leave A1=sq and have already saved the needed
registers. The main generator also serves Q's min_victim=1 tail call.
The released main-only join uses mode 2, outside the raw tail-call range.
The initial experimental screens used mode 0 (engine callers only).
"""
from itertools import product

from anchors import conditions, flags
from flow import Contract, cheapest, render
from lab_next import PLAYER, OUT, edit, init, load, save, screen
from streams import Region, Streams
from tactics import GEN, NEXT, QGEN, QNEXT, HAND


def reduce_plan(c):
    """Strict signed maximum. Select the back edge with the live flags."""
    count, wins = c["comparisons"]+c["calls"], c["better"]+c["calls"]
    # Every score in the tactical domain beats the initial -32768.
    win_last = c["last_better"]+c["single"]
    lose_last = c["calls"]-win_last
    weights = (count-wins-lose_last, lose_last, wins-win_last, win_last)
    choices = {}
    # Signed comparison can overflow. Validate all flag classes as well
    # as the C comparison, rather than testing only values near zero.
    cases = {-32768, -32767, -30000, -1, 0, 1, 30000, 32766, 32767}
    truth = {flags(a, b): a > b for a, b in product(cases, repeat=2)}
    for op in conditions(next(iter(truth))):
        if all(conditions(f)[op] == better for f, better in truth.items()):
            # DBgt; BLE: fallback on improvement, exit on exhaustion
            choices["db"+op] = [10, 14+10, 12+8+8+10, 12+8+8+14]
        if all(conditions(f)[op] != better for f, better in truth.items()):
            # BLE next; new maximum; next: DBRA
            choices["b"+op] = [10+10, 10+14, 8+8+10, 8+8+14]
    assert set(choices) == {"ble", "dbgt"}
    scores = {k: sum(a*b for a, b in zip(weights, x)) for k, x in choices.items()}
    edge = min(scores, key=scores.get)
    task = Contract(2, 8, 1, 1, "NZV", 6, (0, 4, 7))
    code = [render(ins, 3) for ins in cheapest(task)]
    for n in range(1, 257):
        s = Streams(n, moves=Region("ctx", 32768, 512, 2), scores=Region("ctx", 0, 512, 2, True))
        for i in range(n):
            assert s.consume("moves") == s.consume("scores", write=True)
            s.edge(i+1)
    return dict(weights=weights, choices=choices, clocks=scores, edge=edge, handoff=code)


def header(q):
    # Combine the score and history contribution of a (piece, victim)
    # into one aligned load. The other short table is indexed by to88.
    return """
#ifdef __m68k__
int16_t *const n1_history = &g_ctx.cap_hist[0][0][0];
extern int n1_gen(const Board *, HMove *, int);
extern int n1_gen_q(const Board *, HMove *, int, int);
int movegen_tactical(const Board *b, HMove *moves) { return n1_gen(b, moves, -1); }
""" + ("""
int movegen_tactical_q(const Board *b, HMove *moves, int min_vic)
{
    return n1_gen_q(b, moves, min_vic, -1);
}
""" if q else "") + """
#else
""" + HAND + """
#endif
"""


def scorer(plan):
    head = "\n".join("\t"+line for line in plan["handoff"])
    edge = {"ble": "\tble.s .Nt_next",
            "dbgt": "\tdbgt %d7,.Nt_loop\n\tble.s .Nt_end"}[plan["edge"]]
    return f"""
| D0=n, D4.W=skip (0 main), A0=moves, A1=sq. Offsets are byte offsets.
| Enter inside a generator frame. The first score is always > -32768.
	.globl n1_score
	.type n1_score,@function
n1_score:
	move.w %d0,%d7
	subq.w #1,%d7
	move.w #-32768,%d6
	move.l %a0,-(%sp)
	lea -32768(%a0),%a3
	move.l n1_history,%a4
	lea n1_pair,%a2
	lea n1_to,%a6
.Nt_loop:
	move.w (%a0)+,%d1
	cmp.w %d4,%d1
	beq.s .Nt_skip
	tst.w %d1
	bpl.s .Nt_promo
	move.w %d1,%d2
	and.w #119,%d2
	move.b (%a1,%d2.w),%d2
	lsl.w #5,%d2
	moveq #0,%d3
	move.b -2(%a0),%d3
	and.w #119,%d3
	moveq #0,%d5
	move.b (%a1,%d3.w),%d5
	and.w #7,%d5
	btst #3,%d1
	beq.s .Nt_key
	tst.b %d1
	bmi.s .Nt_key
	moveq #1,%d5
.Nt_key:
	add.w %d5,%d5
	add.w %d5,%d5
	add.w %d5,%d2
	move.l (%a2,%d2.w),%d2
	add.w %d3,%d3
	add.w (%a6,%d3.w),%d2
	move.w (%a4,%d2.w),%d5
	asr.w #5,%d5
	swap %d2
	add.w %d2,%d5
	move.w %d5,%d1
	tst.b -1(%a0)
	bpl.s .Nt_ready
	add.w #1280,%d1
	bra.s .Nt_ready
.Nt_promo:
	move.w #1280,%d1
	bra.s .Nt_ready
.Nt_skip:
	move.w #-30000,%d1
.Nt_ready:
{head}
{edge}
	move.w %d1,%d6
	move.l %a0,%a5
.Nt_next:
	dbra %d7,.Nt_loop
.Nt_end:
	move.l (%sp)+,%a0
	subq.l #2,%a5
	cmpa.l %a0,%a5
	beq.s .Nt_out
	move.w (%a0),%d1
	move.w (%a5),(%a0)
	move.w %d1,(%a5)
	move.w -32768(%a0),-32768(%a5)
	move.w %d6,-32768(%a0)
.Nt_out:
	rts
	.size n1_score,.-n1_score
"""


def install(src, plan, q=False, *, prototype=False):
    assert not q or prototype  # Q missed the transfer gate
    mode = 0 if prototype else 2
    path = src/"engine/search.c"
    marker = "#ifdef __m68k__\nextern HMove    pick_best_move_m68k"
    edit(path, marker, header(q)+"\n"+marker)
    edit(path, GEN, f"""#ifdef __m68k__
                cnt = n1_gen(b, moves, {mode});
#else
                cnt = movegen_tactical(b, moves);
                if (cnt) first_tactical(b, moves, scores, cnt, MV_NONE);
#endif
                idx = 0;
                stage = STG_GOOD_TACT;""")
    edit(path, NEXT, """                    HMove cand = idx ? pick_best_move(moves, scores, cnt, idx) : moves[0];
                    ++idx;""")
    if q:
        edit(path, "            n = movegen_tactical_q(b, moves, min_vic);", """#ifdef __m68k__
            n = n1_gen_q(b, moves, min_vic, tt_move);
#else
            n = movegen_tactical_q(b, moves, min_vic);
#endif""")
        edit(path, QGEN, """#ifndef __m68k__
        if (n > 1) first_tactical(b, moves, scores, n, tt_move);
#endif""")
        edit(path, QNEXT, """        HMove m = (n > 1 && (i || q_in_chk)) ? pick_best_move(moves, scores, n, i) : moves[0];""")
    board = src/"engine/board.c"
    edit(board, "static int tables_ready = 0;", """static int tables_ready = 0;
#ifdef __m68k__
uint32_t n1_pair[128];
uint16_t n1_to[128];
#endif""")
    edit(board, "        CASTLE_MASK[i] = 15;", """        CASTLE_MASK[i] = 15;
#ifdef __m68k__
        int a = i >> 3, v = i & 7;
        n1_pair[i] = ((uint32_t)(256*v-8*(a&7)) << 16) | (1024*a+2*v);
        n1_to[i] = s64*16;
#endif""")
    asm = src/"mac/m68k_hot.S"
    text = asm.read_text()
    start, end = text.index("\t.globl\tmovegen_tactical\n"), text.index("\t.size\tmovegen_tactical_q,")
    gen = text[start:end].replace("movegen_tactical", "n1_gen")
    # A6 supplies the destination table. Bring both saves to 44 bytes;
    # board, move buffer and min_victim are now at identical offsets.
    a, b = gen.split(".mt_done:")
    a = a.replace("%a2-%a5, -(%sp)\t| 10 regs = 40 bytes", "%a2-%a6, -(%sp)")
    a = a.replace("48(%sp)", "52(%sp)").replace("44(%sp)", "48(%sp)")
    b = b[b.index("\t.size\tn1_gen,"):]
    extra = "\tbgt.s .Nt_q\n\tbmi.s .Nt_ret\n" if q else "\tbne.s .Nt_ret\n"
    test = "tst.w" if prototype else "cmp.w #2,"
    done = f""".mt_done:
	move.l %a0,%d0
	move.l 52(%sp),%a0
	sub.l %a0,%d0
	lsr.l #1,%d0
	beq.s .Nt_ret
	{test} 58(%sp)
""" + extra + """	moveq #0,%d4
	bsr.w n1_score
.Nt_ret:
	movem.l (%sp)+,%d2-%d7/%a2-%a6
	rts
"""
    if q:
        done += """.Nt_q:
	cmp.w #1,%d0
	ble.s .Nt_ret
	tst.l 60(%sp)
	bmi.s .Nt_ret
	move.w 62(%sp),%d4
	bsr.w n1_score
	bra.s .Nt_ret
"""
        b = b[:b.index(".mtq_done:")]+".mtq_done:\n\tbra.w .mt_done\n"
    else:
        b = b.replace("n1_gen_q", "movegen_tactical_q")
    endline = text.index("\n", end)
    size = text[end:endline].replace("movegen_tactical_q", "n1_gen_q") if q else text[end:endline]
    asm.write_text(text[:start]+a+done+b+size+"\n"+scorer(plan)+text[endline:])


if __name__ == "__main__":
    init()
    plan = reduce_plan(load(OUT/"census.json")[PLAYER]["budget"]["counts"])
    print(plan, flush=True)
    save(OUT/"reduce.json", plan)
    screen(PLAYER, "grown", lambda src: install(src, plan, prototype=True))
