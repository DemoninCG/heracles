| Deferred. The compact version reserves prefix zero for absence. All 1,023 nonzero
| predecessor indices have nonzero biased prefixes. Only the input masks and
| the final /5 differ in representation; table collisions are unchanged.
	lea	rc_prev,%a0
	move.w	-4*S+DEST(%a6),%d1
	add.w	%d1,%d1
	move.w	(%a0,%d1.w),-(%sp)
	move.w	-2*S+DEST(%a6),%d1
	add.w	%d1,%d1
	move.w	(%a0,%d1.w),%d3
	move.w	-S+DEST(%a6),%d1
	add.w	%d1,%d1
	move.w	(%a0,%d1.w),%d6
	lea	continuation+32768,%a4
	moveq	#16,%d5

| @score
.macro	QSCORE next
	eor.w	%d5,%d1
	lsr.w	#3,%d1
	lea	rc_cur,%a3
	move.w	(%a3,%d1.w),%d1
	move.w	%d6,%d0
	jeq	.Lrc2\@
	eor.w	%d1,%d0
	add.w	(%a4,%d0.w),%d2
.Lrc2\@:
	move.w	%d3,%d0
	jeq	.Lrc4\@
	eor.w	%d1,%d0
	lea	continuation+98304,%a3
	add.w	(%a3,%d0.w),%d2
.Lrc4\@:
	move.w	(%sp),%d0
	jeq	.Lrcsum\@
	eor.w	%d0,%d1
	lea	continuation+163840,%a3
	move.w	(%a3,%d1.w),%d0
	jeq	.Lrcsum\@
	move.w	%d0,%d1
	neg.w	%d1
	asr.w	#2,%d1
	add.w	%d1,%d0
.Lrcsum\@:
	add.w	%d0,%d2
#ifdef RC_WIDE_DIV
	jvs	.Lrcbig\@
	add.w	%d2,%d2
	jvs	.Lrcrest\@
	lea	rc_quot+32768,%a3
	move.w	(%a3,%d2.w),%d2
	move.w	%d2,-32768(%a0)
	jle	\next
	move.w	-2(%a0),-(%a6)
	move.w	%d2,-32768(%a6)
	jra	\next
.Lrcrest\@:
	roxr.w	#1,%d2
	tst.w	%d2
	jmi	.Lrcneg\@
	jra	.Lrcpos\@
.Lrcbig\@:
	tst.w	%d2
	jpl	.Lrcneg\@
.Lrcpos\@:
#else
	jeq	.Lrcdone\@
	jlt	.Lrcneg\@
#endif
	mulu.w	#26215,%d2
	swap	%d2
	lsr.w	#1,%d2
	move.w	%d2,-32768(%a0)
	jeq	\next
	move.w	-2(%a0),-(%a6)
	move.w	%d2,-32768(%a6)
	jra	\next
.Lrcneg\@:
	neg.w	%d2
	mulu.w	#26215,%d2
	swap	%d2
	lsr.w	#1,%d2
	neg.w	%d2
.Lrcdone\@:
	move.w	%d2,-32768(%a0)
.endm

| @teach
| d3 and d4 survive. Pre-tabulate the four signed bonuses for each q.
.macro	RCBONUS
	move.w	(%a2)+,%d5
	move.w	%d5,%d6
	jpl	.Lbpos\@
	neg.w	%d6
.Lbpos\@:
	lsl.w	#6,%d6
.endm
.macro	RCGRAV inv,w
	move.w	(%a0,%d0.w),%d1
	muls.w	#\inv,%d1
	move.w	%d1,%d2
	muls.w	%d6,%d2
	swap	%d2
	add.w	%d5,%d1
	sub.w	%d2,%d1
	muls.w	#\w,%d1
	move.w	%d1,(%a0,%d0.w)
.endm
corr_teach:
	ext.l	%d0
	ext.l	%d1
	sub.l	%d1,%d0
	cmp.l	#2048,%d0
	jge	2f
	cmp.l	#-2048,%d0
	jle	3f
	move.w	DEPTH(%a6),%d1
	addq.w	#1,%d1
	muls.w	%d1,%d0
	jpl	1f
	addq.l	#7,%d0
1:	asr.l	#3,%d0
	jeq	9f
	cmp.l	#256,%d0
	jgt	2f
	cmp.l	#-256,%d0
	jge	4f
3:	move.w	#-256,%d0
	jra	4f
2:	move.w	#256,%d0
4:	lsl.w	#3,%d0
	lea	rc_bonus+2048,%a2
	add.w	%d0,%a2
	lea	correction,%a0
	tst.b	SIDE(%a5)
	jeq	5f
	lea	correction+131072,%a0
5:	move.l	#32768,%a1
	RCBONUS
	move.w	RCK(%a6),%d0
	RCGRAV	-4369,15
	add.l	%a1,%a0
	RCBONUS
	move.w	RCK+2(%a6),%d0
	RCGRAV	-29789,11
	add.l	%a1,%a0
	RCBONUS
	move.w	RCK+4(%a6),%d0
	RCGRAV	20165,13
	add.l	%a1,%a0
	move.w	RCK+6(%a6),%d0
	RCGRAV	20165,13
	move.w	-S+DEST(%a6),%d7
	jeq	9f
	add.w	%d7,%d7
	RCBONUS
	move.w	-2*S+DEST(%a6),%d0
	jeq	6f
	lsl.w	#5,%d0
	eor.w	%d7,%d0
	lea	correction+262144,%a0
	RCGRAV	-29127,9
6:	move.w	-4*S+DEST(%a6),%d0
	jeq	9f
	lsl.w	#5,%d0
	eor.w	%d7,%d0
	lea	correction+294912,%a0
	RCGRAV	-29127,9
9:	rts
