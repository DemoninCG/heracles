from pathlib import Path
import re
E = Path("/home/corban/heracles/heracles/build/fast35/work/heracles/engine")
s = (E / "search.c").read_text()
def rep(a, b, n=1):
    global s
    assert s.count(a) >= 1, a
    s = s.replace(a, b, n)
rep('AB_LINK SearchCtx g_ctx;', '''#include <stdio.h>
#define STN 120
static unsigned long long st[STN]; static const char *stn[STN];
#define ST(i,name) (st[i]++, stn[i]=name)
#define STA(i,name,v) (st[i]+=(v), stn[i]=name)
#define NORMW(a,z) ((z)-(a)==1 && (z)<SCORE_MATE_IN_MAX && (z)>-SCORE_MATE_IN_MAX && (a)>-SCORE_MATE_IN_MAX && (a)<SCORE_MATE_IN_MAX)
AB_LINK SearchCtx g_ctx;''')
# q entry
rep('''    if (!mode) {
        /* Preserve AB's first poll''', '''    if (NORMW(alpha,beta)) { ST(0,"q zw"); if(!mode) ST(1,"q zw mode0"); if(mode==2) ST(2,"q zw chk"); } else { ST(3,"q pv/abn"); if (!mode) ST(4,"q pv/abn mode0"); }
    if (!mode) {
        /* Preserve AB's first poll''')
rep('''    if (charge_node()) return 0;

    if (ply > 0) {
        if (p3_rep(b)''', '''    int zw = NORMW(alpha,beta);
    if (zw) { ST(10,"ab zw"); if (in_chk) ST(11,"ab zw chk"); if (excl) ST(12,"ab zw excl"); if (b->halfmove>=4) ST(13,"ab zw hm>=4"); if (ply==0) ST(14,"ab zw root"); }
    else { ST(15,"ab pv/abn"); if (beta-alpha==1) ST(16,"ab abn zw"); if (ply==0) ST(17,"ab pv root"); }
    if (charge_node()) return 0;

    if (ply > 0) {
        if (p3_rep(b)''')
rep('''    /* Staged move loop */
    for (;;) {''', '''    if (zw) { ST(20,"zw loop"); if (tt_move) ST(21,"zw loop tt move"); if (in_chk) ST(22,"zw loop chk"); if (depth<=4) ST(23,"zw loop d<=4"); STA(24,"zw loop depth sum",depth); if (depth<=3) ST(25,"zw loop d<=3"); if(depth==1) ST(26,"zw loop d1"); if(depth==2) ST(27,"zw loop d2"); if (k0) ST(28,"zw k0"); if (cm) ST(29,"zw cm"); if (k1) ST(30, "zw k1"); if (threat_sq!=SQ_NONE) ST(31,"zw threat_sq"); if (mate_threat) ST(32,"zw mate threat"); }
    /* Staged move loop */
    for (;;) {''')
rep('''        if (m == MV_NONE) break;
        if (m == excl) continue;''', '''        if (m == MV_NONE) break;
        if (m == excl) continue;
        if (zw) { ST(40,"zw moves considered"); if (MV_IS_TACTICAL(m)) ST(41,"zw considered tact"); if (P6_IN_QUIET) ST(42,"zw considered in quiet stage"); if (m==tt_move) ST(43,"zw considered tt"); if (P22_DEFERRED) ST(44,"zw considered bad cap"); }''')
rep('''                if (!mk) continue;
                legal++;
                g_ctx.move_stack[ply] = m;''', '''                if (zw) ST(50,"zw makes");
                if (!mk) continue;
                legal++;
                if (zw) { ST(51,"zw legal"); if (MV_IS_TACTICAL(m)) ST(52,"zw legal tact"); if (P6_IN_QUIET) ST(53,"zw legal quiet stage"); if (mk==2) ST(54,"zw gives check"); if (legal==1) ST(55,"zw first legal"); }
                g_ctx.move_stack[ply] = m;''')
rep('''                cnt = movegen_tactical(b, moves);
                if (cnt) first_tactical(b, moves, scores, cnt, MV_NONE);''', '''                cnt = movegen_tactical(b, moves);
                if (zw) { ST(60,"zw tact gens"); STA(61,"zw tact gen moves",cnt); if (cnt==0) ST(62,"zw tact gen 0"); if(cnt==1) ST(63,"zw tact gen 1"); }
                if (cnt) first_tactical(b, moves, scores, cnt, MV_NONE);''')
rep('''                            q_pos_end   = q_spec_end + (int)(part & 0xFFFFu);
                            q_neg_start = q_spec_end + (int)(part >> 16);''', '''                            q_pos_end   = q_spec_end + (int)(part & 0xFFFFu);
                            q_neg_start = q_spec_end + (int)(part >> 16);
                            if (zw) { ST(70,"zw quiet gens"); STA(71,"zw quiet gen moves",cnt); STA(72,"zw quiet positives",part&0xffff); STA(73,"zw quiet negatives",cnt-(part>>16)-q_spec_end); STA(74,"zw spec",q_spec_end); }''')
rep('''                    if (cand == tt_move || cand == k0 || cand == k1 || cand == cm) continue;
                    m = cand;''', '''                    if (zw) { ST(75,"zw quiet picks"); if (idx<=q_pos_end) { ST(76,"zw picks pos"); STA(77,"zw pick pos scan", q_pos_end-idx); } else if (idx>q_neg_start) { ST(78,"zw picks neg"); STA(79,"zw pick neg scan", cnt-idx);} }
                    if (cand == tt_move || cand == k0 || cand == k1 || cand == cm) { if (zw) ST(80,"zw quiet pick dup"); continue; }
                    m = cand;''')
rep('''                        if (n_quiets >= lmp_lim) {
                            if (P6_IN_QUIET && idx > q_spec_end) {''', '''                        if (n_quiets >= lmp_lim) {
                            if (zw) ST(81,"zw lmp prune");
                            if (P6_IN_QUIET && idx > q_spec_end) {''')
rep('''                            if (hval < HIST_PRUNE_LIM[depth]) continue;''', '''                            if (hval < HIST_PRUNE_LIM[depth]) { if (zw) ST(82,"zw hist prune"); continue; }''')
rep('''                        if (!p8_call_see_ge(b, m, SEE_Q_MARGIN[depth])) {''', '''                        if (zw) ST(83,"zw quiet see");
                        if (!p8_call_see_ge(b, m, SEE_Q_MARGIN[depth])) {
                            if (zw) ST(84,"zw quiet see prune");''')
rep('''                        if (R > 0 && sc > alpha && !g_ctx.stopped) {''', '''                        if (zw && R>0) { ST(85,"zw R>0"); if (sc>alpha) ST(86,"zw R>0 research"); }
                        if (R > 0 && sc > alpha && !g_ctx.stopped) {''')
rep('''            nsc = (Score)(-via_gate(b,''', '''            if (zw) ST(90,"zw null");
            nsc = (Score)(-via_gate(b,''')
rep('''            v = ab_entry(b, (Score)(sbeta - 1)''', '''            if (zw) ST(91,"zw SE");
            v = ab_entry(b, (Score)(sbeta - 1)''')
rep('''        if (alpha >= beta) {
                            int16_t bonus''', '''        if (alpha >= beta) {
                            if (zw) { ST(95,"zw cutoffs"); if (!is_tact) ST(96,"zw cutoff quiet"); STA(97,"zw cutoff nquiets", n_quiets); STA(98,"zw cutoff ntacts", n_tacts); if (legal==1) ST(99,"zw cutoff first"); }
                            int16_t bonus''')
rep('''#undef P22_HISTORY''', '''    if (zw && best_score < beta) ST(100,"zw loop fail low");
#undef P22_HISTORY''')
Path("search_stat.c").write_text(s)
src = Path("acc_dump.c").read_text()
src = src.replace('#include "nnue_hook.c"', '#include "nnue.c"').replace('#include "search.c"', '#include "search_stat.c"')
a = src.index("static void unpack"); b = src.index("int main")
src = src[:a] + src[b:]
src = src.replace('df = fopen(argv[2], "wb"); ', '').replace('fprintf(stderr, "%lu evals\\n", evn); fclose(df);',
  'unsigned long long N=0; { extern int dummy; } for (int i=0;i<STN;i++) if (stn[i]) fprintf(stderr, "%d\\t%s\\t%llu\\n", i, stn[i], st[i]);')
src = src.replace("static void stat_hook(const void *b, const void *cur, int bkt);", "")
Path("stat_main.c").write_text(src)
