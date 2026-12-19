| D56, m68000. 4(sp) board, 8 move:score, 12 depth:flag, 14 ply.
| A also supplies bucket and key at 16 and 20. No slot crosses a call.
	.text
	.even
	.globl	imprint
	.type	imprint,@function
imprint:
#if IM_CARRY
	move.l	16(%sp),%d0
	beq.w	.Lim_return
	move.l	%d0,%a0
	move.l	4(%sp),%a1
	move.l	20(%sp),%d0
#else
	move.l	g_tt,%d1
	beq.w	.Lim_return
	move.l	4(%sp),%a1
	move.l	440(%a1),%d0
	move.l	%d0,%d2
	move.w	444(%a1),%d0
	and.l	g_mask,%d2
	move.l	%d2,%a0
	adda.l	%d2,%a0
	add.l	%a0,%d2
	lsl.l	#3,%d2
	add.l	%d1,%d2
	move.l	%d2,%a0
#endif
	move.w	12(%sp),%d1
	or.b	g_age,%d1
#if IM_PREFIX
	cmp.l	(%a0),%d0
	beq.s	.Lim_hit
	tst.b	9(%a0)
	beq.s	.Lim_new
	cmp.l	12(%a0),%d0
	beq.s	.Lim_hit1
	tst.b	21(%a0)
	beq.s	.Lim_new1
#else
	cmp.l	(%a0),%d0
	bne.s	.Lim_test1
	move.b	9(%a0),%d2
	and.b	#3,%d2
	bne.s	.Lim_hit
.Lim_test1:
	cmp.l	12(%a0),%d0
	bne.s	.Lim_empty
	move.b	21(%a0),%d2
	and.b	#3,%d2
	bne.s	.Lim_hit1
.Lim_empty:
	move.b	9(%a0),%d2
	and.b	#3,%d2
	beq.s	.Lim_new
	move.b	21(%a0),%d2
	and.b	#3,%d2
	beq.s	.Lim_new1
#endif
| Both live. XOR below four iff the age bits agree, even after wrap.
	move.b	9(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	bhs.s	.Lim_old
	move.b	21(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	bhs.s	.Lim_new1
	bra.s	.Lim_depth
.Lim_old:
	move.b	21(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	blo.s	.Lim_new
.Lim_depth:
	move.b	8(%a0),%d2
	cmp.b	20(%a0),%d2
	bls.s	.Lim_new
.Lim_new1:
	lea	12(%a0),%a0
.Lim_new:
	move.l	%d0,(%a0)+
	move.l	8(%sp),%d0
	bra.s	.Lim_score

.Lim_hit1:
	lea	12(%a0),%a0
.Lim_hit:
#if IM_PACKED
	move.w	8(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	bhs.s	.Lim_full
	clr.b	%d2
	btst	#1,%d1
	beq.s	.Lim_compare
	sub.w	#512,%d2
.Lim_compare:
	cmp.w	%d1,%d2
	ble.s	.Lim_full
#else
	move.b	9(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	bhs.s	.Lim_full
	move.b	12(%sp),%d2
	btst	#1,%d1
	beq.s	.Lim_compare
	addq.b	#2,%d2
.Lim_compare:
	cmp.b	8(%a0),%d2
	bhs.s	.Lim_full
#endif
	move.w	8(%sp),%d0
	beq.s	.Lim_done
	move.w	%d0,4(%a0)
.Lim_done:
	rts
.Lim_full:
#if IM_PACKED
	addq.l	#4,%a0
#else
	move.l	%d0,(%a0)+
#endif
	move.l	8(%sp),%d0
	tst.w	8(%sp)
	bne.s	.Lim_score
	swap	%d0
	move.w	(%a0),%d0
	swap	%d0
.Lim_score:
	move.w	14(%sp),%d2
	cmp.w	#28872,%d0
	bgt.s	.Lim_win
	cmp.w	#-28872,%d0
	bge.s	.Lim_pair
	sub.w	%d2,%d0
	bra.s	.Lim_pair
.Lim_win:
	add.w	%d2,%d0
.Lim_pair:
	move.l	%d0,(%a0)+
	move.w	%d1,(%a0)+
	cmp.w	#-1,g_mask+2
	bne.s	.Lim_dirty
	moveq	#0,%d0
	move.b	439(%a1),%d0
	cmp.b	#100,%d0
	bhs.s	.Lim_dirty
	move.w	454(%a1),%d1
	cmp.w	3528(%a1),%d1
	blo.s	.Lim_pass
	add.w	%d2,%d2
	lea	tt_proof,%a1
	move.w	(%a1,%d2.w),%d1
	cmp.w	#0xf001,%d1
	bls.s	.Lim_save
	tst.b	%d0
	bne.s	.Lim_save
	move.w	#0xf001,%d1
.Lim_save:
	move.w	%d1,(%a0)
.Lim_return:
	rts
.Lim_dirty:
	move.w	#-1,(%a0)
	rts
.Lim_pass:
	or.w	#0xf200,%d0
	move.w	%d0,(%a0)
	rts
	.size	imprint,.-imprint
