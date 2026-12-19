| D21. Only called on a cache miss, after synchronization. The dense
| entry remains available to the C interface. Like eval_position, A3
| denotes the synchronized slot (including the standalone scratch slot)
| and A2 the board. Stack: us, them, LUT, bias. Return before shift.
	.type	tail_readout, @function
tail_readout:
	movem.l	%d2-%d4/%a2-%a4, -(%sp)
	move.l	%a3, %a4
	move.b	436(%a2), %d1
	move.l	28(%sp), %a0
	move.l	36(%sp), %a1
	move.l	40(%sp), %a3
	move.w	#508, %d3
	move.w	#512, %d4

	.macro	TAIL_FOUR
	NE_PAIR_Q128
	NE_PAIR_Q128
	NE_PAIR_Q128
	NE_PAIR_Q128
	.endm

	moveq	#3, %d2
.t_fast_us:
	TAIL_FOUR
	dbra	%d2, .t_fast_us
	lea	4096(%a1), %a1
	move.l	32(%sp), %a0
	moveq	#3, %d2
.t_fast_them:
	TAIL_FOUR
	dbra	%d2, .t_fast_them

.t_walk:
	move.w	206(%a4), %d0
	cmpi.w	#0x8001, %d0
	bne.s	.t_owner
	lea	-208(%a4), %a4
	bra.s	.t_walk
.t_owner:
	cmpi.w	#0x8000, %d0
	beq.s	.t_miss
	tst.b	%d1
	beq.s	.t_add
	neg.w	%d0
.t_add:
	adda.w	%d0, %a3
	move.l	%a3, %d0
	movem.l	(%sp)+, %d2-%d4/%a2-%a4
	rts

.t_miss:
	move.l	%a3, %a2
	suba.l	%a3, %a3
	moveq	#1, %d2
.t_slow_them:
	TAIL_FOUR
	dbra	%d2, .t_slow_them
	| LUT at pair 48; rewind to pair 16. Skip 16 packed input pairs.
	lea	-16384(%a1), %a1
	move.l	28(%sp), %a0
	lea	64(%a0), %a0
	moveq	#1, %d2
.t_slow_us:
	TAIL_FOUR
	dbra	%d2, .t_slow_us
	move.l	%a3, %d0
	tst.b	%d1
	beq.s	.t_save
	neg.w	%d0
.t_save:
	move.w	%d0, 206(%a4)
	adda.l	%a2, %a3
	move.l	%a3, %d0
	movem.l	(%sp)+, %d2-%d4/%a2-%a4
	rts
	.size	tail_readout, .-tail_readout
