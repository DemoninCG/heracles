/* PROGRAMS */
static int active=-1;

static Score intercept(const Board *b, Score score)
{
    if (active<0) return score;
    const NnueAcc *a = b->acc ? b->acc : g_nnue_acc;
    assert(!a->dirty_w && !a->dirty_b);
    int v=arms[active](b,a,score);
    assert(abs(v)<SCORE_MATE_IN_MAX);
    return v;
}

static void check_fen(const char *fen)
{
    assert(board_set_fen(&live,fen));
    int score=nnue_eval_board(&live);
    printf("%d",score);
    for (unsigned i=0;i<sizeof arms/sizeof *arms;i++) {
        active=i;
        printf(" %d",intercept(&live,score));
    }
    active=-1;
    puts("");
}

static void probe(void)
{
    snapshot();
    printf("[");
    for (active=-1;active<(int)(sizeof arms/sizeof *arms);active++) {
        if (active>=0) printf(",");
        show(fork_search(LIMIT,0,0,0));
    }
    puts("]");
    active=-1;
    restore();
}
