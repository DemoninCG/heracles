/* Search constants exposed to SPSA in HERACLES_TUNE host builds only.
 * TP(name, X01 default). Release and Mac builds never include this list:
 * they keep the original const tables in search.c / eval.c.
 * heracles/tune/spsa.py parses this file for names and defaults. */
TP(rfp_mul,        75)   /* RFP_MARGIN[d] = rfp_mul * d, d <= 6 */
TP(rfp_imp,        20)   /* subtracted from the RFP margin when improving */
TP(razor_base,    150)   /* RAZOR_MARGIN[d] = base + mul * d, d <= 2 */
TP(razor_mul,     150)
TP(nmp_base,        3)   /* NMP_BASE_R[d] = base + d / div */
TP(nmp_div,         3)
TP(nmp_extracap,    3)   /* cap on (eval - beta) >> 8 */
TP(lmpi1,           4)   /* LMP_IMP[1..4]   */
TP(lmpi2,           7)
TP(lmpi3,          12)
TP(lmpi4,          19)
TP(lmpn1,           3)   /* LMP_NOIMP[1..4] */
TP(lmpn2,           4)
TP(lmpn3,           7)
TP(lmpn4,          10)
TP(fut_base,       90)   /* FUT_MARGIN[d] = base + mul * d, d <= 4 */
TP(fut_mul,       110)
TP(histprune_mul, 1500)  /* HIST_PRUNE_LIM[d] = -mul * d, d <= 3 */
TP(seeq_mul,       50)   /* SEE_Q_MARGIN[d] = -mul * d */
TP(seec_mul,       80)   /* SEE_C_MARGIN[d] = -mul * d */
TP(lazy_base,     450)   /* LAZY_PAD[d] = base + mul * d (AB, d <= 4) */
TP(lazy_mul,       60)
TP(q_lazy,        450)   /* eval_position_lazy material pad (Q stand pat) */
TP(lmr_base,      192)   /* LMR_TBL = (base + ln256(d) ln256(m) / div) >> 8 */
TP(lmr_div,       576)
TP(hb_mul,         16)   /* HIST_BONUS[d] = min(mul * d^2, max) */
TP(hb_max,       1200)
TP(asp_delta,      25)   /* initial aspiration half-width */
TP(q_delta,       180)   /* Q delta-pruning margin */
