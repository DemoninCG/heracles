"""Price the producer without the reduction, and unrolling without MOVEM."""
import generate
import neural
from lab_next import OUT, PLAYER, WIDE, edit, init, load, screen
from tactics import NEXT


def producer(src, plan):
    generate.install(src, plan, prototype=True)
    path = src/"engine/search.c"
    edit(path, """                    HMove cand = idx ? pick_best_move(moves, scores, cnt, idx) : moves[0];
                    ++idx;""", NEXT)
    edit(path, """                if (cnt) first_tactical(b, moves, scores, cnt, MV_NONE);""",
         "                for (int j=0; j<cnt; ++j) scores[j] = score_tactical(b, moves[j]);")
    asm = src/"mac/m68k_hot.S"
    full = generate.scorer(plan)
    score = full[:full.index("\tmove.w #-32768,%d6")] + full[full.index("\tlea -32768(%a0),%a3"):]
    score = score[:score.index("\tcmp.w %d6,%d1")] + "\tdbra %d7,.Nt_loop\n" + score[score.index(".Nt_out:"):]
    edit(asm, full, score)


if __name__ == "__main__":
    init()
    plan = load(OUT/"reduce.json")
    screen(PLAYER, "producer", lambda src: producer(src, plan))
    screen(WIDE, "scalar8", lambda src: neural.install(src, neural.schedule(112, 1, 8, False)))
