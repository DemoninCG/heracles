"""r6src.py: new cheap candidates for the second factorial, as run-time constants whose default is today's behaviour. Edits net/src/s_r6 (a copy of s_b1)."""
from pathlib import Path
S = Path(__file__).resolve().parents[1] / "net/src/s_r6"
def ed(f, *rs):
    p = S / f; t = p.read_text()
    for a, b, n in rs: assert t.count(a) == n, (f, t.count(a), a); t = t.replace(a, b)
    p.write_text(t)
ed("rx_params.h", ("TV(aspg, 5)", """TV(aspg, 5)
TV(fhb, 0)      /* a cutoff score counts half beta */
TV(lmrl, 3)     /* reductions from this legal move on */
TV(lmrq, 0)     /* 1: a reduction may end in quiescence */
TV(lmpd, 4)     /* move-count pruning up to this depth */
TV(hpd, 3)      /* history pruning up to this depth */
TV(cxd, 63)     /* check extension up to this depth */
TV(nmpmin, 3)   /* null move from this depth on */
TV(aspb, 0)     /* root fail low: beta to the middle of the window */
TV(aspd, 0)     /* root fail high: search again one ply less deep, up to this often */
TV(imp4, 0)     /* improving: four plies back if two plies back was in check */
TV(kred, 1)     /* killer and countermove: one ply less reduction */
TV(pvr, 1)      /* principal variation: likewise */
TV(chr, 1)      /* checking moves: likewise */
TV(cmat, 0)     /* evaluation correction by material */""", 1))
ed("search.c",
 ("static int16_t RAZOR_MARGIN[3]   = ", "static int16_t RAZOR_MARGIN[3]   = ", 1),
 ("static int16_t HIST_PRUNE_LIM[4] = { 0, -1107, -2214, -3321 };", "static int16_t HIST_PRUNE_LIM[7];", 1),
 ("static int16_t LMP_IMP[5]        = { 3, 4, 8, 13, 19 };", "static int16_t LMP_IMP[7];", 1),
 ("static int16_t LMP_NOIMP[5]      = { 2, 3, 4, 6, 10 };", "static int16_t LMP_NOIMP[7];", 1),
 ("static const int16_t LI[3][5] = { { 3, 3, 7, 11, 16 }, { 3, 4, 8, 13, 19 }, { 3, 5, 10, 16, 23 } };", "static const int16_t LI[4][7] = { { 3, 3, 6, 9, 13, 18, 24 }, { 3, 3, 7, 11, 16, 22, 29 }, { 3, 4, 8, 13, 19, 26, 34 }, { 3, 5, 10, 16, 23, 31, 40 } };", 1),
 ("static const int16_t LN[3][5] = { { 2, 3, 3, 5, 8 }, { 2, 3, 4, 6, 10 }, { 2, 4, 5, 8, 12 } };", "static const int16_t LN[4][7] = { { 2, 2, 3, 4, 6, 9, 12 }, { 2, 3, 3, 5, 8, 11, 15 }, { 2, 3, 4, 6, 10, 14, 18 }, { 2, 4, 5, 8, 12, 17, 22 } };", 1),
 (" LMP_IMP[d] = LI[t_lmpi + 1][d]; LMP_NOIMP[d] = LN[t_lmpn + 1][d];", "", 1),
 ("    for (d = 0; d < 4; d++) HIST_PRUNE_LIM[d] = -t_hprune * d;\n", "    for (d = 0; d < 7; d++) { HIST_PRUNE_LIM[d] = -t_hprune * d < -8000 ? -8001 : -t_hprune * d; LMP_IMP[d] = LI[t_lmpi + 2][d]; LMP_NOIMP[d] = LN[t_lmpn + 2][d]; }\n", 1),
 ("    if (in_chk && ply < g_ctx.root_depth * 2) depth++;", "    if (in_chk && ply < g_ctx.root_depth * 2 && depth <= t_cxd) depth++;", 1),
 ("            improving = static_eval > PLY(ply - 2).ev;\n", "            improving = static_eval > PLY(t_imp4 && ply >= 4 && PLY(ply - 2).ev == EV_NONE ? ply - 4 : ply - 2).ev;\n", 1),
 ("        if (allow_null && depth >= 3 && eval", "        if (allow_null && depth >= t_nmpmin && eval", 1),
 # move count and history pruning by depth
 ("                    depth <= 4 && best_score > -SCORE_MATE_IN_MAX) {", "                    depth <= (t_lmpd > 4 ? t_lmpd : 4) && best_score > -SCORE_MATE_IN_MAX) {", 2),
 ("if (n_quiets >= lmp_lim || (!RX(RX_R1D) && static_eval + RX_FUT(depth) <= alpha)) prune_quiets = 1;", "if (n_quiets >= lmp_lim || (!RX(RX_R1D) && depth <= 4 && static_eval + RX_FUT(depth) <= alpha)) prune_quiets = 1;", 2),
 ("                    if (!is_special_quiet && depth <= 4) {\n                        sint lmp_lim", "                    if (!is_special_quiet && depth <= t_lmpd) {\n                        sint lmp_lim", 1),
 ("""                    if (!is_special_quiet && depth <= 4) {
#else""", """                    if (!is_special_quiet && depth > 3 && depth <= t_hpd && legal >= 4 && (P22_HISTORY ? m_hist : HISTORY(b->side, m)) < HIST_PRUNE_LIM[depth]) continue;
                    if (!is_special_quiet && depth <= 4) {
#else""", 1),
 # reductions
 ("if (!r1_all && depth >= 3 && legal >= 2) {", "if (!r1_all && depth >= 3 && legal + 1 >= t_lmrl) {", 1),
 ("if (m == k0 || m == k1 || m == cm) r1--;", "if (t_kred && (m == k0 || m == k1 || m == cm)) r1--;", 1),
 ("if (r1 > depth - 2) r1 = depth - 2;", "if (r1 > depth - 2 + t_lmrq) r1 = depth - 2 + t_lmrq;", 1),
 ("if (depth >= 3 && legal >= 3 && !is_tact && (!in_chk", "if (depth >= 3 && legal >= t_lmrl && !is_tact && (!in_chk", 1),
 ("                            if (m == k0 || m == k1 || m == cm) R--;", "                            if (t_kred && (m == k0 || m == k1 || m == cm)) R--;", 1),
 ("R = (int)LMR_TBL[d_idx][m_idx];\n                            if (pv_node) R--;", "R = (int)LMR_TBL[d_idx][m_idx];\n                            if (pv_node) R -= t_pvr;", 1),
 ("                            if (child_chk) R--;\n                            if (in_chk) R -= 2;", "                            if (child_chk) R -= t_chr;\n                            if (in_chk) R -= 2;", 1),
 # cutoff score
 ("        save_bound(b, best_move, best_score, depth, (uint8_t)(flag | (rx_pv ? 128u : 0u)), ply);\n", "        if (t_fhb && flag == TT_LOWER && best_score < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX) best_score = (Score)((best_score + beta) >> 1);\n        save_bound(b, best_move, best_score, depth, (uint8_t)(flag | (rx_pv ? 128u : 0u)), ply);\n", 1),
 # root windows
 ("            int root_chk = in_check(b, b->side);\n", "            int root_chk = in_check(b, b->side), fh = 0;\n", 1),
 ("sc = via_gate(b, alpha, beta, 0, d, root_chk, 1);", "sc = via_gate(b, alpha, beta, 0, d - fh > 1 ? d - fh : 1, root_chk, 1);", 1),
 ("                    failed_low = 1;\n", "                    failed_low = 1; fh = 0;\n                    if (t_aspb && beta < SCORE_INF && alpha > -SCORE_INF) beta = (Score)((alpha + beta) / 2);\n", 1),
 ("                } else if (sc >= beta) {\n                    beta = (Score)(beta + delta);", "                } else if (sc >= beta) {\n                    if (fh < t_aspd && sc < SCORE_MATE_IN_MAX) fh++;\n                    beta = (Score)(beta + delta);", 1))
i = (S / "search.c").read_text(); k = i.index("if (R > depth - 2) R = depth - 2;"); (S / "search.c").write_text(i[:k] + "if (R > depth - 2 + t_lmrq) R = depth - 2 + t_lmrq;" + i[k + len("if (R > depth - 2) R = depth - 2;"):])
ed("continuation.h", ("    int16_t cb = bonus * t_contb / 4, cf", "    int cx = bonus * t_contb / 4; int16_t cb = cx > 4095 ? 4095 : cx < -4095 ? -4095 : cx, cf", 1))
ed("correction.h",
 ("    int16_t cont[16384];\n", "    int16_t cont[16384];\n    int16_t mat[8192];     /* material balance and phase */\n", 1),
 ("#define CORR_CONT(i) correction.cont[i]\n", "#define CORR_CONT(i) correction.cont[i]\n#define CORR_MAT(b) correction.mat[(((b)->mat << 1) ^ ((b)->phase << 8) ^ (b)->side) & 8191]\n", 1),
 ("    if (ci >= 0) c += CORR_CONT(ci);\n", "    if (ci >= 0) c += CORR_CONT(ci);\n    if (t_cmat) c += CORR_MAT(b);\n", 1),
 ("    if (ci >= 0) gravity(&CORR_CONT(ci), bonus, magnitude);\n", "    if (ci >= 0) gravity(&CORR_CONT(ci), bonus, magnitude);\n    if (t_cmat) gravity(&CORR_MAT(b), bonus, magnitude);\n", 1))
print("s_r6 written")
