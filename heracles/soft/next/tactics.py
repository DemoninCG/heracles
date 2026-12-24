"""T: emit the list contract once; leave the ordinary picker for subsequent picks."""
from lab_next import PLAYER, edit, init, screen

GEN = """                sint j;
                cnt = movegen_tactical(b, moves);
                for (j = 0; j < cnt; j++) {
                    scores[j] = score_tactical(b, moves[j]);
                }
                idx = 0;
                stage = STG_GOOD_TACT;"""
NEXT = "                    HMove cand = pick_best_move(moves, scores, cnt, idx++);"
QGEN = """        if (n > 1) {
            for (i = 0; i < n; i++) {
                scores[i] = (moves[i] == tt_move) ? -30000 : score_tactical(b, moves[i]);
            }
        }"""
QNEXT = "        HMove m = (n > 1) ? pick_best_move(moves, scores, n, i) : moves[0];"
HAND = """
static inline void first_tactical(const Board *b, HMove *moves, int16_t *scores, int n, HMove skip)
{
    int best = 0;
    int16_t high = -32768;
    for (int j = 0; j < n; ++j) {
        int16_t value = moves[j] == skip ? -30000 : score_tactical(b, moves[j]);
        scores[j] = value;
        if (value > high) {
            high = value;
            best = j;
        }
    }
    if (best) {
        HMove m = moves[best];
        moves[best] = moves[0];
        moves[0] = m;
        scores[best] = scores[0];
        scores[0] = high;
    }
}
"""


def install(src, code=HAND, sites=("main",)):
    path = src/"engine/search.c"
    marker = "extern HMove    pick_best_move_m68k"
    edit(path, "#ifdef __m68k__\n"+marker, code+"\n#ifdef __m68k__\n"+marker)
    if "main" in sites:
        edit(path, GEN, """                cnt = movegen_tactical(b, moves);
                if (cnt) first_tactical(b, moves, scores, cnt, MV_NONE);
                idx = 0;
                stage = STG_GOOD_TACT;""")
        edit(path, NEXT, """                    HMove cand = idx ? pick_best_move(moves, scores, cnt, idx) : moves[0];
                    ++idx;""")
    if "q" in sites:
        edit(path, QGEN, "        if (n > 1) first_tactical(b, moves, scores, n, tt_move);")
        edit(path, QNEXT, """        HMove m = (n > 1 && (i || q_in_chk)) ? pick_best_move(moves, scores, n, i) : moves[0];""")


if __name__ == "__main__":
    init()
    screen(PLAYER, "hand", install)
