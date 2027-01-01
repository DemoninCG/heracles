| Deferred. Read the two long XORs in the shadow half of PCSQ_TBL. The origin is
| addressed through its off-board twin, 64 bytes past the real square.
| Only d0 is scratch. The destination is an ordinary square.
	.set	RCK,176
.macro	RCMOVE from,to,child
	.irp	o,0,4
	move.l	RCK+\o-S+\child(%a6),RCK+\o+\child(%a6)
	move.l	16384-70+\o(\from),%d0
	eor.l	%d0,RCK+\o+\child(%a6)
	move.l	16384-6+\o(\to),%d0
	eor.l	%d0,RCK+\o+\child(%a6)
	.endr
.endm

| Main and quiescence. Raw d0 -> corrected d0. Allow all six same-sign
| words: MOVEA.W and ADDA.W sign-extend, ASR.L rounds the sum down.
rc_read:
	move.w	%d0,%d3
	lea	correction,%a0
	tst.b	SIDE(%a5)
	jeq	1f
	lea	correction+131072,%a0
1:	move.w	RCK(%a6),%d1
	move.w	(%a0,%d1.w),%a1
	move.l	#32768,%d2
	.irp	k,2,4,6
	add.l	%d2,%a0
	move.w	RCK+\k(%a6),%d1
	add.w	(%a0,%d1.w),%a1
	.endr
	move.w	-S+DEST(%a6),%d0
	jeq	3f
	add.w	%d0,%d0
	move.w	-2*S+DEST(%a6),%d1
	jeq	2f
	lsl.w	#5,%d1
	eor.w	%d0,%d1
	lea	correction+262144,%a0
	add.w	(%a0,%d1.w),%a1
2:	move.w	-4*S+DEST(%a6),%d1
	jeq	3f
	lsl.w	#5,%d1
	eor.w	%d0,%d1
	lea	correction+294912,%a0
	add.w	(%a0,%d1.w),%a1
3:	move.l	%a1,%d0
	asr.l	#8,%d0
	add.w	%d3,%d0
	rts
.macro	CORR
	jbsr	rc_read
	move.w	%d0,%d3
	move.w	%d0,%a0
	move.w	%d0,%a1
	move.w	%d0,%a2
	moveq	#0,%d2
	cmp.w	-2*S+EV(%a6),%d3
	sgt	%d2
.endm

| @teach
corr_teach:
	move.w	%d1,-(%sp)
	move.w	%d0,-(%sp)
	move.w	DEPTH(%a6),-(%sp)
	moveq	#0,%d2
	move.b	SIDE(%a5),%d2
	move.w	%d2,-(%sp)
	move.l	%a6,-(%sp)
	jsr	rc_teach
	lea	12(%sp),%sp
	rts

| @prepare
	lea	rc_prev,%a0
	.irp	n,4,2,1
	move.w	-\n*S+DEST(%a6),%d1
	jeq	1f
	.if	\n==4
	lea	continuation+163840,%a4
	.elseif	\n==2
	lea	continuation+98304,%a4
	.else
	lea	continuation+32768,%a4
	.endif
	jra	2f
1:	lea	rc_zero+32768,%a4
2:	add.w	%d1,%d1
	.if	\n==4
	move.w	(%a0,%d1.w),%d2
	.elseif	\n==2
	move.w	(%a0,%d1.w),%d3
	eor.w	%d3,%d2
	move.l	%a4,-(%sp)
	.else
	move.w	(%a0,%d1.w),%d6
	eor.w	%d6,%d3
	move.l	%d5,-(%sp)
	.endif
	.if	\n==4
	move.l	%a4,%d5
	.endif
	.endr
	move.w	%d2,-(%sp)
	moveq	#0,%d5
	move.w	%d5,-(%sp)
	lea	rc_cur,%a3

| @score
rc_qscore:
	move.w	(%a3,%d1.w),%d1
	eor.w	%d6,%d1
	add.w	(%a4,%d1.w),%d2
	eor.w	%d3,%d1
	move.l	12(%sp),%a3
	add.w	(%a3,%d1.w),%d2
	move.w	6(%sp),%d0
	eor.w	%d0,%d1
	move.l	8(%sp),%a3
	move.w	(%a3,%d1.w),%d0
	lea	rc_cur,%a3
	jeq	1f
	move.w	%d0,%d1
	neg.w	%d1
	asr.w	#2,%d1
	add.w	%d1,%d0
1:	add.w	%d0,%d2
#ifdef RC_LUT
	jvs	4f
	move.w	%d2,%d1
	add.w	#512,%d1
	cmp.w	#1024,%d1
	jcc	3f
	add.w	%d1,%d1
	lea	rc_div,%a3
	move.w	(%a3,%d1.w),%d2
	lea	rc_cur,%a3
	rts
4:	tst.w	%d2
	jpl	2f
	jra	5f
3:	tst.w	%d2
#endif
	jlt	2f
5:	mulu.w	#52429,%d2
	swap	%d2
	lsr.w	#2,%d2
	rts
2:	neg.w	%d2
	mulu.w	#52429,%d2
	swap	%d2
	lsr.w	#2,%d2
	neg.w	%d2
	rts
.macro	QSCORE next
	eor.w	%d5,%d1
	jbsr	rc_qscore
	move.w	%d2,-32768(%a0)
	jle	\next
	move.w	-2(%a0),-(%a6)
	move.w	%d2,-32768(%a6)
.endm

| @order
order:
	lea	g_ctx+CTX_HIST,%a0
	tst.b	SIDE(%a5)
	jeq	1f
	lea	16(%a0),%a0
1:	move.l	%a0,-(%sp)
	ext.l	%d0
	move.l	%d0,-(%sp)
	pea	-32768(%a3)
	move.l	%a3,-(%sp)
	move.l	%a6,-(%sp)
	pea	-192(%a5)
	jsr	rc_partition
	lea	24(%sp),%sp
	rts

| @learn
	lea	rc_cur,%a1
	move.w	(%a1,%d2.w),%d2
	lea	rc_prev,%a1
	.irp	n,1,2,4
	move.w	-\n*S+DEST(%a6),%d0
	jeq	1f
	add.w	%d0,%d0
	move.w	(%a1,%d0.w),%d0
	eor.w	%d2,%d0
	.if	\n==1
	lea	continuation+32768,%a0
	.elseif	\n==2
	lea	continuation+98304,%a0
	.else
	lea	continuation+163840,%a0
	move.w	%d6,-(%sp)
	move.w	%d7,-(%sp)
	lsr.w	#3,%d7
	move.w	%d7,%d6
	add.w	%d6,%d6
	add.w	%d7,%d6
	lsr.w	#2,%d6
	move.w	%d6,%d7
	lsl.w	#3,%d7
	.ifc	\dir,down
	neg.w	%d6
	.endif
	.endif
	add.w	%d0,%a0
	CELL	\dir
	.if	\n==4
	move.w	(%sp)+,%d7
	move.w	(%sp)+,%d6
	.endif
1:
	.endr
	swap	%d6
	swap	%d7
	rts

| @evasion
	lea	rc_cur,%a0
	move.l	%a1,-(%sp)
	move.w	(%a0,%d0.w),-(%sp)
	move.w	%d2,-(%sp)
	move.l	%a6,-(%sp)
	jsr	rc_score
	addq.l	#8,%sp
	move.l	(%sp)+,%a1
	move.w	%d0,%d2
