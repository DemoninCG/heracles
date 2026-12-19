| D49: the five production SEE sites only. Board* / HMove / int16_t.
| D0 target, D7 threshold, A0 squares, A3 geometry row, A4 saved SP,
| A5 scanning side, A6 incremented costs. No write to a listed target.
	.text
	.even
	.globl	see_ge
	.type	see_ge, @function
see_ge:
	move.w	8(%sp), %d0
	btst	#11, %d0		| only castles have this bit at these sites
	beq.s	.Lstart
	moveq	#1, %d0
	rts
.Lstart:
	movem.l	%d2-%d7/%a2-%a6, -(%sp)
	move.l	%sp, %a4
	move.l	48(%sp), %a0
	lea	64(%a0), %a0
	lea	.Lprices(%pc), %a6
	moveq	#119, %d5
	and.w	%d0, %d5
	lsr.w	#8, %d0
	and.w	#119, %d0
	moveq	#0, %d2
	move.b	(%a0,%d5.w), %d2
	add.w	%d2, %d2
	move.w	(%a6,%d2.w), %d7
	move.b	(%a0,%d0.w), %d2
	add.w	%d2, %d2
	sub.w	(%a6,%d2.w), %d7
	add.w	54(%sp), %d7
	ble.w	.Lfree
	lea	DELTA_ATK+128, %a3
	sub.w	%d0, %a3
	move.b	372(%a0), %d2
	move.w	%d2, %a5

.Lplay:
	move.w	%d5, -(%sp)		| big endian: save piece : square
	move.b	(%a0,%d5.w), (%sp)
	clr.b	(%a0,%d5.w)
	moveq	#1, %d1
	sub.w	%a5, %d1
	move.w	%d1, %a5		| MOVEA preserves Z
	beq.s	.Lwhite
	cmp.b	#9, 17(%a0,%d0.w)
	beq.s	.Lb17
	cmp.b	#9, 15(%a0,%d0.w)
	bne.s	.Lnp
	moveq	#15, %d5
	bra.s	.Lpawn
.Lb17:
	moveq	#17, %d5
	bra.s	.Lpawn
.Lwhite:
	cmp.b	#1, -17(%a0,%d0.w)
	beq.s	.Lw17
	cmp.b	#1, -15(%a0,%d0.w)
	bne.s	.Lnp
	moveq	#-15, %d5
	bra.s	.Lpawn
.Lw17:
	moveq	#-17, %d5
.Lpawn:
	add.w	%d0, %d5
	moveq	#101, %d6
	bra.w	.Lnormal

.Lnp:
	lea	192(%a0), %a2
	moveq	#0, %d3
	move.b	32(%a2,%d1.w), %d3
	lsl.w	#4, %d1
	add.w	%d1, %a2
	moveq	#0, %d2
#if BALANCE_DEFER
	moveq	#6, %d6
	move.b	(%a2)+, %d5		| original king square, possibly empty
	subq.w	#2, %d3
	bmi.w	.Lroyal
#else
	moveq	#7, %d6
	subq.w	#1, %d3			| each list includes the original king
#endif
.Lnext:
	move.b	(%a2)+, %d2
	move.b	(%a3,%d2.w), %d1
	bne.s	.Lcandidate
.Lskip:
	dbra	%d3, .Lnext
	bra.s	.Ldone
.Lcandidate:
	moveq	#0, %d4
	move.b	(%a0,%d2.w), %d4
	beq.s	.Lskip			| mask bit zero could be a pawn
	and.b	#7, %d4
	btst	%d4, %d1		| nonpawn type numbers are bit indices
	beq.s	.Lskip
	cmp.b	%d6, %d4
	bhs.s	.Lskip
	cmp.b	#2, %d4
	beq.s	.Lknight
#if !BALANCE_DEFER
	cmp.b	#6, %d4
	beq.s	.Lbetter
#endif
	move.w	%d0, %d1
	sub.w	%d2, %d1
	lea	DELTA_STEP+128, %a1
	move.b	(%a1,%d1.w), %d1
	ext.w	%d1
	move.w	%d1, %a1
	move.w	%d2, %d1
.Lray:
	add.w	%a1, %d1
	cmp.w	%d0, %d1
	beq.s	.Lbetter
	tst.b	(%a0,%d1.w)
	beq.s	.Lray
	bra.s	.Lskip
.Lbetter:
#if BALANCE_EARLY
	move.w	%d4, %d1
	add.w	%d1, %d1
	cmp.w	(%a6,%d1.w), %d7
	bge.w	.Lhit			| T >= v+1; K only at sentinel
#endif
	move.w	%d4, %d6
	move.w	%d2, %d5
	dbra	%d3, .Lnext
.Ldone:
	cmp.b	#6, %d6
#if !BALANCE_DEFER
	bhi.s	.Lmiss
#endif
	blo.s	.Lprice
.Lroyal:
#if BALANCE_DEFER
	btst	#6, (%a3,%d5.w)
	beq.s	.Lmiss
	tst.b	(%a0,%d5.w)
	beq.s	.Lmiss
#endif
	cmp.w	#20001, %d7
	beq.s	.Lhit
	move.w	#20001, %d7		| clear even when this is removal 18
	bra.w	.Lplay
.Lknight:
	move.w	%d2, %d5
	move.w	#321, %d6
	bra.s	.Lnormal
.Lprice:
	add.w	%d6, %d6
	move.w	(%a6,%d6.w), %d6
.Lnormal:
	sub.w	%d7, %d6		| T' = v+1-T, continue iff positive
	ble.s	.Lhit
	lea	34(%sp), %a1
	cmpa.l	%a4, %a1
	beq.s	.Lhit			| 17 saved; no more ordinary scans
	move.w	%d6, %d7
	bra.w	.Lplay
.Lmiss:
	moveq	#0, %d0
	move.w	%a5, %d0
	bra.s	.Lout
.Lhit:
	moveq	#1, %d0
	sub.w	%a5, %d0
.Lout:
	move.b	372(%a0), %d1
	eor.b	%d1, %d0
	moveq	#0, %d2
.Lundo:
	move.b	1(%sp), %d2
	move.b	(%sp), (%a0,%d2.w)
	addq.l	#2, %sp
	cmpa.l	%a4, %sp
	bne.s	.Lundo
.Lreturn:
	movem.l	(%sp)+, %d2-%d7/%a2-%a6
	rts
.Lfree:
	moveq	#1, %d0
	bra.s	.Lreturn
.Lprices:
	.word	1,101,321,331,501,951,20001,1
	.word	1,101,321,331,501,951,20001,1
	.size	see_ge, .-see_ge
