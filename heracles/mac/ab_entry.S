| ab_entry for the MC68000 (AB_ASM builds only).
| Step 0: GCC 16.1 output for search.c ab_entry (-m68000 -O3 -fomit-frame-pointer
| -fno-ipa-cp-clone -DSEARCH_I16), mechanically imported; is_pseudo_legal.part.0 calls
| go through the global is_pseudo_legal (same result: callers already exclude m == 0).
| Hand edits follow in later steps; each must keep all 299 X01 fixed-work submissions.
| Line comments "search.c:N" refer to engine/search.c at the import revision.
#if defined(AB_ASM)
	.text
	.align	2
	.globl	ab_entry
	.type	ab_entry, @function
ab_entry:
	lea (-452,%sp),%sp	|,
	movem.l #7994,-(%sp)	|,
	move.l 492(%sp),%a6	| b, b
	move.w 496(%sp),128(%sp)	| alpha, %sfp
	move.w 498(%sp),%d4	| beta, beta
	move.l 500(%sp),64(%sp)	| ply_arg, %sfp
	move.w 504(%sp),72(%sp)	| depth, %sfp
	move.w 506(%sp),74(%sp)	| in_chk, %sfp
	move.l 508(%sp),%d3	| allow_null, allow_null
| search.c:261:     __asm__ goto (subq.b #1,pulse_phase\n\tbeq.w %l[poll] : : : cc, memory : poll);
	subq.b #1,pulse_phase
	beq.w .L2073
.L2074:
| search.c:612:     if (ply > 0) {
	tst.w 66(%sp)	| %sfp
	jle .L2316
| board.c:1076:     int i, lim, hm = (int)b->halfmove;
	moveq #0,%d0	| hm
	move.b 439(%a6),%d0	| MEM[(const struct Board *)b_532(D)].halfmove, hm
| board.c:1078:     if (hm >= 100) return 1;
	moveq #99,%d1	|,
	cmp.l %d0,%d1	| hm,
	jlt .L2383
| board.c:1079:     if (hm < 4) return 0;
	moveq #3,%d2	|,
	cmp.l %d0,%d2	| hm,
	jge .L2077
| board.c:1080:     lim = (int)b->ply - hm;
	moveq #0,%d1	| _2121
	move.w 454(%a6),%d1	| MEM[(const struct Board *)b_532(D)].ply, _2121
| board.c:1080:     lim = (int)b->ply - hm;
	move.l %d1,%d2	| _2121, _854
	sub.l %d0,%d2	| hm, _854
| board.c:1081:     if (lim < 0) lim = 0;
	jmi .L2537
.L2078:
| board.c:1084:     i = (int)b->ply - 4;
	move.l %d1,%a2	| _2121, i
	subq.l #4,%a2	|, i
| board.c:1085:     while (i >= MAX_GAME_HIST) i -= 2;
	cmp.w #511,%a2	|, i
	jle .L2079
	move.l %d1,%d5	| _2121, _1638
	lsr.l #1,%d5	|, _1638
	move.l #258,%d0	|, _2141
	sub.l %d5,%d0	| _1638, _2141
	move.l %d0,%a0	| _2141, tmp830
	add.l %d0,%a0	| _2141, tmp830
	lea -6(%a0,%d1.l),%a2	|, i
.L2079:
| board.c:1089:     for (; i >= lim; i -= 2) {
	cmp.l %d2,%a2	| _854, i
	jlt .L2077
| board.c:1086:     h  = b->hash;
	move.l 440(%a6),%d1	| MEM[(const struct Board *)b_532(D)].hash, h
	moveq #0,%d5	| i
	move.w %a2,%d5	| i, i
	add.l %d5,%d5	| i, tmp834
	move.l %d5,%a1	| tmp834, _1910
	add.l %d5,%a1	| tmp834, _1910
	move.l %a6,%d0	| b, _2184
	add.l #456,%d0	|, _2184
	add.l %d0,%a1	| _2184, ivtmp.1643
	lea (2504,%a6),%a0	|, b, _2147
	add.l %d5,%a0	| tmp834, ivtmp.1645
	add.l #2044,%d0	|, _2137
	add.l %d5,%d0	| tmp834, _2143
	sub.l %d2,%a2	| _854, _1885
	move.l %a2,%d2	| _1885, tmp844
	and.w #65534,%d2	|, tmp844
	add.l %d2,%d2	| tmp844, _1883
	sub.l %d2,%d0	| _1883, _1876
.L2081:
| board.c:1090:         if (b->hist_hash[i] == h && b->hist_hash_hi[i] == b->hash_hi) return 1;
	cmp.l (%a1),%d1	| MEM[(long unsigned int *)_1894], h
	jeq .L2538
| board.c:1089:     for (; i >= lim; i -= 2) {
	subq.l #8,%a1	|, ivtmp.1643
	subq.l #4,%a0	|, ivtmp.1645
	cmp.l %d0,%a0	| _1876, ivtmp.1645
	jne .L2081
.L2077:
| search.c:304:     if (b->pwcount[WHITE] || b->pwcount[BLACK]) return 0;
	tst.b 306(%a6)	| MEM[(const struct Board *)b_532(D)].pwcount[0]
	jne .L2082
| search.c:304:     if (b->pwcount[WHITE] || b->pwcount[BLACK]) return 0;
	tst.b 307(%a6)	| MEM[(const struct Board *)b_532(D)].pwcount[1]
	jne .L2082
| search.c:306:         int total = (int)b->npcount[WHITE] + (int)b->npcount[BLACK];
	move.b 288(%a6),%d0	| MEM[(const struct Board *)b_532(D)].npcount[0], _865
| search.c:306:         int total = (int)b->npcount[WHITE] + (int)b->npcount[BLACK];
	moveq #0,%d1	| _868
	move.b 289(%a6),%d1	| MEM[(const struct Board *)b_532(D)].npcount[1], _868
| search.c:306:         int total = (int)b->npcount[WHITE] + (int)b->npcount[BLACK];
	moveq #0,%d2	| _866
	move.b %d0,%d2	| _865, _866
| search.c:306:         int total = (int)b->npcount[WHITE] + (int)b->npcount[BLACK];
	add.l %d2,%d1	| _866, total
| search.c:307:         if (total == 2) return 1;
	moveq #2,%d2	|,
	cmp.l %d1,%d2	| total,
	jeq .L2383
| search.c:308:         if (total == 3) {
	subq.l #3,%d1	|, total
	jeq .L2539
.L2082:
| search.c:615:             Score mate_lo = (Score)(-SCORE_MATE + ply);
	move.w 66(%sp),%d7	| %sfp,
	add.w #-29000,%d7	|,
	move.w %d7,60(%sp)	|, %sfp
| search.c:617:             if (alpha < mate_lo) alpha = mate_lo;
	move.w 128(%sp),%d1	| %sfp,
	cmp.w %d7,%d1	|,
	jgt .L2540
.L2083:
| search.c:616:             Score mate_hi = (Score)(SCORE_MATE - ply - 1);
	move.w #28999,%d2	|,
	sub.w 66(%sp),%d2	| %sfp,
	move.w %d2,104(%sp)	|, %sfp
| search.c:618:             if (beta > mate_hi) beta = mate_hi;
	cmp.w %d2,%d4	|, beta
	jlt .L2541
.L2084:
| search.c:619:             if (alpha >= beta) return alpha;
	move.w 104(%sp),%d5	| %sfp,
	cmp.w 60(%sp),%d5	| %sfp,
	jle .L2072
.L2580:
| search.c:623:     if (ply >= MAX_PLY - 1) return eval_position(b);
	cmp.w #62,66(%sp)	|, %sfp
	jgt .L2542
.L2076:
| search.c:592:     HMove *moves = g_ctx.mv_buf[ply];
	move.w 66(%sp),%a0	| %sfp,
	move.l %a0,112(%sp)	|, %sfp
| search.c:625:     if (in_chk && ply < g_ctx.root_depth * 2) depth++;
	tst.w 74(%sp)	| %sfp
	jeq .L2088
| search.c:625:     if (in_chk && ply < g_ctx.root_depth * 2) depth++;
	move.l g_ctx+49850,%d0	| g_ctx.root_depth, _11
	add.l %d0,%d0	|, _11
| search.c:625:     if (in_chk && ply < g_ctx.root_depth * 2) depth++;
	cmp.l %a0,%d0	|, _11
	jgt .L2543
.L2088:
| search.c:627:     if (depth <= 0) {
	tst.w 72(%sp)	| %sfp
	jle .L2544
| search.c:583:     sint pv_node = (beta - alpha > 1);
	move.w %d4,%a0	| beta, _1
	sub.w 128(%sp),%a0	| %sfp, _1
	move.l %a0,76(%sp)	| _1, %sfp
| search.c:632:         g_ctx.killers[ply + 1][0] = MV_NONE;
	move.l 112(%sp),%a1	| %sfp,
	addq.l #1,%a1	|,
	move.l %a1,108(%sp)	|, %sfp
| search.c:632:         g_ctx.killers[ply + 1][0] = MV_NONE;
	lea g_ctx,%a4	|, tmp1487
	move.l 112(%sp),%d0	| %sfp, tmp870
	lsl.l #2,%d0	|, tmp870
	clr.l 48(%a4,%d0.l)	| MEM <vector(2) short unsigned int> [(short unsigned int *)vectp.1565_1941]
| tt.c:113:     if (!g_tt) return NULL;
	move.l g_tt,%a2	| g_tt, _1105
| tt.c:113:     if (!g_tt) return NULL;
	cmp.w #0,%a2	|, _1105
	jeq .L2497
| search.c:636:     tte = tt_probe(b->hash, b->hash_hi);
	move.w 444(%a6),%d1	| b_532(D)->hash_hi, _20
| tt.c:114:     b = &g_tt[hash & g_mask];
	move.l 440(%a6),%d0	| b_532(D)->hash, _880
	and.l g_mask,%d0	| g_mask, _880
| tt.c:114:     b = &g_tt[hash & g_mask];
	lsl.l #4,%d0	|, _881
| tt.c:114:     b = &g_tt[hash & g_mask];
	add.l %d0,%a2	| _881, b
| tt.c:115:     if (b->e[0].key16 == hash_hi && TT_FLAG(&b->e[0]) != TT_NONE) return &b->e[0];
	cmp.w (%a2),%d1	| b_882->e[0].key16, _20
	jeq .L2545
| tt.c:116:     if (b->e[1].key16 == hash_hi && TT_FLAG(&b->e[1]) != TT_NONE) return &b->e[1];
	cmp.w 8(%a2),%d1	| b_882->e[1].key16, _20
	jne .L2319
.L2581:
	move.b 15(%a2),%d0	| b_882->e[1].flags_age, _889
	and.b #3,%d0	|, _889
| tt.c:116:     if (b->e[1].key16 == hash_hi && TT_FLAG(&b->e[1]) != TT_NONE) return &b->e[1];
	jeq .L2319
| tt.c:116:     if (b->e[1].key16 == hash_hi && TT_FLAG(&b->e[1]) != TT_NONE) return &b->e[1];
	addq.l #8,%a2	|, _1105
.L2092:
| search.c:638:         tt_move = tte->move;
	move.w 2(%a2),54(%sp)	| _1105->move, %sfp
| search.c:639:         if (ply > 0 && !pv_node && tte->depth >= depth) {
	tst.w 66(%sp)	| %sfp
	jle .L2090
| search.c:639:         if (ply > 0 && !pv_node && tte->depth >= depth) {
	moveq #1,%d1	|,
	cmp.l 76(%sp),%d1	| %sfp,
	jge .L2546
| search.c:648:     if (in_chk) {
	tst.w 74(%sp)	| %sfp
	jne .L2097
| search.c:664:             static_eval = eval_position(b);
	move.l %a6,-(%sp)	| b,
	jsr eval_position
	move.w %d0,146(%sp)	| mat_stm, %sfp
| search.c:665:             g_ctx.eval_stack[ply] = static_eval;
	move.l 116(%sp),%d0	| %sfp, tmp1474
	add.l #24726,%d0	|, tmp1474
	add.l %d0,%d0	| tmp1474, tmp1475
	move.w 146(%sp),(%a4,%d0.l)	| %sfp, g_ctx.eval_stack[_4]
| search.c:666:             improving = (ply >= 2 && g_ctx.eval_stack[ply - 2] != SCORE_NONE &&
	addq.l #4,%sp	|,
	cmp.w #1,66(%sp)	|, %sfp
	jeq .L2320
| search.c:666:             improving = (ply >= 2 && g_ctx.eval_stack[ply - 2] != SCORE_NONE &&
	move.l 112(%sp),%d0	| %sfp, tmp1477
	add.l #24724,%d0	|, tmp1477
	add.l %d0,%d0	| tmp1477, tmp1478
	move.w (%a4,%d0.l),%d0	| g_ctx.eval_stack[_1438], _1439
| search.c:666:             improving = (ply >= 2 && g_ctx.eval_stack[ply - 2] != SCORE_NONE &&
	cmp.w #-31000,%d0	|, _1439
	jeq .L2320
| search.c:666:             improving = (ply >= 2 && g_ctx.eval_stack[ply - 2] != SCORE_NONE &&
	cmp.w 142(%sp),%d0	| %sfp, _1439
	slt %d0		| tmp1480
	ext.w %d0	| tmp1479
	neg.w %d0	| tmp1479
	move.w %d0,146(%sp)	| tmp1479, %sfp
.L2111:
| search.c:674:             Score ts = tt_score_to_search(tte->score, ply);
	move.w 4(%a2),%d0	| _1109->score, eval
| tt.h:50:     if (s > SCORE_MATE_IN_MAX)  return (Score)(s - ply);
	cmp.w #28872,%d0	|, eval
	jgt .L2547
| tt.h:51:     if (s < -SCORE_MATE_IN_MAX) return (Score)(s + ply);
	cmp.w #-28872,%d0	|, eval
	jlt .L2548
.L2118:
| search.c:675:             uint8_t fl = TT_FLAG(tte);
	move.b 7(%a2),%d1	| _1109->flags_age, fl
	and.b #3,%d1	|, fl
| search.c:676:             if (fl == TT_EXACT || (fl == TT_LOWER && ts > eval) || (fl == TT_UPPER && ts < eval)) {
	cmp.b #1,%d1	|, fl
	jeq .L2119
| search.c:676:             if (fl == TT_EXACT || (fl == TT_LOWER && ts > eval) || (fl == TT_UPPER && ts < eval)) {
	cmp.b #2,%d1	|, fl
	jeq .L2549
| search.c:676:             if (fl == TT_EXACT || (fl == TT_LOWER && ts > eval) || (fl == TT_UPPER && ts < eval)) {
	cmp.b #3,%d1	|, fl
	jeq .L2550
.L2122:
| search.c:683:     if (!pv_node && !in_chk) {
	moveq #1,%d0	|,
	cmp.l 76(%sp),%d0	| %sfp,
	jge .L2321
.L2329:
| search.c:697:         if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
	clr.w 132(%sp)	| %sfp
| search.c:607:     uint8_t threat_sq = SQ_NONE;
	move.b #-128,87(%sp)	|, %sfp
| search.c:584:     sint improving, mate_threat = 0;
	clr.w 144(%sp)	| %sfp
.L2106:
| search.c:736:     if (depth >= 4 && tt_move == MV_NONE) {
	cmp.w #3,72(%sp)	|, %sfp
	jgt .L2130
.L2136:
	move.l 112(%sp),%d0	| %sfp, _1032
	moveq #9,%d4	|,
	lsl.l %d4,%d0	|, _1032
| search.c:592:     HMove *moves = g_ctx.mv_buf[ply];
	move.l %d0,%a0	| _1032,
	add.l #g_ctx+49854,%a0	|,
	move.l %a0,44(%sp)	|, %sfp
| search.c:593:     int16_t *scores = g_ctx.sc_buf[ply];
	add.l #g_ctx+82622,%d0	|, _1032
	move.l %d0,82(%sp)	| _1032, %sfp
| search.c:740:     k0 = g_ctx.killers[ply][0];
	move.w #11,%a1	|,
	add.l 112(%sp),%a1	| %sfp,
	move.l %a1,138(%sp)	|, %sfp
	move.l %a1,%d0	|, tmp970
	add.l %a1,%d0	|, tmp970
	add.l %d0,%d0	| tmp970, tmp971
	move.w (%a4,%d0.l),88(%sp)	| g_ctx.killers[_4][0], %sfp
| search.c:741:     k1 = g_ctx.killers[ply][1];
	move.l 112(%sp),%d0	| %sfp, tmp973
	add.l %d0,%d0	|, tmp973
	add.l %d0,%d0	| tmp973, tmp974
	move.w 46(%a4,%d0.l),98(%sp)	| g_ctx.killers[_4][1], %sfp
| search.c:742:     if (ply > 0 && g_ctx.move_stack[ply - 1] != MV_NONE) {
	tst.w 66(%sp)	| %sfp
	jle .L2332
.L2579:
| search.c:742:     if (ply > 0 && g_ctx.move_stack[ply - 1] != MV_NONE) {
	move.l 112(%sp),%d0	| %sfp, tmp978
	add.l #24789,%d0	|, tmp978
	add.l %d0,%d0	| tmp978, tmp979
	move.w (%a4,%d0.l),96(%sp)	| g_ctx.move_stack[_91], %sfp
| search.c:742:     if (ply > 0 && g_ctx.move_stack[ply - 1] != MV_NONE) {
	jeq .L2145
| search.c:744:         cm = g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)];
	move.b 436(%a6),%d0	| b_532(D)->side, _94
	eor.b #1,%d0	|, _94
	and.l #255,%d0	|, _95
| search.c:744:         cm = g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)];
	lea SQ64_TBL,%a1	|, tmp1486
	move.w 96(%sp),%d1	| %sfp,
	and.l #119,%d1	|, _96
	move.b (%a1,%d1.l),%d1	| SQ64_TBL[_96], _98
	and.l #255,%d1	|, _98
| search.c:744:         cm = g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)];
	lsl.l #6,%d0	|, tmp988
	add.l %d1,%d0	| _98, tmp989
| search.c:744:         cm = g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)];
	move.w 96(%sp),%d1	| %sfp, _99
	lsr.w #8,%d1	|, _99
	and.l #119,%d1	|, _100
	move.b (%a1,%d1.l),%d1	| SQ64_TBL[_100], _102
	and.l #255,%d1	|, _102
| search.c:744:         cm = g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)];
	lsl.l #6,%d0	|, tmp996
	add.l %d1,%d0	| _102, tmp997
	add.l #150,%d0	|, tmp998
	add.l %d0,%d0	| tmp998, tmp999
	move.w (%a4,%d0.l),96(%sp)	| g_ctx.countermove[_95][_98][_102], %sfp
.L2145:
| search.c:1055:                     if (n_quiets < 64) quiets_tried[n_quiets++] = m;
	clr.w %d4	| skip_quiets
	clr.w 52(%sp)	| %sfp
	clr.w 130(%sp)	| %sfp
	clr.w 124(%sp)	| %sfp
	clr.w 116(%sp)	| %sfp
	clr.w %d5	| n_sp
	clr.w %d7	| idx
	clr.w 122(%sp)	| %sfp
	clr.w 100(%sp)	| %sfp
	clr.w 50(%sp)	| %sfp
	clr.w 106(%sp)	| %sfp
	move.w #-30000,80(%sp)	|, %sfp
	clr.w 126(%sp)	| %sfp
| search.c:961:                 g_ctx.move_stack[ply] = m;
	move.l 112(%sp),%d0	| %sfp, tmp1551
	add.l #24790,%d0	|, tmp1551
	add.l %d0,%d0	| tmp1551, tmp1551
	move.l %d0,118(%sp)	| tmp1551, %sfp
	move.w %d4,40(%sp)	| skip_quiets, %sfp
.L2146:
| search.c:752:         sint have_hist = 0;
	clr.w 62(%sp)	| %sfp
| search.c:751:         int16_t m_hist = 0;
	clr.w 56(%sp)	| %sfp
| search.c:750:         sint is_bad_cap = 0;
	clr.w 48(%sp)	| %sfp
	move.l #.L2149,%a2	|, tmp1549
.L2234:
	cmp.w #8,%d4	|, stage
	jhi .L2147
.L2470:
	moveq #0,%d0	| stage
	move.w %d4,%d0	| stage, stage
	add.l %d0,%d0	| tmp1002
	move.w (%a2,%d0.l),%d0	|, tmp1003
	jmp %pc@(2,%d0:w)	| tmp1003
	.balignw 2,0x284c
	.swbeg	&9
.L2149:
	.word .L2147-.L2149
	.word .L2156-.L2149
	.word .L2155-.L2149
	.word .L2154-.L2149
	.word .L2153-.L2149
	.word .L2152-.L2149
	.word .L2151-.L2149
	.word .L2150-.L2149
	.word .L2148-.L2149
.L2073:
| search.c:264:     pulse_phase = 64;
	move.b #64,pulse_phase	|, pulse_phase
| search.c:265:     g_ctx.nodes += 64u;
	moveq #64,%d0	|,
	add.l %d0,g_ctx+36	|, g_ctx.nodes
| search.c:266:     check_time_slow();
	jsr check_time_slow
| search.c:610:     if (charge_node()) return 0;
	tst.l g_ctx+40	| g_ctx.stopped
	jeq .L2074
.L2383:
| search.c:610:     if (charge_node()) return 0;
	clr.w 60(%sp)	| %sfp
.L2072:
| search.c:1080: }
	move.w 60(%sp),%d0	| %sfp,
	movem.l (%sp)+,#23800	|,
	lea (452,%sp),%sp	|,
	rts	
.L2538:
| board.c:1090:         if (b->hist_hash[i] == h && b->hist_hash_hi[i] == b->hash_hi) return 1;
	move.w 444(%a6),%d7	| MEM[(const struct Board *)b_532(D)].hash_hi,
	cmp.w (%a0),%d7	| MEM[(short unsigned int *)_1875],
	jeq .L2383
| board.c:1089:     for (; i >= lim; i -= 2) {
	subq.l #8,%a1	|, ivtmp.1643
	subq.l #4,%a0	|, ivtmp.1645
	cmp.l %d0,%a0	| _1876, ivtmp.1645
	jne .L2081
	jra .L2077
.L2316:
| search.c:612:     if (ply > 0) {
	move.w %d4,104(%sp)	| beta, %sfp
	move.w 128(%sp),60(%sp)	| %sfp, %sfp
	jra .L2076
.L2319:
| tt.c:113:     if (!g_tt) return NULL;
	sub.l %a2,%a2	| _1105
.L2497:
| search.c:588:     HMove tt_move = MV_NONE;
	clr.w 54(%sp)	| %sfp
.L2090:
| search.c:648:     if (in_chk) {
	tst.w 74(%sp)	| %sfp
	jeq .L2105
.L2097:
| search.c:651:         g_ctx.eval_stack[ply] = SCORE_NONE;
	move.l 112(%sp),%d0	| %sfp, tmp876
	add.l #24726,%d0	|, tmp876
	add.l %d0,%d0	| tmp876, tmp877
	move.w #-31000,(%a4,%d0.l)	|, g_ctx.eval_stack[_4]
	move.w 74(%sp),132(%sp)	| %sfp, %sfp
| search.c:649:         static_eval = SCORE_NONE;
	move.w #-31000,142(%sp)	|, %sfp
| search.c:652:         improving = 0;
	clr.w 146(%sp)	| %sfp
| search.c:607:     uint8_t threat_sq = SQ_NONE;
	move.b #-128,87(%sp)	|, %sfp
| search.c:584:     sint improving, mate_threat = 0;
	clr.w 144(%sp)	| %sfp
.L2589:
| search.c:736:     if (depth >= 4 && tt_move == MV_NONE) {
	cmp.w #3,72(%sp)	|, %sfp
	jle .L2136
	jra .L2130
.L2148:
| search.c:907:                 if (bad_i >= n_bad) {
	move.w 106(%sp),%d1	| %sfp,
	cmp.w 50(%sp),%d1	| %sfp,
	jle .L2233
| search.c:911:                 m = bad_caps[bad_i++];
	move.w 50(%sp),%a0	| %sfp, _222
| search.c:911:                 m = bad_caps[bad_i++];
	add.l %a0,%a0	| _222, tmp1168
	moveq #0,%d2
	add.l %sp,%d2	|,
	add.l %d2,%a0	|, tmp1169
	move.w 232(%a0),%d6	| bad_caps[_222], cand
| search.c:911:                 m = bad_caps[bad_i++];
	addq.w #1,50(%sp)	|, %sfp
| search.c:912:                 is_bad_cap = 1;
	move.w #1,48(%sp)	|, %sfp
| search.c:755:         while (m == MV_NONE) {
	tst.w %d6	| cand
	jeq .L2234
.L2556:
	move.w %d7,%d3	| idx, idx
	move.w %d6,%d0	| cand, _837
	and.w #119,%d0	|, _837
.L2169:
	move.w %d6,%d7	| cand,
	and.w #-32640,%d7	|,
	move.w %d7,68(%sp)	|, %sfp
	move.w %d3,%d7	| idx, idx
.L2173:
| search.c:922:             uint8_t moved_pc = b->sq[MV_FROM88(m)];
	moveq #0,%d2
	move.w %d0,%d2	| _837,
	move.l %d2,%a3	|, _224
| search.c:922:             uint8_t moved_pc = b->sq[MV_FROM88(m)];
	move.b 64(%a6,%a3.l),86(%sp)	| b_532(D)->sq[_224], %sfp
| search.c:923:             sint is_special_quiet = (!is_tact) && (
	tst.w 68(%sp)	| %sfp
	jne .L2235
.L2565:
| search.c:923:             sint is_special_quiet = (!is_tact) && (
	cmp.b #-128,87(%sp)	|, %sfp
	jeq .L2236
| search.c:924:                 (threat_sq != SQ_NONE && MV_FROM88(m) == threat_sq) ||
	clr.w %d2	| _828
	move.b 87(%sp),%d2	| %sfp, _828
	cmp.w %d2,%d0	| _828, _837
	jeq .L2373
.L2236:
| search.c:924:                 (threat_sq != SQ_NONE && MV_FROM88(m) == threat_sq) ||
	move.b 86(%sp),%d0	| %sfp, _827
	and.b #7,%d0	|, _827
	cmp.b #1,%d0	|, _827
	jeq .L2551
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	moveq #1,%d0	|,
	cmp.l 76(%sp),%d0	| %sfp,
	jge .L2525
.L2379:
| search.c:923:             sint is_special_quiet = (!is_tact) && (
	moveq #0,%d3	| iftmp.327_1095
.L2514:
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	clr.b 48(%sp)	| %sfp
.L2237:
| search.c:957:                 uint32_t nodes_before = (ply == 0) ? node_count() : 0u;
	tst.w 66(%sp)	| %sfp
	jne .L2381
.L2567:
| search.c:270: static inline uint32_t node_count(void) { return g_ctx.nodes + (64u - pulse_phase); }
	move.w #64,%a0	|, _609
	add.l g_ctx+36,%a0	| g_ctx.nodes, _609
	moveq #0,%d0	| _754
	move.b pulse_phase,%d0	| pulse_phase, _754
	sub.l %d0,%a0	| _754, _609
	move.l %a0,90(%sp)	| _609, %sfp
.L2259:
| search.c:958:                 sint mk = make_move_search(b, m, &u, in_chk);
	move.w 74(%sp),%a0	| %sfp,
	move.l %a0,-(%sp)	|,
	lea (152,%sp),%a2	|,, tmp1482
	move.l %a2,-(%sp)	| tmp1482,
	move.w %d6,-(%sp)	| cand,
	move.l %a6,-(%sp)	| b,
	jsr make_move_search
| search.c:959:                 if (!mk) continue;
	lea (14,%sp),%sp	|,
	tst.w %d0	| _253
	jeq .L2146
| search.c:960:                 legal++;
	addq.w #1,52(%sp)	|, %sfp
| search.c:961:                 g_ctx.move_stack[ply] = m;
	move.l 118(%sp),%a1	| %sfp,
	move.w %d6,(%a4,%a1.l)	| cand, g_ctx.move_stack[_4]
| search.c:963:                     sint child_chk = mk - 1;
	move.w %d0,%d2	|, child_chk
	subq.w #1,%d2	|, child_chk
| search.c:964:                     if (legal == 1) {
	cmp.w #1,52(%sp)	|, %sfp
	jeq .L2552
| search.c:968:                         if (depth >= 3 && legal >= 3 && !is_tact && !in_chk && !is_special_quiet) {
	cmp.w #2,72(%sp)	|, %sfp
	jle .L2262
| search.c:968:                         if (depth >= 3 && legal >= 3 && !is_tact && !in_chk && !is_special_quiet) {
	cmp.w #2,52(%sp)	|, %sfp
	jle .L2262
| search.c:968:                         if (depth >= 3 && legal >= 3 && !is_tact && !in_chk && !is_special_quiet) {
	move.w 74(%sp),%d0	| %sfp, _520
	or.w 68(%sp),%d0	| %sfp, _520
	tst.w %d0	| _520
	jne .L2262
| search.c:968:                         if (depth >= 3 && legal >= 3 && !is_tact && !in_chk && !is_special_quiet) {
	tst.l %d3	| iftmp.327_1095
	jne .L2262
| search.c:969:                             sint d_idx = (depth < 64) ? depth : 63;
	move.w 72(%sp),%d0	| %sfp, d_idx_641
	cmp.w #63,%d0	|,
	jle .L2263
	moveq #63,%d0	|, d_idx_641
.L2263:
| search.c:971:                             R = (int)LMR_TBL[d_idx][m_idx];
	ext.l %d0	| _271
| search.c:970:                             sint m_idx = (legal < 64) ? legal : 63;
	move.w 52(%sp),%a0	| %sfp, m_idx_642
	cmp.w #63,52(%sp)	|, %sfp
	jle .L2264
	move.w #63,%a0	|, m_idx_642
.L2264:
| search.c:971:                             R = (int)LMR_TBL[d_idx][m_idx];
	lsl.l #6,%d0	|, tmp1246
	add.l #LMR_TBL,%d0	|, tmp1247
	move.l %d0,%a1	| tmp1247,
	move.b (%a1,%a0.w),%d0	| LMR_TBL[_271][_272], _273
| search.c:972:                             if (pv_node) R--;
	moveq #1,%d3	|,
| search.c:972:                             if (pv_node) R--;
	and.w #255,%d0	|, R.336_274
| search.c:972:                             if (pv_node) R--;
	cmp.l 76(%sp),%d3	| %sfp,
	jge .L2266
| search.c:972:                             if (pv_node) R--;
	subq.w #1,%d0	|, prephitmp_2064
.L2266:
| search.c:973:                             if (!improving) R++;
	tst.w 146(%sp)	| %sfp
	jne .L2267
| search.c:973:                             if (!improving) R++;
	addq.w #1,%d0	|, prephitmp_2064
.L2267:
| search.c:974:                             if (mate_threat) R--;
	move.w %d0,%a0	| prephitmp_2064, _281
	sub.w 144(%sp),%a0	| %sfp, _281
| search.c:975:                             if (m == k0 || m == k1 || m == cm) R--;
	cmp.w 88(%sp),%d6	| %sfp, cand
	jeq .L2268
| search.c:975:                             if (m == k0 || m == k1 || m == cm) R--;
	cmp.w 98(%sp),%d6	| %sfp, cand
	jeq .L2268
| search.c:975:                             if (m == k0 || m == k1 || m == cm) R--;
	cmp.w 96(%sp),%d6	| %sfp, cand
	jeq .L2268
.L2269:
| search.c:978:                                 int16_t hval = have_hist ? m_hist : g_ctx.history[b->side ^ 1u][MV_FROM64(m)][MV_TO64(m)];
	tst.w 62(%sp)	| %sfp
	jne .L2270
| search.c:978:                                 int16_t hval = have_hist ? m_hist : g_ctx.history[b->side ^ 1u][MV_FROM64(m)][MV_TO64(m)];
	move.b 436(%a6),%d0	| b_532(D)->side, _283
	eor.b #1,%d0	|, _283
	and.l #255,%d0	|, _284
| search.c:978:                                 int16_t hval = have_hist ? m_hist : g_ctx.history[b->side ^ 1u][MV_FROM64(m)][MV_TO64(m)];
	lea SQ64_TBL,%a1	|, tmp1486
	moveq #0,%d1	| _286
	move.b (%a1,%a3.l),%d1	| SQ64_TBL[_1379], _286
| search.c:978:                                 int16_t hval = have_hist ? m_hist : g_ctx.history[b->side ^ 1u][MV_FROM64(m)][MV_TO64(m)];
	lsl.l #6,%d0	|, tmp1254
	add.l %d0,%d1	| tmp1254, tmp1255
| search.c:978:                                 int16_t hval = have_hist ? m_hist : g_ctx.history[b->side ^ 1u][MV_FROM64(m)][MV_TO64(m)];
	move.w %d6,%d0	| cand, _287
	lsr.w #8,%d0	|, _287
	and.l #119,%d0	|, _288
	moveq #0,%d3	| _290
	move.b (%a1,%d0.l),%d3	| SQ64_TBL[_288], _290
| search.c:978:                                 int16_t hval = have_hist ? m_hist : g_ctx.history[b->side ^ 1u][MV_FROM64(m)][MV_TO64(m)];
	move.l %d1,%d0	| tmp1255, tmp1262
	lsl.l #6,%d0	|, tmp1262
	add.l %d3,%d0	| _290, tmp1263
	add.l #8342,%d0	|, tmp1264
	add.l %d0,%d0	| tmp1264, tmp1265
	move.w (%a4,%d0.l),56(%sp)	| g_ctx.history[_284][_286][_290], %sfp
.L2270:
| search.c:979:                                 R -= (int)(hval >> 11);
	move.w 56(%sp),%d0	| %sfp, _292
	moveq #11,%d1	|,
	asr.w %d1,%d0	|, _292
	move.w %a0,%d3	| _281,
	sub.w %d0,%d3	| _292,
	move.w %d3,134(%sp)	|, %sfp
| search.c:981:                             if (child_chk) R--;
	tst.w %d2	| child_chk
	jeq .L2271
| search.c:981:                             if (child_chk) R--;
	subq.w #1,134(%sp)	|, %sfp
.L2271:
| search.c:982:                             if (R < 0) R = 0;
	move.w 134(%sp),%d0	| %sfp, _444
	jmi .L2553
.L2272:
	move.w 72(%sp),%a0	| %sfp,
	subq.w #1,%a0	|,
	move.w %a0,62(%sp)	|, %sfp
| search.c:986:                         sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));
	move.w 60(%sp),%d1	| %sfp,
	neg.w %d1
	move.w %d1,102(%sp)	|, %sfp
	move.w 60(%sp),%d3	| %sfp,
	not.w %d3
	move.w %d3,136(%sp)	|, %sfp
| search.c:983:                             if (R > depth - 2) R = depth - 2;
	cmp.w %a0,%d0	|, _444
	jlt .L2273
| search.c:986:                         sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));
	pea 1.w
	move.w %d2,-(%sp)	| child_chk,
	move.w #1,-(%sp)	|,
	move.l 116(%sp),-(%sp)	| %sfp,
	move.w %d1,-(%sp)	|,
	move.w %d3,-(%sp)	|,
	move.l %a6,-(%sp)	| b,
	move.l #via_gate,76(%sp)	|, %sfp
	move.l %d2,56(%sp)	|,
	move.l 76(%sp),%a0	| %sfp,
	jsr (%a0)
| search.c:986:                         sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));
	move.w %d0,%d3	| _474, sc
	neg.w %d3	| sc
| search.c:986:                         sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));
	lea (20,%sp),%sp	|,
	move.l 36(%sp),%d2	|,
.L2274:
| search.c:988:                         if (R > 0 && sc > alpha && !g_ctx.stopped) {
	cmp.w 60(%sp),%d3	| %sfp, sc
	jle .L2261
| search.c:988:                         if (R > 0 && sc > alpha && !g_ctx.stopped) {
	tst.l g_ctx+40	| g_ctx.stopped
	jne .L2261
| search.c:995:                             sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
	pea 1.w
	move.w %d2,-(%sp)	| child_chk,
	move.w 68(%sp),-(%sp)	| %sfp,
	move.l 116(%sp),-(%sp)	| %sfp,
	move.w 114(%sp),-(%sp)	| %sfp,
	move.w 150(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	move.l %d2,56(%sp)	|,
	move.l 76(%sp),%a1	| %sfp,
	jsr (%a1)
| search.c:995:                             sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
	move.w %d0,%d3	| _314, sc
	neg.w %d3	| sc
| search.c:995:                             sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
	lea (20,%sp),%sp	|,
	move.l 36(%sp),%d2	|,
.L2275:
| search.c:998:                         if (sc > alpha && sc < beta && !g_ctx.stopped) {
	cmp.w 60(%sp),%d3	| %sfp, sc
	jle .L2261
| search.c:998:                         if (sc > alpha && sc < beta && !g_ctx.stopped) {
	cmp.w 104(%sp),%d3	| %sfp, sc
	jge .L2261
| search.c:998:                         if (sc > alpha && sc < beta && !g_ctx.stopped) {
	tst.l g_ctx+40	| g_ctx.stopped
	jne .L2261
| search.c:999:                             sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
	pea 1.w
	move.w %d2,-(%sp)	| child_chk,
	move.w 68(%sp),-(%sp)	| %sfp,
	move.l 116(%sp),-(%sp)	| %sfp,
	move.w 114(%sp),-(%sp)	| %sfp,
	move.w 118(%sp),%d0	| %sfp,
	neg.w %d0
	move.w %d0,-(%sp)	|,
	move.l %a6,-(%sp)	| b,
	move.l 76(%sp),%a0	| %sfp,
	jsr (%a0)
| search.c:999:                             sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
	move.w %d0,%d3	| _323, sc
	neg.w %d3	| sc
| search.c:999:                             sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
	lea (20,%sp),%sp	|,
.L2261:
| search.c:1004:                 unmake_move(b, &u);
	move.l %a2,-(%sp)	| tmp1482,
	move.l %a6,-(%sp)	| b,
	jsr unmake_move
| search.c:1005:                 if (g_ctx.stopped) return 0;
	addq.l #8,%sp	|,
	tst.l g_ctx+40	| g_ctx.stopped
	jne .L2383
| search.c:1007:                 if (sc > best_score) {
	cmp.w 80(%sp),%d3	| %sfp, sc
	jle .L2281
| search.c:1010:                     if (ply == 0) {
	tst.w 66(%sp)	| %sfp
	jne .L2282
| search.c:1011:                         g_ctx.root_best = m;
	move.l #49838,%a0	|, tmp1280
	move.w %d6,(%a4,%a0.l)	| cand, g_ctx.root_best
| search.c:1012:                         g_ctx.root_score = sc;
	move.l #49840,%a0	|, tmp1282
	move.w %d3,(%a4,%a0.l)	| sc, g_ctx.root_score
| search.c:270: static inline uint32_t node_count(void) { return g_ctx.nodes + (64u - pulse_phase); }
	move.w #64,%a0	|, _487
	add.l g_ctx+36,%a0	| g_ctx.nodes, _487
	moveq #0,%d2	| _759
	move.b pulse_phase,%d2	| pulse_phase, _759
	sub.l %d2,%a0	| _759, _761
| search.c:1013:                         g_ctx.root_best_nodes = node_count() - nodes_before;
	move.l #49846,%a1	|, tmp1284
	sub.l 90(%sp),%a0	| %sfp, _761
	move.l %a0,(%a4,%a1.l)	| _761, g_ctx.root_best_nodes
| search.c:1014:                         if (sc > alpha) {
	cmp.w 60(%sp),%d3	| %sfp, sc
	jle .L2283
| search.c:1015:                             g_ctx.root_best_ok = m;
	move.l #49842,%a0	|, tmp1290
	move.w %d6,(%a4,%a0.l)	| cand, g_ctx.root_best_ok
| search.c:1016:                             g_ctx.root_score_ok = sc;
	move.l #49844,%a0	|, tmp1292
	move.w %d3,(%a4,%a0.l)	| sc, g_ctx.root_score_ok
.L2284:
| search.c:1021:                         if (alpha >= beta) {
	cmp.w 104(%sp),%d3	| %sfp, sc
	jge .L2554
| search.c:1008:                     best_score = sc;
	move.w %d3,80(%sp)	| sc, %sfp
| search.c:1009:                     best_move = m;
	move.w %d6,126(%sp)	| cand, %sfp
| search.c:1020:                         alpha = sc;
	move.w %d3,60(%sp)	| sc, %sfp
.L2281:
| search.c:1054:                 if (!is_tact) {
	tst.w 68(%sp)	| %sfp
	jne .L2305
| search.c:1055:                     if (n_quiets < 64) quiets_tried[n_quiets++] = m;
	cmp.w #64,100(%sp)	|, %sfp
	jeq .L2146
| search.c:1055:                     if (n_quiets < 64) quiets_tried[n_quiets++] = m;
	move.w 100(%sp),%a0	| %sfp, _396
| search.c:1055:                     if (n_quiets < 64) quiets_tried[n_quiets++] = m;
	add.l %a0,%a0	| _396, tmp1454
	lea (360,%sp),%a1	|,,
	move.w %d6,(%a1,%a0.l)	| cand, quiets_tried[_396]
| search.c:1055:                     if (n_quiets < 64) quiets_tried[n_quiets++] = m;
	addq.w #1,100(%sp)	|, %sfp
| search.c:752:         sint have_hist = 0;
	clr.w 62(%sp)	| %sfp
| search.c:751:         int16_t m_hist = 0;
	clr.w 56(%sp)	| %sfp
| search.c:750:         sint is_bad_cap = 0;
	clr.w 48(%sp)	| %sfp
	move.l #.L2149,%a2	|, tmp1549
	jra .L2234
.L2150:
| search.c:888:                 if (idx >= cnt || skip_quiets) {
	cmp.w %d7,%d5	| idx, n_sp
	jle .L2502
| search.c:888:                 if (idx >= cnt || skip_quiets) {
	tst.w 40(%sp)	| %sfp
	jne .L2502
| search.c:896:                         cand = moves[idx++];
	move.w %d7,%a0	| idx, idx
	lea (%a0,%a0.l),%a3	| idx, idx, _2176
| search.c:900:                         m_hist = scores[idx++];
	move.w %d7,%d3	| idx, _2177
	addq.w #1,%d3	|, _2177
| search.c:892:                     if (idx < q_pos_end) {
	cmp.w 116(%sp),%d7	| %sfp, idx
	jlt .L2555
| search.c:895:                     } else if (idx < q_neg_start) {
	cmp.w 124(%sp),%d7	| %sfp, idx
	jge .L2230
| search.c:896:                         cand = moves[idx++];
	move.l 44(%sp),%a0	| %sfp,
	move.w (%a0,%a3.l),%d6	| *_212, cand
| search.c:897:                         m_hist = 0;
	clr.w 56(%sp)	| %sfp
.L2229:
| search.c:903:                     if (cand == tt_move || cand == k0 || cand == k1 || cand == cm) continue;
	cmp.w 54(%sp),%d6	| %sfp, cand
	jeq .L2370
| search.c:903:                     if (cand == tt_move || cand == k0 || cand == k1 || cand == cm) continue;
	cmp.w 88(%sp),%d6	| %sfp, cand
	jeq .L2370
| search.c:903:                     if (cand == tt_move || cand == k0 || cand == k1 || cand == cm) continue;
	cmp.w 98(%sp),%d6	| %sfp, cand
	jeq .L2370
| search.c:903:                     if (cand == tt_move || cand == k0 || cand == k1 || cand == cm) continue;
	cmp.w 96(%sp),%d6	| %sfp, cand
	jeq .L2370
	move.w %d3,%d7	| _2177, idx
| search.c:902:                     have_hist = 1;
	move.w #1,62(%sp)	|, %sfp
| search.c:755:         while (m == MV_NONE) {
	tst.w %d6	| cand
	jeq .L2234
	jra .L2556
.L2151:
| search.c:806:                 if (!skip_quiets && !pv_node && !in_chk && !mate_threat && legal > 0 &&
	tst.w 40(%sp)	| %sfp
	jne .L2502
| search.c:806:                 if (!skip_quiets && !pv_node && !in_chk && !mate_threat && legal > 0 &&
	moveq #1,%d2	|,
	cmp.l 76(%sp),%d2	| %sfp,
	jge .L2557
.L2178:
| search.c:847:                     uint8_t us = b->side;
	move.b 436(%a6),%d3	| b_532(D)->side, us
| search.c:849:                     cnt = movegen_quiet(b, moves);
	move.l 44(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr movegen_quiet
| search.c:849:                     cnt = movegen_quiet(b, moves);
	move.w %d0,%d5	| _158, n_sp
| search.c:850:                     if (cnt > 0) {
	addq.l #8,%sp	|,
	jgt .L2558
| search.c:848:                     q_spec_end = 0;
	clr.w 130(%sp)	| %sfp
| search.c:882:                         q_neg_start = 0;
	clr.w 124(%sp)	| %sfp
| search.c:881:                         q_pos_end = 0;
	clr.w 116(%sp)	| %sfp
| search.c:884:                     idx = 0;
	clr.w %d7	| idx
| search.c:885:                     stage = STG_QUIET;
	moveq #7,%d4	|, stage
	jra .L2470
.L2154:
| search.c:788:                 if (!skip_quiets && k0 != MV_NONE && k0 != tt_move &&
	tst.w 40(%sp)	| %sfp
	jne .L2345
| search.c:788:                 if (!skip_quiets && k0 != MV_NONE && k0 != tt_move &&
	tst.w 88(%sp)	| %sfp
	jeq .L2345
| search.c:788:                 if (!skip_quiets && k0 != MV_NONE && k0 != tt_move &&
	move.w 54(%sp),%d1	| %sfp,
	cmp.w 88(%sp),%d1	| %sfp,
	jeq .L2345
	move.w 88(%sp),%d3	| %sfp, prephitmp_1320
	and.w #-32640,%d3	|, prephitmp_1320
| search.c:788:                 if (!skip_quiets && k0 != MV_NONE && k0 != tt_move &&
	jeq .L2559
.L2345:
| search.c:787:                 stage = STG_KILLER1;
	moveq #4,%d4	|, stage
	jra .L2470
.L2155:
| search.c:770:                 if (idx >= cnt) {
	cmp.w %d7,%d5	| idx, n_sp
	jgt .L2560
| search.c:771:                     stage = STG_KILLER0;
	moveq #3,%d4	|, stage
	jra .L2470
.L2152:
| search.c:800:                 if (!skip_quiets && cm != MV_NONE && cm != tt_move && cm != k0 && cm != k1 &&
	tst.w 40(%sp)	| %sfp
	jne .L2354
| search.c:800:                 if (!skip_quiets && cm != MV_NONE && cm != tt_move && cm != k0 && cm != k1 &&
	tst.w 96(%sp)	| %sfp
	jeq .L2354
| search.c:800:                 if (!skip_quiets && cm != MV_NONE && cm != tt_move && cm != k0 && cm != k1 &&
	move.w 54(%sp),%d4	| %sfp,
	cmp.w 96(%sp),%d4	| %sfp,
	jeq .L2354
| search.c:800:                 if (!skip_quiets && cm != MV_NONE && cm != tt_move && cm != k0 && cm != k1 &&
	move.w 96(%sp),%d1	| %sfp,
	cmp.w 88(%sp),%d1	| %sfp,
	jeq .L2354
| search.c:800:                 if (!skip_quiets && cm != MV_NONE && cm != tt_move && cm != k0 && cm != k1 &&
	cmp.w 98(%sp),%d1	| %sfp,
	jeq .L2354
	move.w %d1,%d3	|, prephitmp_1320
	and.w #-32640,%d3	|, prephitmp_1320
| search.c:800:                 if (!skip_quiets && cm != MV_NONE && cm != tt_move && cm != k0 && cm != k1 &&
	jeq .L2561
.L2354:
| search.c:799:                 stage = STG_GEN_QUIET;
	moveq #6,%d4	|, stage
	jra .L2470
.L2156:
| search.c:763:                 cnt = movegen_tactical(b, moves);
	move.l 44(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr movegen_tactical
| search.c:763:                 cnt = movegen_tactical(b, moves);
	move.w %d0,%d5	| _103, n_sp
| search.c:764:                 for (j = 0; j < cnt; j++) {
	addq.l #8,%sp	|,
	jle .L2503
	move.l 82(%sp),%a1	| %sfp, ivtmp.1600
	subq.w #1,%d0	|, _2029
	and.l #65535,%d0	|, _2029
	add.l %d0,%d0	| _2029, _2031
	move.l 44(%sp),%a0	| %sfp,
	lea 2(%a0,%d0.l),%a3	|, _857
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	move.l %a4,68(%sp)	| tmp1487, %sfp
| search.c:765:                     scores[j] = score_tactical(b, moves[j]);
	move.w (%a0)+,%d0	| MEM[(HMove *)_1952], _107
| search.c:320:     if (MV_IS_CAP(m)) {
	jmi .L2562
.L2335:
	clr.w %d4	| _940
| search.c:319:     int16_t sc = 0;
	clr.w %d1	| sc
| search.c:328:     if (MV_IS_PROMO(m)) {
	tst.b %d0	| _107
	jpl .L2161
.L2563:
| search.c:329:         sc = (int16_t)(sc + (int16_t)((int16_t)MV_PROMO_PT(m) << 8));
	move.w %d0,%d1	| _107, _943
	moveq #10,%d3	|,
	lsr.w %d3,%d1	|, _943
	and.b #2,%d1	|, _945
	lsr.w #3,%d0	|, _946
	and.b #1,%d0	|, _948
	or.b %d1,%d0	| _945, _949
	addq.b #2,%d0	|, _950
| search.c:329:         sc = (int16_t)(sc + (int16_t)((int16_t)MV_PROMO_PT(m) << 8));
	lsl.w #8,%d0	|, _952
| search.c:329:         sc = (int16_t)(sc + (int16_t)((int16_t)MV_PROMO_PT(m) << 8));
	add.w %d4,%d0	| _940, _952
	move.w %d0,(%a1)	| _952, MEM[(int16_t *)_1918]
| search.c:764:                 for (j = 0; j < cnt; j++) {
	cmp.l %a3,%a0	| _857, ivtmp.1598
	jeq .L2338
.L2504:
	addq.l #2,%a1	|, ivtmp.1600
| search.c:765:                     scores[j] = score_tactical(b, moves[j]);
	move.w (%a0)+,%d0	| MEM[(HMove *)_1952], _107
| search.c:320:     if (MV_IS_CAP(m)) {
	jpl .L2335
.L2562:
| search.c:321:         uint8_t att_pc = b->sq[MV_FROM88(m)];
	moveq #119,%d1	|, _916
	and.l %d0,%d1	| _107, _916
| search.c:321:         uint8_t att_pc = b->sq[MV_FROM88(m)];
	move.b 64(%a6,%d1.l),%d3	| MEM[(const struct Board *)b_532(D)].sq[_916], att_pc
| search.c:323:         uint8_t to88   = MV_TO88(m);
	move.w %d0,%d7	| _107, _919
	lsr.w #8,%d7	|, _919
| search.c:324:         uint8_t vic_pt = (MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[to88]);
	and.l #119,%d7	|, _2163
| search.c:324:         uint8_t vic_pt = (MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[to88]);
	move.w %d0,%d1	| _107, _922
	and.w #-30584,%d1	|, _922
	cmp.w #-32760,%d1	|, _922
	jeq .L2336
| search.c:324:         uint8_t vic_pt = (MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[to88]);
	move.b 64(%a6,%d7.l),%d6	| MEM[(const struct Board *)b_532(D)].sq[_2163], vic_pt
	and.b #7,%d6	|, vic_pt
| search.c:325:         sc = (int16_t)(((int16_t)vic_pt << 8) - ((int16_t)att_pt << 3));
	move.w %d6,%d4	|, _2021
	lsl.w #8,%d4	|, _2021
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	and.l #255,%d6	|, _2023
	moveq #0,%d1	| _932
	move.b %d3,%d1	| att_pc, _932
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	lea SQ64_TBL,%a4	|,
	move.b (%a4,%d7.l),%d7	| SQ64_TBL[_2163], _935
	and.l #255,%d7	|, _935
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	lsl.l #6,%d1	|, tmp1024
	add.l %d7,%d1	| _935, tmp1025
	lsl.l #3,%d1	|, tmp1026
	add.l %d6,%d1	| _2023, tmp1027
	add.l #16534,%d1	|, tmp1028
	add.l %d1,%d1	| tmp1028, tmp1029
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	move.l 68(%sp),%a4	| %sfp,
	move.w (%a4,%d1.l),%d1	| g_ctx.cap_hist[_932][_935][prephitmp_2024], g_ctx.cap_hist[_932][_935][prephitmp_2024]
	asr.w #5,%d1	|, _938
| search.c:325:         sc = (int16_t)(((int16_t)vic_pt << 8) - ((int16_t)att_pt << 3));
	and.w #7,%d3	|, _929
	lsl.w #3,%d3	|, _930
| search.c:325:         sc = (int16_t)(((int16_t)vic_pt << 8) - ((int16_t)att_pt << 3));
	sub.w %d3,%d4	| _930, _931
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	add.w %d1,%d4	| _938, _940
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	move.w %d4,%d1	| _940, sc
.L2568:
| search.c:328:     if (MV_IS_PROMO(m)) {
	tst.b %d0	| _107
	jmi .L2563
.L2161:
| search.c:765:                     scores[j] = score_tactical(b, moves[j]);
	move.w %d1,(%a1)	| sc, MEM[(int16_t *)_2027]
| search.c:764:                 for (j = 0; j < cnt; j++) {
	cmp.l %a3,%a0	| _857, ivtmp.1598
	jne .L2504
.L2338:
| search.c:767:                 idx = 0;
	move.l 68(%sp),%a4	| %sfp, tmp1487
.L2503:
	clr.w %d7	| idx
| search.c:768:                 stage = STG_GOOD_TACT;
	moveq #2,%d4	|, stage
	jra .L2470
.L2153:
| search.c:794:                 if (!skip_quiets && k1 != MV_NONE && k1 != tt_move && k1 != k0 &&
	tst.w 40(%sp)	| %sfp
	jne .L2351
| search.c:794:                 if (!skip_quiets && k1 != MV_NONE && k1 != tt_move && k1 != k0 &&
	tst.w 98(%sp)	| %sfp
	jeq .L2351
| search.c:794:                 if (!skip_quiets && k1 != MV_NONE && k1 != tt_move && k1 != k0 &&
	move.w 54(%sp),%d2	| %sfp,
	cmp.w 98(%sp),%d2	| %sfp,
	jeq .L2351
| search.c:794:                 if (!skip_quiets && k1 != MV_NONE && k1 != tt_move && k1 != k0 &&
	move.w 98(%sp),%d3	| %sfp,
	cmp.w 88(%sp),%d3	| %sfp,
	jeq .L2351
	and.w #-32640,%d3	|, prephitmp_1320
| search.c:794:                 if (!skip_quiets && k1 != MV_NONE && k1 != tt_move && k1 != k0 &&
	jeq .L2564
.L2351:
| search.c:793:                 stage = STG_COUNTERMOVE;
	moveq #5,%d4	|, stage
	jra .L2470
.L2557:
| search.c:806:                 if (!skip_quiets && !pv_node && !in_chk && !mate_threat && legal > 0 &&
	tst.w 132(%sp)	| %sfp
	jne .L2178
| search.c:806:                 if (!skip_quiets && !pv_node && !in_chk && !mate_threat && legal > 0 &&
	tst.w 52(%sp)	| %sfp
	jle .L2178
| search.c:806:                 if (!skip_quiets && !pv_node && !in_chk && !mate_threat && legal > 0 &&
	cmp.w #4,72(%sp)	|, %sfp
	jgt .L2178
| search.c:807:                     depth <= 4 && best_score > -SCORE_MATE_IN_MAX) {
	cmp.w #-28871,80(%sp)	|, %sfp
	jlt .L2178
| search.c:808:                     sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
	move.w 72(%sp),%d0	| %sfp,
	ext.l %d0	| _2167
| search.c:808:                     sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
	add.l %d0,%d0	| _2167, tmp1496
| search.c:808:                     sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
	tst.w 146(%sp)	| %sfp
	jeq .L2179
| search.c:808:                     sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
	lea LMP_IMP,%a0	|, tmp1070
	move.w (%a0,%d0.l),%d1	|, lmp_lim
.L2180:
| search.c:809:                     if (n_quiets >= lmp_lim || static_eval + FUT_MARGIN[depth] <= alpha) {
	cmp.w 100(%sp),%d1	| %sfp, lmp_lim
	jle .L2181
| search.c:809:                     if (n_quiets >= lmp_lim || static_eval + FUT_MARGIN[depth] <= alpha) {
	lea FUT_MARGIN,%a0	|, tmp1074
	move.w (%a0,%d0.l),%a0	| FUT_MARGIN[_2167], _130
| search.c:809:                     if (n_quiets >= lmp_lim || static_eval + FUT_MARGIN[depth] <= alpha) {
	move.w 142(%sp),%d4	| %sfp,
	lea (%a0,%d4.w),%a1	|, _131
| search.c:809:                     if (n_quiets >= lmp_lim || static_eval + FUT_MARGIN[depth] <= alpha) {
	move.w 60(%sp),%a0	| %sfp, _132
| search.c:809:                     if (n_quiets >= lmp_lim || static_eval + FUT_MARGIN[depth] <= alpha) {
	cmp.l %a1,%a0	| _131, _132
	jlt .L2178
.L2181:
| search.c:817:                     uint8_t us_c = b->side;
	move.b 436(%a6),%d2	| b_532(D)->side, us_c
| search.c:818:                     uint8_t rank6 = (us_c == WHITE) ? 0x50u : 0x20u;
	jne .L2357
| search.c:818:                     uint8_t rank6 = (us_c == WHITE) ? 0x50u : 0x20u;
	moveq #80,%d3	|, rank6
.L2182:
| search.c:820:                     for (pi = 0; pi < (int)b->pwcount[us_c]; pi++) {
	and.l #255,%d2	|, _1002
	lea (%a6,%d2.l),%a0	| b, _1002, tmp1081
	move.b 306(%a0),%d4	| b_532(D)->pwcount[_1002], _1001
| search.c:820:                     for (pi = 0; pi < (int)b->pwcount[us_c]; pi++) {
	jeq .L2183
| search.c:820:                     for (pi = 0; pi < (int)b->pwcount[us_c]; pi++) {
	and.l #255,%d4	|, _1000
| search.c:820:                     for (pi = 0; pi < (int)b->pwcount[us_c]; pi++) {
	clr.w %d1	| pi
| search.c:820:                     for (pi = 0; pi < (int)b->pwcount[us_c]; pi++) {
	moveq #0,%d0	| _137
	lsl.l #3,%d2	|, tmp1488
| search.c:821:                         if ((b->pwlist[us_c][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
	lea (%a6,%d2.l),%a0	| b, tmp1488, tmp1083
.L2185:
| search.c:821:                         if ((b->pwlist[us_c][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
	lea (%a0,%d0.l),%a1	| tmp1083, _137,
	move.b 290(%a1),%d0	| b_532(D)->pwlist[_1002][_1023], _692
	and.b #112,%d0	|, _692
	cmp.b %d3,%d0	| rank6, _692
	jeq .L2184
	addq.w #1,%d1	|, pi
| search.c:820:                     for (pi = 0; pi < (int)b->pwcount[us_c]; pi++) {
	moveq #0,%d0	| _137
	move.w %d1,%d0	| pi, _137
	cmp.l %d0,%d4	| _137, _1000
	jgt .L2185
| search.c:819:                     sint pi, has_r6 = 0;
	clr.w %d3	| has_r6
| search.c:823:                     if (threat_sq == SQ_NONE && !has_r6) {
	cmp.b #-128,87(%sp)	|, %sfp
	jne .L2311
.L2386:
| search.c:824:                         skip_quiets = 1;
	move.w #1,40(%sp)	|, %sfp
.L2502:
| search.c:825:                         stage = STG_BAD_TACT;
	moveq #8,%d4	|, stage
	jra .L2470
.L2559:
	move.w 88(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr (ab_pseudo_legal)
| search.c:789:                     !MV_IS_TACTICAL(k0) && is_pseudo_legal(b, k0)) {
	addq.l #6,%sp	|,
	tst.l %d0	| _746
	jeq .L2345
| search.c:790:                     m = k0;
	move.w %d3,68(%sp)	| prephitmp_1320, %sfp
	move.w 88(%sp),%d6	| %sfp, cand
| search.c:787:                 stage = STG_KILLER1;
	moveq #4,%d4	|, stage
	move.w %d6,%d0	| cand, _837
	and.w #119,%d0	|, _837
| search.c:922:             uint8_t moved_pc = b->sq[MV_FROM88(m)];
	moveq #0,%d2
	move.w %d0,%d2	| _837,
	move.l %d2,%a3	|, _224
| search.c:922:             uint8_t moved_pc = b->sq[MV_FROM88(m)];
	move.b 64(%a6,%a3.l),86(%sp)	| b_532(D)->sq[_224], %sfp
| search.c:923:             sint is_special_quiet = (!is_tact) && (
	tst.w 68(%sp)	| %sfp
	jeq .L2565
.L2235:
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	moveq #1,%d2	|,
	cmp.l 76(%sp),%d2	| %sfp,
	jge .L2566
.L2258:
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	tst.w %d6	| cand
	jge .L2379
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	move.w %d6,%d0	| cand, _775
	and.w #-30584,%d0	|, _775
	cmp.w #-32760,%d0	|, _775
	jeq .L2380
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	move.w %d6,%d0	| cand, _249
	lsr.w #8,%d0	|, _249
	and.l #119,%d0	|, _250
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	move.b 64(%a6,%d0.l),%d0	| b_532(D)->sq[_250],
	and.b #7,%d0	|,
	move.b %d0,48(%sp)	|, %sfp
	moveq #0,%d3	| iftmp.327_1095
.L2571:
| search.c:957:                 uint32_t nodes_before = (ply == 0) ? node_count() : 0u;
	tst.w 66(%sp)	| %sfp
	jeq .L2567
.L2381:
| search.c:957:                 uint32_t nodes_before = (ply == 0) ? node_count() : 0u;
	clr.l 90(%sp)	| %sfp
	jra .L2259
.L2336:
| search.c:324:         uint8_t vic_pt = (MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[to88]);
	moveq #1,%d6	|, _2023
	move.w #256,%d4	|, _2021
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	moveq #0,%d1	| _932
	move.b %d3,%d1	| att_pc, _932
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	lea SQ64_TBL,%a4	|,
	move.b (%a4,%d7.l),%d7	| SQ64_TBL[_2163], _935
	and.l #255,%d7	|, _935
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	lsl.l #6,%d1	|, tmp1024
	add.l %d7,%d1	| _935, tmp1025
	lsl.l #3,%d1	|, tmp1026
	add.l %d6,%d1	| _2023, tmp1027
	add.l #16534,%d1	|, tmp1028
	add.l %d1,%d1	| tmp1028, tmp1029
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	move.l 68(%sp),%a4	| %sfp,
	move.w (%a4,%d1.l),%d1	| g_ctx.cap_hist[_932][_935][prephitmp_2024], g_ctx.cap_hist[_932][_935][prephitmp_2024]
	asr.w #5,%d1	|, _938
| search.c:325:         sc = (int16_t)(((int16_t)vic_pt << 8) - ((int16_t)att_pt << 3));
	and.w #7,%d3	|, _929
	lsl.w #3,%d3	|, _930
| search.c:325:         sc = (int16_t)(((int16_t)vic_pt << 8) - ((int16_t)att_pt << 3));
	sub.w %d3,%d4	| _930, _931
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	add.w %d1,%d4	| _938, _940
| search.c:326:         sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
	move.w %d4,%d1	| _940, sc
	jra .L2568
.L2147:
| search.c:758:                 if (tt_move != MV_NONE && is_pseudo_legal(b, tt_move)) {
	tst.w 54(%sp)	| %sfp
	jne .L2569
.L2333:
| search.c:757:                 stage = STG_GEN_TACT;
	moveq #1,%d4	|, stage
	jra .L2470
.L2569:
	move.w 54(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr (ab_pseudo_legal)
| search.c:758:                 if (tt_move != MV_NONE && is_pseudo_legal(b, tt_move)) {
	addq.l #6,%sp	|,
	tst.l %d0	| _40
	jeq .L2333
	move.w 54(%sp),%d1	| %sfp,
	and.w #-32640,%d1	|,
	move.w %d1,68(%sp)	|, %sfp
| search.c:759:                     m = tt_move;
	move.w 54(%sp),%d6	| %sfp, cand
| search.c:757:                 stage = STG_GEN_TACT;
	moveq #1,%d4	|, stage
	move.w %d6,%d0	| cand, _837
	and.w #119,%d0	|, _837
	jra .L2173
.L2373:
| search.c:923:             sint is_special_quiet = (!is_tact) && (
	moveq #1,%d3	|, iftmp.327_1095
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	clr.b 48(%sp)	| %sfp
	jra .L2237
.L2551:
| search.c:925:                 (PC_TYPE(moved_pc) == PT_PAWN && ((MV_TO88(m) & 0x70u) == 0x60u || (MV_TO88(m) & 0x70u) == 0x10u))
	move.w %d6,%d0	| cand, _225
	lsr.w #8,%d0	|, _225
	and.w #112,%d0	|, _403
| search.c:925:                 (PC_TYPE(moved_pc) == PT_PAWN && ((MV_TO88(m) & 0x70u) == 0x60u || (MV_TO88(m) & 0x70u) == 0x10u))
	cmp.w #96,%d0	|, _403
	jeq .L2373
| search.c:923:             sint is_special_quiet = (!is_tact) && (
	moveq #1,%d3	|, iftmp.327_1095
| search.c:925:                 (PC_TYPE(moved_pc) == PT_PAWN && ((MV_TO88(m) & 0x70u) == 0x60u || (MV_TO88(m) & 0x70u) == 0x10u))
	cmp.w #16,%d0	|, _403
	jeq .L2514
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	cmp.l 76(%sp),%d3	| %sfp,
	jlt .L2379
.L2525:
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	tst.w 132(%sp)	| %sfp
	jne .L2379
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	tst.w 52(%sp)	| %sfp
	jle .L2379
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	cmp.w #-28871,80(%sp)	|, %sfp
	jlt .L2379
| search.c:932:                     if (!is_special_quiet && depth <= 4) {
	cmp.w #4,72(%sp)	|, %sfp
	jgt .L2379
| search.c:808:                     sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
	move.w 72(%sp),%d3	| %sfp,
	ext.l %d3	| _2162
| search.c:933:                         sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
	add.l %d3,%d3	| _2162, tmp1495
| search.c:933:                         sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
	tst.w 146(%sp)	| %sfp
	jeq .L2249
| search.c:933:                         sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
	lea LMP_IMP,%a0	|, tmp1175
	move.w (%a0,%d3.l),%d0	|, lmp_lim
.L2250:
| search.c:934:                         if (n_quiets >= lmp_lim) {
	cmp.w 100(%sp),%d0	| %sfp, lmp_lim
	jle .L2513
| search.c:938:                         if (static_eval + FUT_MARGIN[depth] <= alpha) {
	lea FUT_MARGIN,%a0	|, tmp1182
	move.w (%a0,%d3.l),%a0	| FUT_MARGIN[_2162], _231
| search.c:938:                         if (static_eval + FUT_MARGIN[depth] <= alpha) {
	move.w 142(%sp),%d2	| %sfp,
	lea (%a0,%d2.w),%a1	|, _232
| search.c:938:                         if (static_eval + FUT_MARGIN[depth] <= alpha) {
	move.w 60(%sp),%a0	| %sfp, _233
| search.c:938:                         if (static_eval + FUT_MARGIN[depth] <= alpha) {
	cmp.l %a1,%a0	| _232, _233
	jge .L2513
| search.c:942:                         if (depth <= 3 && legal >= 4) {
	cmp.w #4,72(%sp)	|, %sfp
	jeq .L2255
| search.c:942:                         if (depth <= 3 && legal >= 4) {
	cmp.w #3,52(%sp)	|, %sfp
	jle .L2255
| search.c:943:                             int16_t hval = have_hist ? m_hist : g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
	tst.w 62(%sp)	| %sfp
	jne .L2378
| search.c:943:                             int16_t hval = have_hist ? m_hist : g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
	moveq #0,%d0	| _235
	move.b 436(%a6),%d0	| b_532(D)->side, _235
| search.c:943:                             int16_t hval = have_hist ? m_hist : g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
	lea SQ64_TBL,%a1	|, tmp1486
	moveq #0,%d1	| _237
	move.b (%a1,%a3.l),%d1	| SQ64_TBL[_224], _237
| search.c:943:                             int16_t hval = have_hist ? m_hist : g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
	lsl.l #6,%d0	|, tmp1196
	add.l %d0,%d1	| tmp1196, tmp1197
| search.c:943:                             int16_t hval = have_hist ? m_hist : g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
	move.w %d6,%d0	| cand, _238
	lsr.w #8,%d0	|, _238
	and.l #119,%d0	|, _239
	moveq #0,%d2	| _241
	move.b (%a1,%d0.l),%d2	| SQ64_TBL[_239], _241
| search.c:943:                             int16_t hval = have_hist ? m_hist : g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
	move.l %d1,%d0	| tmp1197, tmp1204
	lsl.l #6,%d0	|, tmp1204
	add.l %d2,%d0	| _241, tmp1205
	add.l #8342,%d0	|, tmp1206
	add.l %d0,%d0	| tmp1206, tmp1207
	move.w (%a4,%d0.l),%d0	| g_ctx.history[_235][_237][_241], hval
| search.c:944:                             if (hval < HIST_PRUNE_LIM[depth]) continue;
	lea HIST_PRUNE_LIM,%a0	|, tmp1208
| search.c:944:                             if (hval < HIST_PRUNE_LIM[depth]) continue;
	cmp.w (%a0,%d3.l),%d0	| HIST_PRUNE_LIM[_2162], hval
	jlt .L2146
.L2255:
| search.c:946:                         if (!see_ge(b, m, SEE_Q_MARGIN[depth])) {
	lea SEE_Q_MARGIN,%a0	|, tmp1210
| search.c:946:                         if (!see_ge(b, m, SEE_Q_MARGIN[depth])) {
	move.w (%a0,%d3.l),-(%sp)	| SEE_Q_MARGIN[_2162],
	move.w %d6,-(%sp)	| cand,
	move.l %a6,-(%sp)	| b,
	jsr see_ge
| search.c:946:                         if (!see_ge(b, m, SEE_Q_MARGIN[depth])) {
	addq.l #8,%sp	|,
	tst.l %d0	| _244
	jeq .L2146
| search.c:923:             sint is_special_quiet = (!is_tact) && (
	moveq #0,%d3	| iftmp.327_1095
	jra .L2514
.L2262:
| search.c:986:                         sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));
	move.w 72(%sp),%a0	| %sfp,
	subq.w #1,%a0	|,
	move.w %a0,62(%sp)	|, %sfp
| search.c:986:                         sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));
	move.w 60(%sp),%d1	| %sfp,
	neg.w %d1
	move.w %d1,102(%sp)	|, %sfp
	pea 1.w
	move.w %d2,-(%sp)	| child_chk,
	move.w %a0,-(%sp)	|,
	move.l 116(%sp),-(%sp)	| %sfp,
	move.w %d1,-(%sp)	|,
	move.w 74(%sp),%d3	| %sfp,
	not.w %d3
	move.w %d3,-(%sp)	|,
	move.l %a6,-(%sp)	| b,
	move.l #via_gate,76(%sp)	|, %sfp
	move.l %d2,56(%sp)	|,
	move.l 76(%sp),%a0	| %sfp,
	jsr (%a0)
| search.c:986:                         sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));
	move.w %d0,%d3	| _43, sc
	neg.w %d3	| sc
| search.c:986:                         sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));
	lea (20,%sp),%sp	|,
	move.l 36(%sp),%d2	|,
	jra .L2275
.L2566:
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	tst.w 132(%sp)	| %sfp
	jne .L2258
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	tst.w 52(%sp)	| %sfp
	jle .L2258
.L2572:
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	cmp.w #-28871,80(%sp)	|, %sfp
	jlt .L2258
| search.c:950:                 } else if (is_bad_cap && depth <= 4) {
	tst.w 48(%sp)	| %sfp
	jeq .L2258
| search.c:950:                 } else if (is_bad_cap && depth <= 4) {
	cmp.w #4,72(%sp)	|, %sfp
	jgt .L2258
| search.c:951:                     if (!see_ge(b, m, SEE_C_MARGIN[depth])) continue;
	move.w 72(%sp),%d0	| %sfp,
	ext.l %d0	| _245
| search.c:951:                     if (!see_ge(b, m, SEE_C_MARGIN[depth])) continue;
	add.l %d0,%d0	| _245, tmp1216
| search.c:951:                     if (!see_ge(b, m, SEE_C_MARGIN[depth])) continue;
	lea SEE_C_MARGIN,%a0	|, tmp1213
	move.w (%a0,%d0.l),-(%sp)	| SEE_C_MARGIN[_245],
	move.w %d6,-(%sp)	| cand,
	move.l %a6,-(%sp)	| b,
	jsr see_ge
| search.c:951:                     if (!see_ge(b, m, SEE_C_MARGIN[depth])) continue;
	addq.l #8,%sp	|,
	tst.l %d0	| _247
	jne .L2258
| search.c:752:         sint have_hist = 0;
	clr.w 62(%sp)	| %sfp
| search.c:751:         int16_t m_hist = 0;
	clr.w 56(%sp)	| %sfp
| search.c:750:         sint is_bad_cap = 0;
	clr.w 48(%sp)	| %sfp
	move.l #.L2149,%a2	|, tmp1549
	jra .L2234
.L2380:
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	moveq #0,%d3	| iftmp.327_1095
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	move.b #1,48(%sp)	|, %sfp
	jra .L2237
.L2305:
| search.c:1056:                 } else if (cap_vic >= PT_PAWN && cap_vic <= PT_KING && n_tacts < 32) {
	move.b 48(%sp),%d0	| %sfp, _397
	subq.b #1,%d0	|, _397
| search.c:1056:                 } else if (cap_vic >= PT_PAWN && cap_vic <= PT_KING && n_tacts < 32) {
	cmp.b #5,%d0	|, _397
	jhi .L2146
| search.c:1056:                 } else if (cap_vic >= PT_PAWN && cap_vic <= PT_KING && n_tacts < 32) {
	cmp.w #32,122(%sp)	|, %sfp
	jeq .L2146
| search.c:1057:                     tacts_tried[n_tacts] = m;
	move.w 122(%sp),%a0	| %sfp, _398
| search.c:1057:                     tacts_tried[n_tacts] = m;
	lea (%a0,%a0.l),%a1	| _398, _398, tmp1458
	lea (488,%sp),%a3	|,,
	add.l %a3,%a1	|, tmp1459
	move.w %d6,-192(%a1)	| cand, tacts_tried[_398]
| search.c:1058:                     tacts_att[n_tacts] = moved_pc;
	add.l %a3,%a0	|, tmp1461
	move.b 86(%sp),-320(%a0)	| %sfp, tacts_att[_398]
| search.c:1059:                     tacts_vic[n_tacts] = cap_vic;
	move.b 48(%sp),-288(%a0)	| %sfp, tacts_vic[_398]
| search.c:1060:                     n_tacts++;
	addq.w #1,122(%sp)	|, %sfp
| search.c:752:         sint have_hist = 0;
	clr.w 62(%sp)	| %sfp
| search.c:751:         int16_t m_hist = 0;
	clr.w 56(%sp)	| %sfp
| search.c:750:         sint is_bad_cap = 0;
	clr.w 48(%sp)	| %sfp
	move.l #.L2149,%a2	|, tmp1549
	jra .L2234
.L2560:
| search.c:773:                     HMove cand = pick_best_move(moves, scores, cnt, idx++);
	move.w %d7,%d3	| idx, idx
	addq.w #1,%d3	|, idx
| search.c:773:                     HMove cand = pick_best_move(moves, scores, cnt, idx++);
	move.w %d7,%a0	| idx,
	move.l %a0,-(%sp)	|,
	move.w %d5,%a1	| n_sp,
	move.l %a1,-(%sp)	|,
	move.l 90(%sp),-(%sp)	| %sfp,
	move.l 56(%sp),-(%sp)	| %sfp,
	jsr pick_best_move_m68k
	move.w %d0,%d6	| cand, cand
| search.c:774:                     if (cand == tt_move) continue;
	lea (16,%sp),%sp	|,
	cmp.w 54(%sp),%d0	| %sfp, cand
	jeq .L2341
| search.c:776:                     if (!MV_IS_PROMO(cand)) {
	tst.b %d6	| cand
	jpl .L2164
| search.c:922:             uint8_t moved_pc = b->sq[MV_FROM88(m)];
	moveq #119,%d0	|,
	and.l %d6,%d0	| cand,
	move.l %d0,%a3	|, _224
| search.c:922:             uint8_t moved_pc = b->sq[MV_FROM88(m)];
	move.b 64(%a6,%d0.l),86(%sp)	| b_532(D)->sq[_2182], %sfp
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	moveq #1,%d1	|,
	cmp.l 76(%sp),%d1	| %sfp,
	jge .L2570
.L2471:
| search.c:773:                     HMove cand = pick_best_move(moves, scores, cnt, idx++);
	move.w %d3,%d7	| idx, idx
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	tst.w %d6	| cand
	jge .L2377
| search.c:773:                     HMove cand = pick_best_move(moves, scores, cnt, idx++);
	move.w #-32640,68(%sp)	|, %sfp
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	move.w %d6,%d0	| cand, _249
	lsr.w #8,%d0	|, _249
	and.l #119,%d0	|, _250
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	move.b 64(%a6,%d0.l),%d0	| b_532(D)->sq[_250],
	and.b #7,%d0	|,
	move.b %d0,48(%sp)	|, %sfp
	moveq #0,%d3	| iftmp.327_1095
	jra .L2571
.L2570:
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	tst.w 132(%sp)	| %sfp
	jne .L2471
	move.w %d6,%d1	| cand,
	and.w #-32640,%d1	|,
	move.w %d1,68(%sp)	|, %sfp
| search.c:773:                     HMove cand = pick_best_move(moves, scores, cnt, idx++);
	move.w %d3,%d7	| idx, idx
| search.c:930:             if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
	tst.w 52(%sp)	| %sfp
	jgt .L2572
	jra .L2258
.L2282:
| search.c:1019:                     if (sc > alpha) {
	cmp.w 60(%sp),%d3	| %sfp, sc
	jgt .L2284
.L2283:
| search.c:1008:                     best_score = sc;
	move.w %d3,80(%sp)	| sc, %sfp
| search.c:1009:                     best_move = m;
	move.w %d6,126(%sp)	| cand, %sfp
	jra .L2281
.L2552:
| search.c:965:                         sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
	pea 1.w
	move.w %d2,-(%sp)	| child_chk,
	move.w 78(%sp),%d0	| %sfp,
	subq.w #1,%d0	|,
	move.w %d0,-(%sp)	|,
	move.l 116(%sp),-(%sp)	| %sfp,
	move.w 72(%sp),%d1	| %sfp,
	neg.w %d1
	move.w %d1,-(%sp)	|,
	move.w 118(%sp),%d2	| %sfp,
	neg.w %d2
	move.w %d2,-(%sp)	|,
	move.l %a6,-(%sp)	| b,
	jsr via_gate
| search.c:965:                         sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
	move.w %d0,%d3	| _268, sc
	neg.w %d3	| sc
| search.c:965:                         sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
	lea (20,%sp),%sp	|,
	jra .L2261
.L2370:
| search.c:903:                     if (cand == tt_move || cand == k0 || cand == k1 || cand == cm) continue;
	move.w %d3,%d7	| _2177, idx
| search.c:902:                     have_hist = 1;
	move.w #1,62(%sp)	|, %sfp
	jra .L2234
.L2164:
| search.c:922:             uint8_t moved_pc = b->sq[MV_FROM88(m)];
	and.w #119,%d0	|, _837
	moveq #119,%d1	|, _2165
	and.l %d6,%d1	| cand, _2165
| search.c:777:                         uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(cand)]);
	move.b 64(%a6,%d1.l),%d1	| b_532(D)->sq[_2165], pretmp_2166
| search.c:778:                         uint8_t vic_pt = (MV_FLAGS(cand) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(cand)]);
	move.w %d6,%d2	| cand, _652
	and.w #-30584,%d2	|, _652
	cmp.w #-32760,%d2	|, _652
	jeq .L2573
| search.c:777:                         uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(cand)]);
	and.b #7,%d1	|, att_pt_617
| search.c:778:                         uint8_t vic_pt = (MV_FLAGS(cand) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(cand)]);
	move.w %d6,%d0	| cand, _118
	lsr.w #8,%d0	|, _118
	and.l #119,%d0	|, _119
| search.c:778:                         uint8_t vic_pt = (MV_FLAGS(cand) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(cand)]);
	move.b 64(%a6,%d0.l),%d0	| b_532(D)->sq[_119], vic_pt_618
	and.b #7,%d0	|, vic_pt_618
| search.c:779:                         if (vic_pt < att_pt && !see_ge(b, cand, 0)) {
	cmp.b %d1,%d0	| att_pt_617, vic_pt_618
	jcs .L2168
.L2170:
| search.c:773:                     HMove cand = pick_best_move(moves, scores, cnt, idx++);
	move.w %d3,%d7	| idx, idx
| search.c:755:         while (m == MV_NONE) {
	tst.w %d6	| cand
	jeq .L2234
	jra .L2556
.L2558:
| search.c:851:                         uint8_t rank6 = (us == WHITE) ? 0x50u : 0x20u;
	tst.b %d3	| us
	jne .L2364
| search.c:851:                         uint8_t rank6 = (us == WHITE) ? 0x50u : 0x20u;
	moveq #80,%d6	|, rank6
.L2205:
| search.c:853:                         for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
	moveq #0,%d2	| _430
	move.b %d3,%d2	| us, _430
	lea (%a6,%d2.l),%a0	| b, _430, tmp1116
	move.b 306(%a0),%d4	| b_532(D)->pwcount[_430], _1047
| search.c:853:                         for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
	jeq .L2474
| search.c:853:                         for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
	and.l #255,%d4	|, _1039
| search.c:853:                         for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
	sub.l %a0,%a0	| pi
| search.c:853:                         for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
	moveq #0,%d1	| _162
	lsl.l #3,%d2	|, tmp1494
| search.c:854:                             if ((b->pwlist[us][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
	lea (%a6,%d2.l),%a1	| b, tmp1494, tmp1118
.L2208:
| search.c:854:                             if ((b->pwlist[us][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
	lea (%a1,%d1.l),%a3	| tmp1118, _162,
	move.b 290(%a3),%d1	| b_532(D)->pwlist[_430][_982], _705
	and.b #112,%d1	|, _705
	cmp.b %d6,%d1	| rank6, _705
	jeq .L2207
	addq.w #1,%a0	|, pi
| search.c:853:                         for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
	moveq #0,%d1	| _162
	move.w %a0,%d1	| pi, _162
	cmp.l %d1,%d4	| _162, _1039
	jgt .L2208
.L2474:
| search.c:856:                         if (threat_sq != SQ_NONE || has_r6) {
	cmp.b #-128,87(%sp)	|, %sfp
	jne .L2210
| search.c:874:                             q_pos_end   = q_spec_end + (int)(part & 0xFFFFu);
	move.l 44(%sp),%a1	| %sfp, _1961
	move.l 82(%sp),%d1	| %sfp, _1959
| search.c:848:                     q_spec_end = 0;
	clr.w 130(%sp)	| %sfp
	clr.w %d4	| _1963
	sub.l %a0,%a0	| _1953
| search.c:873:                                                               cnt - q_spec_end, &g_ctx.history[us][0][0]);
	and.l #255,%d3	|, _1892
	moveq #13,%d2	|,
	lsl.l %d2,%d3	|, _712
| search.c:872:                             uint32_t part = score_quiets_part(moves + q_spec_end, scores + q_spec_end,
	add.l #g_ctx+16684,%d3	|, _712
	move.l %d3,-(%sp)	| _712,
	move.w %d0,%a3	| _158, _187
	sub.l %a0,%a3	| _1953, _187
	move.l %a3,-(%sp)	| _187,
	move.l %d1,-(%sp)	| _1959,
	move.l %a1,-(%sp)	| _1961,
	jsr score_quiets_part_m68k
| search.c:874:                             q_pos_end   = q_spec_end + (int)(part & 0xFFFFu);
	move.w %d4,%d3	| _1963,
	add.w %d0,%d3	| part,
	move.w %d3,132(%sp)	|, %sfp
| search.c:875:                             q_neg_start = q_spec_end + (int)(part >> 16);
	clr.w %d0	| _197
	swap %d0	| _197
| search.c:875:                             q_neg_start = q_spec_end + (int)(part >> 16);
	add.w %d0,%d4	| _197, _1963
	move.w %d4,140(%sp)	| _1963, %sfp
| search.c:875:                             q_neg_start = q_spec_end + (int)(part >> 16);
	lea (16,%sp),%sp	|,
| search.c:884:                     idx = 0;
	clr.w %d7	| idx
| search.c:885:                     stage = STG_QUIET;
	moveq #7,%d4	|, stage
	jra .L2470
.L2555:
| search.c:893:                         cand = pick_best_move(moves, scores, q_pos_end, idx);
	move.l %a0,-(%sp)	| idx,
	move.w 120(%sp),%a0	| %sfp,
	move.l %a0,-(%sp)	|,
	move.l 90(%sp),-(%sp)	| %sfp,
	move.l 56(%sp),-(%sp)	| %sfp,
	jsr pick_best_move_m68k
	move.w %d0,%d6	| cand, cand
| search.c:894:                         m_hist = scores[idx++];
	move.l 98(%sp),%a1	| %sfp,
	move.w (%a1,%a3.l),72(%sp)	| *_207, %sfp
	lea (16,%sp),%sp	|,
	jra .L2229
.L2573:
| search.c:779:                         if (vic_pt < att_pt && !see_ge(b, cand, 0)) {
	and.b #6,%d1	|, _1129
	jeq .L2169
.L2168:
| search.c:779:                         if (vic_pt < att_pt && !see_ge(b, cand, 0)) {
	clr.w -(%sp)
	move.w %d6,-(%sp)	| cand,
	move.l %a6,-(%sp)	| b,
	jsr see_ge
| search.c:779:                         if (vic_pt < att_pt && !see_ge(b, cand, 0)) {
	addq.l #8,%sp	|,
	tst.l %d0	| _121
	jne .L2170
| search.c:780:                             if (n_bad < 32) bad_caps[n_bad++] = cand;
	cmp.w #32,106(%sp)	|, %sfp
	jne .L2574
.L2341:
| search.c:773:                     HMove cand = pick_best_move(moves, scores, cnt, idx++);
	move.w %d3,%d7	| idx, idx
	jra .L2234
.L2302:
| search.c:297:     if (val > 8000) val = 8000;
	cmp.l #8000,%d2	|, val_811
	jle .L2303
	move.l #8000,%d2	|, val_811
.L2303:
| search.c:299:     *h = (int16_t)val;
	move.l %d0,%a3	| tmp1539,
	move.w %d2,(%a3,%d1.l)	| val_811, MEM <struct SearchCtx> [(int16_t *)&g_ctx].cap_hist[_384][_389][_391]
| search.c:1041:                             for (q = 0; q < n_tacts; q++) {
	cmp.l 40(%sp),%a2	| %sfp, ivtmp.1582
	jne .L2304
	move.w 44(%sp),%d3	| %sfp, cand
	move.w %d4,%a3	| sc, sc
	move.l %d6,%a6	| b, b
.L2299:
| search.c:1008:                     best_score = sc;
	move.w %a3,80(%sp)	| sc, %sfp
| search.c:1009:                     best_move = m;
	move.w %d3,126(%sp)	| cand, %sfp
.L2233:
| search.c:1066:     if (legal == 0) {
	tst.w 52(%sp)	| %sfp
	jeq .L2575
| search.c:1072:         if (best_score <= orig_alpha) flag = TT_UPPER;
	move.w 128(%sp),%d2	| %sfp,
	cmp.w 80(%sp),%d2	| %sfp,
	jge .L2384
| search.c:1073:         else if (best_score >= beta)  flag = TT_LOWER;
	move.w 80(%sp),%d3	| %sfp,
	cmp.w 104(%sp),%d3	| %sfp,
	jlt .L2385
	moveq #2,%d0	|, prephitmp_2151
| search.c:285:     imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
	move.w 66(%sp),-(%sp)	| %sfp,
| search.c:285:     imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
	move.w 74(%sp),%d1	| %sfp, _816
	lsl.w #8,%d1	|, _816
| search.c:285:     imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
	or.w %d0,%d1	| prephitmp_2151, _816
	move.w %d1,-(%sp)	| _816,
	move.w 84(%sp),-(%sp)	| %sfp,
	move.w 132(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr imprint
| search.c:1077:     g_ctx.child_best[ply] = best_move;
	move.l 124(%sp),%d0	| %sfp, tmp1467
	add.l #24854,%d0	|, tmp1467
	add.l %d0,%d0	| tmp1467, tmp1468
	move.w 138(%sp),(%a4,%d0.l)	| %sfp, g_ctx.child_best[_4]
| search.c:1079:     return best_score;
	lea (12,%sp),%sp	|,
	move.w 80(%sp),60(%sp)	| %sfp, %sfp
.L2585:
| search.c:1080: }
	move.w 60(%sp),%d0	| %sfp,
	movem.l (%sp)+,#23800	|,
	lea (452,%sp),%sp	|,
	rts	
.L2230:
| search.c:899:                         cand = pick_best_move(moves, scores, cnt, idx);
	move.l %a0,-(%sp)	| idx,
	move.w %d5,%a1	| n_sp,
	move.l %a1,-(%sp)	|,
	move.l 90(%sp),-(%sp)	| %sfp,
	move.l 56(%sp),-(%sp)	| %sfp,
	jsr pick_best_move_m68k
	move.w %d0,%d6	| cand, cand
| search.c:900:                         m_hist = scores[idx++];
	move.l 98(%sp),%a0	| %sfp,
	move.w (%a0,%a3.l),72(%sp)	| *_219, %sfp
	lea (16,%sp),%sp	|,
	jra .L2229
.L2364:
| search.c:851:                         uint8_t rank6 = (us == WHITE) ? 0x50u : 0x20u;
	moveq #32,%d6	|, rank6
	jra .L2205
.L2207:
| search.c:856:                         if (threat_sq != SQ_NONE || has_r6) {
	cmp.b #-128,87(%sp)	|, %sfp
	jeq .L2576
| search.c:854:                             if ((b->pwlist[us][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
	moveq #1,%d4	|, has_r6
	move.l 44(%sp),%a0	| %sfp, ivtmp.1634
	move.w %d0,%d1	|, _1922
	subq.w #1,%d1	|, _1922
	and.l #65535,%d1	|, _1922
	add.l %d1,%d1	| _1922, _1920
	lea 2(%a0,%d1.l),%a3	|, _1917
| search.c:853:                         for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
	clr.w 116(%sp)	| %sfp
	move.b 87(%sp),%d2	| %sfp, threat_sq
	clr.w %d6	| q_pos_end
	move.l %a4,68(%sp)	| tmp1487, %sfp
.L2222:
| search.c:860:                                 HMove qm = moves[ti];
	move.w (%a0)+,%d1	| MEM[(HMove *)_1925], qm
| search.c:861:                                 uint8_t f88 = MV_FROM88(qm);
	move.b %d1,%d7	|, f88
	and.b #119,%d7	|, f88
| search.c:863:                                 if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	cmp.b %d2,%d7	| threat_sq, f88
	jeq .L2212
| search.c:863:                                 if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	tst.w %d4	| has_r6
	jeq .L2577
.L2213:
| search.c:864:                                     (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	and.l #255,%d7	|, _172
| search.c:864:                                     (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	move.b 64(%a6,%d7.l),%d7	| b_532(D)->sq[_172], _704
	and.b #7,%d7	|, _704
	cmp.b #1,%d7	|, _704
	jeq .L2218
.L2521:
| search.c:859:                             for (ti = 0; ti < cnt; ti++) {
	cmp.l %a0,%a3	| ivtmp.1634, _1917
	jeq .L2495
| search.c:860:                                 HMove qm = moves[ti];
	move.w (%a0)+,%d1	|, qm
| search.c:861:                                 uint8_t f88 = MV_FROM88(qm);
	move.b %d1,%d7	|, f88
	and.b #119,%d7	|, f88
| search.c:863:                                 if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	cmp.b %d2,%d7	| threat_sq, f88
	jne .L2213
.L2212:
| search.c:865:                                     moves[ti] = moves[q_spec_end];
	move.w %d6,%a1	| q_pos_end, q_pos_end
	add.l %a1,%a1	| q_pos_end, _175
	move.l 44(%sp),%a4	| %sfp, _176
| search.c:865:                                     moves[ti] = moves[q_spec_end];
	move.w (%a4,%a1.l),-2(%a0)	| *_176, MEM[(HMove *)_1924 + 4294967294B]
| search.c:866:                                     moves[q_spec_end] = qm;
	move.w %d1,(%a4,%a1.l)	| qm, *_176
| search.c:867:                                     scores[q_spec_end++] = 10000;
	addq.w #1,%d6	|, q_pos_end
| search.c:867:                                     scores[q_spec_end++] = 10000;
	move.l 82(%sp),%a4	| %sfp,
	move.w #10000,(%a4,%a1.l)	|, *_183
| search.c:859:                             for (ti = 0; ti < cnt; ti++) {
	cmp.l %a0,%a3	| ivtmp.1634, _1917
	jne .L2222
.L2495:
	move.w %d6,116(%sp)	| q_pos_end, %sfp
	move.l 68(%sp),%a4	| %sfp, tmp1487
.L2216:
| search.c:871:                         if (cnt > q_spec_end) {
	cmp.w 116(%sp),%d5	| %sfp, n_sp
	jgt .L2578
	move.w 116(%sp),130(%sp)	| %sfp, %sfp
| search.c:878:                             q_neg_start = q_spec_end;
	move.w 116(%sp),124(%sp)	| %sfp, %sfp
| search.c:884:                     idx = 0;
	clr.w %d7	| idx
| search.c:885:                     stage = STG_QUIET;
	moveq #7,%d4	|, stage
	jra .L2470
.L2115:
| search.c:588:     HMove tt_move = MV_NONE;
	clr.w 146(%sp)	| %sfp
| search.c:673:         if (tte) {
	cmp.w #0,%a2	|, _1105
	jne .L2111
.L2583:
| search.c:683:     if (!pv_node && !in_chk) {
	moveq #1,%d1	|,
	cmp.l 76(%sp),%d1	| %sfp,
	jlt .L2329
.L2321:
	move.w 142(%sp),%d0	| %sfp, eval
.L2125:
| search.c:684:         if (depth <= 6 && beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX) {
	cmp.w #6,72(%sp)	|, %sfp
	jle .L2128
.L2592:
| search.c:697:         if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
	tst.l %d3	| allow_null
	jeq .L2131
| search.c:697:         if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
	cmp.w 104(%sp),%d0	| %sfp, eval
	jlt .L2131
| search.c:697:         if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
	move.b 436(%a6),%d2	| b_532(D)->side, _61
| board.h:100:     return b->npcount[side] > 1;
	moveq #0,%d1	| _1540
	move.b %d2,%d1	| _61, _1540
	lea (%a6,%d1.l),%a0	| b, _1540, tmp898
| search.c:697:         if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
	cmp.b #1,288(%a0)	|, MEM[(const struct Board *)b_532(D)].npcount[_1540]
	jhi .L2132
.L2131:
| search.c:584:     sint improving, mate_threat = 0;
	clr.w 132(%sp)	| %sfp
| search.c:607:     uint8_t threat_sq = SQ_NONE;
	move.b #-128,87(%sp)	|, %sfp
| search.c:584:     sint improving, mate_threat = 0;
	clr.w 144(%sp)	| %sfp
.L2130:
| search.c:736:     if (depth >= 4 && tt_move == MV_NONE) {
	tst.w 54(%sp)	| %sfp
	jne .L2136
| search.c:737:         depth--;
	subq.w #1,72(%sp)	|, %sfp
	move.l 112(%sp),%d0	| %sfp, _1032
	moveq #9,%d4	|,
	lsl.l %d4,%d0	|, _1032
| search.c:592:     HMove *moves = g_ctx.mv_buf[ply];
	move.l %d0,%a0	| _1032,
	add.l #g_ctx+49854,%a0	|,
	move.l %a0,44(%sp)	|, %sfp
| search.c:593:     int16_t *scores = g_ctx.sc_buf[ply];
	add.l #g_ctx+82622,%d0	|, _1032
	move.l %d0,82(%sp)	| _1032, %sfp
| search.c:740:     k0 = g_ctx.killers[ply][0];
	move.w #11,%a1	|,
	add.l 112(%sp),%a1	| %sfp,
	move.l %a1,138(%sp)	|, %sfp
	move.l %a1,%d0	|, tmp970
	add.l %a1,%d0	|, tmp970
	add.l %d0,%d0	| tmp970, tmp971
	move.w (%a4,%d0.l),88(%sp)	| g_ctx.killers[_4][0], %sfp
| search.c:741:     k1 = g_ctx.killers[ply][1];
	move.l 112(%sp),%d0	| %sfp, tmp973
	add.l %d0,%d0	|, tmp973
	add.l %d0,%d0	| tmp973, tmp974
	move.w 46(%a4,%d0.l),98(%sp)	| g_ctx.killers[_4][1], %sfp
| search.c:742:     if (ply > 0 && g_ctx.move_stack[ply - 1] != MV_NONE) {
	tst.w 66(%sp)	| %sfp
	jgt .L2579
.L2332:
| search.c:590:     HMove k0 = MV_NONE, k1 = MV_NONE, cm = MV_NONE;
	clr.w 96(%sp)	| %sfp
| search.c:1055:                     if (n_quiets < 64) quiets_tried[n_quiets++] = m;
	clr.w %d4	| skip_quiets
	clr.w 52(%sp)	| %sfp
	clr.w 130(%sp)	| %sfp
	clr.w 124(%sp)	| %sfp
	clr.w 116(%sp)	| %sfp
	clr.w %d5	| n_sp
	clr.w %d7	| idx
	clr.w 122(%sp)	| %sfp
	clr.w 100(%sp)	| %sfp
	clr.w 50(%sp)	| %sfp
	clr.w 106(%sp)	| %sfp
	move.w #-30000,80(%sp)	|, %sfp
	clr.w 126(%sp)	| %sfp
| search.c:961:                 g_ctx.move_stack[ply] = m;
	move.l 112(%sp),%d0	| %sfp, tmp1551
	add.l #24790,%d0	|, tmp1551
	add.l %d0,%d0	| tmp1551, tmp1551
	move.l %d0,118(%sp)	| tmp1551, %sfp
	move.w %d4,40(%sp)	| skip_quiets, %sfp
	jra .L2146
.L2564:
	move.w 98(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr (ab_pseudo_legal)
| search.c:795:                     !MV_IS_TACTICAL(k1) && is_pseudo_legal(b, k1)) {
	addq.l #6,%sp	|,
	tst.l %d0	| _748
	jeq .L2351
| search.c:796:                     m = k1;
	move.w %d3,68(%sp)	| prephitmp_1320, %sfp
	move.w 98(%sp),%d6	| %sfp, cand
| search.c:793:                 stage = STG_COUNTERMOVE;
	moveq #5,%d4	|, stage
	move.w %d6,%d0	| cand, _837
	and.w #119,%d0	|, _837
	jra .L2173
.L2540:
| search.c:617:             if (alpha < mate_lo) alpha = mate_lo;
	move.w %d1,60(%sp)	|, %sfp
| search.c:616:             Score mate_hi = (Score)(SCORE_MATE - ply - 1);
	move.w #28999,%d2	|,
	sub.w 66(%sp),%d2	| %sfp,
	move.w %d2,104(%sp)	|, %sfp
| search.c:618:             if (beta > mate_hi) beta = mate_hi;
	cmp.w %d2,%d4	|, beta
	jge .L2084
.L2541:
	move.w %d4,104(%sp)	| beta, %sfp
| search.c:619:             if (alpha >= beta) return alpha;
	move.w 104(%sp),%d5	| %sfp,
	cmp.w 60(%sp),%d5	| %sfp,
	jgt .L2580
	jra .L2072
.L2218:
| search.c:862:                                 uint8_t t88 = MV_TO88(qm);
	move.w %d1,%d7	| qm, _170
	lsr.w #8,%d7	|, _170
	and.b #112,%d7	|, _697
| search.c:864:                                     (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	cmp.b #96,%d7	|, _697
	jeq .L2212
| search.c:864:                                     (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	cmp.b #16,%d7	|, _697
	jne .L2521
| search.c:865:                                     moves[ti] = moves[q_spec_end];
	move.w %d6,%a1	| q_pos_end, q_pos_end
	add.l %a1,%a1	| q_pos_end, _175
	move.l 44(%sp),%a4	| %sfp, _176
| search.c:865:                                     moves[ti] = moves[q_spec_end];
	move.w (%a4,%a1.l),-2(%a0)	| *_176, MEM[(HMove *)_1924 + 4294967294B]
| search.c:866:                                     moves[q_spec_end] = qm;
	move.w %d1,(%a4,%a1.l)	| qm, *_176
| search.c:867:                                     scores[q_spec_end++] = 10000;
	addq.w #1,%d6	|, q_pos_end
| search.c:867:                                     scores[q_spec_end++] = 10000;
	move.l 82(%sp),%a4	| %sfp,
	move.w #10000,(%a4,%a1.l)	|, *_183
| search.c:859:                             for (ti = 0; ti < cnt; ti++) {
	cmp.l %a0,%a3	| ivtmp.1634, _1917
	jne .L2222
	jra .L2495
.L2545:
	move.b 7(%a2),%d0	| b_882->e[0].flags_age, _889
	and.b #3,%d0	|, _889
| tt.c:115:     if (b->e[0].key16 == hash_hi && TT_FLAG(&b->e[0]) != TT_NONE) return &b->e[0];
	jne .L2092
| tt.c:116:     if (b->e[1].key16 == hash_hi && TT_FLAG(&b->e[1]) != TT_NONE) return &b->e[1];
	cmp.w 8(%a2),%d1	| b_882->e[1].key16, _20
	jeq .L2581
	jra .L2319
.L2543:
| search.c:625:     if (in_chk && ply < g_ctx.root_depth * 2) depth++;
	addq.w #1,72(%sp)	|, %sfp
	jra .L2088
.L2105:
| search.c:655:         if (!pv_node && depth <= 4 && b->phase > 4) {
	moveq #1,%d2	|,
	cmp.l 76(%sp),%d2	| %sfp,
	jlt .L2107
.L2096:
| search.c:655:         if (!pv_node && depth <= 4 && b->phase > 4) {
	cmp.w #4,72(%sp)	|, %sfp
	jgt .L2107
| search.c:655:         if (!pv_node && depth <= 4 && b->phase > 4) {
	cmp.b #4,446(%a6)	|, b_532(D)->phase
	jgt .L2582
.L2107:
| search.c:664:             static_eval = eval_position(b);
	move.l %a6,-(%sp)	| b,
	jsr eval_position
	move.w %d0,146(%sp)	| mat_stm, %sfp
| search.c:665:             g_ctx.eval_stack[ply] = static_eval;
	move.l 116(%sp),%d0	| %sfp, tmp889
	add.l #24726,%d0	|, tmp889
	add.l %d0,%d0	| tmp889, tmp890
	move.w 146(%sp),(%a4,%d0.l)	| %sfp, g_ctx.eval_stack[_4]
| search.c:666:             improving = (ply >= 2 && g_ctx.eval_stack[ply - 2] != SCORE_NONE &&
	addq.l #4,%sp	|,
	cmp.w #1,66(%sp)	|, %sfp
	jle .L2115
| search.c:666:             improving = (ply >= 2 && g_ctx.eval_stack[ply - 2] != SCORE_NONE &&
	move.l 112(%sp),%d0	| %sfp, tmp892
	add.l #24724,%d0	|, tmp892
	add.l %d0,%d0	| tmp892, tmp893
	move.w (%a4,%d0.l),%d0	| g_ctx.eval_stack[_41], _42
| search.c:666:             improving = (ply >= 2 && g_ctx.eval_stack[ply - 2] != SCORE_NONE &&
	cmp.w #-31000,%d0	|, _42
	jeq .L2115
| search.c:666:             improving = (ply >= 2 && g_ctx.eval_stack[ply - 2] != SCORE_NONE &&
	cmp.w 142(%sp),%d0	| %sfp, _42
	slt %d0		| tmp895
	ext.w %d0	| tmp894
	neg.w %d0	| tmp894
	move.w %d0,146(%sp)	| tmp894, %sfp
| search.c:673:         if (tte) {
	cmp.w #0,%a2	|, _1105
	jne .L2111
	jra .L2583
.L2561:
	move.w %d1,-(%sp)	|,
	move.l %a6,-(%sp)	| b,
	jsr (ab_pseudo_legal)
| search.c:801:                     !MV_IS_TACTICAL(cm) && is_pseudo_legal(b, cm)) {
	addq.l #6,%sp	|,
	tst.l %d0	| _750
	jeq .L2354
| search.c:802:                     m = cm;
	move.w %d3,68(%sp)	| prephitmp_1320, %sfp
	move.w 96(%sp),%d6	| %sfp, cand
| search.c:799:                 stage = STG_GEN_QUIET;
	moveq #6,%d4	|, stage
	move.w %d6,%d0	| cand, _837
	and.w #119,%d0	|, _837
	jra .L2173
.L2537:
| board.c:1081:     if (lim < 0) lim = 0;
	moveq #0,%d2	| _854
	jra .L2078
.L2575:
| search.c:1067:         return in_chk ? (Score)(-SCORE_MATE + ply) : 0;
	tst.w 74(%sp)	| %sfp
	jeq .L2383
| search.c:1067:         return in_chk ? (Score)(-SCORE_MATE + ply) : 0;
	move.w 66(%sp),%d1	| %sfp,
	add.w #-29000,%d1	|,
.L2516:
	move.w %d1,60(%sp)	|, %sfp
| search.c:1080: }
	move.w 60(%sp),%d0	| %sfp,
	movem.l (%sp)+,#23800	|,
	lea (452,%sp),%sp	|,
	rts	
.L2576:
	move.l 44(%sp),%a0	| %sfp, ivtmp.1628
	move.w %d0,%d1	|, _2119
	subq.w #1,%d1	|, _2119
	and.l #65535,%d1	|, _2119
	add.l %d1,%d1	| _2119, _2109
	lea 2(%a0,%d1.l),%a3	|, _2013
| search.c:856:                         if (threat_sq != SQ_NONE || has_r6) {
	clr.w 116(%sp)	| %sfp
	clr.w %d4	| q_pos_end
.L2223:
| search.c:860:                                 HMove qm = moves[ti];
	move.w (%a0)+,%d1	| MEM[(HMove *)_2094], qm
| search.c:864:                                     (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	moveq #119,%d2	|, _2051
	and.l %d1,%d2	| qm, _2051
| search.c:864:                                     (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	move.b 64(%a6,%d2.l),%d2	| b_532(D)->sq[_2051], _2049
	and.b #7,%d2	|, _2049
	cmp.b #1,%d2	|, _2049
	jeq .L2584
.L2226:
| search.c:859:                             for (ti = 0; ti < cnt; ti++) {
	cmp.l %a3,%a0	| _2013, ivtmp.1628
	jne .L2223
.L2590:
	move.w %d4,116(%sp)	| q_pos_end, %sfp
	jra .L2216
.L2268:
| search.c:975:                             if (m == k0 || m == k1 || m == cm) R--;
	subq.w #1,%a0	|, _281
	jra .L2269
.L2273:
| search.c:986:                         sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));
	pea 1.w
	move.w %d2,-(%sp)	| child_chk,
	move.w 68(%sp),%a1	| %sfp,
	sub.w %d0,%a1	| _444,
	move.w %a1,-(%sp)	|,
	move.l 116(%sp),-(%sp)	| %sfp,
	move.w 114(%sp),-(%sp)	| %sfp,
	move.w 150(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	move.l #via_gate,76(%sp)	|, %sfp
	move.l %d2,56(%sp)	|,
	move.l 76(%sp),%a0	| %sfp,
	jsr (%a0)
| search.c:986:                         sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));
	move.w %d0,%d3	| _308, sc
	neg.w %d3	| sc
| search.c:988:                         if (R > 0 && sc > alpha && !g_ctx.stopped) {
	lea (20,%sp),%sp	|,
	move.l 36(%sp),%d2	|,
	tst.w 134(%sp)	| %sfp
	jgt .L2274
	jra .L2275
.L2384:
| search.c:1072:         if (best_score <= orig_alpha) flag = TT_UPPER;
	moveq #3,%d0	|, prephitmp_2151
| search.c:285:     imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
	move.w 66(%sp),-(%sp)	| %sfp,
| search.c:285:     imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
	move.w 74(%sp),%d1	| %sfp, _816
	lsl.w #8,%d1	|, _816
| search.c:285:     imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
	or.w %d0,%d1	| prephitmp_2151, _816
	move.w %d1,-(%sp)	| _816,
	move.w 84(%sp),-(%sp)	| %sfp,
	move.w 132(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr imprint
| search.c:1077:     g_ctx.child_best[ply] = best_move;
	move.l 124(%sp),%d0	| %sfp, tmp1467
	add.l #24854,%d0	|, tmp1467
	add.l %d0,%d0	| tmp1467, tmp1468
	move.w 138(%sp),(%a4,%d0.l)	| %sfp, g_ctx.child_best[_4]
| search.c:1079:     return best_score;
	lea (12,%sp),%sp	|,
	move.w 80(%sp),60(%sp)	| %sfp, %sfp
	jra .L2585
.L2377:
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	move.w #128,68(%sp)	|, %sfp
| search.c:923:             sint is_special_quiet = (!is_tact) && (
	moveq #0,%d3	| iftmp.327_1095
| search.c:956:                 uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
	clr.b 48(%sp)	| %sfp
	jra .L2237
.L2544:
| search.c:628:         return q_entry(b, alpha, beta, ply, in_chk + 1);
	move.w 74(%sp),%d0	| %sfp,
	ext.l %d0	| _14
	addq.l #1,%d0	|, _14
	move.l %d0,504(%sp)	| _14,
	move.l 112(%sp),500(%sp)	| %sfp,
	move.w 104(%sp),498(%sp)	| %sfp,
	move.w 60(%sp),496(%sp)	| %sfp,
	move.l %a6,492(%sp)	| b,
| search.c:1080: }
	movem.l (%sp)+,#23800	|,
	lea (452,%sp),%sp	|,
| search.c:628:         return q_entry(b, alpha, beta, ply, in_chk + 1);
	jra q_entry
.L2546:
| search.c:639:         if (ply > 0 && !pv_node && tte->depth >= depth) {
	move.b 6(%a2),%d1	| _1105->depth,
	ext.w %d1	| _23
| search.c:639:         if (ply > 0 && !pv_node && tte->depth >= depth) {
	cmp.w 72(%sp),%d1	| %sfp, _23
	jlt .L2499
| search.c:640:             Score ts = tt_score_to_search(tte->score, ply);
	move.w 4(%a2),%d1	| _1105->score, _24
| tt.h:50:     if (s > SCORE_MATE_IN_MAX)  return (Score)(s - ply);
	cmp.w #28872,%d1	|, _24
	jgt .L2586
| tt.h:51:     if (s < -SCORE_MATE_IN_MAX) return (Score)(s + ply);
	cmp.w #-28872,%d1	|, _24
	jlt .L2587
.L2099:
| search.c:642:             if (fl == TT_EXACT) return ts;
	cmp.b #1,%d0	|, _889
	jeq .L2516
| search.c:643:             if (fl == TT_LOWER && ts >= beta) return ts;
	cmp.b #2,%d0	|, _889
	jeq .L2588
| search.c:644:             if (fl == TT_UPPER && ts <= alpha) return ts;
	cmp.w 60(%sp),%d1	| %sfp, _24
	jle .L2516
.L2499:
| search.c:648:     if (in_chk) {
	tst.w 74(%sp)	| %sfp
	jeq .L2096
.L2531:
| search.c:651:         g_ctx.eval_stack[ply] = SCORE_NONE;
	move.l 112(%sp),%d0	| %sfp, tmp876
	add.l #24726,%d0	|, tmp876
	add.l %d0,%d0	| tmp876, tmp877
	move.w #-31000,(%a4,%d0.l)	|, g_ctx.eval_stack[_4]
	move.w 74(%sp),132(%sp)	| %sfp, %sfp
| search.c:649:         static_eval = SCORE_NONE;
	move.w #-31000,142(%sp)	|, %sfp
| search.c:652:         improving = 0;
	clr.w 146(%sp)	| %sfp
| search.c:607:     uint8_t threat_sq = SQ_NONE;
	move.b #-128,87(%sp)	|, %sfp
| search.c:584:     sint improving, mate_threat = 0;
	clr.w 144(%sp)	| %sfp
	jra .L2589
.L2119:
| search.c:683:     if (!pv_node && !in_chk) {
	moveq #1,%d5	|,
	cmp.l 76(%sp),%d5	| %sfp,
	jge .L2125
| search.c:697:         if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
	clr.w 132(%sp)	| %sfp
| search.c:607:     uint8_t threat_sq = SQ_NONE;
	move.b #-128,87(%sp)	|, %sfp
| search.c:584:     sint improving, mate_threat = 0;
	clr.w 144(%sp)	| %sfp
	jra .L2106
.L2547:
| tt.h:50:     if (s > SCORE_MATE_IN_MAX)  return (Score)(s - ply);
	sub.w 66(%sp),%d0	| %sfp, eval
| tt.h:50:     if (s > SCORE_MATE_IN_MAX)  return (Score)(s - ply);
	jra .L2118
.L2584:
| search.c:862:                                 uint8_t t88 = MV_TO88(qm);
	move.w %d1,%d2	| qm, _2048
	lsr.w #8,%d2	|, _2048
	and.b #112,%d2	|, _2046
| search.c:864:                                     (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	cmp.b #96,%d2	|, _2046
	jeq .L2227
| search.c:864:                                     (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	cmp.b #16,%d2	|, _2046
	jne .L2226
.L2227:
| search.c:865:                                     moves[ti] = moves[q_spec_end];
	move.w %d4,%d2	| q_pos_end,
	ext.l %d2	| q_pos_end
	add.l %d2,%d2	| q_pos_end, _2062
	move.l 44(%sp),%a1	| %sfp, _2061
| search.c:865:                                     moves[ti] = moves[q_spec_end];
	move.w (%a1,%d2.l),-2(%a0)	| *_2061, MEM[(HMove *)_2099 + 4294967294B]
| search.c:866:                                     moves[q_spec_end] = qm;
	move.w %d1,(%a1,%d2.l)	| qm, *_2061
| search.c:867:                                     scores[q_spec_end++] = 10000;
	addq.w #1,%d4	|, q_pos_end
| search.c:867:                                     scores[q_spec_end++] = 10000;
	move.l 82(%sp),%a1	| %sfp,
	move.w #10000,(%a1,%d2.l)	|, *_2053
| search.c:859:                             for (ti = 0; ti < cnt; ti++) {
	cmp.l %a3,%a0	| _2013, ivtmp.1628
	jne .L2223
	jra .L2590
.L2577:
| search.c:863:                                 if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	move.l %a0,%a1	| ivtmp.1634, ivtmp.1634
.L2217:
| search.c:859:                             for (ti = 0; ti < cnt; ti++) {
	cmp.l %a1,%a3	| ivtmp.1634, _1917
	jeq .L2495
| search.c:860:                                 HMove qm = moves[ti];
	move.l %a1,%a0	| ivtmp.1634, ivtmp.1634
	move.w (%a0)+,%d1	| MEM[(HMove *)_1403], qm
| search.c:861:                                 uint8_t f88 = MV_FROM88(qm);
	move.b %d1,%d7	|, f88_1399
	and.b #119,%d7	|, f88_1399
| search.c:863:                                 if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	cmp.b %d2,%d7	| threat_sq, f88_1399
	jeq .L2212
| search.c:859:                             for (ti = 0; ti < cnt; ti++) {
	cmp.l %a0,%a3	| ivtmp.1634, _1917
	jeq .L2495
| search.c:860:                                 HMove qm = moves[ti];
	move.w (%a0),%d1	| MEM[(HMove *)_1496], qm
	addq.l #4,%a1	|, ivtmp.1634
| search.c:861:                                 uint8_t f88 = MV_FROM88(qm);
	move.b %d1,%d7	|, f88_1500
	and.b #119,%d7	|, f88_1500
| search.c:863:                                 if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	cmp.b %d2,%d7	| threat_sq, f88_1500
	jne .L2217
	move.l %a1,%a0	| ivtmp.1634, ivtmp.1634
| search.c:865:                                     moves[ti] = moves[q_spec_end];
	move.w %d6,%a1	| q_pos_end, q_pos_end
	add.l %a1,%a1	| q_pos_end, _175
	move.l 44(%sp),%a4	| %sfp, _176
| search.c:865:                                     moves[ti] = moves[q_spec_end];
	move.w (%a4,%a1.l),-2(%a0)	| *_176, MEM[(HMove *)_1924 + 4294967294B]
| search.c:866:                                     moves[q_spec_end] = qm;
	move.w %d1,(%a4,%a1.l)	| qm, *_176
| search.c:867:                                     scores[q_spec_end++] = 10000;
	addq.w #1,%d6	|, q_pos_end
| search.c:867:                                     scores[q_spec_end++] = 10000;
	move.l 82(%sp),%a4	| %sfp,
	move.w #10000,(%a4,%a1.l)	|, *_183
| search.c:859:                             for (ti = 0; ti < cnt; ti++) {
	cmp.l %a0,%a3	| ivtmp.1634, _1917
	jne .L2222
	jra .L2495
.L2385:
| search.c:1073:         else if (best_score >= beta)  flag = TT_LOWER;
	moveq #1,%d0	|, prephitmp_2151
| search.c:285:     imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
	move.w 66(%sp),-(%sp)	| %sfp,
| search.c:285:     imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
	move.w 74(%sp),%d1	| %sfp, _816
	lsl.w #8,%d1	|, _816
| search.c:285:     imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
	or.w %d0,%d1	| prephitmp_2151, _816
	move.w %d1,-(%sp)	| _816,
	move.w 84(%sp),-(%sp)	| %sfp,
	move.w 132(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr imprint
| search.c:1077:     g_ctx.child_best[ply] = best_move;
	move.l 124(%sp),%d0	| %sfp, tmp1467
	add.l #24854,%d0	|, tmp1467
	add.l %d0,%d0	| tmp1467, tmp1468
	move.w 138(%sp),(%a4,%d0.l)	| %sfp, g_ctx.child_best[_4]
| search.c:1079:     return best_score;
	lea (12,%sp),%sp	|,
	move.w 80(%sp),60(%sp)	| %sfp, %sfp
	jra .L2585
.L2128:
| search.c:684:         if (depth <= 6 && beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX) {
	move.w 104(%sp),%d1	| %sfp, _422
	add.w #28871,%d1	|, _422
	cmp.w #-7794,%d1	|, _422
	jhi .L2133
| search.c:685:             int16_t rfp_margin = (int16_t)(RFP_MARGIN[depth] - (improving ? RFP_IMP_BONUS : 0));
	move.w 72(%sp),%a0	| %sfp, _46
	add.l %a0,%a0	| _46, tmp906
	lea RFP_MARGIN,%a1	|, tmp903
	move.w (%a0,%a1.l),%d1	| RFP_MARGIN[_46], _47
| search.c:685:             int16_t rfp_margin = (int16_t)(RFP_MARGIN[depth] - (improving ? RFP_IMP_BONUS : 0));
	tst.w 146(%sp)	| %sfp
	jeq .L2500
| search.c:685:             int16_t rfp_margin = (int16_t)(RFP_MARGIN[depth] - (improving ? RFP_IMP_BONUS : 0));
	add.w #-20,%d1	|, _47
.L2500:
	move.w 104(%sp),%a0	| %sfp, _53
| search.c:686:             if (eval - rfp_margin >= beta) {
	move.w %d0,%a1	| eval, _50
	sub.w %d1,%a1	| _47, _52
| search.c:686:             if (eval - rfp_margin >= beta) {
	cmp.l %a1,%a0	| _52, _53
	jle .L2326
.L2133:
| search.c:691:         if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && eval + RAZOR_MARGIN[depth] <= alpha) {
	cmp.w #2,72(%sp)	|, %sfp
	jgt .L2135
| search.c:691:         if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && eval + RAZOR_MARGIN[depth] <= alpha) {
	cmp.w #-28871,60(%sp)	|, %sfp
	jlt .L2325
| search.c:691:         if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && eval + RAZOR_MARGIN[depth] <= alpha) {
	move.w 72(%sp),%a0	| %sfp, _55
	add.l %a0,%a0	| _55, tmp914
	lea RAZOR_MARGIN,%a1	|, tmp911
	move.w (%a0,%a1.l),%a0	| RAZOR_MARGIN[_55], _57
| search.c:691:         if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && eval + RAZOR_MARGIN[depth] <= alpha) {
	lea (%a0,%d0.w),%a1	|, _58
| search.c:691:         if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && eval + RAZOR_MARGIN[depth] <= alpha) {
	move.w 60(%sp),%a0	| %sfp, _59
| search.c:691:         if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && eval + RAZOR_MARGIN[depth] <= alpha) {
	cmp.l %a1,%a0	| _58, _59
	jge .L2591
.L2325:
| search.c:691:         if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && eval + RAZOR_MARGIN[depth] <= alpha) {
	clr.w 132(%sp)	| %sfp
| search.c:607:     uint8_t threat_sq = SQ_NONE;
	move.b #-128,87(%sp)	|, %sfp
| search.c:584:     sint improving, mate_threat = 0;
	clr.w 144(%sp)	| %sfp
	jra .L2136
.L2210:
| search.c:852:                         sint pi, has_r6 = 0;
	clr.w %d4	| has_r6
	move.l 44(%sp),%a0	| %sfp, ivtmp.1634
	move.w %d0,%d1	|, _1922
	subq.w #1,%d1	|, _1922
	and.l #65535,%d1	|, _1922
	add.l %d1,%d1	| _1922, _1920
	lea 2(%a0,%d1.l),%a3	|, _1917
| search.c:853:                         for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
	clr.w 116(%sp)	| %sfp
	move.b 87(%sp),%d2	| %sfp, threat_sq
	clr.w %d6	| q_pos_end
	move.l %a4,68(%sp)	| tmp1487, %sfp
	jra .L2222
.L2539:
| search.c:309:             int c = (b->npcount[WHITE] == 2) ? WHITE : BLACK;
	cmp.b #2,%d0	|, _865
	sne %d0		| tmp849
	ext.w %d0	| tmp850
	ext.l %d0	| tmp848
| search.c:310:             uint8_t pt = PC_TYPE(b->sq[b->nplist[c][1]]);
	lsl.l #4,%d0	|, tmp852
	move.l %a6,%a0	| b, tmp853
	sub.l %d0,%a0	| tmp852, tmp853
	moveq #0,%d0	| _873
	move.b 257(%a0),%d0	| MEM[(const struct Board *)b_532(D)].nplist[c_871][1], _873
| search.c:310:             uint8_t pt = PC_TYPE(b->sq[b->nplist[c][1]]);
	move.b 64(%a6,%d0.l),%d0	| MEM[(const struct Board *)b_532(D)].sq[_873], pt_875
	and.b #7,%d0	|, pt_875
| search.c:311:             if (pt == PT_KNIGHT || pt == PT_BISHOP) return 1;
	subq.b #2,%d0	|, _876
| search.c:311:             if (pt == PT_KNIGHT || pt == PT_BISHOP) return 1;
	cmp.b #1,%d0	|, _876
	jls .L2383
| search.c:615:             Score mate_lo = (Score)(-SCORE_MATE + ply);
	move.w 66(%sp),%d7	| %sfp,
	add.w #-29000,%d7	|,
	move.w %d7,60(%sp)	|, %sfp
| search.c:617:             if (alpha < mate_lo) alpha = mate_lo;
	move.w 128(%sp),%d1	| %sfp,
	cmp.w %d7,%d1	|,
	jle .L2083
	jra .L2540
.L2574:
| search.c:780:                             if (n_bad < 32) bad_caps[n_bad++] = cand;
	move.w 106(%sp),%a0	| %sfp, _124
| search.c:780:                             if (n_bad < 32) bad_caps[n_bad++] = cand;
	add.l %a0,%a0	| _124, tmp1064
	moveq #0,%d7
	add.l %sp,%d7	|,
	add.l %d7,%a0	|, tmp1065
	move.w %d6,232(%a0)	| cand, bad_caps[_124]
| search.c:773:                     HMove cand = pick_best_move(moves, scores, cnt, idx++);
	move.w %d3,%d7	| idx, idx
| search.c:780:                             if (n_bad < 32) bad_caps[n_bad++] = cand;
	addq.w #1,106(%sp)	|, %sfp
	jra .L2234
.L2553:
| search.c:982:                             if (R < 0) R = 0;
	clr.w %d0	| _444
	jra .L2272
.L2542:
| search.c:623:     if (ply >= MAX_PLY - 1) return eval_position(b);
	move.l %a6,492(%sp)	| b,
| search.c:1080: }
	movem.l (%sp)+,#23800	|,
	lea (452,%sp),%sp	|,
| search.c:623:     if (ply >= MAX_PLY - 1) return eval_position(b);
	jra eval_position
.L2548:
| tt.h:51:     if (s < -SCORE_MATE_IN_MAX) return (Score)(s + ply);
	add.w 66(%sp),%d0	| %sfp, eval
| tt.h:51:     if (s < -SCORE_MATE_IN_MAX) return (Score)(s + ply);
	jra .L2118
.L2582:
| search.c:656:             int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
	move.w 448(%a6),142(%sp)	| b_532(D)->mat, %sfp
| search.c:656:             int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
	tst.b 436(%a6)	| b_532(D)->side
	jeq .L2109
| search.c:656:             int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
	neg.w 142(%sp)	| %sfp
.L2109:
| search.c:657:             int16_t pad = LAZY_PAD[depth];
	move.w 72(%sp),%a0	| %sfp, _31
| search.c:658:             if (mat_stm >= beta + pad || mat_stm <= alpha - pad) {
	move.w 142(%sp),%d2	| %sfp,
	ext.l %d2	| _32
| search.c:657:             int16_t pad = LAZY_PAD[depth];
	move.l %a0,%d1	| _31, tmp1485
	add.l %a0,%d1	| _31, tmp1485
| search.c:658:             if (mat_stm >= beta + pad || mat_stm <= alpha - pad) {
	lea LAZY_PAD,%a0	|, tmp878
	move.w (%a0,%d1.l),%a1	| LAZY_PAD[_31], _34
	move.w 104(%sp),%a0	| %sfp, _53
	move.l %a0,%d0	| _53, _35
	add.l %a1,%d0	| _34, _35
| search.c:658:             if (mat_stm >= beta + pad || mat_stm <= alpha - pad) {
	cmp.l %d2,%d0	| _32, _35
	jle .L2110
| search.c:658:             if (mat_stm >= beta + pad || mat_stm <= alpha - pad) {
	move.w 60(%sp),%a3	| %sfp, _37
	move.l %a3,%d0	| _37, _39
	sub.l %a1,%d0	| _34, _39
| search.c:658:             if (mat_stm >= beta + pad || mat_stm <= alpha - pad) {
	cmp.l %d2,%d0	| _32, _39
	jlt .L2107
.L2110:
| search.c:669:             g_ctx.eval_stack[ply] = SCORE_NONE;
	move.l 112(%sp),%d0	| %sfp, tmp885
	add.l #24726,%d0	|, tmp885
	add.l %d0,%d0	| tmp885, tmp886
	move.w #-31000,(%a4,%d0.l)	|, g_ctx.eval_stack[_4]
| search.c:673:         if (tte) {
	cmp.w #0,%a2	|, _1105
	jne .L2320
| search.c:684:         if (depth <= 6 && beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX) {
	move.w 104(%sp),%d0	| %sfp, _1042
	add.w #28871,%d0	|, _1042
	cmp.w #-7794,%d0	|, _1042
	jhi .L2323
| search.c:685:             int16_t rfp_margin = (int16_t)(RFP_MARGIN[depth] - (improving ? RFP_IMP_BONUS : 0));
	lea RFP_MARGIN,%a1	|, tmp900
	move.w (%a1,%d1.l),%d1	| RFP_MARGIN[_31], _47
| search.c:672:         eval = static_eval;
	move.w 142(%sp),%d0	| %sfp, eval
| search.c:670:             improving = 0;
	clr.w 146(%sp)	| %sfp
| search.c:686:             if (eval - rfp_margin >= beta) {
	move.w %d0,%a1	| eval, _50
	sub.w %d1,%a1	| _47, _52
| search.c:686:             if (eval - rfp_margin >= beta) {
	cmp.l %a1,%a0	| _52, _53
	jgt .L2133
	jra .L2326
.L2550:
| search.c:683:     if (!pv_node && !in_chk) {
	moveq #1,%d4	|,
	cmp.l 76(%sp),%d4	| %sfp,
	jlt .L2329
| search.c:676:             if (fl == TT_EXACT || (fl == TT_LOWER && ts > eval) || (fl == TT_UPPER && ts < eval)) {
	cmp.w 142(%sp),%d0	| %sfp, eval
	jgt .L2321
| search.c:684:         if (depth <= 6 && beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX) {
	cmp.w #6,72(%sp)	|, %sfp
	jgt .L2592
	jra .L2128
.L2320:
| search.c:670:             improving = 0;
	clr.w 146(%sp)	| %sfp
	jra .L2111
.L2587:
| tt.h:51:     if (s < -SCORE_MATE_IN_MAX) return (Score)(s + ply);
	add.w 66(%sp),%d1	| %sfp, _24
| tt.h:51:     if (s < -SCORE_MATE_IN_MAX) return (Score)(s + ply);
	jra .L2099
.L2591:
| search.c:692:             Score qsc = q_entry(b, alpha, beta, ply, 1);
	pea 1.w
	move.l 116(%sp),-(%sp)	| %sfp,
	move.w 112(%sp),-(%sp)	| %sfp,
	move.w 70(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr q_entry
| search.c:693:             if (g_ctx.stopped) return 0;
	lea (16,%sp),%sp	|,
	tst.l g_ctx+40	| g_ctx.stopped
	jne .L2383
| search.c:694:             if (qsc <= alpha) return qsc;
	cmp.w 60(%sp),%d0	| %sfp, qsc
	jgt .L2325
.L2326:
| search.c:694:             if (qsc <= alpha) return qsc;
	move.w %d0,60(%sp)	| qsc, %sfp
| search.c:1080: }
	move.w 60(%sp),%d0	| %sfp,
	movem.l (%sp)+,#23800	|,
	lea (452,%sp),%sp	|,
	rts	
.L2135:
| search.c:697:         if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
	tst.l %d3	| allow_null
	jeq .L2329
| search.c:697:         if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
	cmp.w 104(%sp),%d0	| %sfp, eval
	jlt .L2329
| search.c:697:         if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
	move.b 436(%a6),%d2	| b_532(D)->side, _61
| board.h:100:     return b->npcount[side] > 1;
	moveq #0,%d1	| _735
	move.b %d2,%d1	| _61, _735
	lea (%a6,%d1.l),%a0	| b, _735, tmp923
| search.c:697:         if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
	cmp.b #1,288(%a0)	|, MEM[(const struct Board *)b_532(D)].npcount[_735]
	jls .L2329
.L2132:
| search.c:704:             nd = depth - 1 - R;
	move.w 72(%sp),%a1	| %sfp, _1030
	subq.w #1,%a1	|, _1030
| search.c:703:             R = (int)NMP_BASE_R[depth < 32 ? depth : 31] + extra;
	move.w 72(%sp),%d1	| %sfp, _66
	cmp.w #31,%d1	|,
	jle .L2138
	moveq #31,%d1	|, _66
.L2138:
| search.c:703:             R = (int)NMP_BASE_R[depth < 32 ? depth : 31] + extra;
	lea NMP_BASE_R,%a0	|, tmp925
	move.b (%a0,%d1.w),%d1	| NMP_BASE_R[_67], _69
	and.w #255,%d1	|, _69
| search.c:704:             nd = depth - 1 - R;
	move.w %a1,%a0	| _1030, _1016
	sub.w %d1,%a0	| _69, _1016
| search.c:698:             sint extra = (eval - beta) >> 8;
	move.w %d0,%a1	| eval,
	sub.w 104(%sp),%a1	| %sfp,
	move.l %a1,%d0	|, _64
| search.c:698:             sint extra = (eval - beta) >> 8;
	asr.l #8,%d0	|, _65
| search.c:702:             if (extra > NMP_EXTRA_CAP) extra = NMP_EXTRA_CAP;
	moveq #3,%d1	|,
	cmp.l %d0,%d1	| _65,
	jge .L2139
	moveq #3,%d0	|, _65
.L2139:
| search.c:704:             nd = depth - 1 - R;
	move.w %a0,%d5	| _1016, _179
	sub.w %d0,%d5	| _65, _179
| search.c:705:             if (nd < 0) nd = 0;
	jmi .L2593
.L2140:
| search.c:707:             g_ctx.move_stack[ply] = MV_NONE;
	move.l 112(%sp),%d0	| %sfp, tmp936
	add.l #24790,%d0	|, tmp936
	add.l %d0,%d0	| tmp936, tmp937
	clr.w (%a4,%d0.l)	| g_ctx.move_stack[_4]
| search.c:708:             g_ctx.child_best[ply + 1] = MV_NONE;
	move.l 108(%sp),%d6	| %sfp, tmp1491
	add.l #24854,%d6	|, tmp1491
	move.l %d6,%d0	| tmp1491, tmp940
	add.l %d6,%d0	| tmp1491, tmp940
	clr.w (%a4,%d0.l)	| g_ctx.child_best[_17]
| board.c:1042:     u->ep_sq    = b->ep_sq;
	move.w 438(%a6),%d4	| MEM <vector(2) unsigned char> [(unsigned char *)b_532(D) + 438B], vect__892.1568
	move.w %d4,%d0	| vect__892.1568, tmp941
	lsr.w #8,%d0	|, tmp941
| board.c:1042:     u->ep_sq    = b->ep_sq;
	move.w %d4,156(%sp)	| vect__892.1568, MEM <vector(2) unsigned char> [(unsigned char *)&u + 8B]
| board.c:1044:     u->hash     = b->hash;
	move.l 440(%a6),%d1	| b_532(D)->hash, _894
| board.c:1044:     u->hash     = b->hash;
	move.l %d1,158(%sp)	| _894, u.hash
| board.c:1045:     u->hash_hi  = b->hash_hi;
	move.w 444(%a6),%d3	| b_532(D)->hash_hi, _895
| board.c:1045:     u->hash_hi  = b->hash_hi;
	move.w %d3,162(%sp)	| _895, u.hash_hi
| board.c:1047:     if (b->ep_sq != SQ_NONE) {
	cmp.b #-128,%d0	|, tmp941
	jeq .L2141
| board.c:1049:         b->hash    ^= ZOB_EP[ef];
	and.l #7,%d0	|, _897
	add.l %d0,%d0	| _897, tmp945
	move.l %d0,%a1	| tmp945, tmp946
	add.l %d0,%a1	| tmp945, tmp946
| board.c:1049:         b->hash    ^= ZOB_EP[ef];
	lea ZOB_EP,%a0	|, tmp944
	move.l (%a1,%a0.l),%d7	| ZOB_EP[_897],
	eor.l %d7,%d1	|, _894
| board.c:1050:         b->hash_hi ^= ZOB_EP_HI[ef];
	lea ZOB_EP_HI,%a0	|, tmp947
| board.c:1050:         b->hash_hi ^= ZOB_EP_HI[ef];
	move.w (%a0,%d0.l),%d0	| ZOB_EP_HI[_897],
	eor.w %d0,%d3	|, _895
| board.c:1051:         b->ep_sq    = SQ_NONE;
	move.b #-128,438(%a6)	|, b_532(D)->ep_sq
.L2141:
| board.c:1053:     b->side     ^= 1u;
	eor.b #1,%d2	|, _61
	move.b %d2,436(%a6)	| _61, b_532(D)->side
| board.c:1054:     b->hash     ^= ZOB_SIDE;
	move.l ZOB_SIDE,%d0	| ZOB_SIDE, _906
	eor.l %d1,%d0	| _894, _906
	move.l %d0,440(%a6)	| _906, b_532(D)->hash
| board.c:1055:     b->hash_hi  ^= ZOB_SIDE_HI;
	move.w ZOB_SIDE_HI,%d1	| ZOB_SIDE_HI,
	eor.w %d1,%d3	|, _909
	move.w %d3,444(%a6)	| _909, b_532(D)->hash_hi
| board.c:1056:     b->halfmove++;
	addq.b #1,%d4	|,
	move.b %d4,439(%a6)	|, b_532(D)->halfmove
| board.c:1057:     b->ply++;
	move.w 454(%a6),%d1	| b_532(D)->ply, _912
	addq.w #1,%d1	|, _912
	move.w %d1,454(%a6)	| _912, b_532(D)->ply
| board.c:1058:     if (b->ply < MAX_GAME_HIST) {
	cmp.w #511,%d1	|, _912
	jhi .L2142
| board.c:1059:         b->hist_hash[b->ply]    = b->hash;
	and.l #65535,%d1	|,
	move.l %d1,%a0	|, _913
| board.c:1059:         b->hist_hash[b->ply]    = b->hash;
	moveq #114,%d1	|, tmp949
	add.l %a0,%d1	| _913, tmp949
	add.l %d1,%d1	| tmp949, tmp950
	add.l %d1,%d1	| tmp950, tmp951
	move.l %d0,(%a6,%d1.l)	| _906, b_532(D)->hist_hash[_913]
| board.c:1060:         b->hist_hash_hi[b->ply] = b->hash_hi;
	lea (1252,%a0),%a0	|, tmp952
	add.l %a0,%a0	| tmp952, tmp953
	move.w %d3,(%a0,%a6.l)	| _909, b_532(D)->hist_hash_hi[_913]
.L2142:
| search.c:710:             nsc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-beta + 1), ply + 1, nd, 0, 0));
	clr.l -(%sp)
	clr.w -(%sp)
	move.w %d5,-(%sp)	| _179,
	move.l 116(%sp),-(%sp)	| %sfp,
	moveq #1,%d2	|,
	sub.w 116(%sp),%d2	| %sfp,
	move.w %d2,-(%sp)	|,
	move.w 118(%sp),%d3	| %sfp,
	neg.w %d3
	move.w %d3,-(%sp)	|,
	move.l %a6,-(%sp)	| b,
	jsr via_gate
| board.c:1066:     b->ply--;
	subq.w #1,454(%a6)	|, b_532(D)->ply
| board.c:1067:     b->side    ^= 1u;
	eor.b #1,436(%a6)	|, b_532(D)->side
| board.c:1068:     b->ep_sq    = u->ep_sq;
	move.w 176(%sp),438(%a6)	| MEM <const vector(2) unsigned char> [(unsigned char *)&u + 8B], MEM <vector(2) unsigned char> [(unsigned char *)b_532(D) + 438B]
| board.c:1070:     b->hash     = u->hash;
	move.l 178(%sp),440(%a6)	| u.hash, b_532(D)->hash
| board.c:1071:     b->hash_hi  = u->hash_hi;
	move.w 182(%sp),444(%a6)	| u.hash_hi, b_532(D)->hash_hi
| search.c:713:             if (g_ctx.stopped) return 0;
	lea (20,%sp),%sp	|,
	tst.l g_ctx+40	| g_ctx.stopped
	jne .L2383
| search.c:710:             nsc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-beta + 1), ply + 1, nd, 0, 0));
	neg.w %d0	| nsc
| search.c:714:             if (nsc >= beta) {
	cmp.w 104(%sp),%d0	| %sfp, nsc
	jge .L2594
| search.c:718:             if (g_ctx.child_best[ply + 1] != MV_NONE) {
	add.l %d6,%d6	| tmp1491, tmp960
	move.w (%a4,%d6.l),%d1	| g_ctx.child_best[_17], _85
| search.c:718:             if (g_ctx.child_best[ply + 1] != MV_NONE) {
	jeq .L2331
| search.c:719:                 threat_sq = MV_TO88(g_ctx.child_best[ply + 1]);
	lsr.w #8,%d1	|, _86
| search.c:719:                 threat_sq = MV_TO88(g_ctx.child_best[ply + 1]);
	and.b #119,%d1	|,
	move.b %d1,87(%sp)	|, %sfp
| search.c:721:             if (nsc <= -SCORE_MATE_IN_MAX) {
	cmp.w #-28871,%d0	|, nsc
	slt %d0		| tmp963
	ext.w %d0	| tmp962
	neg.w %d0	| tmp962
	move.w %d0,144(%sp)	| tmp962, %sfp
	move.w %d0,132(%sp)	| tmp962, %sfp
.L2597:
| search.c:736:     if (depth >= 4 && tt_move == MV_NONE) {
	cmp.w #3,72(%sp)	|, %sfp
	jle .L2136
	jra .L2130
.L2593:
| search.c:705:             if (nd < 0) nd = 0;
	clr.w %d5	| _179
	jra .L2140
.L2357:
| search.c:818:                     uint8_t rank6 = (us_c == WHITE) ? 0x50u : 0x20u;
	moveq #32,%d3	|, rank6
	jra .L2182
.L2184:
| search.c:823:                     if (threat_sq == SQ_NONE && !has_r6) {
	cmp.b #-128,87(%sp)	|, %sfp
	jeq .L2310
| search.c:821:                         if ((b->pwlist[us_c][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
	moveq #1,%d3	|, has_r6
.L2311:
| search.c:828:                         cnt = movegen_quiet(b, moves);
	move.l 44(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr movegen_quiet
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	addq.l #8,%sp	|,
	tst.w %d0	| _1381
	jle .L2360
.L2188:
	move.l 44(%sp),%a0	| %sfp, ivtmp.1616
	subq.w #1,%d0	|, _2134
	and.l #65535,%d0	|, _2134
	add.l %d0,%d0	| _2134, _2146
	lea 2(%a0,%d0.l),%a1	|, _643
| search.c:827:                         sint ti, n_sp = 0;
	clr.w %d5	| n_sp
	move.b 87(%sp),%d4	| %sfp, threat_sq
	move.l %a0,%a3	| ivtmp.1616, moves
	move.l %a1,%d2	| _643, _643
	move.l 82(%sp),%a1	| %sfp, scores
.L2204:
| search.c:830:                             HMove qm = moves[ti];
	move.w (%a0)+,%d0	| MEM[(HMove *)_2122], qm
| search.c:831:                             uint8_t f88 = MV_FROM88(qm);
	move.b %d0,%d1	|, f88
	and.b #119,%d1	|, f88
| search.c:833:                             if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	cmp.b %d4,%d1	| threat_sq, f88
	jeq .L2195
| search.c:833:                             if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	tst.w %d3	| has_r6
	jeq .L2595
.L2196:
| search.c:834:                                 (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	and.l #255,%d1	|, _148
| search.c:834:                                 (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	move.b 64(%a6,%d1.l),%d1	| b_532(D)->sq[_148], _690
	and.b #7,%d1	|, _690
	cmp.b #1,%d1	|, _690
	jeq .L2200
.L2519:
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	cmp.l %d2,%a0	| _643, ivtmp.1616
	jeq .L2194
| search.c:830:                             HMove qm = moves[ti];
	move.w (%a0)+,%d0	|, qm
| search.c:831:                             uint8_t f88 = MV_FROM88(qm);
	move.b %d0,%d1	|, f88
	and.b #119,%d1	|, f88
| search.c:833:                             if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	cmp.b %d4,%d1	| threat_sq, f88
	jne .L2196
.L2195:
| search.c:835:                                 moves[n_sp] = qm;
	move.w %d5,%d1	| n_sp,
	ext.l %d1	| n_sp
	add.l %d1,%d1	| n_sp, _151
| search.c:835:                                 moves[n_sp] = qm;
	move.w %d0,(%a3,%d1.l)	| qm, *_152
| search.c:836:                                 scores[n_sp++] = 10000;
	addq.w #1,%d5	|, n_sp
| search.c:836:                                 scores[n_sp++] = 10000;
	move.w #10000,(%a1,%d1.l)	|, *_155
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	cmp.l %d2,%a0	| _643, ivtmp.1616
	jne .L2204
.L2194:
| search.c:844:                         stage = (cnt > 0) ? STG_QUIET : STG_BAD_TACT;
	clr.w 40(%sp)	| %sfp
| search.c:840:                         q_spec_end = n_sp;
	move.w %d5,130(%sp)	| n_sp, %sfp
| search.c:842:                         q_neg_start = n_sp;
	move.w %d5,124(%sp)	| n_sp, %sfp
| search.c:841:                         q_pos_end = n_sp;
	move.w %d5,116(%sp)	| n_sp, %sfp
| search.c:843:                         idx = 0;
	clr.w %d7	| idx
| search.c:844:                         stage = (cnt > 0) ? STG_QUIET : STG_BAD_TACT;
	tst.w %d5	| n_sp
	jle .L2502
| search.c:885:                     stage = STG_QUIET;
	moveq #7,%d4	|, stage
	jra .L2470
.L2200:
| search.c:832:                             uint8_t t88 = MV_TO88(qm);
	move.w %d0,%d1	| qm, _146
	lsr.w #8,%d1	|, _146
	and.b #112,%d1	|, _689
| search.c:834:                                 (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	cmp.b #96,%d1	|, _689
	jeq .L2195
| search.c:834:                                 (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	cmp.b #16,%d1	|, _689
	jne .L2519
| search.c:835:                                 moves[n_sp] = qm;
	move.w %d5,%d1	| n_sp,
	ext.l %d1	| n_sp
	add.l %d1,%d1	| n_sp, _151
| search.c:835:                                 moves[n_sp] = qm;
	move.w %d0,(%a3,%d1.l)	| qm, *_152
| search.c:836:                                 scores[n_sp++] = 10000;
	addq.w #1,%d5	|, n_sp
| search.c:836:                                 scores[n_sp++] = 10000;
	move.w #10000,(%a1,%d1.l)	|, *_155
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	cmp.l %d2,%a0	| _643, ivtmp.1616
	jne .L2204
	jra .L2194
.L2595:
| search.c:833:                             if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	move.l %a0,%d1	| ivtmp.1616, ivtmp.1616
.L2199:
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	cmp.l %d2,%d1	| _643, ivtmp.1616
	jeq .L2194
| search.c:830:                             HMove qm = moves[ti];
	move.l %d1,%a0	| ivtmp.1616, ivtmp.1616
	move.w (%a0)+,%d0	| MEM[(HMove *)_1393], qm
| search.c:831:                             uint8_t f88 = MV_FROM88(qm);
	move.b %d0,%d6	|, f88_1389
	and.b #119,%d6	|, f88_1389
| search.c:833:                             if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	cmp.b %d4,%d6	| threat_sq, f88_1389
	jeq .L2195
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	cmp.l %d2,%a0	| _643, ivtmp.1616
	jeq .L2194
| search.c:830:                             HMove qm = moves[ti];
	move.w (%a0),%d0	| MEM[(HMove *)_1529], qm
	addq.l #4,%d1	|, ivtmp.1616
| search.c:831:                             uint8_t f88 = MV_FROM88(qm);
	move.b %d0,%d6	|, f88_1533
	and.b #119,%d6	|, f88_1533
| search.c:833:                             if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
	cmp.b %d4,%d6	| threat_sq, f88_1533
	jne .L2199
	move.l %d1,%a0	| ivtmp.1616, ivtmp.1616
| search.c:835:                                 moves[n_sp] = qm;
	move.w %d5,%d1	| n_sp,
	ext.l %d1	| n_sp
	add.l %d1,%d1	| n_sp, _151
| search.c:835:                                 moves[n_sp] = qm;
	move.w %d0,(%a3,%d1.l)	| qm, *_152
| search.c:836:                                 scores[n_sp++] = 10000;
	addq.w #1,%d5	|, n_sp
| search.c:836:                                 scores[n_sp++] = 10000;
	move.w #10000,(%a1,%d1.l)	|, *_155
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	cmp.l %d2,%a0	| _643, ivtmp.1616
	jne .L2204
	jra .L2194
.L2183:
| search.c:823:                     if (threat_sq == SQ_NONE && !has_r6) {
	cmp.b #-128,87(%sp)	|, %sfp
	jeq .L2386
| search.c:828:                         cnt = movegen_quiet(b, moves);
	move.l 44(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr movegen_quiet
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	addq.l #8,%sp	|,
| search.c:819:                     sint pi, has_r6 = 0;
	clr.w %d3	| has_r6
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	tst.w %d0	| _1381
	jgt .L2188
.L2360:
	clr.w 40(%sp)	| %sfp
| search.c:827:                         sint ti, n_sp = 0;
	clr.w 130(%sp)	| %sfp
	clr.w 124(%sp)	| %sfp
	clr.w 116(%sp)	| %sfp
	clr.w %d5	| n_sp
| search.c:843:                         idx = 0;
	clr.w %d7	| idx
| search.c:844:                         stage = (cnt > 0) ? STG_QUIET : STG_BAD_TACT;
	moveq #8,%d4	|, stage
	jra .L2470
.L2310:
| search.c:828:                         cnt = movegen_quiet(b, moves);
	move.l 44(%sp),-(%sp)	| %sfp,
	move.l %a6,-(%sp)	| b,
	jsr movegen_quiet
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	addq.l #8,%sp	|,
	tst.w %d0	| _141
	jle .L2360
	move.l 44(%sp),%a0	| %sfp, ivtmp.1610
	subq.w #1,%d0	|, _2132
	and.l #65535,%d0	|, _2132
	add.l %d0,%d0	| _2132, _2120
	lea 2(%a0,%d0.l),%a1	|, _2096
| search.c:827:                         sint ti, n_sp = 0;
	clr.w %d5	| n_sp
	move.l %a0,%a3	| ivtmp.1610, moves
	move.l %a1,%d2	| _2096, _2096
	move.l 82(%sp),%a1	| %sfp, scores
| search.c:830:                             HMove qm = moves[ti];
	move.w (%a0)+,%d0	| MEM[(HMove *)_2144], qm
| search.c:834:                                 (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	moveq #119,%d1	|, _1978
	and.l %d0,%d1	| qm, _1978
| search.c:834:                                 (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	move.b 64(%a6,%d1.l),%d1	| b_532(D)->sq[_1978], _1976
	and.b #7,%d1	|, _1976
	cmp.b #1,%d1	|, _1976
	jeq .L2596
.L2191:
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	cmp.l %a0,%d2	| ivtmp.1610, _2096
	jeq .L2194
.L2536:
| search.c:830:                             HMove qm = moves[ti];
	move.w (%a0)+,%d0	| MEM[(HMove *)_2144], qm
| search.c:834:                                 (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	moveq #119,%d1	|, _1978
	and.l %d0,%d1	| qm, _1978
| search.c:834:                                 (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	move.b 64(%a6,%d1.l),%d1	| b_532(D)->sq[_1978], _1976
	and.b #7,%d1	|, _1976
	cmp.b #1,%d1	|, _1976
	jne .L2191
.L2596:
| search.c:832:                             uint8_t t88 = MV_TO88(qm);
	move.w %d0,%d1	| qm, _1975
	lsr.w #8,%d1	|, _1975
	and.b #112,%d1	|, _1973
| search.c:834:                                 (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	cmp.b #96,%d1	|, _1973
	jeq .L2192
| search.c:834:                                 (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
	cmp.b #16,%d1	|, _1973
	jne .L2191
.L2192:
| search.c:835:                                 moves[n_sp] = qm;
	move.w %d5,%d1	| n_sp,
	ext.l %d1	| n_sp
	add.l %d1,%d1	| n_sp, _1986
| search.c:835:                                 moves[n_sp] = qm;
	move.w %d0,(%a3,%d1.l)	| qm, *_1985
| search.c:836:                                 scores[n_sp++] = 10000;
	addq.w #1,%d5	|, n_sp
| search.c:836:                                 scores[n_sp++] = 10000;
	move.w #10000,(%a1,%d1.l)	|, *_1980
| search.c:829:                         for (ti = 0; ti < cnt; ti++) {
	cmp.l %a0,%d2	| ivtmp.1610, _2096
	jne .L2536
	jra .L2194
.L2554:
| search.c:1022:                             int16_t bonus = HIST_BONUS[depth < 16 ? depth : 15];
	move.l %a3,%d7	| _224, _224
	move.w %d3,%a3	| sc, sc
	move.w %d6,%d3	| cand, cand
	move.w 72(%sp),%a0	| %sfp, _328
	cmp.w #15,72(%sp)	|, %sfp
	jle .L2285
	move.w #15,%a0	|, _328
.L2285:
	move.w %a0,%a0	| _328, _329
| search.c:1022:                             int16_t bonus = HIST_BONUS[depth < 16 ? depth : 15];
	add.l %a0,%a0	| _329, tmp1297
	lea HIST_BONUS,%a1	|, tmp1293
	move.w (%a0,%a1.l),%d0	| HIST_BONUS[_329], bonus
| search.c:1024:                             if (!is_tact) {
	tst.w 68(%sp)	| %sfp
	jne .L2286
| search.c:1025:                                 if (m != g_ctx.killers[ply][0]) {
	move.l 138(%sp),%d1	| %sfp, tmp1300
	add.l %d1,%d1	|, tmp1300
	add.l %d1,%d1	| tmp1300, tmp1301
	move.w (%a4,%d1.l),%a0	| g_ctx.killers[_4][0], _330
| search.c:1025:                                 if (m != g_ctx.killers[ply][0]) {
	cmp.w %a0,%d3	| _330, cand
	jeq .L2287
| search.c:1027:                                     g_ctx.killers[ply][0] = m;
	move.l %d3,%d2	|, _1939
	swap %d2	| _1939
	clr.w %d2	| _1939
	move.w %a0,%d2	| _330, _1939
	move.l %d2,(%a4,%d1.l)	| _1939, MEM <vector(2) short unsigned int> [(short unsigned int *)vectp.1577_1940]
.L2287:
| search.c:1031:                                     g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)] = m;
	move.b 436(%a6),%d6	| b_532(D)->side, pretmp_2155
| search.c:1029:                                 if (ply > 0 && g_ctx.move_stack[ply - 1] != MV_NONE) {
	tst.w 66(%sp)	| %sfp
	jle .L2515
| search.c:1029:                                 if (ply > 0 && g_ctx.move_stack[ply - 1] != MV_NONE) {
	move.l 112(%sp),%d1	| %sfp, tmp1312
	add.l #24789,%d1	|, tmp1312
	add.l %d1,%d1	| tmp1312, tmp1313
	move.w (%a4,%d1.l),%d4	| g_ctx.move_stack[_331], _332
| search.c:1029:                                 if (ply > 0 && g_ctx.move_stack[ply - 1] != MV_NONE) {
	jeq .L2515
| search.c:1031:                                     g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)] = m;
	move.b %d6,%d1	| pretmp_2155, _334
	eor.b #1,%d1	|, _334
	and.l #255,%d1	|, _335
| search.c:1031:                                     g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)] = m;
	lea SQ64_TBL,%a1	|, tmp1486
	moveq #119,%d2	|, _336
	and.l %d4,%d2	| _332, _336
	move.b (%a1,%d2.l),%d2	| SQ64_TBL[_336], _338
	and.l #255,%d2	|, _338
| search.c:1031:                                     g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)] = m;
	lsl.l #6,%d1	|, tmp1322
	move.l %d1,%d5	| tmp1322, tmp1323
	add.l %d2,%d5	| _338, tmp1323
| search.c:1031:                                     g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)] = m;
	move.w %d4,%d1	| _332, _339
	lsr.w #8,%d1	|, _339
	and.l #119,%d1	|, _340
	moveq #0,%d2	| _342
	move.b (%a1,%d1.l),%d2	| SQ64_TBL[_340], _342
| search.c:1031:                                     g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)] = m;
	move.l %d5,%d1	| tmp1323, tmp1330
	lsl.l #6,%d1	|, tmp1330
	add.l %d2,%d1	| _342, tmp1331
	add.l #150,%d1	|, tmp1332
	add.l %d1,%d1	| tmp1332, tmp1333
	move.w %d3,(%a4,%d1.l)	| cand, g_ctx.countermove[_335][_338][_342]
.L2288:
| search.c:1033:                                 update_history(&g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)], bonus);
	moveq #0,%d2	| _344
	move.b %d6,%d2	| pretmp_2155, _344
| search.c:1033:                                 update_history(&g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)], bonus);
	moveq #0,%d4	| _347
	move.b (%a1,%d7.l),%d4	| SQ64_TBL[_1379], _347
| search.c:1033:                                 update_history(&g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)], bonus);
	move.w %d3,%d1	| cand, _348
	lsr.w #8,%d1	|, _348
	and.l #119,%d1	|, _350
	moveq #0,%d6	| _352
	move.b (%a1,%d1.l),%d6	| SQ64_TBL[_350], _352
| search.c:294:     int16_t hv = *h;
	move.l %d2,%d1	| _344, tmp1341
	lsl.l #6,%d1	|, tmp1341
	add.l %d4,%d1	| _347, tmp1342
	lsl.l #6,%d1	|, tmp1343
	add.l %d6,%d1	| _352, tmp1344
	add.l #8342,%d1	|, tmp1345
	move.l %d1,%d2	| tmp1345, tmp1346
	add.l %d1,%d2	| tmp1345, tmp1346
	move.w (%a4,%d2.l),%d1	| MEM <struct SearchCtx> [(int16_t *)&g_ctx].history[_344][_347][_352], hv
| search.c:299:     *h = (int16_t)val;
	lea g_ctx,%a4	|, tmp1487
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	move.w %d0,%a0	| bonus, _764
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	lea (%a0,%d1.w),%a0	|, _765
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	muls.w %d0,%d1	| bonus, _768
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	move.l %d1,%d4	| _768, _769
	moveq #13,%d7	|,
	asr.l %d7,%d4	|, _769
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	move.l %a0,%d1	| _765, val_770
	sub.l %d4,%d1	| _769, val_770
| search.c:298:     else if (val < -8000) val = -8000;
	cmp.l #-8000,%d1	|, val_770
	jge .L2289
	move.l #-8000,%d1	|, val_770
.L2290:
| search.c:299:     *h = (int16_t)val;
	move.w %d1,(%a4,%d2.l)	| val_770, MEM <struct SearchCtx> [(int16_t *)&g_ctx].history[_344][_347][_352]
| search.c:1034:                                 for (q = 0; q < n_quiets; q++) {
	tst.w 100(%sp)	| %sfp
	jle .L2291
	move.w %d0,%d6	| bonus, abs_b_781
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	move.w %d0,%d1	| bonus, _356
	neg.w %d1	| _356
	move.w %d1,%a0	| _356,
	move.l %a0,40(%sp)	|, %sfp
	lea (360,%sp),%a2	|,, ivtmp.1592
	moveq #0,%d1	| n_quiets
	move.w 100(%sp),%d1	| %sfp, n_quiets
	add.l %d1,%d1	| n_quiets, _540
	move.l %d1,%d5	| _540, _2079
	add.l %a2,%d5	| ivtmp.1592, _2079
| search.c:299:     *h = (int16_t)val;
	move.l #g_ctx,%d7	|, tmp1542
	move.w %a3,44(%sp)	| sc, %sfp
	move.w %d0,48(%sp)	| bonus, %sfp
.L2296:
| search.c:1035:                                     HMove qm = quiets_tried[q];
	move.w (%a2)+,%d2	| MEM[(short unsigned int *)_964], qm
| search.c:1036:                                     update_history(&g_ctx.history[b->side][MV_FROM64(qm)][MV_TO64(qm)], (int16_t)(-bonus));
	moveq #0,%d1	| _358
	move.b 436(%a6),%d1	| b_532(D)->side, _358
| search.c:1036:                                     update_history(&g_ctx.history[b->side][MV_FROM64(qm)][MV_TO64(qm)], (int16_t)(-bonus));
	moveq #119,%d4	|, _361
	and.l %d2,%d4	| qm, _361
	move.b (%a1,%d4.l),%d4	| SQ64_TBL[_361], _363
	and.l #255,%d4	|, _363
| search.c:1036:                                     update_history(&g_ctx.history[b->side][MV_FROM64(qm)][MV_TO64(qm)], (int16_t)(-bonus));
	lsr.w #8,%d2	|, _364
	and.l #119,%d2	|, _367
	move.b (%a1,%d2.l),%d2	| SQ64_TBL[_367], _369
	and.l #255,%d2	|, _369
| search.c:294:     int16_t hv = *h;
	lsl.l #6,%d1	|, tmp1377
	add.l %d4,%d1	| _363, tmp1378
	lsl.l #6,%d1	|, tmp1379
	add.l %d2,%d1	| _369, tmp1380
	add.l #8342,%d1	|, tmp1381
	add.l %d1,%d1	| tmp1381, tmp1382
	move.w (%a4,%d1.l),%d2	| MEM <struct SearchCtx> [(int16_t *)&g_ctx].history[_358][_363][_369], hv
| search.c:299:     *h = (int16_t)val;
	move.l %d7,%a4	| tmp1542, tmp1487
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	move.l 40(%sp),%a3	| %sfp,
	lea (%a3,%d2.w),%a0	|, _780
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	muls.w %d6,%d2	| abs_b_781, _783
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	moveq #13,%d4	|,
	asr.l %d4,%d2	|, _784
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	move.l %a0,%d4	| _780, val_785
	sub.l %d2,%d4	| _784, val_785
| search.c:298:     else if (val < -8000) val = -8000;
	cmp.l #-8000,%d4	|, val_785
	jge .L2294
	move.l #-8000,%d4	|, val_785
.L2295:
| search.c:299:     *h = (int16_t)val;
	move.l %d7,%a0	| tmp1542,
	move.w %d4,(%a0,%d1.l)	| val_785, MEM <struct SearchCtx> [(int16_t *)&g_ctx].history[_358][_363][_369]
| search.c:1034:                                 for (q = 0; q < n_quiets; q++) {
	cmp.l %a2,%d5	| ivtmp.1592, _2079
	jne .L2296
	move.w 44(%sp),%a3	| %sfp, sc
	move.w 48(%sp),%d0	| %sfp, bonus
.L2291:
| search.c:1041:                             for (q = 0; q < n_tacts; q++) {
	tst.w 122(%sp)	| %sfp
	jle .L2299
| search.c:1042:                                 update_history(&g_ctx.cap_hist[tacts_att[q]][MV_TO64(tacts_tried[q])][tacts_vic[q]], (int16_t)(-bonus));
	move.w %d0,%d1	| bonus, _381
	neg.w %d1	| _381
	move.w %d0,%d5	| bonus, abs_b_807
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	ext.l %d1	| _805
	lea (168,%sp),%a2	|,, ivtmp.1582
	move.l %sp,%d7	|, ivtmp.1584
	add.l #296,%d7	|, ivtmp.1584
	move.l %sp,%d6	|, ivtmp.1586
	add.l #200,%d6	|, ivtmp.1586
	move.w 122(%sp),%a1	| %sfp,
	lea (%a1,%a2.l),%a0	|,
	move.l %a0,40(%sp)	|, %sfp
| search.c:299:     *h = (int16_t)val;
	move.l #g_ctx,%d0	|, tmp1539
	move.w %d3,44(%sp)	| cand, %sfp
	move.w %a3,%d4	| sc, sc
	move.l %d1,56(%sp)	| _805, %sfp
	move.l %d6,%a0	| ivtmp.1586, ivtmp.1586
	move.l %a6,%d6	| b, b
	move.l #SQ64_TBL,68(%sp)	|, %sfp
	move.l %d7,%a1	| ivtmp.1584, ivtmp.1584
.L2304:
| search.c:1042:                                 update_history(&g_ctx.cap_hist[tacts_att[q]][MV_TO64(tacts_tried[q])][tacts_vic[q]], (int16_t)(-bonus));
	moveq #0,%d1	| _384
	move.b (%a2)+,%d1	| MEM[(unsigned char *)_2005], _384
| search.c:1042:                                 update_history(&g_ctx.cap_hist[tacts_att[q]][MV_TO64(tacts_tried[q])][tacts_vic[q]], (int16_t)(-bonus));
	move.w (%a1)+,%d2	| MEM[(short unsigned int *)_2002], _385
	lsr.w #8,%d2	|, _386
	and.l #119,%d2	|, _387
	move.l 68(%sp),%a3	| %sfp,
	moveq #0,%d7	| _389
	move.b (%a3,%d2.l),%d7	| SQ64_TBL[_387], _389
| search.c:1042:                                 update_history(&g_ctx.cap_hist[tacts_att[q]][MV_TO64(tacts_tried[q])][tacts_vic[q]], (int16_t)(-bonus));
	moveq #0,%d2	| _391
	move.b (%a0)+,%d2	| MEM[(unsigned char *)_2008], _391
| search.c:294:     int16_t hv = *h;
	lsl.l #6,%d1	|, tmp1435
	add.l %d7,%d1	| _389, tmp1436
	lsl.l #3,%d1	|, tmp1437
	add.l %d2,%d1	| _391, tmp1438
	add.l #16534,%d1	|, tmp1439
	add.l %d1,%d1	| tmp1439, tmp1440
	move.w (%a4,%d1.l),%d7	| MEM <struct SearchCtx> [(int16_t *)&g_ctx].cap_hist[_384][_389][_391], hv
| search.c:299:     *h = (int16_t)val;
	move.l %d0,%a4	| tmp1539, tmp1487
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	move.w %d7,%a6	| hv,
	add.l 56(%sp),%a6	| %sfp,
	move.l %a6,%d2	|, _806
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	muls.w %d5,%d7	| abs_b_807, _809
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	moveq #13,%d3	|,
	asr.l %d3,%d7	|, _810
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	sub.l %d7,%d2	| _810, val_811
| search.c:298:     else if (val < -8000) val = -8000;
	cmp.l #-8000,%d2	|, val_811
	jge .L2302
	move.l #-8000,%d2	|, val_811
	jra .L2303
.L2294:
| search.c:297:     if (val > 8000) val = 8000;
	cmp.l #8000,%d4	|, val_785
	jle .L2295
	move.l #8000,%d4	|, val_785
	jra .L2295
.L2549:
| search.c:676:             if (fl == TT_EXACT || (fl == TT_LOWER && ts > eval) || (fl == TT_UPPER && ts < eval)) {
	cmp.w 142(%sp),%d0	| %sfp, eval
	jle .L2122
| search.c:683:     if (!pv_node && !in_chk) {
	moveq #1,%d7	|,
	cmp.l 76(%sp),%d7	| %sfp,
	jge .L2125
| search.c:697:         if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
	clr.w 132(%sp)	| %sfp
| search.c:607:     uint8_t threat_sq = SQ_NONE;
	move.b #-128,87(%sp)	|, %sfp
| search.c:584:     sint improving, mate_threat = 0;
	clr.w 144(%sp)	| %sfp
	jra .L2106
.L2578:
| search.c:872:                             uint32_t part = score_quiets_part(moves + q_spec_end, scores + q_spec_end,
	move.w 116(%sp),%a0	| %sfp, _1953
| search.c:872:                             uint32_t part = score_quiets_part(moves + q_spec_end, scores + q_spec_end,
	lea (%a0,%a0.l),%a1	| _1953, _1953, _1957
| search.c:872:                             uint32_t part = score_quiets_part(moves + q_spec_end, scores + q_spec_end,
	move.l 82(%sp),%d1	| %sfp, _1959
	add.l %a1,%d1	| _1957, _1959
	add.l 44(%sp),%a1	| %sfp, _1961
| search.c:874:                             q_pos_end   = q_spec_end + (int)(part & 0xFFFFu);
	move.w 116(%sp),%d4	| %sfp, _1963
	move.w %d4,130(%sp)	| _1963, %sfp
| search.c:873:                                                               cnt - q_spec_end, &g_ctx.history[us][0][0]);
	and.l #255,%d3	|, _1892
	moveq #13,%d2	|,
	lsl.l %d2,%d3	|, _712
| search.c:872:                             uint32_t part = score_quiets_part(moves + q_spec_end, scores + q_spec_end,
	add.l #g_ctx+16684,%d3	|, _712
	move.l %d3,-(%sp)	| _712,
	move.w %d0,%a3	| _158, _187
	sub.l %a0,%a3	| _1953, _187
	move.l %a3,-(%sp)	| _187,
	move.l %d1,-(%sp)	| _1959,
	move.l %a1,-(%sp)	| _1961,
	jsr score_quiets_part_m68k
| search.c:874:                             q_pos_end   = q_spec_end + (int)(part & 0xFFFFu);
	move.w %d4,%d3	| _1963,
	add.w %d0,%d3	| part,
	move.w %d3,132(%sp)	|, %sfp
| search.c:875:                             q_neg_start = q_spec_end + (int)(part >> 16);
	clr.w %d0	| _197
	swap %d0	| _197
| search.c:875:                             q_neg_start = q_spec_end + (int)(part >> 16);
	add.w %d0,%d4	| _197, _1963
	move.w %d4,140(%sp)	| _1963, %sfp
| search.c:875:                             q_neg_start = q_spec_end + (int)(part >> 16);
	lea (16,%sp),%sp	|,
| search.c:884:                     idx = 0;
	clr.w %d7	| idx
| search.c:885:                     stage = STG_QUIET;
	moveq #7,%d4	|, stage
	jra .L2470
.L2286:
| search.c:1038:                             } else if (cap_vic >= PT_PAWN && cap_vic <= PT_KING) {
	move.b 48(%sp),%d1	| %sfp, _372
	subq.b #1,%d1	|, _372
| search.c:1038:                             } else if (cap_vic >= PT_PAWN && cap_vic <= PT_KING) {
	cmp.b #5,%d1	|, _372
	jhi .L2291
| search.c:1039:                                 update_history(&g_ctx.cap_hist[moved_pc][MV_TO64(m)][cap_vic], bonus);
	lea SQ64_TBL,%a1	|, tmp1486
	move.w %d3,%d1	| cand, _374
	lsr.w #8,%d1	|, _374
	and.l #119,%d1	|, _375
	moveq #0,%d2	| _377
	move.b (%a1,%d1.l),%d2	| SQ64_TBL[_375], _377
| search.c:1039:                                 update_history(&g_ctx.cap_hist[moved_pc][MV_TO64(m)][cap_vic], bonus);
	moveq #0,%d6	| _378
	move.b 48(%sp),%d6	| %sfp, _378
| search.c:294:     int16_t hv = *h;
	moveq #0,%d1	| tmp1403
	move.b 86(%sp),%d1	| %sfp, tmp1403
	lsl.l #6,%d1	|, tmp1403
	add.l %d2,%d1	| _377, tmp1404
	lsl.l #3,%d1	|, tmp1405
	add.l %d6,%d1	| _378, tmp1406
	add.l #16534,%d1	|, tmp1407
	move.l %d1,%a1	| tmp1407, tmp1408
	add.l %d1,%a1	| tmp1407, tmp1408
	move.w (%a4,%a1.l),%d1	| MEM <struct SearchCtx> [(int16_t *)&g_ctx].cap_hist[_373][_377][_378], hv
| search.c:299:     *h = (int16_t)val;
	lea g_ctx,%a4	|, tmp1487
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	move.w %d0,%a0	| bonus, _791
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	lea (%a0,%d1.w),%a0	|, _792
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	muls.w %d0,%d1	| bonus, _795
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	move.l %d1,%d2	| _795, _796
	moveq #13,%d4	|,
	asr.l %d4,%d2	|, _796
| search.c:296:     int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
	move.l %a0,%d1	| _792, val_797
	sub.l %d2,%d1	| _796, val_797
| search.c:298:     else if (val < -8000) val = -8000;
	cmp.l #-8000,%d1	|, val_797
	jge .L2297
	move.l #-8000,%d1	|, val_797
.L2298:
| search.c:299:     *h = (int16_t)val;
	move.w %d1,(%a4,%a1.l)	| val_797, MEM <struct SearchCtx> [(int16_t *)&g_ctx].cap_hist[_373][_377][_378]
	jra .L2291
.L2289:
| search.c:297:     if (val > 8000) val = 8000;
	cmp.l #8000,%d1	|, val_770
	jle .L2290
	move.l #8000,%d1	|, val_770
	jra .L2290
.L2179:
| search.c:808:                     sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
	lea LMP_NOIMP,%a0	|, tmp1072
	move.w (%a0,%d0.l),%d1	|, lmp_lim
	jra .L2180
.L2586:
| tt.h:50:     if (s > SCORE_MATE_IN_MAX)  return (Score)(s - ply);
	sub.w 66(%sp),%d1	| %sfp, _24
| tt.h:50:     if (s > SCORE_MATE_IN_MAX)  return (Score)(s - ply);
	jra .L2099
.L2515:
	lea SQ64_TBL,%a1	|, tmp1486
	jra .L2288
.L2513:
| search.c:939:                             if (stage == STG_QUIET && idx > q_spec_end) skip_quiets = 1;
	cmp.w #7,%d4	|, stage
	jne .L2146
| search.c:939:                             if (stage == STG_QUIET && idx > q_spec_end) skip_quiets = 1;
	cmp.w 130(%sp),%d7	| %sfp, idx
	sgt %d0		| tmp1190
	ext.w %d0	| tmp1189
	neg.w %d0	| _1060
	or.w %d0,40(%sp)	| _1060, %sfp
| search.c:752:         sint have_hist = 0;
	clr.w 62(%sp)	| %sfp
| search.c:751:         int16_t m_hist = 0;
	clr.w 56(%sp)	| %sfp
| search.c:750:         sint is_bad_cap = 0;
	clr.w 48(%sp)	| %sfp
	move.l #.L2149,%a2	|, tmp1549
	jra .L2234
.L2249:
| search.c:933:                         sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
	lea LMP_NOIMP,%a0	|, tmp1177
	move.w (%a0,%d3.l),%d0	|, lmp_lim
	jra .L2250
.L2297:
| search.c:297:     if (val > 8000) val = 8000;
	cmp.l #8000,%d1	|, val_797
	jle .L2298
	move.l #8000,%d1	|, val_797
| search.c:299:     *h = (int16_t)val;
	move.w %d1,(%a4,%a1.l)	| val_797, MEM <struct SearchCtx> [(int16_t *)&g_ctx].cap_hist[_373][_377][_378]
	jra .L2291
.L2588:
| search.c:643:             if (fl == TT_LOWER && ts >= beta) return ts;
	cmp.w 104(%sp),%d1	| %sfp, _24
	jge .L2516
| search.c:648:     if (in_chk) {
	tst.w 74(%sp)	| %sfp
	jne .L2531
	jra .L2096
.L2323:
| search.c:672:         eval = static_eval;
	move.w 142(%sp),%d0	| %sfp, eval
| search.c:670:             improving = 0;
	clr.w 146(%sp)	| %sfp
	jra .L2133
.L2378:
| search.c:943:                             int16_t hval = have_hist ? m_hist : g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
	move.w 56(%sp),%d0	| %sfp, hval
| search.c:944:                             if (hval < HIST_PRUNE_LIM[depth]) continue;
	lea HIST_PRUNE_LIM,%a0	|, tmp1208
| search.c:944:                             if (hval < HIST_PRUNE_LIM[depth]) continue;
	cmp.w (%a0,%d3.l),%d0	| HIST_PRUNE_LIM[_2162], hval
	jge .L2255
	jra .L2146
.L2331:
| search.c:607:     uint8_t threat_sq = SQ_NONE;
	move.b #-128,87(%sp)	|, %sfp
| search.c:721:             if (nsc <= -SCORE_MATE_IN_MAX) {
	cmp.w #-28871,%d0	|, nsc
	slt %d0		| tmp963
	ext.w %d0	| tmp962
	neg.w %d0	| tmp962
	move.w %d0,144(%sp)	| tmp962, %sfp
	move.w %d0,132(%sp)	| tmp962, %sfp
	jra .L2597
.L2594:
| search.c:715:                 if (nsc >= SCORE_MATE_IN_MAX) nsc = beta;
	cmp.w #28871,%d0	|, nsc
	jle .L2326
| search.c:715:                 if (nsc >= SCORE_MATE_IN_MAX) nsc = beta;
	move.w 104(%sp),60(%sp)	| %sfp, %sfp
| search.c:1080: }
	move.w 60(%sp),%d0	| %sfp,
	movem.l (%sp)+,#23800	|,
	lea (452,%sp),%sp	|,
	rts	
	.size	ab_entry, .-ab_entry

| Step 1: private copy of GCC's is_pseudo_legal.part.0 (board.c), called directly as
| before; every call site has already excluded m == MV_NONE.
	.align	2
	.type	ab_pseudo_legal, @function
ab_pseudo_legal:
	lea (-16,%sp),%sp	|,
	move.l %a2,-(%sp)	|,
	move.l %d3,-(%sp)	|,
	move.l 28(%sp),%a0	| b, b
	move.w 32(%sp),%d0	| m, m
| board.c:596:     from = MV_FROM88(m);
	move.b %d0,%d1	|,
	and.b #119,%d1	|,
	move.b %d1,20(%sp)	|, %sfp
| board.c:599:     pc   = b->sq[from];
	moveq #119,%d1	|, _11
	and.l %d0,%d1	| m, _11
| board.c:599:     pc   = b->sq[from];
	move.b 64(%a0,%d1.l),%d1	| b_1(D)->sq[_11], pc
| board.c:601:     if (pc == PC_EMPTY || PC_COLOR(pc) != us) return 0;
	jeq .Lpl447
| board.c:594:     us   = b->side;
	move.b 436(%a0),%d2	| b_1(D)->side,
	move.w %d2,%a1	|, us
| board.c:601:     if (pc == PC_EMPTY || PC_COLOR(pc) != us) return 0;
	move.b %d1,%d2	| pc, _13
	lsr.b #3,%d2	|, _13
| board.c:601:     if (pc == PC_EMPTY || PC_COLOR(pc) != us) return 0;
	move.w %a1,%d3	| us,
	cmp.b %d3,%d2	|, _13
	jne .Lpl447
| board.c:597:     to   = MV_TO88(m);
	move.w %d0,%d2	| m, _7
	lsr.w #8,%d2	|, _7
| board.c:597:     to   = MV_TO88(m);
	move.b %d2,%d3	|,
	and.b #119,%d3	|,
	move.b %d3,22(%sp)	|, %sfp
| board.c:598:     fl   = MV_FLAGS(m);
	move.w %d0,%d3	| m,
	and.w #-30584,%d3	|,
	move.w %d3,18(%sp)	|, %sfp
| board.c:602:     pt  = PC_TYPE(pc);
	move.b %d1,%d3	| pc,
	and.b #7,%d3	|,
	move.b %d3,21(%sp)	|, %sfp
| board.c:603:     cap = b->sq[to];
	and.l #119,%d2	|, _15
| board.c:603:     cap = b->sq[to];
	move.b 64(%a0,%d2.l),%d2	| b_1(D)->sq[_15], cap
| board.c:605:     if (fl == MF_EP) {
	cmp.w #-32760,18(%sp)	|, %sfp
	jeq .Lpl518
| board.c:614:     if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) {
	cmp.w #2048,18(%sp)	|, %sfp
	jeq .Lpl519
| board.c:614:     if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) {
	cmp.w #2056,18(%sp)	|, %sfp
	jeq .Lpl520
| board.c:649:     if (MV_IS_CAP(m)) {
	tst.w %d0	| m
	jlt .Lpl521
| board.c:652:         if (cap != PC_EMPTY) return 0;
	tst.b %d2	| cap
	jne .Lpl447
| board.c:655:     if (pt == PT_PAWN) {
	cmp.b #1,21(%sp)	|, %sfp
	jeq .Lpl461
| board.c:673:     if (MV_IS_PROMO(m) || fl == MF_DBL_PAWN) return 0;
	tst.b %d0	| m
	jmi .Lpl447
| board.c:673:     if (MV_IS_PROMO(m) || fl == MF_DBL_PAWN) return 0;
	cmp.w #8,18(%sp)	|, %sfp
	jeq .Lpl447
.Lpl462:
| board.c:676:         int16_t idx = (int16_t)(128 + (int16_t)to - (int16_t)from);
	move.b 22(%sp),%d2	| %sfp, _91
	add.b #-128,%d2	|, _91
	and.w #255,%d2	|, _133
	clr.w %d0	| _79
	move.b 20(%sp),%d0	| %sfp, _79
	sub.w %d0,%d2	| _79, _81
| board.c:677:         if (!(DELTA_ATK[idx] & PC_ATK_BIT[pc])) return 0;
	and.l #65535,%d2	|, _82
| board.c:677:         if (!(DELTA_ATK[idx] & PC_ATK_BIT[pc])) return 0;
	and.l #255,%d1	|, _84
| board.c:677:         if (!(DELTA_ATK[idx] & PC_ATK_BIT[pc])) return 0;
	lea PC_ATK_BIT,%a1	|, tmp214
	lea DELTA_ATK,%a2	|,
	move.b (%a2,%d2.l),%d0	| DELTA_ATK[_82], _86
	and.b (%a1,%d1.l),%d0	| PC_ATK_BIT[_84], _86
| board.c:677:         if (!(DELTA_ATK[idx] & PC_ATK_BIT[pc])) return 0;
	jeq .Lpl447
| board.c:678:         if (IS_SLIDER(pt)) {
	move.b 21(%sp),%d0	| %sfp, _87
	subq.b #3,%d0	|, _87
| board.c:678:         if (IS_SLIDER(pt)) {
	cmp.b #2,%d0	|, _87
	jhi .Lpl452
| board.c:679:             int8_t step = DELTA_STEP[idx];
	lea DELTA_STEP,%a1	|, tmp218
	move.b (%a1,%d2.l),%d1	| DELTA_STEP[_82], step.50_89
| board.c:680:             uint8_t cur = (uint8_t)(from + step);
	move.b 20(%sp),%d0	| %sfp, cur
	add.b %d1,%d0	| step.50_89, cur
| board.c:681:             while (cur != to) {
	cmp.b 22(%sp),%d0	| %sfp, cur
	jeq .Lpl452
	cmp.b #1,%d1	|, step.50_89
	jne .Lpl474
.Lpl473:
| board.c:682:                 if (b->sq[cur] != PC_EMPTY) return 0;
	moveq #0,%d1	| _166
	move.b %d0,%d1	| cur, _166
| board.c:682:                 if (b->sq[cur] != PC_EMPTY) return 0;
	tst.b 64(%a0,%d1.l)	| b_1(D)->sq[_166]
	jne .Lpl447
| board.c:683:                 cur = (uint8_t)(cur + step);
	addq.b #1,%d0	|, cur
| board.c:681:             while (cur != to) {
	cmp.b 22(%sp),%d0	| %sfp, cur
	jne .Lpl473
.Lpl452:
| board.c:609:             if (us == WHITE) return (d == 15 || d == 17);
	moveq #1,%d1	|, <retval>
.Lpl446:
| board.c:688: }
	move.l %d1,%d0	| <retval>,
	move.l (%sp)+,%d3	|,
	move.l (%sp)+,%a2	|,
	lea (16,%sp),%sp	|,
	rts	
.Lpl519:
| board.c:615:         if (pt != PT_KING) return 0;
	cmp.b #6,21(%sp)	|, %sfp
	jeq .Lpl522
.Lpl447:
| board.c:592:     if (m == MV_NONE) return 0;
	moveq #0,%d1	| <retval>
.Lpl526:
| board.c:688: }
	move.l %d1,%d0	| <retval>,
	move.l (%sp)+,%d3	|,
	move.l (%sp)+,%a2	|,
	lea (16,%sp),%sp	|,
	rts	
.Lpl518:
| board.c:606:         if (pt != PT_PAWN || to != b->ep_sq || cap != PC_EMPTY) return 0;
	cmp.b #1,21(%sp)	|, %sfp
	jne .Lpl447
| board.c:606:         if (pt != PT_PAWN || to != b->ep_sq || cap != PC_EMPTY) return 0;
	move.b 22(%sp),%d0	| %sfp,
	cmp.b 438(%a0),%d0	| b_1(D)->ep_sq,
	jne .Lpl447
| board.c:606:         if (pt != PT_PAWN || to != b->ep_sq || cap != PC_EMPTY) return 0;
	tst.b %d2	| cap
	jne .Lpl447
| board.c:608:             int8_t d = (int8_t)(to - from);
	move.b %d0,%d1	|, d
	sub.b 20(%sp),%d1	| %sfp, d
| board.c:609:             if (us == WHITE) return (d == 15 || d == 17);
	move.w %a1,%d2	| us,
	tst.b %d2
	jne .Lpl451
| board.c:609:             if (us == WHITE) return (d == 15 || d == 17);
	cmp.b #15,%d1	|, d
	jeq .Lpl452
| board.c:609:             if (us == WHITE) return (d == 15 || d == 17);
	cmp.b #17,%d1	|, d
	seq %d1		| tmp138
	ext.w %d1	| tmp139
	ext.l %d1	| tmp137
	neg.l %d1	| <retval>
| board.c:688: }
	move.l %d1,%d0	| <retval>,
	move.l (%sp)+,%d3	|,
	move.l (%sp)+,%a2	|,
	lea (16,%sp),%sp	|,
	rts	
.Lpl522:
| board.c:617:             if (from != SQ_E1) return 0;
	and.w #30583,%d0	|, _159
| board.c:616:         if (us == WHITE) {
	move.w %a1,%d3	| us,
	tst.b %d3
	jne .Lpl523
| board.c:622:                        !is_square_attacked(b, SQ_F1, BLACK) &&
	cmp.w #1540,%d0	|, _159
	jne .Lpl447
| board.c:619:                 return (to == SQ_G1) && (b->castle & CASTLE_WK) &&
	btst #0,437(%a0)	|, b_1(D)->castle
	jeq .Lpl447
| board.c:619:                 return (to == SQ_G1) && (b->castle & CASTLE_WK) &&
	tst.b 69(%a0)	| b_1(D)->sq[5]
	jne .Lpl447
| board.c:620:                        b->sq[SQ_F1] == PC_EMPTY && b->sq[SQ_G1] == PC_EMPTY &&
	tst.b 70(%a0)	| b_1(D)->sq[6]
	jne .Lpl447
| board.c:621:                        !is_square_attacked(b, SQ_E1, BLACK) &&
	pea 1.w
	pea 4.w
	move.l %a0,-(%sp)	| b,
	move.l %a0,22(%sp)	|,
	jsr is_square_attacked
| board.c:620:                        b->sq[SQ_F1] == PC_EMPTY && b->sq[SQ_G1] == PC_EMPTY &&
	lea (12,%sp),%sp	|,
	move.l 10(%sp),%a0	|,
	tst.l %d0	| <retval>
	jne .Lpl447
| board.c:622:                        !is_square_attacked(b, SQ_F1, BLACK) &&
	pea 1.w
	pea 5.w
	move.l %a0,-(%sp)	| b,
	move.l %d0,26(%sp)	| <retval>,
	move.l %a0,22(%sp)	|,
	jsr is_square_attacked
| board.c:621:                        !is_square_attacked(b, SQ_E1, BLACK) &&
	lea (12,%sp),%sp	|,
	move.l 14(%sp),%d1	|,
	move.l 10(%sp),%a0	|,
	tst.l %d0	| _25
	jne .Lpl446
| board.c:623:                        !is_square_attacked(b, SQ_G1, BLACK);
	pea 1.w
	pea 6.w
| board.c:629:                        !is_square_attacked(b, SQ_C1, BLACK);
	move.l %a0,-(%sp)	| b,
	jsr is_square_attacked
| board.c:628:                        !is_square_attacked(b, SQ_D1, BLACK) &&
	lea (12,%sp),%sp	|,
	tst.l %d0	| _34
	seq %d1		| tmp158
	ext.w %d1	| tmp159
	ext.l %d1	| tmp157
	neg.l %d1	| <retval>
.Lpl525:
| board.c:688: }
	move.l %d1,%d0	| <retval>,
	move.l (%sp)+,%d3	|,
	move.l (%sp)+,%a2	|,
	lea (16,%sp),%sp	|,
	rts	
.Lpl474:
| board.c:682:                 if (b->sq[cur] != PC_EMPTY) return 0;
	moveq #0,%d2	| _92
	move.b %d0,%d2	| cur, _92
| board.c:682:                 if (b->sq[cur] != PC_EMPTY) return 0;
	tst.b 64(%a0,%d2.l)	| b_1(D)->sq[_92]
	jne .Lpl447
| board.c:683:                 cur = (uint8_t)(cur + step);
	add.b %d1,%d0	| step.50_89, cur
| board.c:681:             while (cur != to) {
	cmp.b 22(%sp),%d0	| %sfp, cur
	jne .Lpl474
| board.c:609:             if (us == WHITE) return (d == 15 || d == 17);
	moveq #1,%d1	|, <retval>
	jra .Lpl446
.Lpl520:
| board.c:615:         if (pt != PT_KING) return 0;
	cmp.b #6,21(%sp)	|, %sfp
	jne .Lpl447
| board.c:617:             if (from != SQ_E1) return 0;
	and.w #30583,%d0	|, _160
| board.c:616:         if (us == WHITE) {
	move.w %a1,%d1	| us,
	tst.b %d1
	jne .Lpl524
| board.c:628:                        !is_square_attacked(b, SQ_D1, BLACK) &&
	cmp.w #516,%d0	|, _160
	jne .Lpl447
| board.c:625:                 return (to == SQ_C1) && (b->castle & CASTLE_WQ) &&
	btst #1,437(%a0)	|, b_1(D)->castle
	jeq .Lpl447
| board.c:625:                 return (to == SQ_C1) && (b->castle & CASTLE_WQ) &&
	tst.b 67(%a0)	| b_1(D)->sq[3]
	jne .Lpl447
| board.c:626:                        b->sq[SQ_D1] == PC_EMPTY && b->sq[SQ_C1] == PC_EMPTY && b->sq[SQ_B1] == PC_EMPTY &&
	tst.b 66(%a0)	| b_1(D)->sq[2]
	jne .Lpl447
| board.c:626:                        b->sq[SQ_D1] == PC_EMPTY && b->sq[SQ_C1] == PC_EMPTY && b->sq[SQ_B1] == PC_EMPTY &&
	tst.b 65(%a0)	| b_1(D)->sq[1]
	jne .Lpl447
| board.c:627:                        !is_square_attacked(b, SQ_E1, BLACK) &&
	pea 1.w
	pea 4.w
	move.l %a0,-(%sp)	| b,
	move.l %a0,22(%sp)	|,
	jsr is_square_attacked
| board.c:626:                        b->sq[SQ_D1] == PC_EMPTY && b->sq[SQ_C1] == PC_EMPTY && b->sq[SQ_B1] == PC_EMPTY &&
	lea (12,%sp),%sp	|,
	move.l 10(%sp),%a0	|,
	tst.l %d0	| <retval>
	jne .Lpl447
| board.c:628:                        !is_square_attacked(b, SQ_D1, BLACK) &&
	pea 1.w
	pea 3.w
	move.l %a0,-(%sp)	| b,
	move.l %d0,26(%sp)	| <retval>,
	move.l %a0,22(%sp)	|,
	jsr is_square_attacked
| board.c:627:                        !is_square_attacked(b, SQ_E1, BLACK) &&
	lea (12,%sp),%sp	|,
	move.l 14(%sp),%d1	|,
	move.l 10(%sp),%a0	|,
	tst.l %d0	| _33
	jne .Lpl446
| board.c:629:                        !is_square_attacked(b, SQ_C1, BLACK);
	pea 1.w
	pea 2.w
	move.l %a0,-(%sp)	| b,
	jsr is_square_attacked
| board.c:628:                        !is_square_attacked(b, SQ_D1, BLACK) &&
	lea (12,%sp),%sp	|,
	tst.l %d0	| _34
	seq %d1		| tmp158
	ext.w %d1	| tmp159
	ext.l %d1	| tmp157
	neg.l %d1	| <retval>
	jra .Lpl525
.Lpl521:
| board.c:650:         if (cap == PC_EMPTY || PC_COLOR(cap) != them) return 0;
	tst.b %d2	| cap
	jeq .Lpl447
| board.c:650:         if (cap == PC_EMPTY || PC_COLOR(cap) != them) return 0;
	lsr.b #3,%d2	|, _51
| board.c:650:         if (cap == PC_EMPTY || PC_COLOR(cap) != them) return 0;
	move.w %a1,%d3	| us,
	eor.b #1,%d3	|,
	cmp.b %d3,%d2	|, _51
	jne .Lpl447
| board.c:655:     if (pt == PT_PAWN) {
	cmp.b #1,21(%sp)	|, %sfp
	jeq .Lpl461
| board.c:673:     if (MV_IS_PROMO(m) || fl == MF_DBL_PAWN) return 0;
	tst.b %d0	| m
	jpl .Lpl462
| board.c:592:     if (m == MV_NONE) return 0;
	moveq #0,%d1	| <retval>
	jra .Lpl526
.Lpl523:
| board.c:637:                        !is_square_attacked(b, SQ_F8, WHITE) &&
	cmp.w #30324,%d0	|, _159
	jne .Lpl447
| board.c:634:                 return (to == SQ_G8) && (b->castle & CASTLE_BK) &&
	btst #2,437(%a0)	|, b_1(D)->castle
	jeq .Lpl447
| board.c:634:                 return (to == SQ_G8) && (b->castle & CASTLE_BK) &&
	tst.b 181(%a0)	| b_1(D)->sq[117]
	jne .Lpl447
| board.c:635:                        b->sq[SQ_F8] == PC_EMPTY && b->sq[SQ_G8] == PC_EMPTY &&
	tst.b 182(%a0)	| b_1(D)->sq[118]
	jne .Lpl447
| board.c:636:                        !is_square_attacked(b, SQ_E8, WHITE) &&
	clr.l -(%sp)
	pea 116.w
	move.l %a0,-(%sp)	| b,
	move.l %a0,22(%sp)	|,
	jsr is_square_attacked
| board.c:635:                        b->sq[SQ_F8] == PC_EMPTY && b->sq[SQ_G8] == PC_EMPTY &&
	lea (12,%sp),%sp	|,
	move.l 10(%sp),%a0	|,
	tst.l %d0	| <retval>
	jne .Lpl447
| board.c:637:                        !is_square_attacked(b, SQ_F8, WHITE) &&
	clr.l -(%sp)
	pea 117.w
	move.l %a0,-(%sp)	| b,
	move.l %d0,26(%sp)	| <retval>,
	move.l %a0,22(%sp)	|,
	jsr is_square_attacked
| board.c:636:                        !is_square_attacked(b, SQ_E8, WHITE) &&
	lea (12,%sp),%sp	|,
	move.l 14(%sp),%d1	|,
	move.l 10(%sp),%a0	|,
	tst.l %d0	| _40
	jne .Lpl446
| board.c:638:                        !is_square_attacked(b, SQ_G8, WHITE);
	clr.l -(%sp)
	pea 118.w
| board.c:629:                        !is_square_attacked(b, SQ_C1, BLACK);
	move.l %a0,-(%sp)	| b,
	jsr is_square_attacked
| board.c:628:                        !is_square_attacked(b, SQ_D1, BLACK) &&
	lea (12,%sp),%sp	|,
	tst.l %d0	| _34
	seq %d1		| tmp158
	ext.w %d1	| tmp159
	ext.l %d1	| tmp157
	neg.l %d1	| <retval>
	jra .Lpl525
.Lpl461:
| board.c:657:         uint8_t r = SQ_RANK(from);
	move.b 20(%sp),%d1	| %sfp, _161
	lsr.b #4,%d1	|, _161
| board.c:659:         if (MV_IS_PROMO(m) != (r == promo_r)) return 0;
	move.b %d0,%d2	|, _163
	lsr.b #7,%d2	|, _163
| board.c:656:         int8_t fwd = (us == WHITE) ? 16 : -16;
	move.w %a1,%d3	| us,
	tst.b %d3
	jne .Lpl464
| board.c:659:         if (MV_IS_PROMO(m) != (r == promo_r)) return 0;
	cmp.b #6,%d1	|, _161
	seq %d3
	neg.b %d3
| board.c:659:         if (MV_IS_PROMO(m) != (r == promo_r)) return 0;
	cmp.b %d3,%d2	|, _163
	jne .Lpl447
| board.c:661:         if (fl == MF_DBL_PAWN) {
	cmp.w #8,18(%sp)	|, %sfp
	jeq .Lpl527
	moveq #16,%d1	|, prephitmp_157
	clr.b %d2	| prephitmp_156
.Lpl467:
| board.c:666:         if (MV_IS_CAP(m)) {
	tst.w %d0	| m
	jlt .Lpl528
| board.c:670:         return (to == (uint8_t)(from + fwd));
	add.b 20(%sp),%d1	| %sfp, _74
| board.c:670:         return (to == (uint8_t)(from + fwd));
	cmp.b 22(%sp),%d1	| %sfp, _74
	seq %d1		| tmp204
	ext.w %d1	| tmp205
	ext.l %d1	| tmp203
	neg.l %d1	| <retval>
| board.c:688: }
	move.l %d1,%d0	| <retval>,
	move.l (%sp)+,%d3	|,
	move.l (%sp)+,%a2	|,
	lea (16,%sp),%sp	|,
	rts	
.Lpl524:
| board.c:643:                        !is_square_attacked(b, SQ_D8, WHITE) &&
	cmp.w #29300,%d0	|, _160
	jne .Lpl447
| board.c:640:                 return (to == SQ_C8) && (b->castle & CASTLE_BQ) &&
	btst #3,437(%a0)	|, b_1(D)->castle
	jeq .Lpl447
| board.c:640:                 return (to == SQ_C8) && (b->castle & CASTLE_BQ) &&
	tst.b 179(%a0)	| b_1(D)->sq[115]
	jne .Lpl447
| board.c:641:                        b->sq[SQ_D8] == PC_EMPTY && b->sq[SQ_C8] == PC_EMPTY && b->sq[SQ_B8] == PC_EMPTY &&
	tst.b 178(%a0)	| b_1(D)->sq[114]
	jne .Lpl447
| board.c:641:                        b->sq[SQ_D8] == PC_EMPTY && b->sq[SQ_C8] == PC_EMPTY && b->sq[SQ_B8] == PC_EMPTY &&
	tst.b 177(%a0)	| b_1(D)->sq[113]
	jne .Lpl447
| board.c:642:                        !is_square_attacked(b, SQ_E8, WHITE) &&
	clr.l -(%sp)
	pea 116.w
	move.l %a0,-(%sp)	| b,
	move.l %a0,22(%sp)	|,
	jsr is_square_attacked
| board.c:641:                        b->sq[SQ_D8] == PC_EMPTY && b->sq[SQ_C8] == PC_EMPTY && b->sq[SQ_B8] == PC_EMPTY &&
	lea (12,%sp),%sp	|,
	move.l 10(%sp),%a0	|,
	tst.l %d0	| <retval>
	jne .Lpl447
| board.c:643:                        !is_square_attacked(b, SQ_D8, WHITE) &&
	clr.l -(%sp)
	pea 115.w
	move.l %a0,-(%sp)	| b,
	move.l %d0,26(%sp)	| <retval>,
	move.l %a0,22(%sp)	|,
	jsr is_square_attacked
| board.c:642:                        !is_square_attacked(b, SQ_E8, WHITE) &&
	lea (12,%sp),%sp	|,
	move.l 14(%sp),%d1	|,
	move.l 10(%sp),%a0	|,
	tst.l %d0	| _48
	jne .Lpl446
| board.c:644:                        !is_square_attacked(b, SQ_C8, WHITE);
	clr.l -(%sp)
	pea 114.w
| board.c:629:                        !is_square_attacked(b, SQ_C1, BLACK);
	move.l %a0,-(%sp)	| b,
	jsr is_square_attacked
| board.c:628:                        !is_square_attacked(b, SQ_D1, BLACK) &&
	lea (12,%sp),%sp	|,
	tst.l %d0	| _34
	seq %d1		| tmp158
	ext.w %d1	| tmp159
	ext.l %d1	| tmp157
	neg.l %d1	| <retval>
	jra .Lpl525
.Lpl451:
| board.c:610:             else             return (d == -15 || d == -17);
	cmp.b #-15,%d1	|, d
	jeq .Lpl452
| board.c:610:             else             return (d == -15 || d == -17);
	cmp.b #-17,%d1	|, d
	seq %d1		| tmp142
	ext.w %d1	| tmp143
	ext.l %d1	| tmp141
	neg.l %d1	| <retval>
| board.c:688: }
	move.l %d1,%d0	| <retval>,
	move.l (%sp)+,%d3	|,
	move.l (%sp)+,%a2	|,
	lea (16,%sp),%sp	|,
	rts	
.Lpl464:
| board.c:659:         if (MV_IS_PROMO(m) != (r == promo_r)) return 0;
	cmp.b #1,%d1	|, _161
	seq %d3
	neg.b %d3
| board.c:659:         if (MV_IS_PROMO(m) != (r == promo_r)) return 0;
	cmp.b %d3,%d2	|, _163
	jne .Lpl447
| board.c:661:         if (fl == MF_DBL_PAWN) {
	cmp.w #8,18(%sp)	|, %sfp
	jeq .Lpl475
	moveq #-16,%d1	|, prephitmp_157
	moveq #1,%d2	|, prephitmp_156
	jra .Lpl467
.Lpl528:
| board.c:667:             int8_t d = (int8_t)(to - from);
	move.b 22(%sp),%d1	| %sfp, d
	sub.b 20(%sp),%d1	| %sfp, d
| board.c:668:             return (d == fwd - 1 || d == fwd + 1);
	tst.b %d2	| prephitmp_156
	jeq .Lpl469
	moveq #-17,%d0	|, _70
.Lpl470:
	cmp.b %d1,%d0	| d, _70
	jeq .Lpl452
| board.c:668:             return (d == fwd - 1 || d == fwd + 1);
	tst.b %d2	| prephitmp_156
	jeq .Lpl471
	moveq #-15,%d0	|, _72
	cmp.b %d0,%d1	| _72, d
	seq %d1		| tmp199
	ext.w %d1	| tmp200
	ext.l %d1	| tmp198
	neg.l %d1	| <retval>
.Lpl529:
| board.c:688: }
	move.l %d1,%d0	| <retval>,
	move.l (%sp)+,%d3	|,
	move.l (%sp)+,%a2	|,
	lea (16,%sp),%sp	|,
	rts	
.Lpl469:
| board.c:668:             return (d == fwd - 1 || d == fwd + 1);
	moveq #15,%d0	|, _70
	jra .Lpl470
.Lpl471:
| board.c:668:             return (d == fwd - 1 || d == fwd + 1);
	moveq #17,%d0	|, _72
	cmp.b %d0,%d1	| _72, d
	seq %d1		| tmp199
	ext.w %d1	| tmp200
	ext.l %d1	| tmp198
	neg.l %d1	| <retval>
	jra .Lpl529
.Lpl527:
| board.c:656:         int8_t fwd = (us == WHITE) ? 16 : -16;
	moveq #16,%d0	|, fwd
| board.c:662:             uint8_t start_r = (us == WHITE) ? 1u : 6u;
	moveq #1,%d2	|, start_r
.Lpl466:
| board.c:663:             return (r == start_r) && (to == (uint8_t)(from + 2 * fwd)) &&
	cmp.b %d2,%d1	| start_r, _161
	jne .Lpl447
| board.c:663:             return (r == start_r) && (to == (uint8_t)(from + 2 * fwd)) &&
	move.b %d0,%d1	| fwd, _62
	add.b %d0,%d1	| fwd, _62
| board.c:663:             return (r == start_r) && (to == (uint8_t)(from + 2 * fwd)) &&
	add.b 20(%sp),%d1	| %sfp, _63
| board.c:663:             return (r == start_r) && (to == (uint8_t)(from + 2 * fwd)) &&
	cmp.b 22(%sp),%d1	| %sfp, _63
	jne .Lpl447
| board.c:664:                    (b->sq[(uint8_t)(from + fwd)] == PC_EMPTY);
	move.b 22(%sp),%d1	| %sfp, _64
	sub.b %d0,%d1	| fwd, _64
	and.l #255,%d1	|, _65
| board.c:663:             return (r == start_r) && (to == (uint8_t)(from + 2 * fwd)) &&
	tst.b 64(%a0,%d1.l)	| b_1(D)->sq[_65]
	seq %d1		| tmp193
	ext.w %d1	| tmp194
	ext.l %d1	| tmp192
	neg.l %d1	| <retval>
| board.c:688: }
	move.l %d1,%d0	| <retval>,
	move.l (%sp)+,%d3	|,
	move.l (%sp)+,%a2	|,
	lea (16,%sp),%sp	|,
	rts	
.Lpl475:
| board.c:656:         int8_t fwd = (us == WHITE) ? 16 : -16;
	moveq #-16,%d0	|, fwd
| board.c:662:             uint8_t start_r = (us == WHITE) ? 1u : 6u;
	moveq #6,%d2	|, start_r
	jra .Lpl466
	.size	ab_pseudo_legal, .-ab_pseudo_legal

#endif
