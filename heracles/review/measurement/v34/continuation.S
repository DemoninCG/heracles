| Two real predecessors and the quiet decoder are available. Arguments:
| moves, scores, count, history, board squares, continuation, 2*k1, 2*k2.
| d0 and d1 keep long index high words 0 and 1 (tables are 64 KiB apart).
	.text
	.even
	.globl	partition_ch
	.type	partition_ch, @function
partition_ch:
	movem.l	%d2-%d7/%a2-%a6,-(%sp)
	move.l	48(%sp),%a0
	move.l	%a0,%a1
	move.l	52(%sp),%d6
	sub.l	%a0,%d6
	move.w	58(%sp),%d0
	add.w	%d0,%d0
	lea	(%a0,%d0.w),%a2
	move.l	60(%sp),%a3
	move.l	quiet_mid,%a4
	move.l	64(%sp),%a5
	move.l	68(%sp),%a6
	move.w	74(%sp),%d3
	move.w	78(%sp),%d4
	moveq	#0x77,%d7
	moveq	#0,%d0
	moveq	#1,%d1
	swap	%d1
.Lch_loop:
	cmpa.l	%a2,%a0
	bhs.s	.Lch_done
	move.w	(%a0),%d5
	move.w	%d5,%d0
	add.w	%d0,%d0
	move.w	(%a4,%d0.w),%d0		| 128*from64 + 2*to64
	move.w	(%a3,%d0.w),%d2
	add.w	%d2,%d2
	andi.w	#126,%d0
	move.w	%d5,%d1
	and.w	%d7,%d1
	move.b	(%a5,%d1.w),%d1
	lsl.w	#7,%d1
	or.w	%d1,%d0			| 128*piece + 2*to64
	move.w	%d0,%d1
	eor.w	%d3,%d0
	eor.w	%d4,%d1
	add.w	(%a6,%d0.l),%d2
	add.w	(%a6,%d1.l),%d2
	asr.w	#2,%d2
	bmi.s	.Lch_negative
	beq.s	.Lch_next
	cmpa.l	%a1,%a0
	beq.s	.Lch_store
	move.w	(%a1),(%a0)
	move.w	%d5,(%a1)
.Lch_store:
	move.w	%d2,(%a1,%d6.l)
	addq.l	#2,%a1
.Lch_next:
	addq.l	#2,%a0
	bra.s	.Lch_loop
.Lch_negative:
	move.w	-(%a2),(%a0)
	move.w	%d5,(%a2)
	move.w	%d2,(%a2,%d6.l)
	bra.s	.Lch_loop
.Lch_done:
	move.l	%a2,%d0
	sub.l	48(%sp),%d0
	lsr.l	#1,%d0
	swap	%d0
	move.l	%a1,%d1
	sub.l	48(%sp),%d1
	lsr.l	#1,%d1
	or.w	%d1,%d0
	movem.l	(%sp)+,%d2-%d7/%a2-%a6
	rts
	.size	partition_ch, .-partition_ch
