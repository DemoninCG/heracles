/* Score upgrades on the first main use of a quiescence-written score.
 * No board snapshot is consulted. The original H value stays in the
 * release cache; return the chosen value to the appropriate readers. */
enum { XZERO=1, XCURRENTPOS, XPROMOTE, XBIAS, XCAL, XODD, XEVEN, XCAP64, XEND };
static const char *const crossing[] = {
    "", "xzero","current","promote","bias","cal","odd","even","cap64"
};

static int cross_policy(const char *name) {
    for (int k=1;k<XEND;k++) if (!strcmp(crossing[k],name)) return k;
    return 0;
}

static int cross_read(const Board *b, Pair *e, int h, bool q) {
    if (!e->q) return h;
    if (q && cross!=XPROMOTE) return h;
    if (e->purchased) return e->s;
    if (q) return h;
    ++role.prepared;
    e->purchased=1;
    int v;
    if (cross==XZERO) v=h;
    else if (cross==XBIAS) v=h+32;
    else if (cross==XCAL) v=h+clamp(32+(h>>3),-160,160);
    else {
        ++role.paid;
        v=once(b);
        if (cross==XODD || cross==XEVEN) {
            assert(!in_check(b,WHITE) && !in_check(b,BLACK));
            Board other=*b;
            other.ep_sq=SQ_NONE;
            other.side^=1;
            int d=teacher(&other)-nnue_eval_board(&other);
            ++role.paid;
            v=h+((v-h)+(cross==XEVEN ? d : -d))/2;
        }
        if (cross==XCAP64) v=h+clamp(v-h,-64,64);
    }
    assert(abs(v)<SCORE_MATE_IN_MAX);
    e->s=(int16_t)v;
    return v;
}

static void cross_turn(Board *b, unsigned cap) {
    if (!memo) memo=calloc(MEMO_N,sizeof(*memo));
    if (!memo) abort();
    memset(memo,0,MEMO_N*sizeof(*memo));
    Result h=cold(b,cap);
    printf("{\"H\":");output(h);
    mixing=true;
    for (cross=1;cross<XEND;cross++) {
        memset(&role,0,sizeof role);
        Result r=cold(b,cap);
        if (cross==XZERO) assert(same(h,r));
        assert(role.unique[2]==role.prepared);
        printf(",\"%s\":[",crossing[cross]);
        print_mv(r.move);
        printf(",%d,%d,%u,%u,%u,%u,%u,%u]",r.score,r.depth,(unsigned)r.nodes,
               role.prepared,role.paid,role.alias,role.clock,role.emergency);
    }
    mixing=false;
    cross=0;
    printf("}\n");
    fflush(stdout);
}
