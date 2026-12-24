/* Interpreter only. Splice the candidate declarations, quiet and deferred
 * handlers and predicates verbatim. Specify the expected sequence separately. */
#ifdef __m68k__
static int __attribute__((noinline)) p22_case(int kind, int rejected, int bucket, int ply)
{
    static const HMove choices[] = {
        MV_NONE, 0x3121, 0x7060|MF_PROMO_N, 0x7060|MF_PROMO_B, 0x7060|MF_PROMO_R,
        0x7160|MF_PCAP_N, 0x7160|MF_PCAP_B, 0x7160|MF_PCAP_R
    };
    static const HMove duplicates[] = {0x2010, 0x2111, 0x2212, 0x2313};
    HMove tt_move = duplicates[0], k0 = duplicates[1], k1 = duplicates[2], cm = duplicates[3];
    HMove *moves = g_ctx.mv_buf[ply];
    int16_t *scores = g_ctx.sc_buf[ply];
    HMove bad_caps[] = {0x3423|MF_CAPTURE, 0x4433|MF_CAPTURE};
    int n_bad = (kind == 0 || kind >= 10) ? 0 : 2, bad_i = 0;
    int skip_quiets = (kind == 9 || kind == 10);
    int candidate = kind >= 1 && kind <= 7;
    int cnt = rejected + (candidate || skip_quiets), idx = 0;
    int q_pos_end = bucket == 0 ? cnt : 0;
    int q_neg_start = bucket == 2 ? 0 : cnt;
    int16_t expected = bucket == 0 ? 32763 : bucket == 1 ? 0 : -32768;
    for (int j=0; j<rejected; ++j) {
        moves[j] = duplicates[j];
        scores[j] = bucket == 0 ? 32767-j : -1-j;
    }
    moves[rejected] = candidate ? choices[kind] : 0x3121;
    scores[rejected] = bucket == 1 ? 1234 : expected;
    int quiet = candidate || kind == 11;
    void *stage = kind == 11 ? &&P22_DIRECT : &&P6_STG_QUIET;
    int seen = 0;
    for (;;) {
@DECL@
        while (m == MV_NONE) {
            goto *stage;
        P22_DIRECT:
            m = 0x3121;
            stage = &&P6_STG_DONE;
            continue;
@HANDLERS@
@MACROS@
        if (m == MV_NONE) break;
        if (seen >= quiet+n_bad) return 0;
        int deferred = seen >= quiet;
        HMove want = deferred ? bad_caps[seen-quiet] : kind == 11 ? 0x3121 : choices[kind];
        if (m != want || !!(@BAD@) != deferred) return 0;
        if (!MV_IS_TACTICAL(m)) {
            int16_t actual = @HISTORY@ ? m_hist : -2026;
            if (!!(@HISTORY@) != candidate || actual != (candidate ? expected : -2026)) return 0;
        }
        ++seen;
    }
    return seen == quiet+n_bad && bad_i == n_bad &&
           idx == (skip_quiets || kind == 11 ? 0 : cnt);
}

uint64_t check_entries(Board *b, int mode)
{
    if (mode <= 4) return p22_entry_checks(b, mode);
    int n = 0;
    for (int kind=0; kind<12; ++kind)
        for (int rejected=0; rejected<=4; ++rejected)
            for (int bucket=0; bucket<3; ++bucket) {
                if (!p22_case(kind, rejected, bucket, mode == 5 ? 0 : MAX_PLY-1)) return 0;
                ++n;
            }
    return n;
}
#endif
