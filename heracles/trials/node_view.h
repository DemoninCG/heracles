/* Fixed-size guest window, indexed by count across all passes. All fields
 * are words so a host can compare them independently of ABI and padding. */
#define VIEW(x) x
#ifdef __m68k__
#define VIEW_SIZE 16384
#else
#define VIEW_SIZE 102400
#endif
int16_t view_data[VIEW_SIZE][16];
uint32_t view_start;

static void node_view(Board *b, int ply, int alpha, int beta, int depth, int check)
{
    unsigned k = g_ctx.nodes - 1 - view_start;
    if (k < VIEW_SIZE) {
        int16_t *r = view_data[k];
        TTEntry *e = tt_probe(b->hash, b->hash_hi);
        NnueAcc *a = b->acc;
        r[0] = b->hash >> 16;
        r[1] = b->hash;
        r[2] = b->hash_hi;
        r[3] = ply;
        r[4] = depth;
        r[5] = check;
        r[6] = alpha;
        r[7] = beta;
        r[8] = b->halfmove;
        r[9] = a && a != g_nnue_acc ? (a->mv_from << 8) | a->mv_to : 0;
        r[10] = e ? e->move : 0;
        r[11] = e ? e->score : SCORE_NONE;
        r[12] = e ? e->context : 0;
        r[13] = e ? e->depth : 0;
        r[14] = e ? TT_FLAG(e) : 0;
        r[15] = SCORE_NONE;
    }
}

static void node_eval(Score value)
{
    unsigned k = g_ctx.nodes - 1 - view_start;
    if (k < VIEW_SIZE) view_data[k][15] = value;
}
