#include "../engine/nnue_config.h"

#if NNUE_H != 112
#error "Wrong W2 kernel width"
#endif
#define ACC_B0 224
#define ACC_B1 256
#define ACC_B2 288
#define ACC_B3 320
#define ACC_WXOR_OFF 448
#define ACC_BXOR_OFF 449
#define ACC_DW_OFF 450
#define ACC_MVPC_OFF 452
#define ACC_MVFR_OFF 453
#define ACC_MVPR_OFF 454
#define ACC_MVTO_OFF 455
#define ACC_CAPPC_OFF 456
#define ACC_CAPSQ_OFF 457
#define ACC_RKPC_OFF 458
#define ACC_SIZE 464
#define NE_LOOPS 13

| Hand-written Motorola MC68000 assembly hot kernels for Heracles.
| Matches struct Board offsets verified by _Static_assert in board.c:
|   sq = 64, nplist = 256, npcount = 288, pwlist = 290, pwcount = 306,
|   pidx = 308, side = 436, castle = 437, ep_sq = 438, halfmove = 439,
|   hash = 440, hash_hi = 444, phase = 446, mat = 448, acc = 450, ply = 454.
|   b->sq has 64-byte 0x80 (PC_OFFBOARD) guard bands before and after,
|   and 0x80 in every offboard 0x88 square.

	.text
	.align 2

| ============================================================================
| int is_square_attacked(const Board *b, int sq, int by_side)
|   4(%sp)  = const Board *b
|   10(%sp) = int16 sq (0..119)
|   14(%sp) = int16 by_side (0 = WHITE, 1 = BLACK)
| ============================================================================
	.globl	is_square_attacked
	.type	is_square_attacked, @function
is_square_attacked:
	move.l	4(%sp), %a1		| a1 = b
	move.w	10(%sp), %d0		| d0.w = sq
	move.w	14(%sp), %d1		| d1.w = by_side (0 or 1)
	lea	64(%a1), %a0		| a0 = b->sq

	| 1. Direct pawn check (zero callee-saved regs pushed on hit!)
	tst.w	%d1
	bne.s	.isa_bpawn
	cmp.b	#1, -17(%a0, %d0.w)	| sq_arr[sq - 17] == WP?
	beq.s	.isa_hit0
	cmp.b	#1, -15(%a0, %d0.w)	| sq_arr[sq - 15] == WP?
	beq.s	.isa_hit0
	bra.s	.isa_np
.isa_bpawn:
	cmp.b	#9, 17(%a0, %d0.w)	| sq_arr[sq + 17] == BP?
	beq.s	.isa_hit0
	cmp.b	#9, 15(%a0, %d0.w)	| sq_arr[sq + 15] == BP?
	bne.s	.isa_np
.isa_hit0:
	moveq	#1, %d0
	rts

	| 2. Non-pawn piece list scan
.isa_np:
	movem.l	%d2-%d4/%a2-%a3, -(%sp)
	lea	256(%a1), %a2		| a2 = b->nplist[0] (npcount at +32)
	moveq	#0, %d3
	move.b	32(%a2, %d1.w), %d3	| d3 = npcount[by_side]
	subq.w	#1, %d3
	bmi.s	.isa_ret0
	lsl.w	#4, %d1
	add.w	%d1, %a2		| a2 = &b->nplist[by_side][0]
	lea	DELTA_ATK+128, %a3
	sub.w	%d0, %a3		| a3 = DELTA_ATK + 128 - sq
	lea	PC_ATK_BIT, %a1		| a1 = PC_ATK_BIT
	moveq	#0, %d2			| keep upper bits of d2 zero

.isa_loop:
	move.b	(%a2)+, %d2		| d2.w = psq (0..119)
	move.b	(%a3, %d2.w), %d1	| mask = atk_row[psq]
	bne.s	.isa_cand
.isa_next:
	dbra	%d3, .isa_loop
.isa_ret0:
	moveq	#0, %d0
	movem.l	(%sp)+, %d2-%d4/%a2-%a3
	rts

.isa_cand:
	moveq	#0, %d4
	move.b	(%a0, %d2.w), %d4	| d4 = pc (1..14)
	and.b	(%a1, %d4.w), %d1	| mask & PC_ATK_BIT[pc]
	beq.s	.isa_next
	and.b	#7, %d4			| pt = pc & 7
	cmp.b	#3, %d4			| pt < PT_BISHOP (N=2)?
	blo.s	.isa_ret1
	cmp.b	#5, %d4			| pt > PT_QUEEN (K=6)?
	bhi.s	.isa_ret1

	| Slider ray walk from psq (d2.w) to sq (d0.w)
	move.w	%d0, %d1
	sub.w	%d2, %d1		| d1.w = sq - psq
	lea	DELTA_STEP+128, %a1
	move.b	(%a1, %d1.w), %d4
	ext.w	%d4			| d4.w = step
	move.w	%d2, %d1		| cur = psq
.isa_ray:
	add.w	%d4, %d1
	cmp.w	%d0, %d1
	beq.s	.isa_ret1
	tst.b	(%a0, %d1.w)
	beq.s	.isa_ray
	lea	PC_ATK_BIT, %a1		| restore PC_ATK_BIT
	dbra	%d3, .isa_loop
	moveq	#0, %d0
	movem.l	(%sp)+, %d2-%d4/%a2-%a3
	rts

.isa_ret1:
	moveq	#1, %d0
	movem.l	(%sp)+, %d2-%d4/%a2-%a3
	rts
	.size	is_square_attacked, .-is_square_attacked


| int n1_gen(const Board *b, HMove *moves, int mode)
| The C search asks for mode 2 (score and put the first best in front);
| the public generator and unfiltered quiescence want the original order.
	.globl	n1_gen
	.type	n1_gen, @function
n1_gen:
	movem.l	%d3-%d7/%a2-%a4,-(%sp)
	move.l	36(%sp),%a1
	lea	64(%a1),%a1
	move.l	40(%sp),%a0
	bsr.s	.Lgen_regs
	move.l	%a0,%d0
	sub.l	%a3,%d0
	lsr.l	#1,%d0
	beq.s	1f
	cmp.w	#2,46(%sp)
	bne.s	1f
	move.l	%a3,%a0
	moveq	#0,%d4
	bsr.w	n1_score
1:	movem.l	(%sp)+,%d3-%d7/%a2-%a4
	rts
	.size	n1_gen, .-n1_gen

| Both register generators take A0 = moves, A1 = b->sq. Return the
| unscored range [A3,A0), preserving A1 and the core's A5/A6.
	.globl	n1_gen_regs
	.type	n1_gen_regs,@function
n1_gen_regs:
.Lgen_regs:
	move.l	%a0,%a3
	moveq	#0,%d7
	moveq	#0,%d6
	moveq	#8,%d5
	move.b	438-64(%a1),%d3		| ep target (0x80 if none)
	tst.b	436-64(%a1)
	bne.w	.mt_bp
	lea	290-64(%a1),%a2
	move.b	306-64(%a1),%d7
	subq.w	#1,%d7
	bmi.w	.mt_wk
.Lside0_enter:
	tst.b %d3
	bgt.s .Lside0_general
.Lside0_fast:
	moveq #91,%d2
.Lside0_fastloop:
	move.b (%a2)+,%d6
	cmp.b %d2,%d6
	bcc.s .Lside0_promo
	btst %d2,15(%a1,%d6.w)
	beq.s .Lside0_fast0done
	moveq #-113,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	move.b %d6,(%a0)+
.Lside0_fast0done:
	btst %d2,17(%a1,%d6.w)
	dbne %d7,.Lside0_fastloop	| no target: advance or finish
	beq.w .mt_wk
	moveq #-111,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	move.b %d6,(%a0)+
	dbra %d7,.Lside0_fastloop
	bra.w .mt_wk
.Lside0_promo:
	tst.b 16(%a1,%d6.w)
	bne.s .Lside0_promoafter
	moveq #24,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	moveq #-120,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
.Lside0_promoafter:
	move.b 15(%a1,%d6.w),%d1
	ble.s .Lside0_promo0done
	cmp.b %d5,%d1
	bcs.s .Lside0_promo0done
	moveq #-105,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	moveq #-120,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
.Lside0_promo0done:
	move.b 17(%a1,%d6.w),%d1
	ble.s .Lside0_promo1done
	cmp.b %d5,%d1
	bcs.s .Lside0_promo1done
	moveq #-103,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	moveq #-120,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
.Lside0_promo1done:
	dbra %d7,.Lside0_enter
	bra.w .mt_wk
.Lside0_general:
	moveq #-15,%d0
	add.b %d3,%d0
	move.w %d0,%d2
	subq.b #2,%d2
.Lside0_generalloop:
	move.b (%a2)+,%d6
	cmp.b #96,%d6
	bcc.s .Lside0_promo
	move.b 15(%a1,%d6.w),%d1
	bne.s .Lside0_general0donepiece
	cmp.b %d0,%d6
	bne.s .Lside0_general0done
	moveq #-113,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	moveq #8,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	bra.s .Lside0_general0done
.Lside0_general0donepiece:
	cmp.b %d5,%d1
	ble.s .Lside0_general0done
	moveq #-113,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	move.b %d6,(%a0)+
.Lside0_general0done:
	move.b 17(%a1,%d6.w),%d1
	bne.s .Lside0_general1donepiece
	cmp.b %d2,%d6
	bne.s .Lside0_general1done
	moveq #-111,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	moveq #8,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	bra.s .Lside0_general1done
.Lside0_general1donepiece:
	cmp.b %d5,%d1
	ble.s .Lside0_general1done
	moveq #-111,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	move.b %d6,(%a0)+
.Lside0_general1done:
	dbra %d7,.Lside0_generalloop
	bra.w .mt_wk
.mt_bp:
	lea	298-64(%a1),%a2
	move.b	307-64(%a1),%d7
	subq.w	#1,%d7
	bmi.w	.mt_bk
.Lside1_enter:
	tst.b %d3
	ble.w .Lside1_fast
.Lside1_general:
	moveq #17,%d0
	add.b %d3,%d0
	move.w %d0,%d2
	subq.b #2,%d2
.Lside1_generalloop:
	move.b (%a2)+,%d6
	cmp.b #32,%d6
	bcs.s .Lside1_promo
	move.b -17(%a1,%d6.w),%d1
	bne.s .Lside1_general0donepiece
	cmp.b %d0,%d6
	bne.s .Lside1_general0done
	moveq #111,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	moveq #8,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	bra.s .Lside1_general0done
.Lside1_general0donepiece:
	cmp.b #7,%d1
	bcc.s .Lside1_general0done
	moveq #111,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	move.b %d6,(%a0)+
.Lside1_general0done:
	move.b -15(%a1,%d6.w),%d1
	bne.s .Lside1_general1donepiece
	cmp.b %d2,%d6
	bne.s .Lside1_general1done
	moveq #113,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	moveq #8,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	bra.s .Lside1_general1done
.Lside1_general1donepiece:
	cmp.b #7,%d1
	bcc.s .Lside1_general1done
	moveq #113,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	move.b %d6,(%a0)+
.Lside1_general1done:
	dbra %d7,.Lside1_generalloop
	bra.w .mt_bk
.Lside1_promo:
	tst.b -16(%a1,%d6.w)
	bne.s .Lside1_promoafter
	moveq #-8,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	moveq #-120,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
.Lside1_promoafter:
	move.b -17(%a1,%d6.w),%d1
	ble.s .Lside1_promo0done
	cmp.b %d5,%d1
	bcc.s .Lside1_promo0done
	moveq #119,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	moveq #-120,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
.Lside1_promo0done:
	move.b -15(%a1,%d6.w),%d1
	beq.s .Lside1_promo1done
	cmp.b #7,%d1
	bcc.s .Lside1_promo1done
	moveq #121,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	moveq #-120,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
.Lside1_promo1done:
	dbra %d7,.Lside1_enter
	bra.w .mt_bk
.Lside1_fast:
	moveq #24,%d2
.Lside1_fastloop:
	move.b (%a2)+,%d6
	cmp.b %d2,%d6
	bcs.s .Lside1_promo
	move.b -17(%a1,%d6.w),%d1
	ble.s .Lside1_fast0done
	cmp.b %d5,%d1
	bcc.s .Lside1_fast0done
	moveq #111,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	move.b %d6,(%a0)+
.Lside1_fast0done:
	move.b -15(%a1,%d6.w),%d1
	dbgt %d7,.Lside1_fastloop	| empty or off board
	ble.s .mt_bk
	cmp.b %d5,%d1
	bcc.s .Lside1_fast1done
	moveq #113,%d1
	add.b %d6,%d1
	move.b %d1,(%a0)+
	move.b %d6,(%a0)+
.Lside1_fast1done:
	dbra %d7,.Lside1_fastloop

| A4 = &sq[from]. Emit the destination byte with the capture flag
| already folded into the delta, then the origin byte, in big-endian order.
| D3 = bit number 3; D5 = 8. A sentinel (0x80) fails either color test.
	.macro T_EMIT r
	add.b	%d6,\r
	move.b	\r,(%a0)+
	move.b	%d6,(%a0)+
	.endm

	.macro T_JUMPS black, king, deltas:vararg
	.irp delta,\deltas
	.if \black
	move.b	\delta(%a4),%d1
	ble.s	9f
	cmp.b	%d5,%d1
	bcc.s	9f
	.else
	btst	%d3,\delta(%a4)
	beq.s	9f
	.endif
	moveq	#(((\delta)&255)-128),%d1
	T_EMIT	%d1
9:
	.endr
	.if \king
	subq.w	#2,%d7
	bpl.w	.mt_np_loop
	.else
	dbra	%d7,.mt_np_loop
	.endif
	rts
	.endm

| Stop at the first occupied square or offboard guard. The seventh
| square can be the empty edge of the board, hence the final BEQ.
	.macro T_RAY black, step
	.irp k,1,2,3,4,5,6
	move.b	(\k*\step)(%a4),%d1
	bne.s	.Lhit\@_\k
	.endr
	move.b	(7*\step)(%a4),%d1
	beq.s	9f
	.irp k,7,6,5,4,3,2,1
.Lhit\@_\k:
	.if \black
	cmp.b	%d5,%d1
	bcc.s	9f
	.else
	and.b	%d5,%d1
	beq.s	9f
	.endif
	moveq	#(((\k*\step)&255)-128),%d2
	.if \k > 1
	bra.s	8f
	.endif
	.endr
8:	T_EMIT	%d2
9:
	.endm

| Most kings have nothing to take. Look at all eight neighbours at once, a row
| per long: with the king on an even address they are the last three bytes, else
| the first three. Bit 3 marks an enemy of White. Adding 7 sets it for the codes
| 1 to 6, White's pieces, and clears it for 0, 9 to 14 and the guard 0x80. The
| king's own byte never counts.
	.macro K_NONE black, none
	btst	#0,%d6
	bne.s	2f
	.irp	n,18,17
	.if	\black
	move.l	#0x07070707,%d3
	move.l	-\n(%a4),%d1
	add.l	%d3,%d1
	move.l	16-\n(%a4),%d2
	add.l	%d3,%d2
	or.l	%d2,%d1
	move.l	32-\n(%a4),%d2
	add.l	%d3,%d2
	or.l	%d2,%d1
	.else
	move.l	-\n(%a4),%d1
	or.l	16-\n(%a4),%d1
	or.l	32-\n(%a4),%d1
	.endif
	.if	\n == 18
	and.l	#0x00080808,%d1
	beq.w	\none
	bra.s	3f
2:
	.else
	and.l	#0x08080800,%d1
	beq.w	\none
	.endif
	.endr
3:
	.endm

	.macro T_RAYS black, deltas:vararg
	.irp delta,\deltas
	T_RAY	\black,\delta
	.endr
	dbra	%d7,.mt_np_loop
	rts
	.endm

| The king is always first. Both pawn loops leave D6.W zero above
| the low byte and D7.W = -1. Process remaining pieces in list order.
.mt_bk:
	lea	272-64(%a1),%a2
	move.b	289-64(%a1),%d7
	ext.w	%d7
	moveq	#0,%d0
	move.b	(%a2)+,%d6
	lea	(%a1,%d6.w),%a4
	K_NONE	1,.mt_none
	T_JUMPS	1,1,-17,-16,-15,-1,1,15,16,17
.mt_wk:
	lea	256-64(%a1),%a2
	move.b	288-64(%a1),%d7
	ext.w	%d7
	moveq	#0,%d0
	moveq	#3,%d3
	move.b	(%a2)+,%d6
	lea	(%a1,%d6.w),%a4
	K_NONE	0,.mt_none
	T_JUMPS	0,1,-17,-16,-15,-1,1,15,16,17
.mt_none:
	subq.w	#2,%d7
	bpl.s	.mt_np_loop
	rts
.mt_np_loop:
	move.b	(%a2)+,%d6
	lea	(%a1,%d6.w),%a4
	move.b	(%a4),%d0
	add.w	%d0,%d0
	move.w	.mt_piece(%pc,%d0.w),%d1
	jmp	.mt_piece(%pc,%d1.w)
.mt_piece:
	.word	0,0,.mt_wn-.mt_piece,.mt_wb-.mt_piece
	.word	.mt_wr-.mt_piece,.mt_wq-.mt_piece,.mt_wq-.mt_piece,0
	.word	0,0,.mt_bn-.mt_piece,.mt_bb-.mt_piece
	.word	.mt_br-.mt_piece,.mt_bq-.mt_piece,.mt_bq-.mt_piece
.mt_wn:
	T_JUMPS	0,0,-33,-31,-18,-14,14,18,31,33
.mt_bn:
	T_JUMPS	1,0,-33,-31,-18,-14,14,18,31,33
.mt_wb:
	T_RAYS	0,-17,-15,15,17
.mt_bb:
	T_RAYS	1,-17,-15,15,17
.mt_wr:
	T_RAYS	0,-16,-1,1,16
.mt_br:
	T_RAYS	1,-16,-1,1,16
.mt_wq:
	T_RAYS	0,-17,-16,-15,-1,1,15,16,17
.mt_bq:
	T_RAYS	1,-17,-16,-15,-1,1,15,16,17
	.size	n1_gen_regs, .-n1_gen_regs


| ============================================================================
| int movegen_tactical_q(const Board *b, HMove *moves, int min_vic_pt)
|   4(%sp)  = const Board *b
|   8(%sp)  = HMove *moves
|   14(%sp) = int16 min_vic_pt
| ============================================================================
	.globl	movegen_tactical_q
	.type	movegen_tactical_q, @function
movegen_tactical_q:
	cmp.w	#1, 14(%sp)		| min_vic_pt <= PT_PAWN?
	ble.w	n1_gen
	movem.l	%d3-%d7/%a2-%a4,-(%sp)
	move.l	36(%sp),%a1
	lea	64(%a1),%a1
	move.l	40(%sp),%a0
	move.w	46(%sp),%d0
	bsr.s	.Lgen_q_regs
	move.l	%a0,%d0
	sub.l	%a3,%d0
	lsr.l	#1,%d0
	movem.l	(%sp)+,%d3-%d7/%a2-%a4
	rts
	.size	movegen_tactical_q, .-movegen_tactical_q

| D0.W = minimum victim, at least a knight. Promotions always come first.
	.globl	n1_gen_q_regs
	.type	n1_gen_q_regs,@function
n1_gen_q_regs:
.Lgen_q_regs:
	movem.l	%a0/%a5,-(%sp)
	move.w	%d0,%d5
	moveq	#0,%d6
	moveq	#0,%d7
	tst.b	436-64(%a1)
	bne.w	.mtq_black

| Generate all queen promotions in pawn list order. Then visit enemy
| non-pawns in list order. The minimum piece code in D5 includes their
| color bit; the two pawn origins precede the non-pawn attackers.
	.macro Q_GEN us, step
	lea	290-64+8*\us(%a1),%a2
	move.b	306-64+\us(%a1),%d7
	subq.w	#1,%d7
	bmi.s	.Lqt\@
	moveq	#(96-64*\us),%d4
.Lqp\@:
	move.b	(%a2)+,%d6
	cmp.b	%d4,%d6
	.if \us
	dbcs	%d7,.Lqp\@
	bcc.s	.Lqt\@
	.else
	dbcc	%d7,.Lqp\@
	bcs.s	.Lqt\@
	.endif
	move.b	%d6,%d2
	or.b	#0x88,%d2
	tst.b	\step(%a1,%d6.w)
	bne.s	1f
	moveq	#(\step+8),%d1
	add.b	%d6,%d1
	move.b	%d1,(%a0)+
	move.b	%d2,(%a0)+
1:
	.irp adj,-1,1
	.if \us
	move.b	(\step+\adj)(%a1,%d6.w),%d1
	ble.s	2f
	cmp.b	#8,%d1
	bcc.s	2f
	.else
	btst	#3,(\step+\adj)(%a1,%d6.w)
	beq.s	2f
	.endif
	moveq	#(((\step+\adj+8)&255)-128),%d1
	add.b	%d6,%d1
	move.b	%d1,(%a0)+
	move.b	%d2,(%a0)+
2:
	.endr
	dbra	%d7,.Lqp\@
.Lqt\@:
	move.b	289-64-\us(%a1),%d7
	ext.w	%d7
	subq.w	#2,%d7			| exclude their king
	bmi.w	.Lqend\@
	move.b	288-64+\us(%a1),%d6
	subq.w	#1,%d6
	lea	273-64-16*\us(%a1),%a4
	lea	DELTA_STEP+128,%a5
	moveq	#0,%d0
	moveq	#0,%d2
	.if \us == 0
	addq.b	#8,%d5
	.endif
.Lqnext\@:
	move.b	(%a4)+,%d0		| D0 = target
	cmp.b	(%a1,%d0.w),%d5
	bhi.w	.Lqadvance\@
	.if \us
	cmp.b	#16,%d0
	bcs.s	.Lqscan\@
	.else
	cmp.b	#112,%d0
	bcc.s	.Lqscan\@
	.endif
	moveq	#(1+8*\us),%d1
	.irp adj,-1,1
	cmp.b	(\adj-(\step))(%a1,%d0.w),%d1
	bne.s	3f
	moveq	#-128,%d4
	add.b	%d0,%d4
	move.b	%d4,(%a0)+
	moveq	#(\adj-(\step)),%d4
	add.b	%d0,%d4
	move.b	%d4,(%a0)+
3:
	.endr
.Lqscan\@:
	lea	256-64+16*\us(%a1),%a2
	move.w	%d6,%d3
	bmi.s	.Lqadvance\@
	lea	DELTA_ATK+128,%a3
	sub.w	%d0,%a3
.Lqfrom\@:
	move.b	(%a2)+,%d2		| D2 = origin
	move.b	(%a3,%d2.w),%d1
	dbne	%d3,.Lqfrom\@		| skip unaligned pairs
	beq.s	.Lqadvance\@
	moveq	#0,%d4
	move.b	(%a1,%d2.w),%d4
	and.b	.Lqbits\@(%pc,%d4.w),%d1
	beq.s	.Lqmore\@
	and.b	#0x38,%d1		| bishop, rook or queen
	beq.s	.Lqemit\@
	move.w	%d0,%d1
	sub.w	%d2,%d1
	move.b	(%a5,%d1.w),%d4
	ext.w	%d4
	move.w	%d2,%d1
4:	add.w	%d4,%d1
	tst.b	(%a1,%d1.w)
	beq.s	4b
	cmp.w	%d0,%d1
	bne.s	.Lqmore\@
.Lqemit\@:
	moveq	#-128,%d1
	add.b	%d0,%d1
	move.b	%d1,(%a0)+
	move.b	%d2,(%a0)+
.Lqmore\@:
	dbra	%d3,.Lqfrom\@
.Lqadvance\@:
	dbra	%d7,.Lqnext\@
.Lqend\@:
	movem.l	(%sp)+,%a3/%a5
	rts
.Lqbits\@:
	.byte 0,0,4,8,16,32,64,0,0,0,4,8,16,32,64,0
	.endm

	Q_GEN	0,16
.mtq_black:
	Q_GEN	1,-16
	.size	n1_gen_q_regs, .-n1_gen_q_regs

| D0=n, D4.W=skip (0 main), A0=moves, A1=sq. Offsets are byte offsets.
| Keeps D0, A0, A5/A6. The first score is always > -32768.
	.globl n1_score
	.type n1_score,@function
n1_score:
	move.w %d0,%d7
	subq.w #1,%d7
	move.w #-32768,%d6
	lea -32768(%a0),%a3
	move.l n1_history,%a4
	lea n1_pair,%a2
.Nt_loop:
	move.w (%a0)+,%d1
	bpl.s .Nt_promo
	cmp.w %d4,%d1
	beq.s .Nt_skip
	moveq #119,%d2
	and.w %d1,%d2
	move.b (%a1,%d2.w),%d2
	lsl.w #4,%d2
	moveq #119,%d3
	and.b -2(%a0),%d3
	add.b (%a1,%d3.w),%d2		| attacker:destination piece
	add.w %d2,%d2
	add.w %d2,%d2
	move.l (%a2,%d2.w),%d2
	add.w %d3,%d3
	add.w .Nt_to(%pc,%d3.w),%d2
	move.w (%a4,%d2.w),%d3
	asr.w #5,%d3
	swap %d2
	add.w %d2,%d3
	tst.b %d1
	bpl.s .Nt_ready
	add.w #1280,%d3
.Nt_ready:
	move.w %d3,(%a3)+
	cmp.w %d6,%d3
	ble.s .Nt_next
	move.w %d3,%d6
	move.l %a0,%d5
.Nt_next:
	dbra %d7,.Nt_loop
.Nt_end:
	sub.w %d0,%a0
	sub.w %d0,%a0
	move.l %d5,%a1
	subq.l #2,%a1
	cmpa.l %a0,%a1
	beq.s .Nt_out
	move.w (%a0),%d1
	move.w (%a1),(%a0)
	move.w %d1,(%a1)
	move.w -32768(%a0),-32768(%a1)
	move.w %d6,-32768(%a0)
.Nt_out:
	rts
.Nt_promo:
	cmp.w %d4,%d1
	beq.s .Nt_skip
	move.w #1280,%d3
	bra.s .Nt_ready
.Nt_skip:
	move.w #-30000,%d3
	bra.s .Nt_ready
	.size n1_score,.-n1_score

| Byte offset of cap_hist[0][SQ64_TBL[to]][0]. Bit 3 of a square is zero.
.Nt_to:
	.set .Nt_sq,0
	.rept 120
	.word ((.Nt_sq>>4)*8+(.Nt_sq&7))*16
	.set .Nt_sq,.Nt_sq+1
	.endr



| ============================================================================
| H112 NNUE: 56 packed pairs per view.
| ============================================================================

| int32_t nnue_eval_m68k(const int32_t *acc_us, const int32_t *acc_th,
|                        const int16_t *lut_bkt, int32_t bias)
| For H112, lut_bkt points between the first two 1024-byte tiles.
| ADDA.W into A3 sign-extends table entries and bounded D7 subtotals.
#include "nnue_readout.inc"
	.globl	nnue_eval_m68k
	.type	nnue_eval_m68k, @function
nnue_eval_m68k:
#if defined(NNUE_BIPOLAR) && NNUE_BIPOLAR
	| Bipolar SCReLU: 128-entry centered RAM-LUT (256 B/row, center at +128 B).
	| ZERO MULS! Direct signed [-126, +126] byte offset into 0(%a1, %dX.w)!
	movem.l	%d2-%d6/%a2-%a3, -(%sp)	| 7 regs = 28 bytes
	move.l	32(%sp), %a0		| a0 = acc_us
	move.l	36(%sp), %a2		| a2 = acc_th
	move.l	40(%sp), %a1		| a1 = lut_bkt
	lea	128(%a1), %a1		| center of row 0 (q = 0)
	move.l	44(%sp), %a3		| a3 = 32-bit running sum = bias

	moveq	#126, %d3
	move.w	#256, %d4
	moveq	#-126, %d5
	move.l	#0x00008000, %d6

	.macro	NE_PAIR
	move.l	(%a0)+, %d0
	move.w	%d0, %d1
	cmp.w	%d3, %d1
	ble.s	.Lb_lhi_\@
	move.w	%d3, %d1
	bra.s	.Lb_ldo_\@
.Lb_lhi_\@:
	cmp.w	%d5, %d1
	bge.s	.Lb_ldo_\@
	move.w	%d5, %d1
.Lb_ldo_\@:
	adda.w	0(%a1, %d1.w), %a3
	adda.w	%d4, %a1
	add.l	%d6, %d0
	swap	%d0
	cmp.w	%d3, %d0
	ble.s	.Lb_hhi_\@
	move.w	%d3, %d0
	bra.s	.Lb_hdo_\@
.Lb_hhi_\@:
	cmp.w	%d5, %d0
	bge.s	.Lb_hdo_\@
	move.w	%d5, %d0
.Lb_hdo_\@:
	adda.w	0(%a1, %d0.w), %a3
	adda.w	%d4, %a1
	.endm

	moveq	#NE_LOOPS, %d2
.ne_loop1:
	NE_PAIR
	NE_PAIR
	NE_PAIR
	NE_PAIR
	dbra	%d2, .ne_loop1

	move.l	%a2, %a0
	moveq	#NE_LOOPS, %d2
.ne_loop2:
	NE_PAIR
	NE_PAIR
	NE_PAIR
	NE_PAIR
	dbra	%d2, .ne_loop2

	move.l	%a3, %d0
	movem.l	(%sp)+, %d2-%d6/%a2-%a3
	rts
#elif defined(NNUE_QA128) && NNUE_QA128
	movem.l %d3-%d7/%a2-%a3/%a6,-(%sp)
	move.l 36(%sp),%a0
	move.l 40(%sp),%a2
	move.l 44(%sp),%a1
	move.l 48(%sp),%a3
	bsr.s .Lread_clean
	movem.l (%sp)+,%d3-%d7/%a2-%a3/%a6
	rts
.Lread_clean:
	move.w #1016,%d6
	moveq #0,%d7
.Lview:
	NN_VIEW read
	move.l %a2,%d0
	move.l %a2,%a0
	sub.l %a2,%a2
	bne.w .Lview
	move.l %a3,%d0
	rts
	NN_MIXED 0
	NN_MIXED 24
#else
	movem.l	%d2-%d4/%a2-%a3, -(%sp)	| 5 regs = 20 bytes
	move.l	24(%sp), %a0		| a0 = acc_us
	move.l	28(%sp), %a2		| a2 = acc_th
	move.l	32(%sp), %a1		| a1 = lut_bkt
	lea	128(%a1), %a1		| row 2k at -128, row 2k+1 at 0
	move.l	36(%sp), %a3		| a3 = 32-bit running sum = bias

	moveq	#126, %d3
	move.w	#256, %d4

	.macro	NE_PAIR
	move.l	(%a0)+, %d0		| bit 31 = 1 iff hi <= 0 (skip hi completely!)
	bmi.s	.Lne_nohi_\@
	tst.w	%d0
	bmi.s	.Lne_hip1_\@
	cmp.w	%d3, %d0
	ble.s	.Lne_lok1_\@
	move.w	%d3, %d0
.Lne_lok1_\@:
	adda.w	-128(%a1, %d0.w), %a3
	swap	%d0
	bra.s	.Lne_hido_\@
.Lne_hip1_\@:
	swap	%d0
	addq.w	#1, %d0
.Lne_hido_\@:
	cmp.w	%d3, %d0
	ble.s	.Lne_hok_\@
	move.w	%d3, %d0
.Lne_hok_\@:
	adda.w	0(%a1, %d0.w), %a3
	bra.s	.Lne_nx_\@
.Lne_nohi_\@:
	tst.w	%d0
	ble.s	.Lne_nx_\@
	cmp.w	%d3, %d0
	ble.s	.Lne_lok2_\@
	move.w	%d3, %d0
.Lne_lok2_\@:
	adda.w	-128(%a1, %d0.w), %a3
.Lne_nx_\@:
	adda.w	%d4, %a1
	.endm

	| Perspective 1: NNUE_H2 SWAR-32 longs (4x unrolled)
	moveq	#NE_LOOPS, %d2
.ne_loop1:
	NE_PAIR
	NE_PAIR
	NE_PAIR
	NE_PAIR
	dbra	%d2, .ne_loop1

	| Perspective 2: NNUE_H2 SWAR-32 longs (4x unrolled)
	move.l	%a2, %a0
	moveq	#NE_LOOPS, %d2
.ne_loop2:
	NE_PAIR
	NE_PAIR
	NE_PAIR
	NE_PAIR
	dbra	%d2, .ne_loop2

	move.l	%a3, %d0
	movem.l	(%sp)+, %d2-%d4/%a2-%a3
	rts
#endif
	.size	nnue_eval_m68k, .-nnue_eval_m68k


| ============================================================================
| C evaluation entries. On a miss save the key, board and cache slot
| with the C nonvolatile registers. A0 is then at 24(sp), A1 at 28(sp).
| The raw network entry always synchronizes the slot and skips the cache.
| ============================================================================
| D0.W = side:phase. The two LUTs are already in board order. Keep
| Black's pointer in A5 when free, otherwise stack it. D6.W = 127 * 8.
	.macro NN_LOAD_HEAD black
	lsl.w #4,%d0
	lea g_nnue_heads,%a0
	movem.l (%a0,%d0.w),%d6/%a0-%a1/%a3
	move.l %a0,\black
	moveq #0,%d7
	.endm

	.globl nnue_eval_board
	.type nnue_eval_board,@function
nnue_eval_board:
	move.l 4(%sp),%a0
	sub.l %a1,%a1		| no cache destination
	movem.l %d1/%d3-%d7/%a0-%a6,-(%sp)
	bra.w .ev_slow
	.size nnue_eval_board,.-nnue_eval_board

| The C ending recognizer has already tried this board.
	.globl eval_position_net
	.type eval_position_net,@function
eval_position_net:
	move.l 4(%sp),%a0
	bra.s .ev_mg
	.size eval_position_net,.-eval_position_net

	.globl	eval_position
	.type	eval_position, @function
.ev_low:				| the recognizers know pawnless endings and KPK only
	move.b	306(%a0), %d0
	add.b	307(%a0), %d0
	beq.s	.ev_eg
	subq.b	#1, %d0
	bne.s	.ev_mg
	cmp.w	#0x0101, 288(%a0)
	bne.s	.ev_mg
	jmp	probe_kpk
.ev_eg:
	jmp	eval_position_pawnless
eval_position:
	move.l	4(%sp), %a0		| a0 = b
	cmp.b	#6, 446(%a0)		| b->phase <= 6? (signed int8_t)
	ble.s	.ev_low
.ev_mg:
	move.l	440(%a0), %d0		| 32-bit big-endian b->hash
	and.l	#0x1FFFF, %d0		| 17-bit index (131,072 entries = 512 KiB Eval Cache!)
	lsl.l	#2, %d0			| * 4 (sizeof(EvalEntry))
	lea	g_eval_tt, %a1
	adda.l	%d0, %a1		| a1 = ee
	move.w	444(%a0), %d1		| b->hash_hi
	or.w	#1, %d1			| k16 = hash_hi | 1
	cmp.w	(%a1), %d1		| ee->key16 == k16?
	bne.s	.ev_miss
	move.w	2(%a1), %d0		| CACHE HIT: return ee->score!
	ext.l	%d0
	rts

.ev_miss:
	movem.l %d1/%d3-%d7/%a0-%a6,-(%sp)
	move.l 450(%a0),%d0
	beq.s .ev_slow
	move.l %d0,%a1
	move.w ACC_DW_OFF(%a1),%d0
	beq.s .ev_clean
	cmp.w #0x0101,%d0
	bne.s .ev_slow
	| As in the core, try the whole chain before falling back to
	| per-view synchronization for king crossings and castling.
	lea 192(%a0),%a5
	bsr.w n1_chain_regs
	bpl.s .ev_score
.ev_slow:
	move.l 24(%sp),%a5
	move.l 450(%a5),%d0
	beq.s 1f
	move.l %d0,%a4
	bsr.w nnue_prepare_regs
	bra.s 2f
1:	lea g_nnue_acc,%a4
	bsr.w .Lrefresh_both
2:	move.l %a5,%a0
	bra.s .ev_heads
.ev_clean:
	move.l %a1,%a4
.ev_heads:
	move.w 436(%a0),%d0	| keep side, replace castling rights with phase
	move.b 446(%a0),%d0
	bpl.s 2f
	tst.l 28(%sp)		| nnue_eval_board clamps a signed phase below zero
	bne.s 2f
	clr.b %d0
2:	NN_LOAD_HEAD -(%sp)
	move.l %a4,%a0
	move.l %a0,%a2
	moveq #0,%d1
	bsr.s .ev_one
	move.l (%sp)+,%a1
	lea -ACC_B0(%a4),%a0
	lea 1(%a0),%a2
	move.w #0x0800,%d1
	bsr.s .ev_one
.ev_score:
	movem.l (%sp)+,%d1/%d3-%d7/%a0-%a6
	asr.l #4,%d0
	tst.b 436(%a0)
	beq.s 1f
	sub.w 448(%a0),%d0
	bra.s 2f
1:	add.w 448(%a0),%d0
2:	move.l %a1,%d2		| only a completed cached evaluation writes the pair
	beq.s 3f
	move.w %d1,(%a1)
	move.w %d0,2(%a1)
3:	ext.l %d0
	rts

| A0 points to the current record. A2 selects the view's flag and
| mirror byte. Only a forward step from a clean predecessor can be
| pending here. Both paths advance A4 and leave the full sum in A3.
.ev_one:
	tst.b ACC_DW_OFF(%a2)
	beq.s .ev_read
	move.b ACC_WXOR_OFF-ACC_SIZE(%a2),%d1
	move.b %d1,ACC_WXOR_OFF(%a2)
	clr.b ACC_DW_OFF(%a2)
	move.w ACC_MVPC_OFF(%a0),%d0
	move.w ACC_MVPR_OFF(%a0),%d2
	move.w ACC_CAPPC_OFF(%a0),%d3
	lea -ACC_SIZE(%a4),%a0
	cmp.w #256,%d3		| high byte is the victim piece
	bcs.w .Lj_view
	lea edge_direct,%a5
	bra.w .LcapView
.ev_read:
	move.l %a4,%a0
	lea ACC_B0(%a4),%a4
	sub.l %a2,%a2		| one clean view only
	bra.w .Lview		| .ev_heads or the first view left D6/D7 ready
	.size	eval_position, .-eval_position

| D1 = perspective mask; look up a signed edge, or take the fallback
| before touching the destination. Castling must be excluded beforehand.
	.macro NN_EDGE move, dir, row, dst, miss
	move.w ACC_MVPC_OFF(\move),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l 32(\dir,%d0.w),\row
	moveq #0,%d0
	move.b ACC_MVTO_OFF(\move),%d0
	eor.b %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (\row,%d0.w),\dst
	jeq \miss
	.endm

| Compare the full mover, origin, victim, destination and king mirrors.
| Only the set index is hashed. Callers exclude promotions, the index
| check excludes en passant. D0 = key, D2 = mirrors, A2 = set.
	.macro NN_CAPTURE_INDEX move, miss
	move.l capture_bank,%d0
	jeq \miss
	move.l %d0,%a2
	move.l ACC_MVPC_OFF(\move),%d0
	move.w ACC_CAPPC_OFF(\move),%d0
	cmp.b ACC_MVTO_OFF(\move),%d0
	jne \miss
	move.l %d0,%d1
	swap %d1
	lsl.w #4,%d1
	eor.w %d0,%d1
	mulu.w #20251,%d1
	swap %d1
	and.w #0x3f0,%d1	| bits 20..25 select a set of 16-byte tags
	add.w %d1,%a2
	move.w ACC_WXOR_OFF(%a0),%d2
	.endm

| Probe only. Neither a miss nor an intermediate replay ages a tag.
	.macro NN_CAPTURE_HIT move, miss
	NN_CAPTURE_INDEX \move,\miss
	cmp.l (%a2),%d0
	beq.s 1f
	cmp.l 1024(%a2),%d0
	beq.s 2f
	cmp.l 2048(%a2),%d0
	jne \miss
	lea 1024(%a2),%a2
2:	lea 1024(%a2),%a2
1:	cmp.w 4(%a2),%d2
	jne \miss
	tst.w 6(%a2)
	jeq \miss
	.endm

| Start at three lives; a final hit adds two up to seven or eight.
	.macro NN_CREDIT lives
	cmp.w #7,\lives
	bcc.s 1f
	addq.w #2,6(%a2)
1:
	.endm

	.macro NN_HEAD black
	move.l %a1,%a4
	move.w 436-192(%a5),%d0
	move.b 446-192(%a5),%d0
	NN_LOAD_HEAD \black
	lea -ACC_SIZE(%a4),%a0
	.endm

| A1 = current accumulator with both dirty bytes 1, A5 = board + 192.
| The core may not have made the last move itself. Validate the entire
| chain before writing a slot. N set: fall back without any changes.
| N clear: D0.L is the unshifted sum, including the output bias.
	.globl n1_chain_regs
	.type n1_chain_regs, @function
n1_chain_regs:
	lea g_nnue_acc,%a2
	move.b ACC_MVPC_OFF(%a1),%d0
	cmp.b ACC_MVPR_OFF(%a1),%d0
	bne.s .Lchain_promo
	move.l %a1,%a0
.Lchain_back:
	cmpa.l %a2,%a0
	bls.s .Lchain_fail
	tst.b ACC_RKPC_OFF(%a0)
	bne.s .Lchain_fail
	lea -ACC_SIZE(%a0),%a0
	move.w ACC_DW_OFF(%a0),%d0
	beq.s .Lchain_found
	cmp.w #0x0101,%d0
	beq.s .Lchain_back
.Lchain_fail:
	moveq #-1,%d1
	rts
| A promotion right after a clean vector. It has no signed edge and no
| place in the capture bank.
.Lchain_promo:
	cmpa.l %a2,%a1
	bls.s .Lchain_fail
	tst.w ACC_DW_OFF-ACC_SIZE(%a1)
	bne.s .Lchain_fail
	tst.b ACC_CAPPC_OFF(%a1)
	beq.w .Lchain_last
	bsr.s .Lchain_pcap
	moveq #0,%d1
	rts
.Lchain_pcap:
	NN_HEAD %a5
	bra.w .LcapBoth
.Lchain_found:
	lea ACC_SIZE(%a0),%a3
	cmpa.l %a1,%a3
	beq.s .Lchain_last
	movem.l %a1/%a5,-(%sp)
.Lchain_apply:
	tst.b ACC_CAPPC_OFF(%a3)
	bne.s .Lchain_store
	lea ACC_SIZE(%a3),%a2
	cmpa.l (%sp),%a2
	bne.s .Lchain_two
	tst.b ACC_CAPPC_OFF(%a2)
	beq.s .Lchain_store
	| The next move captures the piece just placed, including EP.
	move.w ACC_MVPR_OFF(%a3),%d0
	cmp.w ACC_CAPPC_OFF(%a2),%d0
	bne.w .Lchain_try
	movem.l (%sp)+,%a1/%a5
	bsr.w .Lchain_capture
	moveq #0,%d1
	rts
.Lchain_store:
	bsr.w .Lapply_regs
.Lchain_next:
	move.l %a3,%a0
	lea ACC_SIZE(%a0),%a3
	cmpa.l (%sp),%a3
	bne.s .Lchain_apply
	movem.l (%sp)+,%a1/%a5
.Lchain_last:
	moveq #1,%d5		| materialize the last vector of a chain
	bsr.w .Lj_regs
	moveq #0,%d1
	rts
.Lchain_two:
	| At least three pending moves: combine two quiet steps before
	| the final update/readout. An absent edge needs the usual replay.
	tst.b ACC_CAPPC_OFF(%a2)
	bne.s .Lchain_store
	lea edge_direct,%a5
	moveq #0,%d1
	move.b ACC_WXOR_OFF(%a0),%d1
	NN_EDGE %a3,%a5,%a1,%d2,.Lchain_store
	NN_EDGE %a2,%a5,%a1,%d3,.Lchain_store
	move.w #0x0800,%d1
	move.b ACC_BXOR_OFF(%a0),%d1
	NN_EDGE %a3,%a5,%a1,%d4,.Lchain_store
	NN_EDGE %a2,%a5,%a1,%d5,.Lchain_store
	| The clean predecessor supplies both mirror bytes and two zero
	| dirty flags. Both children have the same mirrors.
	move.l ACC_WXOR_OFF(%a0),%d0
	move.l %d0,ACC_WXOR_OFF(%a3)
	move.l %a2,%a3
	move.l %d0,ACC_WXOR_OFF(%a3)
	move.l %d4,%a4
	move.l %d5,%a5
	bsr.w .Ltwo_apply
	lea ACC_B0(%a3),%a3
	move.l %a4,%d2
	move.l %a5,%d3
	bsr.w .Ltwo_apply
	lea -ACC_B0(%a3),%a3
	bra.w .Lchain_next

| A quiet move followed by a capture elsewhere. A live capture row
| and two signed edges let us go straight from grandparent to child.
| On any miss, replay the parent and run the usual final lookup once.
.Lchain_try:
	move.l %a2,%a1
	NN_CAPTURE_HIT %a1,.Lchain_store
	lea edge_direct,%a5
	moveq #0,%d1
	move.b ACC_WXOR_OFF(%a0),%d1
	NN_EDGE %a3,%a5,%a1,%d4,.Lchain_store
	move.w #0x0800,%d1
	move.b ACC_BXOR_OFF(%a0),%d1
	NN_EDGE %a3,%a5,%a1,%d5,.Lchain_store
	NN_CREDIT 6(%a2)
	move.l 8(%a2),%a2
	movem.l (%sp)+,%a1/%a5
	bsr.s .Lchain_fold
	moveq #0,%d1
	rts
.Lchain_fold:
	NN_HEAD -(%sp)
	lea -ACC_SIZE(%a0),%a0
	move.w %d2,ACC_WXOR_OFF(%a4)
	move.w %d7,ACC_DW_OFF(%a4)	| zero from NN_HEAD
	move.l %d5,%a5		| second signed edge, preserved across view one
	bsr.s .Lfold_view
	move.l (%sp)+,%a1
	move.l %a5,%d4
.Lfold_view:
	| A2 advances between views. Leave the entire parent replayable.
	tst.l %d4
	bmi.s 1f
	move.l %d4,%a6
	bra.w .Lj_oldrows
1:	neg.l %d4
	move.l %d4,%a6
	bra.w .Lminus_both
	.size n1_chain_regs,.-n1_chain_regs

	.globl	n1_sync
	.type	n1_sync, @function
n1_sync:
	movem.l %d3-%d7/%a2-%a6,-(%sp)
	move.l 44(%sp),%a5
	lea 192(%a5),%a5
	move.l 48(%sp),%a1
	moveq #1,%d5		| the C entry always stores
	bsr.s .Lj_regs
	movem.l (%sp)+,%d3-%d7/%a2-%a6
	rts
	.size n1_sync,.-n1_sync

| a1 = current accumulator, a5 = board + 192. Both parent views are
| clean: copy the mirrors and zero dirty flags together. Returns the
| unshifted sum in d0.l; the caller saves live registers, including a6.
	.globl n1_sync_regs
	.type n1_sync_regs, @function
n1_sync_regs:
	| D5.W = 0 defers quiet moves. Later quiescence captures pass
	| 256 + (parent alpha - parent stand); 1, 255 and negatives store.
	| This hint never affects the readout or evaluation cache write.
	tst.w %d5
	beq.w .Lq_regs
.Lj_regs:
	NN_HEAD %a5
	tst.b ACC_CAPPC_OFF(%a4)
	bne.w .Lcap_cache
	move.l ACC_WXOR_OFF(%a0),ACC_WXOR_OFF(%a4)
	moveq #0,%d1
	move.b ACC_WXOR_OFF(%a4),%d1
	move.w ACC_MVPC_OFF(%a4),%d0
	move.w ACC_MVPR_OFF(%a4),%d2
	bsr.w .Lj_view
	move.l %a5,%a1
	move.w #0x0800,%d1
	move.b (ACC_BXOR_OFF-ACC_B0)(%a4),%d1
	move.w (ACC_MVPC_OFF-ACC_B0)(%a4),%d0
	move.w (ACC_MVPR_OFF-ACC_B0)(%a4),%d2
.Lj_view:
	| A6 is free until the lookup selects a row. Reloading the directory
	| for Black costs less than stacking and reloading its LUT pointer.
	lea edge_direct,%a6
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l 32(%a6,%d0.w),%a2
	moveq #0,%d4
	move.b %d2,%d4
	eor.b %d1,%d4
	add.w %d4,%d4
	add.w %d4,%d4
	move.l (%a2,%d4.w),%d4
	| A positive edge is the common case. MOVE sets N/Z and clears V,
	| so BGT selects it without testing separately for a missing edge.
	bgt.w .Lj_view_add
	beq.w .Lj_view_direct
	neg.l %d4
	move.l %d4,%a2
.Lj_minus_row:
	NN_VIEW minus
	move.l %a3,%d0
	rts
.Lj_view_add:
	move.l %d4,%a2
	NN_VIEW plus
	move.l %a3,%d0
	rts
.Lj_view_direct:
	move.l (%a6,%d0.w),%a2
	eor.w %d1,%d2
	add.w %d2,%d2
	add.w %d2,%d2
	move.l (%a6,%d2.w),%a6
.Lj_oldrows:
	move.l %a5,-(%sp)
	NN_VIEW subadd,1,%a5
	move.l (%sp)+,%a5
	move.l %a3,%d0
	rts
	.macro NN_CAPTURE victim
	moveq #0,%d1
	move.b ACC_WXOR_OFF(%a4),%d1
	move.w ACC_MVPC_OFF(%a4),%d0
	move.w ACC_MVPR_OFF(%a4),%d2
	move.w \victim(%a4),%d3
	bsr.w .LcapView
	move.l (%sp)+,%a1
	move.w #0x0800,%d1
	move.b (ACC_BXOR_OFF-ACC_B0)(%a4),%d1
	move.w (ACC_MVPC_OFF-ACC_B0)(%a4),%d0
	move.w (ACC_MVPR_OFF-ACC_B0)(%a4),%d2
	move.w (\victim-ACC_B0)(%a4),%d3
	.endm
| The two destination terms cancel. Read the grandparent, subtract
| the victim on its original square, and leave the parent replayable.
.Lchain_capture:
	NN_HEAD -(%sp)
	lea -ACC_SIZE(%a0),%a0
	move.l ACC_WXOR_OFF(%a0),ACC_WXOR_OFF(%a4)
	lea edge_direct,%a5
	NN_CAPTURE (ACC_MVPC_OFF-ACC_SIZE)
	bra.w .LcapView

	| Keep both rejection branches short. Only a missing bank or
	| en passant pays for the long jump to the uncached path.
.Lcap_bypass:
	bra.w .LcapBoth
.Lcap_cache:
	NN_CAPTURE_INDEX %a4,.Lcap_bypass
	cmp.l (%a2),%d0
	beq.s .Lcap_found
	cmp.l 1024(%a2),%d0
	beq.s .Lcap_second
	cmp.l 2048(%a2),%d0
	beq.s .Lcap_third
	| Age the least frequently used row on a conflict. A change of
	| mirrors for an existing move competes with that move directly.
	move.w 6(%a2),%d3
	lea 2048(%a2),%a6
	cmp.w 1030(%a2),%d3
	bls.s 1f
	lea 1024(%a2),%a2
	move.w 6(%a2),%d3
1:	cmp.w 6(%a6),%d3
	bls.s .Lcap_other
	move.l %a6,%a2
.Lcap_other:
	subq.w #1,6(%a2)
	bgt.w .LcapBoth
	move.l %d0,(%a2)
	move.w %d2,4(%a2)
	clr.w 6(%a2)
	bra.w .LcapBoth
.Lcap_third:
	lea 1024(%a2),%a2
.Lcap_second:
	lea 1024(%a2),%a2
.Lcap_found:
	cmp.w 4(%a2),%d2
	bne.s .Lcap_other
	move.w 6(%a2),%d1
	beq.s .Lcap_build
	NN_CREDIT %d1
	| Predict a cutoff when -stand(parent) - value(victim) >= beta.
	cmp.w 12(%a2),%d5
	move.l 8(%a2),%a2	| MOVEA keeps the flags
	bge.s .Lcap_lazy
.Lcap_store:
	move.w %d2,ACC_WXOR_OFF(%a4)
	move.w %d7,ACC_DW_OFF(%a4)	| zero from NN_HEAD or .Lcap_build
	| A2 advances from the white delta straight into the black one.
	bsr.w .Lj_minus_row
	move.l %a5,%a1
	bra.w .Lj_minus_row
.Lcap_lazy:
	| Leave the entire dirty record intact for a possible replay.
	bsr.w .Lq_minus_row
	move.l %a5,%a1
	bra.w .Lq_minus_row
.Lcap_build:
	| Cache the threshold once per row, using the white material values.
	lea MAT_SKIP_PC,%a6
	move.b ACC_CAPPC_OFF(%a4),%d1
	and.w #7,%d1
	add.w %d1,%d1
	move.w (%a6,%d1.w),%d1
	add.w #256,%d1
	move.w %d1,12(%a2)
	move.w #3,6(%a2)
	movem.l %a0-%a1/%a3/%a5,-(%sp)
	move.l 8(%a2),%a3
	lea edge_direct,%a5
	moveq #0,%d1
	move.b ACC_WXOR_OFF(%a0),%d1
	bsr.w .Lcap_delta
	lea ACC_B0(%a3),%a3
	move.w #0x0800,%d1
	move.b (ACC_BXOR_OFF-ACC_SIZE)(%a4),%d1
	bsr.w .Lcap_delta
	lea -ACC_B0(%a3),%a2
	movem.l (%sp)+,%a0-%a1/%a3/%a5
	move.w #1016,%d6		| .Lcap_delta used all eight data registers
	moveq #0,%d7
	move.w ACC_WXOR_OFF(%a0),%d2
	bra.s .Lcap_store
.LcapBoth:
	move.l %a5,-(%sp)		| uncached captures need A5 for the directory
	move.l ACC_WXOR_OFF(%a0),ACC_WXOR_OFF(%a4)
	lea edge_direct,%a5
	NN_CAPTURE ACC_CAPPC_OFF
.LcapView:
	eor.w %d1,%d3
	add.w %d3,%d3
	add.w %d3,%d3
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	eor.w %d1,%d2
	move.l 32(%a5,%d0.w),%a2
	moveq #0,%d4
	move.b %d2,%d4
	add.w %d4,%d4
	add.w %d4,%d4
	move.l (%a2,%d4.w),%d4
	bgt.s .LcapPos
	bmi.s .LcapNeg
	| No edge. Fetch all three rows, including the victim in A5.
	move.l (%a5,%d0.w),%a2
	add.w %d2,%d2
	add.w %d2,%d2
	move.l (%a5,%d2.w),%a6
	move.l (%a5,%d3.w),%a5
	bra.w .LcapMiss
.LcapPos:
	move.l (%a5,%d3.w),%a2
	move.l %d4,%a6
	bra.w .Lj_oldrows
.LcapNeg:
	move.l (%a5,%d3.w),%a6
	neg.l %d4
	move.l %d4,%a2
.Lminus_both:
	move.l %a5,-(%sp)
	NN_VIEW subsub,1,%a5
	move.l (%sp)+,%a5
	move.l %a3,%d0
	rts
.LcapMiss:
	NN_VIEW miss,1,#-1024
	lea edge_direct,%a5
	move.l %a3,%d0
	rts
| Quiescence uses few of the accumulators it evaluates after quiet moves.
| Leave both dirty flags and the move record intact so a later reader can
| replay it normally. All three short exits use the normal store path.
.Lq_store:
	bra.w .Lj_regs
.Lq_regs:
	tst.b ACC_CAPPC_OFF(%a1)
	bne.s .Lq_store
	lea edge_direct,%a3
	moveq #0,%d1
	move.b ACC_WXOR_OFF-ACC_SIZE(%a1),%d1
	NN_EDGE %a1,%a3,%a0,%d0,.Lq_store
	move.l %d0,%a2
	move.w #0x0800,%d1
	move.b ACC_BXOR_OFF-ACC_SIZE(%a1),%d1
	NN_EDGE %a1,%a3,%a0,%d0,.Lq_store
	move.l %d0,%a6
	NN_HEAD %a5
	bsr.s .Lq_view
	move.l %a5,%a1
	move.l %a6,%a2
.Lq_view:
	move.l %a2,%d4
	bmi.w .Lq_sub
	NN_VIEW plus,0,%a4
	move.l %a3,%d0
	rts
.Lq_sub:
	neg.l %d4
	move.l %d4,%a2
.Lq_minus_row:
	NN_VIEW minus,0,%a4
	move.l %a3,%d0
	rts

	.size n1_sync_regs,.-n1_sync_regs

#include "nnue_load.inc"

| ============================================================================
| A4 = current slot, A5 = board. Per perspective, walk back until
| a clean predecessor or a king crossing. Keep the final non-castling
| step for .ev_one. A king crossing in the other view is irrelevant.
	.type nnue_prepare_regs,@function
nnue_prepare_regs:
	moveq #0,%d3
	bsr.s .Lprepare_one
	moveq #1,%d3
.Lprepare_one:
	move.l %a4,%a2
	lea ACC_DW_OFF(%a2),%a1
	add.w %d3,%a1
	tst.b (%a1)
	beq.s .Lprepared
	lea g_nnue_acc,%a0
	moveq #1,%d0
.Lseek:
	cmp.b (%a1),%d0
	bne.s .Lrebuild
	cmpa.l %a0,%a2
	bls.s .Lrebuild
	lea -ACC_SIZE(%a2),%a2
	lea -ACC_SIZE(%a1),%a1
	tst.b (%a1)
	bne.s .Lseek
.Lforward:
	lea ACC_SIZE(%a2),%a2
	cmpa.l %a4,%a2
	blo.s 1f
	tst.b ACC_RKPC_OFF(%a4)
	beq.s .Lprepared
1:	move.l %a2,%a6
	moveq #0,%d5
	bsr.w n1_step_regs
	cmpa.l %a4,%a2
	blo.s .Lforward
.Lprepared:
	rts
.Lrebuild:
	bsr.s .Lrefresh_one
	cmpa.l %a2,%a4
	beq.s .Lprepared
	move.l %a4,%a6
.Lbackfill:
	moveq #1,%d5
	bsr.w n1_step_regs
	lea -ACC_SIZE(%a6),%a6
	cmpa.l %a2,%a6
	bhi.s .Lbackfill
	rts
	.size nnue_prepare_regs,.-nnue_prepare_regs

| Unconditional refresh for the root, including the null-accumulator case.
	.globl nnue_refresh_slot
	.type nnue_refresh_slot,@function
nnue_refresh_slot:
	movem.l %d3-%d7/%a2-%a6,-(%sp)
	movem.l 44(%sp),%a4/%a5
	exg %a4,%a5
	bsr.s .Lrefresh_both
	movem.l (%sp)+,%d3-%d7/%a2-%a6
	rts
	.size nnue_refresh_slot,.-nnue_refresh_slot
	.type nnue_refresh_regs,@function
nnue_refresh_regs:
.Lrefresh_both:
	moveq #0,%d3
	bsr.s .Lrefresh_one
	moveq #1,%d3
.Lrefresh_one:
	movem.l %d3/%a2/%a4-%a5,-(%sp)
	lea 64(%a5),%a0
	lea saved_view,%a2
	move.l %a4,%a3
	moveq #0,%d6
	tst.b %d3
	beq.s 1f
	lea ACC_B0(%a3),%a3
	lea 576(%a2),%a2		| skip both White mirrors
	addq.l #1,%a4
	move.w #0x0870,%d6	| flip colors and ranks
	btst #2,272(%a5)
	bra.s 2f
1:	btst #2,256(%a5)
2:	beq.s 3f
	lea 288(%a2),%a2		| king on files e-h: flip files too
	addq.w #7,%d6
3:	move.b %d6,ACC_WXOR_OFF(%a4)
	clr.b ACC_DW_OFF(%a4)

| Compare the whole board, four squares at a time. A2 walks the saved 64
| bytes, then lands on its packed sum. The input uses the board's 0x88
| stride. Keep removals before A5 and additions after it, with space for
| one of each per square even when two unrelated positions are compared.
| ============================================================================
	lsl.w	#2,%d6			| color and square XOR, scaled for pointers
	lea	-512(%sp),%sp
	lea	256(%sp),%a5
	move.l	%a5,%a1
	move.l	%a5,%a6
	lea	edge_direct,%a4
	.irp rank,0,16,32,48,64,80,96,112
	.irp file,0,4
	cmpm.l	(%a0)+,(%a2)+
	beq.s	1f
	move.w	#((\rank+\file)*4),%d2
	eor.w	%d6,%d2
	bsr.w	.Lrefresh_diff
1:
	.endr
	addq.l	#8,%a0
	.endr
	move.l	%a1,%a4

	.macro	NR_ROWS op, limit
	cmpa.l	\limit,%a0
	beq.s	.Lnr_done\@
.Lnr_row\@:
	move.l	(%a0),%a1
	.irp r,%d0,%d1,%d2,%d3,%d4,%d5,%d6,%d7
	\op\().l (%a1)+,\r
	.endr
	move.l	%a1,(%a0)+
	cmpa.l	\limit,%a0
	bne.s	.Lnr_row\@
.Lnr_done\@:
	.endm
	.irp offset,0,32,64,96,128,160,192
	movem.l	(%a2)+,%d0-%d7
	move.l	%a4,%a0
	NR_ROWS	sub,%a5
	NR_ROWS	add,%a6
	movem.l	%d0-%d7,-32(%a2)
	movem.l	%d0-%d7,\offset(%a3)
	.endr
	lea	512(%sp),%sp
	movem.l	(%sp)+,%d3/%a2/%a4-%a5
	rts

| D2 starts at the first transformed square of the group. Flip its
| file bits in Gray-code order 0,1,3,2, independent of the king mirror.
.Lrefresh_diff:
	.irp pos,0,1,3,2
	.if \pos == 3
	eor.w	#8,%d2
	.elseif \pos
	eor.w	#4,%d2
	.endif
	moveq	#0,%d0
	move.b	(\pos-4)(%a2),%d0
	moveq	#0,%d1
	move.b	(\pos-4)(%a0),%d1
	cmp.b	%d0,%d1
	beq.s	3f
	move.b	%d1,(\pos-4)(%a2)
	tst.b	%d0
	beq.s	2f
	ror.w	#6,%d0			| piece code << 10
	eor.w	%d2,%d0
	move.l	(%a4,%d0.w),-(%a1)
2:	tst.b	%d1
	beq.s	3f
	ror.w	#6,%d1
	eor.w	%d2,%d1
	move.l	(%a4,%d1.w),(%a6)+
3:
	.endr
	rts
	.size nnue_refresh_regs,.-nnue_refresh_regs

| ============================================================================
| HMove pick_best_move_m68k(HMove *moves, int16_t *scores, int n, int start)
| 3-instruction selection scan preserving strict > tie-breaking (100% bit-exact with C!).
| ============================================================================
	.globl	pick_best_move_m68k
	.type	pick_best_move_m68k, @function
pick_best_move_m68k:
	movem.l	%d2/%a2-%a3, -(%sp)	| 3 regs = 12 bytes
	move.l	16(%sp), %a2		| a2 = moves
	move.l	20(%sp), %a1		| a1 = scores
	move.w	26(%sp), %d2		| d2.w = n
	move.w	30(%sp), %d1		| d1.w = start
	sub.w	%d1, %d2		| n - start
	add.w	%d1, %d1		| start * 2
	adda.w	%d1, %a1		| &scores[start]
	adda.w	%d1, %a2		| &moves[start]
	subq.w	#2, %d2			| dbra count = (n - start - 1) - 1
	bmi.s	.pbm_ret
	move.w	(%a1), %d0		| best_s = scores[start]
	move.l	%a1, %a3		| best_ptr = &scores[start]
	lea	2(%a1), %a0		| scan = &scores[start + 1]
.pbm_loop:
	cmp.w	(%a0)+, %d0		| best_s - scores[i]
	dblt	%d2, .pbm_loop
	bge.s	.pbm_done
	move.w	-2(%a0), %d0
	lea	-2(%a0), %a3
	dbra	%d2, .pbm_loop
.pbm_done:
	cmpa.l	%a1, %a3
	beq.s	.pbm_ret
	move.w	(%a1), (%a3)
	move.w	%d0, (%a1)
	suba.l	%a1, %a3
	move.l	%a3, %d1
	move.w	(%a2), %d2
	moveq	#0, %d0
	move.w	(%a2, %d1.w), %d0
	move.w	%d0, (%a2)
	move.w	%d2, (%a2, %d1.w)
	movem.l	(%sp)+, %d2/%a2-%a3
	rts
.pbm_ret:
	moveq	#0, %d0
	move.w	(%a2), %d0
	movem.l	(%sp)+, %d2/%a2-%a3
	rts
	.size	pick_best_move_m68k, .-pick_best_move_m68k


| ============================================================================
| void nnue_apply_both_m68k(const NnueAcc *prev, NnueAcc *cur)
| Both perspectives advance from a clean predecessor, no castling.
|   4(%sp) = prev, 8(%sp) = cur
| ============================================================================
	.globl	nnue_apply_both_m68k
	.type	nnue_apply_both_m68k, @function
nnue_apply_both_m68k:
	movem.l %d3-%d7/%a2-%a6,-(%sp)
	move.l 44(%sp),%a0
	move.l 48(%sp),%a3
	bsr.s .Lapply_regs
	movem.l (%sp)+,%d3-%d7/%a2-%a6
	rts

| Use the same 7 x 8 packed pairs for one signed edge, a capture,
| or a missing edge (two explicit rows, plus an optional capture).
	.macro NN_APPLY base, op, src, op2, src2, op3, src3, parent=0
	.irp k,0,32,64,96,128,160,192
	movem.l (%a0)+,%d0-%d7
	.irp r,%d0,%d1,%d2,%d3,%d4,%d5,%d6,%d7
	\op\().l (\src)+,\r
	.endr
	.if \parent
	movem.l %d0-%d7,(\base+\k-ACC_SIZE)(%a3)
	.endif
	.ifnb \op2
	.irp r,%d0,%d1,%d2,%d3,%d4,%d5,%d6,%d7
	\op2\().l (\src2)+,\r
	.endr
	.endif
	.ifnb \op3
	.irp r,%d0,%d1,%d2,%d3,%d4,%d5,%d6,%d7
	\op3\().l (\src3)+,\r
	.endr
	.endif
	movem.l %d0-%d7,(\base+\k)(%a3)
	.endr
	.endm

	.macro NN_EDGES
	moveq #0,%d1
	move.b ACC_WXOR_OFF(%a3),%d1
	NN_EDGE %a3,%a5,%a1,%d0,.edge_direct
	move.l %d0,%a1
	move.w #0x0800,%d1
	move.b ACC_BXOR_OFF(%a3),%d1
	NN_EDGE %a3,%a5,%a2,%d0,.edge_direct
	move.l %d0,%a2
	.endm

| A0 = clean predecessor, A3 = destination (preserved).
.Lapply_regs:
	lea edge_direct,%a5
	move.l ACC_WXOR_OFF(%a0),ACC_WXOR_OFF(%a3)
	tst.b ACC_CAPPC_OFF(%a3)
	bne.w .Lapply_capture
	NN_EDGES
	move.l %a1,%d0
	bmi.w .edge00_neg
	NN_APPLY 0,add,%a1
	bra.w .edge00_next
.edge00_neg:
	neg.l %d0
	move.l %d0,%a1
.Lapply_negative:
	NN_APPLY 0,sub,%a1
.edge00_next:
	move.l %a2,%d0
	bmi.w .edge01_neg
	NN_APPLY 224,add,%a2
	bra.w .edge01_next
.edge01_neg:
	neg.l %d0
	move.l %d0,%a2
	NN_APPLY 224,sub,%a2
.edge01_next:
	rts
| Reuse a capture delta on replay, without ageing or filling the cache.
| Unlike the final readout, an intermediate move may be a promotion.
.Lapply_capture:
	move.b ACC_MVPC_OFF(%a3),%d0
	cmp.b ACC_MVPR_OFF(%a3),%d0
	bne.s .Lapply_normal
	NN_CAPTURE_HIT %a3,.Lapply_normal
	move.l 8(%a2),%a1
	move.l #-ACC_B0,%d0
	sub.l %a1,%d0
	move.l %d0,%a2		| negative pointer to the second view
	bra.w .Lapply_negative
.Lapply_normal:
	NN_EDGES
	move.w ACC_CAPPC_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a6
	moveq #0,%d1
	move.b ACC_WXOR_OFF(%a3),%d1
	move.w ACC_CAPPC_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a4
	move.l %a1,%d0
	bmi.w .edge10_neg
	NN_APPLY 0,add,%a1,sub,%a4
	bra.w .edge10_next
.edge10_neg:
	neg.l %d0
	move.l %d0,%a1
	NN_APPLY 0,sub,%a1,sub,%a4
.edge10_next:
	move.l %a2,%d0
	bmi.w .edge11_neg
	NN_APPLY 224,add,%a2,sub,%a6
	bra.w .edge11_next
.edge11_neg:
	neg.l %d0
	move.l %d0,%a2
	NN_APPLY 224,sub,%a2,sub,%a6
.edge11_next:
	rts
.edge_direct:
	tst.b ACC_CAPPC_OFF(%a3)
	bne.w .direct_capture
	moveq #0,%d1
	move.b ACC_WXOR_OFF(%a3),%d1
	move.w ACC_MVPC_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a1
	move.w ACC_MVPR_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a2
	NN_APPLY 0,sub,%a1,add,%a2
	move.w #0x0800,%d1
	move.b ACC_BXOR_OFF(%a3),%d1
	move.w ACC_MVPC_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a1
	move.w ACC_MVPR_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a2
	NN_APPLY 224,sub,%a1,add,%a2
	rts
.direct_capture:
	moveq #0,%d1
	move.b ACC_WXOR_OFF(%a3),%d1
	move.w ACC_MVPC_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a1
	move.w ACC_MVPR_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a2
	move.w ACC_CAPPC_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a4
	NN_APPLY 0,sub,%a1,add,%a2,sub,%a4
	move.w #0x0800,%d1
	move.b ACC_BXOR_OFF(%a3),%d1
	move.w ACC_MVPC_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a1
	move.w ACC_MVPR_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a2
	move.w ACC_CAPPC_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a4
	NN_APPLY 224,sub,%a1,add,%a2,sub,%a4
	rts
| For each batch, store the first result but keep it in D0-D7 for
| the next step. On undo the intermediate vector is ready to use.
| A0 = source, A3 = second destination, D2/D3 = signed edges.
| Preserves A3-A6; advances A0 by one view.
.Ltwo_apply:
	tst.l %d2
	bpl.s 1f
	neg.l %d2
	move.l %d2,%a1
	tst.l %d3
	bmi.s 2f
	move.l %d3,%a2
	bra.s 3f
2:	neg.l %d3
	move.l %d3,%a2
	bra.w 4f
1:	move.l %d2,%a1
	tst.l %d3
	bpl.w 5f
	neg.l %d3
	move.l %d3,%a2
	bra.w 6f
3:	NN_APPLY 0,sub,%a1,add,%a2,parent=1
	rts
4:	NN_APPLY 0,sub,%a1,sub,%a2,parent=1
	rts
5:	move.l %d3,%a2
	NN_APPLY 0,add,%a1,add,%a2,parent=1
	rts
6:	NN_APPLY 0,add,%a1,sub,%a2,parent=1
	rts

| A3 = output, A4 = move, A5 = directory, D1 = perspective mask.
| Store from - to + victim. Use explicit rows so long captures benefit too.
.Lcap_delta:
	.macro CAP_ROW field, dst
	move.w \field(%a4),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),\dst
	.endm
	CAP_ROW ACC_MVPC_OFF,%a0
	CAP_ROW ACC_MVPR_OFF,%a1
	CAP_ROW ACC_CAPPC_OFF,%a2
	NN_APPLY 0,sub,%a1,add,%a2
	rts
	.size	nnue_apply_both_m68k, .-nnue_apply_both_m68k


| ============================================================================
| D3 = view, D5 = reverse, A6 = move. Preserve D3/A2/A4-A6.
| Update just one view, forward or backward, without a readout.
	.globl n1_step_regs
	.type n1_step_regs,@function
n1_step_regs:
	movem.l %d3/%a2/%a4-%a5,-(%sp)
	lea -ACC_SIZE(%a6),%a0
	move.l %a6,%a3
	tst.w %d5
	beq.s 1f
	exg %a0,%a3
1:	moveq #0,%d1
	tst.w %d3
	bne.s .Lstep_black
	move.b ACC_WXOR_OFF(%a0),%d1
	move.b %d1,ACC_WXOR_OFF(%a3)
	clr.b ACC_DW_OFF(%a3)
	bra.s .Lstep_move
.Lstep_black:
	move.w #0x0800,%d1
	move.b ACC_BXOR_OFF(%a0),%d1
	move.b %d1,ACC_BXOR_OFF(%a3)
	clr.b ACC_DW_OFF+1(%a3)
	lea ACC_B0(%a0),%a0
	lea ACC_B0(%a3),%a3
.Lstep_move:
	lea edge_direct,%a5
	tst.b ACC_RKPC_OFF(%a6)
	bne.w .Lstep_castle
	move.w ACC_MVPC_OFF(%a6),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	moveq #0,%d2
	move.b ACC_MVTO_OFF(%a6),%d2
	eor.b %d1,%d2
	add.w %d2,%d2
	add.w %d2,%d2
	move.l 32(%a5,%d0.w),%a1
	move.l (%a1,%d2.w),%d3
	beq.w .Lstep_direct
	tst.w %d5
	beq.s 1f
	neg.l %d3			| undo: reverse the edge sign
1:	tst.b ACC_CAPPC_OFF(%a6)
	bne.w .Lstep_capture
	move.l %d3,%a1
	tst.l %d3
	bmi.w .Lstep_sub
	NN_APPLY 0,add,%a1
.Lstep_done:
	movem.l (%sp)+,%d3/%a2/%a4-%a5
	rts
.Lstep_sub:
	neg.l %d3
	move.l %d3,%a1
	NN_APPLY 0,sub,%a1
	bra.w .Lstep_done

	.macro NN_ROW index, dst
	move.w \index(%a6),%d2
	eor.w %d1,%d2
	add.w %d2,%d2
	add.w %d2,%d2
	move.l (%a5,%d2.w),\dst
	.endm
.Lstep_capture:
	NN_ROW ACC_CAPPC_OFF,%a2
	tst.l %d3
	bmi.s .Lstep_neg
	move.l %d3,%a1
	tst.w %d5
	bne.w .Lstep_add_both
	exg %a1,%a2
	bra.w .Lstep_pair
.Lstep_neg:
	neg.l %d3
	move.l %d3,%a1
	tst.w %d5
	bne.w .Lstep_pair
	NN_APPLY 0,sub,%a1,sub,%a2
	bra.w .Lstep_done
.Lstep_add_both:
	NN_APPLY 0,add,%a1,add,%a2
	bra.w .Lstep_done

| Explicit rows for missed edges and promotions. On undo the rows
| exchange roles and a victim is added back on its actual square.
.Lstep_direct:
	move.l (%a5,%d0.w),%a1
	NN_ROW ACC_MVPR_OFF,%a2
	tst.w %d5
	beq.s 1f
	exg %a1,%a2
1:	tst.b ACC_CAPPC_OFF(%a6)
	beq.w .Lstep_pair
	NN_ROW ACC_CAPPC_OFF,%a4
	tst.w %d5
	bne.w .Lstep_restore
	NN_APPLY 0,sub,%a1,add,%a2,sub,%a4
	bra.w .Lstep_done
.Lstep_restore:
	NN_APPLY 0,sub,%a1,add,%a2,add,%a4
	bra.w .Lstep_done

.Lstep_castle:
	move.w ACC_RKPC_OFF(%a6),%d0
	eor.w %d1,%d0
	move.w %d0,%d2
	move.b ACC_RKPC_OFF+2(%a6),%d2
	eor.b %d1,%d2
	lsl.w #2,%d0
	lsl.w #2,%d2
	move.l (%a5,%d0.w),%a1
	move.l (%a5,%d2.w),%a2
	tst.w %d5
	beq.s 1f
	exg %a1,%a2
1:	movem.w %d1/%d5,-(%sp)
	bsr.s .Lstep_rows
	movem.w (%sp)+,%d1/%d5
	move.l %a3,%a0			| king step in place after the rook
	| A two-square king move has no reserved edge directory entry.
	move.w ACC_MVPC_OFF(%a6),%d0
	eor.w %d1,%d0
	lsl.w #2,%d0
	bra.w .Lstep_direct
.Lstep_pair:
	bsr.s .Lstep_rows
	bra.w .Lstep_done
.Lstep_rows:
	NN_APPLY 0,sub,%a1,add,%a2
	rts
	.size n1_step_regs, .-n1_step_regs

| ============================================================================
| void unmake_move(Board *b, const Undo *u)
|   4(%sp) = Board *b, 8(%sp) = const Undo *u
| Single MOVEM.L restores 14-byte contiguous Board[436..449] from Undo[6..19]!
| a4 = b + 256 -> nplist(+0), npcount(+32), pwlist(+34), pwcount(+50), pidx(+52)!
| Uses only 5 callee-saved regs (d2-d4/a2/a4)!
| ============================================================================
	.globl	unmake_move
	.type	unmake_move, @function
unmake_move:
	move.l 4(%sp),%a0
	move.l 8(%sp),%a1
	.globl p8_regs_unmake_move
p8_regs_unmake_move:
	movem.l	%d2-%d4/%a2/%a4, -(%sp)	| 5 regs = 20 bytes

	subq.w	#1, 454(%a0)		| b->ply--
	move.l	450(%a0), %d0
	beq.s	.um_noacc
	move.l	%d0, %a2
	lea	-ACC_SIZE(%a2), %a2
	move.l	%a2, 450(%a0)
.um_noacc:
	movem.l	6(%a1), %d0-%d2		| 12 bytes: side..pad_phase
	movem.l	%d0-%d2, 436(%a0)
	move.w	18(%a1), 448(%a0)	| 2 bytes: mat

	move.w (%a1),%d3
	moveq #119,%d0
	and.w %d3,%d0
	moveq #119,%d1
	and.b (%a1),%d1
	lea 64(%a0),%a2
	lea 256(%a0),%a4
	lea .l2_public(%pc),%a0
.l2_tail:
	tst.b %d3
	bmi.w	.um_promo

	move.b	(%a2, %d1.w), %d4	| pc = sq[to]
	move.b	%d4, (%a2, %d0.w)	| sq[from] = pc
	clr.b	(%a2, %d1.w)		| sq[to] = 0
	moveq	#0, %d2
	move.b	52(%a4, %d1.w), %d2	| idx = pidx[to]
	move.b	%d2, 52(%a4, %d0.w)	| pidx[from] = idx

	and.b	#7, %d4
	cmp.b	#1, %d4
	beq.s	.um_pawn

	moveq	#0, %d4
	move.b	6(%a1), %d4		| us = u->saved_side
	lsl.w	#4, %d4
	add.w	%d2, %d4
	move.b	%d0, 0(%a4, %d4.w)	| nplist[us][idx] = from

	btst #11,%d3
	bne.w	.um_castle

.um_cap_chk:
	move.b	2(%a1), %d4		| u->captured
	beq.s	.um_done

	moveq	#0, %d0
	move.b	3(%a1), %d0		| cap_sq
	move.b	%d4, (%a2, %d0.w)	| sq[cap_sq] = cap
	moveq	#0, %d1
	move.b	6(%a1), %d1
	eor.b	#1, %d1			| them
	moveq	#0, %d2
	move.b	4(%a1), %d2		| saved_idx
	and.b	#7, %d4
	cmp.b	#1, %d4
	beq.s	.um_cap_pawn

	moveq	#0, %d3
	move.b	32(%a4, %d1.w), %d3	| last = npcount[them]
	addq.b	#1, 32(%a4, %d1.w)
	lsl.w	#4, %d1
	lea	0(%a4, %d1.w), %a2	| nplist[them]
	cmp.w	%d2, %d3
	beq.s	.um_cnp_put
	moveq	#0, %d4
	move.b	(%a2, %d2.w), %d4
	move.b	%d4, (%a2, %d3.w)
	move.b	%d3, 52(%a4, %d4.w)
.um_cnp_put:
	move.b	%d0, (%a2, %d2.w)
	move.b	%d2, 52(%a4, %d0.w)
.um_done:
	jmp (%a0)
.l2_public:
	movem.l	(%sp)+, %d2-%d4/%a2/%a4
	rts

.um_pawn:
	moveq	#0, %d4
	move.b	6(%a1), %d4
	lsl.w	#3, %d4
	add.w	%d2, %d4
	move.b	%d0, 34(%a4, %d4.w)	| pwlist[us][idx] = from
	bra.s	.um_cap_chk

.um_cap_pawn:
	moveq	#0, %d3
	move.b	50(%a4, %d1.w), %d3	| last = pwcount[them]
	addq.b	#1, 50(%a4, %d1.w)
	lsl.w	#3, %d1
	lea	34(%a4, %d1.w), %a2	| pwlist[them]
	cmp.w	%d2, %d3
	beq.s	.um_cpw_put
	moveq	#0, %d4
	move.b	(%a2, %d2.w), %d4
	move.b	%d4, (%a2, %d3.w)
	move.b	%d3, 52(%a4, %d4.w)
.um_cpw_put:
	move.b	%d0, (%a2, %d2.w)
	move.b	%d2, 52(%a4, %d0.w)
	jmp (%a0)

.um_castle:
	move.w	%d0, %d1
	move.w	%d0, %d2
	btst	#3, 1(%a1)
	bne.s	.um_cq
	addq.w	#3, %d1
	addq.w	#1, %d2
	bra.s	.um_cmv
.um_cq:
	subq.w	#4, %d1
	subq.w	#1, %d2
.um_cmv:
	moveq	#0, %d4
	move.b	6(%a1), %d4
	move.b	%d4, %d3
	lsl.b	#3, %d3
	or.b	#4, %d3
	clr.b	(%a2, %d2.w)
	move.b	%d3, (%a2, %d1.w)
	moveq	#0, %d3
	move.b	52(%a4, %d2.w), %d3
	move.b	%d3, 52(%a4, %d1.w)
	lsl.w	#4, %d4
	add.w	%d3, %d4
	move.b	%d1, 0(%a4, %d4.w)
	bra.w	.um_cap_chk

.um_promo:
	moveq	#0, %d4
	move.b	6(%a1), %d4
	subq.b	#1, 32(%a4, %d4.w)	| npcount[us]--
	clr.b	(%a2, %d1.w)
	move.b	%d4, %d1
	lsl.b	#3, %d1
	or.b	#1, %d1
	move.b	%d1, (%a2, %d0.w)
	moveq	#0, %d2
	move.b	5(%a1), %d2
	moveq	#0, %d3
	move.b	50(%a4, %d4.w), %d3	| last = pwcount[us]
	addq.b	#1, 50(%a4, %d4.w)
	lsl.w	#3, %d4
	lea	34(%a4, %d4.w), %a2	| temp a2 = pwlist[us]
	cmp.w	%d2, %d3
	beq.s	.um_pr_put
	moveq	#0, %d1
	move.b	(%a2, %d2.w), %d1
	move.b	%d1, (%a2, %d3.w)
	move.b	%d3, 52(%a4, %d1.w)
.um_pr_put:
	move.b	%d0, (%a2, %d2.w)
	move.b	%d2, 52(%a4, %d0.w)
	lea	-192(%a4), %a2		| restore a2 = b->sq for cap_chk
	bra.w	.um_cap_chk
	.size	unmake_move, .-unmake_move


| ============================================================================
| int make_move_fast(Board *b, HMove m, Undo *u, int in_chk)
| int make_move_search(Board *b, HMove m, Undo *u, int in_chk)
|   make_move_fast:   returns 0=illegal, 1=legal
|   make_move_search: returns 0=illegal, 1=legal (no check), 2=legal (gives check)
| Stack args (after 10 regs = 40 bytes pushed):
|   44(%sp) = Board *b   (4 B)
|   48(%sp) = HMove m    (2 B: 48=m_hi, 49=m_lo)
|   50(%sp) = Undo *u    (4 B)
|   56(%sp) = int16 in_chk (low word of int at 54(%sp))
| Registers:
|   a5 = b, a4 = u, a3 = b->sq, a2 = b+256 (nplist/npcount/pwlist/pwcount/pidx+52)
|   d2 = from, d3 = to, d4 = (search_flag<<16)|m, d5 = pc, d6 = hash, d7.w = hash_hi
| ============================================================================
	.globl	make_move_search
	.type	make_move_search, @function
make_move_search:
	move.l 4(%sp),%a0
	move.w 8(%sp),%d0
	move.l 10(%sp),%a1
	move.w 16(%sp),%d1
	.globl p8_regs_make_move_search
p8_regs_make_move_search:
	movem.l	%d2-%d7/%a2-%a5, -(%sp)	| 10 regs = 40 bytes
	moveq	#-1, %d4		| bit 31 = 1 -> fuse check detection!
	bra.s	.mm_entry
	.size	make_move_search, .-make_move_search

	.globl	make_move_fast
	.type	make_move_fast, @function
make_move_fast:
	move.l 4(%sp),%a0
	move.w 8(%sp),%d0
	move.l 10(%sp),%a1
	move.w 16(%sp),%d1
	movem.l %d2-%d7/%a2-%a5,-(%sp)
	moveq #0,%d4
.mm_entry:
	tst.w %d1
	sne %d4
	swap %d4
	move.l %a0,%a5
	move.l %a1,%a4
	lea 64(%a5),%a3
	lea 256(%a5),%a2
	move.w %d0,%d4
	move.w %d4,(%a4)
	moveq #119,%d2
	and.w %d4,%d2
	moveq #119,%d3
	and.b (%a4),%d3
	move.w %d3,2(%a4)
	clr.w 4(%a4)
	movem.l 436(%a5),%d0/%d6/%d7
	movem.l %d0/%d6/%d7,6(%a4)
	move.w 448(%a5),18(%a4)
	swap %d7
	moveq #0,%d5
	move.b (%a3,%d2.w),%d5
	move.l 450(%a5),%d0
	beq.s .mm_noacc
	move.l %d0,%a0
	lea ACC_SIZE(%a0),%a0
	move.l %a0,450(%a5)
	move.w #0x0101,ACC_DW_OFF(%a0)
	move.w %d5,%d0
	and.w #7,%d0
	cmp.b #6,%d0
	bne.s .mm_acc_fill
	move.w %d2,%d1
	eor.w %d3,%d1
	btst #2,%d1
	beq.s .mm_acc_fill
	moveq #0,%d0
	move.b 436(%a5),%d0
	lea ACC_DW_OFF(%a0),%a1
	move.b #2,(%a1,%d0.w)
.mm_acc_fill:
	move.b %d5,ACC_MVPC_OFF(%a0)
	move.b %d2,ACC_MVFR_OFF(%a0)
	move.b %d5,ACC_MVPR_OFF(%a0)
	move.b %d3,ACC_MVTO_OFF(%a0)
	moveq #0,%d0
	move.l %d0,ACC_CAPPC_OFF(%a0)
#ifdef C3
	move.w -2(%a0),ACC_SIZE-2(%a0)
#endif
.mm_noacc:
	move.b 438(%a5),%d0
	bmi.s .mm_no_oldep
	and.w #7,%d0
	move.b #0x80,438(%a5)
	add.w %d0,%d0
	lea ZOB_EP_HI,%a0
	move.w (%a0,%d0.w),%d1
	eor.w %d1,%d7
	add.w %d0,%d0
	lea ZOB_EP,%a0
	move.l (%a0,%d0.w),%d1
	eor.l %d1,%d6
.mm_no_oldep:
	addq.b #1,439(%a5)
	tst.w %d4
	bmi.w .mm_cap
.mm_nocap:
	move.w %d5,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	lea PCSQ_ROW,%a0
	move.l (%a0,%d0.w),%a1
	move.w %d2,%d0
	lsl.w #3,%d0
	lea 64(%a1,%d0.w),%a0
	clr.b (%a3,%d2.w)
	move.l (%a0)+,%d1
	eor.l %d1,%d6
	move.w (%a0),%d0
	eor.w %d0,%d7
	tst.b %d4
	bmi.w .mm_promo
	move.b %d5,(%a3,%d3.w)
	move.w %d3,%d0
	lsl.w #3,%d0
	lea (%a1,%d0.w),%a0
	move.l (%a0)+,%d0
	eor.l %d0,%d6
	move.w (%a0)+,%d0
	eor.w %d0,%d7
	moveq #0,%d0
	move.b 52(%a2,%d2.w),%d0
	move.b %d0,52(%a2,%d3.w)
	add.w (%a0),%d0
	bpl.s .mm_pawn_to
	move.b %d3,32(%a2,%d0.w)
	btst #11,%d4
	bne.w .mm_castle
#ifdef C3
	bra.w .mm_post_place
#else
	bra.s .mm_post_place
#endif
.mm_pawn_to:
	clr.b 439(%a5)
	move.b %d3,32(%a2,%d0.w)
#ifdef C3
	move.l 450(%a5),%d0
	beq.s .Lno_push_key
	move.w 64(%a0),%d1
	move.l %d0,%a0
	move.w %d2,%d0
	lsl.w #3,%d0
	move.w 70(%a1,%d0.w),%d0
	eor.w %d1,%d0
	eor.w %d0,ACC_SIZE-2(%a0)
.Lno_push_key:
#endif
	btst #3,%d4
	beq.s .mm_post_place
	tst.w %d4
	bmi.s .mm_post_place
	move.b 436(%a5),%d1
	eor.b #1,%d1
	lsl.b #3,%d1
	or.b #1,%d1
	cmp.b -1(%a3,%d3.w),%d1
	beq.s .mm_set_ep
	cmp.b 1(%a3,%d3.w),%d1
	bne.s .mm_post_place
.mm_set_ep:
	move.w %d2,%d0
	tst.b 436(%a5)
	bne.s .mm_ep_blk
	add.w #16,%d0
	bra.s .mm_ep_do
.mm_ep_blk:
	sub.w #16,%d0
.mm_ep_do:
	move.b %d0,438(%a5)
	and.w #7,%d0
	add.w %d0,%d0
	lea ZOB_EP_HI,%a0
	move.w (%a0,%d0.w),%d1
	eor.w %d1,%d7
	add.w %d0,%d0
	lea ZOB_EP,%a0
	move.l (%a0,%d0.w),%d1
	eor.l %d1,%d6
.mm_post_place:
	moveq #0,%d0
	move.b 437(%a5),%d0
	beq.s .mm_nocastle_upd
	lea CASTLE_MASK,%a0
	move.w %d0,%d1
	and.b (%a0,%d2.w),%d1
	and.b (%a0,%d3.w),%d1
	cmp.b %d0,%d1
	beq.s .mm_nocastle_upd
	move.b %d1,437(%a5)
	move.l %d5,-(%sp)
	add.w %d0,%d0
	add.w %d1,%d1
	lea ZOB_CASTLE_HI,%a0
	move.w (%a0,%d0.w),%d5
	eor.w %d5,%d7
	move.w (%a0,%d1.w),%d5
	eor.w %d5,%d7
	add.w %d0,%d0
	add.w %d1,%d1
	lea ZOB_CASTLE,%a0
	move.l (%a0,%d0.w),%d5
	eor.l %d5,%d6
	move.l (%a0,%d1.w),%d5
	eor.l %d5,%d6
	move.l (%sp)+,%d5
.mm_nocastle_upd:
	move.l %d6,440(%a5)
	move.w %d7,444(%a5)
	moveq #0,%d1
	move.b 436(%a5),%d1
	move.b %d1,%d0
	eor.b #1,%d0
	move.b %d0,436(%a5)
	move.w 454(%a5),%d0
	addq.w #1,%d0
	move.w %d0,454(%a5)
	cmp.w #512,%d0
	bhs.s .mm_nohist
	add.w %d0,%d0
	lea 2504(%a5),%a0
	move.w %d7,(%a0,%d0.w)
	add.w %d0,%d0
	lea 456(%a5),%a0
	move.l %d6,(%a0,%d0.w)
.mm_nohist:
	lsl.w #4,%d1
	moveq #0,%d6
	move.b 0(%a2,%d1.w),%d6
	btst #16,%d4
	bne.s .mm_chk_leg
	move.w %d5,%d0
	and.w #7,%d0
	cmp.b #6,%d0
	beq.s .mm_chk_leg
	move.w %d4,%d0
	and.w #0x8888,%d0
	cmp.w #0x8008,%d0
	beq.s .mm_chk_leg
	move.w %d2,%d0
	sub.w %d6,%d0
	lea DELTA_ATK+128,%a0
	move.b (%a0,%d0.w),%d0
	and.b #24,%d0
	beq.w .mm_legal
.mm_chk_leg:
.p10_0_l1_scan:
	tst.b %d1
	bne.s .p10_0_l1_white
	moveq #9,%d0
	cmp.b 17(%a3,%d6.w),%d0
	beq.s .p10_0_l1_pawn
	cmp.b 15(%a3,%d6.w),%d0
	beq.s .p10_0_l1_pawn
	moveq #0,%d7
	move.b 33(%a2),%d7
	lea 16(%a2),%a2
	bra.s .p10_0_l1_np
.p10_0_l1_pawn:
	bra.w .ur_entry
.p10_0_l1_white:
	moveq #1,%d0
	cmp.b -17(%a3,%d6.w),%d0
	beq.s .p10_0_l1_pawn
	cmp.b -15(%a3,%d6.w),%d0
	beq.s .p10_0_l1_pawn
	moveq #0,%d7
	move.b 32(%a2),%d7
.p10_0_l1_np:
	move.l %d2,%a1
	moveq #0,%d2
	moveq #0,%d0
	lea DELTA_ATK+128,%a0
	suba.w %d6,%a0
	subq.w #1,%d7
	bmi.s .p10_0_l1_miss
.p10_0_l1_loop:
	move.b (%a2)+,%d0
	move.b (%a0,%d0.w),%d1
	bne.s .p10_0_l1_cand
.p10_0_l1_next:
	dbra %d7,.p10_0_l1_loop
.p10_0_l1_miss:
	move.l %a1,%d2
	bra.w .mm_legal
.p10_0_l1_cand:
	move.b (%a3,%d0.w),%d2
	and.b .p10_0_l1_bits(%pc,%d2.w),%d1
	beq.s .p10_0_l1_next
	and.b #0x38,%d1
	beq.s .p10_0_l1_hit
	move.w %d6,%d1
	sub.w %d0,%d1
	lea DELTA_STEP+128,%a0
	move.b (%a0,%d1.w),%d1
	ext.w %d1
.p10_0_l1_ray:
	add.w %d1,%d0
	cmp.w %d6,%d0
	beq.s .p10_0_l1_hit
	tst.b (%a3,%d0.w)
	beq.s .p10_0_l1_ray
	lea DELTA_ATK+128,%a0
	suba.w %d6,%a0
	dbra %d7,.p10_0_l1_loop
	bra.s .p10_0_l1_miss
.p10_0_l1_hit:
	move.l %a1,%d2
	bra.w .ur_entry
.p10_0_l1_bits:
	.byte 0,1,4,8,16,32,64,0,0,2,4,8,16,32,64,0
.ur_entry:
	subq.w #1,454(%a5)
	move.l 450(%a5),%d0
	beq.s .ur_noacc
	move.l %d0,%a2
	lea -ACC_SIZE(%a2),%a2
	move.l %a2,450(%a5)
.ur_noacc:
	movem.l 6(%a4),%d0-%d1/%d6
	movem.l %d0-%d1/%d6,436(%a5)
	move.w 18(%a4),448(%a5)
	move.l %a4,%a1
	move.l %a3,%a2
	lea 256(%a5),%a4
	move.w %d2,%d0
	move.w %d3,%d1
	move.w %d4,%d3
	lea .l2_reject(%pc),%a0
	bra.w .l2_tail
.l2_reject:
	moveq #0,%d0
	movem.l (%sp)+,%d2-%d7/%a2-%a5
	rts
.mm_legal:
	tst.l %d4
	bmi.s .mm_gives_chk
	moveq #1,%d0
	movem.l (%sp)+,%d2-%d7/%a2-%a5
	rts
.mm_gives_chk:
	lea 256(%a5),%a2
	moveq #0,%d0
	move.b 436(%a5),%d0
	lsl.w #4,%d0
	moveq #0,%d6
	move.b 0(%a2,%d0.w),%d6
	move.w %d6,%d0
	sub.w %d3,%d0
	lea DELTA_ATK+128,%a0
	move.b (%a0,%d0.w),%d1
	beq.s .mm_gc_disc
	lea PC_ATK_BIT,%a1
	and.b (%a1,%d5.w),%d1
	beq.s .mm_gc_disc
	and.b #0x38,%d1
	beq.w .mm_ret2
	lea DELTA_STEP+128,%a1
	move.b (%a1,%d0.w),%d7
	ext.w %d7
	move.w %d3,%d0
.mm_gc_ray:
	add.w %d7,%d0
	cmp.w %d6,%d0
	beq.w .mm_ret2
	tst.b (%a3,%d0.w)
	beq.s .mm_gc_ray
.mm_gc_disc:
	move.w %d6,%d0
	sub.w %d2,%d0
	move.b (%a0,%d0.w),%d1
	and.b #24,%d1
	bne.s .mm_gc_full
	move.w %d4,%d1
	and.w #0x8888,%d1
	cmp.w #0x8008,%d1
	beq.s .mm_gc_full
	cmp.w #0x0800,%d1
	beq.s .mm_gc_full
	cmp.w #0x0808,%d1
	beq.s .mm_gc_full
	moveq #1,%d0
	movem.l (%sp)+,%d2-%d7/%a2-%a5
	rts
.mm_gc_full:
	move.b 436(%a5),%d1
.p10_1_l1_scan:
	tst.b %d1
	bne.s .p10_1_l1_white
	moveq #9,%d0
	cmp.b 17(%a3,%d6.w),%d0
	beq.s .p10_1_l1_pawn
	cmp.b 15(%a3,%d6.w),%d0
	beq.s .p10_1_l1_pawn
	moveq #0,%d7
	move.b 33(%a2),%d7
	lea 16(%a2),%a2
	bra.s .p10_1_l1_np
.p10_1_l1_pawn:
	moveq #2,%d0
	movem.l (%sp)+,%d2-%d7/%a2-%a5
	rts
.p10_1_l1_white:
	moveq #1,%d0
	cmp.b -17(%a3,%d6.w),%d0
	beq.s .p10_1_l1_pawn
	cmp.b -15(%a3,%d6.w),%d0
	beq.s .p10_1_l1_pawn
	moveq #0,%d7
	move.b 32(%a2),%d7
.p10_1_l1_np:
	moveq #0,%d2
	moveq #0,%d0
	lea DELTA_ATK+128,%a0
	suba.w %d6,%a0
	subq.w #1,%d7
	bmi.s .p10_1_l1_miss
.p10_1_l1_loop:
	move.b (%a2)+,%d0
	move.b (%a0,%d0.w),%d1
	bne.s .p10_1_l1_cand
.p10_1_l1_next:
	dbra %d7,.p10_1_l1_loop
.p10_1_l1_miss:
	moveq #1,%d0
	movem.l (%sp)+,%d2-%d7/%a2-%a5
	rts
.p10_1_l1_cand:
	move.b (%a3,%d0.w),%d2
	and.b .p10_1_l1_bits(%pc,%d2.w),%d1
	beq.s .p10_1_l1_next
	and.b #0x38,%d1
	beq.s .p10_1_l1_hit
	move.w %d6,%d1
	sub.w %d0,%d1
	lea DELTA_STEP+128,%a0
	move.b (%a0,%d1.w),%d1
	ext.w %d1
.p10_1_l1_ray:
	add.w %d1,%d0
	cmp.w %d6,%d0
	beq.s .p10_1_l1_hit
	tst.b (%a3,%d0.w)
	beq.s .p10_1_l1_ray
	lea DELTA_ATK+128,%a0
	suba.w %d6,%a0
	dbra %d7,.p10_1_l1_loop
	bra.s .p10_1_l1_miss
.p10_1_l1_hit:
	moveq #2,%d0
	movem.l (%sp)+,%d2-%d7/%a2-%a5
	rts
.p10_1_l1_bits:
	.byte 0,1,4,8,16,32,64,0,0,2,4,8,16,32,64,0
.mm_ret2:
	moveq #2,%d0
	movem.l (%sp)+,%d2-%d7/%a2-%a5
	rts
.mm_cap:
	move.l %d5,-(%sp)
	move.w %d3,%d0
	move.b %d4,%d1
	and.b #0x88,%d1
	cmp.b #0x08,%d1
	bne.s .mm_cap_noep
	tst.b 436(%a5)
	bne.s .mm_ep_b
	sub.w #16,%d0
	bra.s .mm_ep_set
.mm_ep_b:
	add.w #16,%d0
.mm_ep_set:
	move.b %d0,3(%a4)
.mm_cap_noep:
	moveq #0,%d5
	move.b (%a3,%d0.w),%d5
	move.b %d5,2(%a4)
	clr.b (%a3,%d0.w)
	clr.b 439(%a5)
	move.l 450(%a5),%d1
	beq.s .mm_cap_noacc
	move.l %d1,%a0
	move.b %d5,ACC_CAPPC_OFF(%a0)
	move.b %d0,ACC_CAPSQ_OFF(%a0)
.mm_cap_noacc:
	move.w %d5,%d1
	add.w %d1,%d1
	lea MAT_SKIP_PC,%a0
	move.w (%a0,%d1.w),%d1
	sub.w %d1,448(%a5)
	move.w %d5,%d1
	add.w %d1,%d1
	add.w %d1,%d1
	lea PCSQ_ROW,%a0
	move.l (%a0,%d1.w),%a0
	move.w %d0,%d1
	lsl.w #3,%d1
	adda.w %d1,%a0
	move.l (%a0)+,%d1
	eor.l %d1,%d6
	move.w (%a0),%d1
	eor.w %d1,%d7
	moveq #0,%d1
	move.b 436(%a5),%d1
	eor.b #1,%d1
	and.w #7,%d5
	move.b 52(%a2,%d0.w),%d0
	move.b %d0,4(%a4)
	and.w #0xFF,%d0
	cmp.b #1,%d5
	beq.s .mm_cap_pawn
	lea PHASE_WT,%a0
	move.b (%a0,%d5.w),%d5
	sub.b %d5,446(%a5)
	subq.b #1,32(%a2,%d1.w)
	moveq #0,%d5
	move.b 32(%a2,%d1.w),%d5
	cmp.w %d0,%d5
	beq.s .mm_cap_done
	lsl.w #4,%d1
	lea 0(%a2,%d1.w),%a0
	moveq #0,%d1
	move.b (%a0,%d5.w),%d1
	move.b %d1,(%a0,%d0.w)
	move.b %d0,52(%a2,%d1.w)
	bra.s .mm_cap_done
.mm_cap_pawn:
#ifdef C3
	move.l 450(%a5),%d5
	beq.s .Lno_cap_key
	move.l %d5,%a1
	move.w 66(%a0),%d5
	eor.w %d5,ACC_SIZE-2(%a1)
.Lno_cap_key:
#endif
	subq.b #1,50(%a2,%d1.w)
	moveq #0,%d5
	move.b 50(%a2,%d1.w),%d5
	cmp.w %d0,%d5
	beq.s .mm_cap_done
	lsl.w #3,%d1
	lea 34(%a2,%d1.w),%a0
	moveq #0,%d1
	move.b (%a0,%d5.w),%d1
	move.b %d1,(%a0,%d0.w)
	move.b %d0,52(%a2,%d1.w)
.mm_cap_done:
	move.l (%sp)+,%d5
	bra.w .mm_nocap
.mm_promo:
#ifdef C3
	move.l 450(%a5),%d0
	beq.s .Lno_promo_key
	move.w 2(%a0),%d1
	move.l %d0,%a0
	eor.w %d1,ACC_SIZE-2(%a0)
.Lno_promo_key:
#endif
	clr.b 439(%a5)
	move.l %d6,440(%a5)
	move.w %d7,444(%a5)
	move.l %d2,-(%sp)
	moveq #0,%d0
	move.w %d3,%d0
	move.l %d0,-(%sp)
	moveq #0,%d0
	move.w %d2,%d0
	move.l %d0,-(%sp)
	moveq #0,%d0
	move.b 436(%a5),%d0
	move.l %d0,-(%sp)
	moveq #0,%d0
	move.w %d4,%d0
	move.l %d0,-(%sp)
	move.l %a4,-(%sp)
	move.l %a5,-(%sp)
	jsr make_move_promo
	lea 24(%sp),%sp
	move.l (%sp)+,%d2
	move.l 440(%a5),%d6
	move.w 444(%a5),%d7
	move.b (%a3,%d3.w),%d5
	move.l 450(%a5),%d0
	beq.w .mm_post_place
	move.l %d0,%a0
	move.b %d5,ACC_MVPR_OFF(%a0)
	bra.w .mm_post_place
.mm_castle:
	move.l %d6,440(%a5)
	move.w %d7,444(%a5)
	move.l %d2,-(%sp)
	moveq #0,%d0
	move.w %d4,%d0
	and.w #0x8888,%d0
	move.l %d0,-(%sp)
	moveq #0,%d0
	move.w %d2,%d0
	move.l %d0,-(%sp)
	moveq #0,%d0
	move.b 436(%a5),%d0
	move.l %d0,-(%sp)
	move.l %a5,-(%sp)
	jsr make_move_castle
	lea 16(%sp),%sp
	move.l (%sp)+,%d2
	move.l 440(%a5),%d6
	move.w 444(%a5),%d7
	bra.w .mm_post_place
	.size	make_move_fast, .-make_move_fast

| Caller cleans up the full AB block in either case. Big endian:
| depth.w:check.w is also a zero long for the special Q entry.
	.text
	.even
| via_gate is in core68k.S.

| D49: the five production SEE sites only. Board* / HMove / int16_t.
| D0 target, D7 threshold, A0 squares, A3 geometry row, A4 saved SP,
| A5 scanning side, A6 incremented costs. No write to a listed target.
	.text
	.even
	.globl	see_ge
	.type	see_ge, @function
see_ge:
	move.l 4(%sp),%a0
	move.w 8(%sp),%d0
	move.w 10(%sp),%d1
	.globl p8_regs_see_ge
p8_regs_see_ge:
	btst #11,%d0
	beq.s .Lstart
	moveq #1,%d0
	rts
.Lstart:
	movem.l %d2-%d7/%a2-%a6,-(%sp)
	lea 64(%a0),%a0
	lea .Lprices(%pc),%a6
	moveq #119,%d5
	and.w %d0,%d5
	lsr.w #8,%d0
	and.w #119,%d0
	moveq #0,%d2
	move.b (%a0,%d5.w),%d2
	add.w %d2,%d2
	move.w (%a6,%d2.w),%d7
	move.b (%a0,%d0.w),%d2
	add.w %d2,%d2
	sub.w (%a6,%d2.w),%d7
	add.w %d1,%d7
	ble.w .Lfree
	lea DELTA_ATK+128,%a3
	sub.w %d0,%a3
	move.b 372(%a0),%d2
	move.w %d2,%a5
	move.w %d5,%a4
	moveq #1,%d1
	sub.w %a5,%d1
	move.w %d1,%a5
	beq.s .v11_white
	cmp.b #9,17(%a0,%d0.w)
	beq.s .v11_b17
	cmp.b #9,15(%a0,%d0.w)
	bne.s .v11_np
	moveq #15,%d5
	bra.s .v11_pawn
.v11_b17:
	moveq #17,%d5
	bra.s .v11_pawn
.v11_white:
	cmp.b #1,-17(%a0,%d0.w)
	beq.s .v11_w17
	cmp.b #1,-15(%a0,%d0.w)
	bne.s .v11_np
	moveq #-15,%d5
	bra.s .v11_pawn
.v11_w17:
	moveq #-17,%d5
.v11_pawn:
	add.w %d0,%d5
	cmp.w %a4,%d5
	beq.w .v11_retry
	moveq #101,%d6
	bra.w .v11_normal
.v11_np:
	lea 192(%a0),%a2
	moveq #0,%d3
	move.b 32(%a2,%d1.w),%d3
	lsl.w #4,%d1
	add.w %d1,%a2
	moveq #0,%d2
	moveq #6,%d6
	move.b (%a2)+,%d5
	subq.w #2,%d3
	bmi.w .v11_royal
.v11_next:
	move.b (%a2)+,%d2
	move.b (%a3,%d2.w),%d1
	bne.s .v11_candidate
.v11_skip:
	dbra %d3,.v11_next
	bra.s .v11_done
.v11_candidate:
	moveq #0,%d4
	move.b (%a0,%d2.w),%d4
	beq.s .v11_skip
	cmp.w %a4,%d2
	beq.s .v11_skip
	and.b #7,%d4
	btst %d4,%d1
	beq.s .v11_skip
	cmp.b %d6,%d4
	bhs.s .v11_skip
	cmp.b #2,%d4
	beq.w .v11_knight
	move.w %d0,%d1
	sub.w %d2,%d1
	lea DELTA_STEP+128,%a1
	move.b (%a1,%d1.w),%d1
	ext.w %d1
	move.w %d1,%a1
	move.w %d2,%d1
.v11_ray:
	add.w %a1,%d1
	cmp.w %d0,%d1
	beq.s .v11_better
	tst.b (%a0,%d1.w)
	beq.s .v11_ray
	cmp.w %a4,%d1
	beq.s .v11_ray
	bra.s .v11_skip
.v11_better:
	move.w %d4,%d1
	add.w %d1,%d1
	cmp.w (%a6,%d1.w),%d7
	bge.w .v11_hit
	move.w %d4,%d6
	move.w %d2,%d5
	dbra %d3,.v11_next
.v11_done:
	cmp.b #6,%d6
	blo.s .v11_price
.v11_royal:
	btst #6,(%a3,%d5.w)
	beq.s .v11_miss
	tst.b (%a0,%d5.w)
	beq.s .v11_miss
	cmp.w %a4,%d5
	beq.s .v11_miss
	cmp.w #20001,%d7
	beq.s .v11_hit
	move.w #20001,%d7
	bra.w .v11_commit
.v11_knight:
	move.w %d2,%d5
	move.w #321,%d6
	bra.s .v11_normal
.v11_price:
	add.w %d6,%d6
	move.w (%a6,%d6.w),%d6
.v11_normal:
	sub.w %d7,%d6
	ble.s .v11_hit
	move.w %d6,%d7
	bra.w .v11_commit
.v11_miss:
	moveq #1,%d0
	bra.s .v11_finish
.v11_hit:
	moveq #0,%d0
.v11_finish:
	movem.l (%sp)+,%d2-%d7/%a2-%a6
	rts
.v11_retry:
	move.w %a4,%d5
	move.l %sp,%a4
	moveq #0,%d2
	move.b 372(%a0),%d2
	move.w %d2,%a5
	bra.w .v11_later
.v11_commit:
	move.w %a4,%d1
	move.l %sp,%a4
	move.w %d1,-(%sp)
	move.b (%a0,%d1.w),(%sp)
	clr.b (%a0,%d1.w)
.v11_later:
.Lplay:
	move.w %d5,-(%sp)
	move.b (%a0,%d5.w),(%sp)
	clr.b (%a0,%d5.w)
	moveq #1,%d1
	sub.w %a5,%d1
	move.w %d1,%a5
	beq.s .Lwhite
	cmp.b #9,17(%a0,%d0.w)
	beq.s .Lb17
	cmp.b #9,15(%a0,%d0.w)
	bne.s .Lnp
	moveq #15,%d5
	bra.s .Lpawn
.Lb17:
	moveq #17,%d5
	bra.s .Lpawn
.Lwhite:
	cmp.b #1,-17(%a0,%d0.w)
	beq.s .Lw17
	cmp.b #1,-15(%a0,%d0.w)
	bne.s .Lnp
	moveq #-15,%d5
	bra.s .Lpawn
.Lw17:
	moveq #-17,%d5
.Lpawn:
	add.w %d0,%d5
	moveq #101,%d6
	bra.w .Lnormal
.Lnp:
	lea 192(%a0),%a2
	moveq #0,%d3
	move.b 32(%a2,%d1.w),%d3
	lsl.w #4,%d1
	add.w %d1,%a2
	moveq #0,%d2
	moveq #6,%d6
	move.b (%a2)+,%d5
	subq.w #2,%d3
	bmi.w .Lroyal
.Lnext:
	move.b (%a2)+,%d2
	move.b (%a3,%d2.w),%d1
	bne.s .Lcandidate
.Lskip:
	dbra %d3,.Lnext
	bra.s .Ldone
.Lcandidate:
	moveq #0,%d4
	move.b (%a0,%d2.w),%d4
	beq.s .Lskip
	and.b #7,%d4
	btst %d4,%d1
	beq.s .Lskip
	cmp.b %d6,%d4
	bhs.s .Lskip
	cmp.b #2,%d4
	beq.s .Lknight
	move.w %d0,%d1
	sub.w %d2,%d1
	lea DELTA_STEP+128,%a1
	move.b (%a1,%d1.w),%d1
	ext.w %d1
	move.w %d1,%a1
	move.w %d2,%d1
.Lray:
	add.w %a1,%d1
	cmp.w %d0,%d1
	beq.s .Lbetter
	tst.b (%a0,%d1.w)
	beq.s .Lray
	bra.s .Lskip
.Lbetter:
	move.w %d4,%d1
	add.w %d1,%d1
	cmp.w (%a6,%d1.w),%d7
	bge.w .Lhit
	move.w %d4,%d6
	move.w %d2,%d5
	dbra %d3,.Lnext
.Ldone:
	cmp.b #6,%d6
	blo.s .Lprice
.Lroyal:
	btst #6,(%a3,%d5.w)
	beq.s .Lmiss
	tst.b (%a0,%d5.w)
	beq.s .Lmiss
	cmp.w #20001,%d7
	beq.s .Lhit
	move.w #20001,%d7
	bra.w .Lplay
.Lknight:
	move.w %d2,%d5
	move.w #321,%d6
	bra.s .Lnormal
.Lprice:
	add.w %d6,%d6
	move.w (%a6,%d6.w),%d6
.Lnormal:
	sub.w %d7,%d6
	ble.s .Lhit
	lea 34(%sp),%a1
	cmpa.l %a4,%a1
	beq.s .Lhit
	move.w %d6,%d7
	bra.w .Lplay
.Lmiss:
	moveq #0,%d0
	move.w %a5,%d0
	bra.s .Lout
.Lhit:
	moveq #1,%d0
	sub.w %a5,%d0
.Lout:
	move.b 372(%a0),%d1
	eor.b %d1,%d0
	moveq #0,%d2
.Lundo:
	move.b 1(%sp),%d2
	move.b (%sp),(%a0,%d2.w)
	addq.l #2,%sp
	cmpa.l %a4,%sp
	bne.s .Lundo
.Lreturn:
	movem.l (%sp)+,%d2-%d7/%a2-%a6
	rts
.Lfree:
	moveq #1,%d0
	bra.s .Lreturn
.Lprices:
	.word 1,101,321,331,501,951,20001,1
	.word 1,101,321,331,501,951,20001,1
	.size	see_ge, .-see_ge

| D56 for the original 3.2 table: two 8-byte ways, 16-bit tag.
| 4(sp) board, 8 move:score, 12 depth:flags, 14 ply. D0-D2/A0-A1 scratch.
| All writes come from search with nonnegative depth <= MAX_PLY.
	.text
	.even
	.globl	imprint
	.type	imprint,@function
imprint:
	move.l	g_tt,%d1
	beq.w	.Lim_return
	move.l	4(%sp),%a1
	move.l	440(%a1),%d2
	and.l	g_mask,%d2
	lsl.l	#4,%d2
	add.l	%d1,%d2
	move.l	%d2,%a0
	move.w	444(%a1),%d0
	move.w	12(%sp),%d1
	or.b	g_age,%d1
| Live ways always form a prefix. An empty zero-key hit is equivalent
| to a fresh write: depth 0 cannot be protected, old move is also zero.
	cmp.w	(%a0),%d0
	beq.s	.Lim_hit
	tst.b	7(%a0)
	beq.s	.Lim_new
	cmp.w	8(%a0),%d0
	beq.s	.Lim_hit1
	tst.b	15(%a0)
	beq.s	.Lim_new1
| XOR below four iff the six age bits agree (including wrap).
	move.b	7(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	bhs.s	.Lim_old
	move.b	15(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	bhs.s	.Lim_new1
	bra.s	.Lim_depth
.Lim_old:
	move.b	15(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	blo.s	.Lim_new
.Lim_depth:
	move.b	6(%a0),%d2
	cmp.b	14(%a0),%d2
	bls.s	.Lim_new
.Lim_new1:
	lea	8(%a0),%a0
.Lim_new:
	move.w	%d0,(%a0)+
	move.l	8(%sp),%d0
	bra.s	.Lim_score
.Lim_hit1:
	lea	8(%a0),%a0
.Lim_hit:
	move.w	6(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	bhs.s	.Lim_full
| Signed compare: old depth minus two for non-exact, low byte zero.
| The incoming flags can break a tie but cannot bridge a whole ply.
	clr.b	%d2
	btst	#1,%d1
	beq.s	.Lim_compare
	sub.w	#512,%d2
.Lim_compare:
	cmp.w	%d1,%d2
	ble.s	.Lim_full
	move.w	8(%sp),%d0
	beq.s	.Lim_return
	move.w	%d0,2(%a0)
	rts
.Lim_full:
	addq.l	#2,%a0
	move.l	8(%sp),%d0
	tst.w	8(%sp)
	bne.s	.Lim_score
	swap	%d0
	move.w	(%a0),%d0
	swap	%d0
.Lim_score:
	cmp.w	#28872,%d0
	bgt.s	.Lim_win
	cmp.w	#-28872,%d0
	bge.s	.Lim_pair
	sub.w	14(%sp),%d0
	bra.s	.Lim_pair
.Lim_win:
	add.w	14(%sp),%d0
.Lim_pair:
	move.l	%d0,(%a0)+
	move.w	%d1,(%a0)
.Lim_return:
	rts
	.size	imprint, .-imprint

| Absent keys address zero cells. Arguments:
| moves, scores, count, history, board squares, continuation, 2*k1, 2*k2.
| Both tables put the destination in the high byte, just as a move does.
| d0 and d1 keep long index high words 0 and 1 (tables are 64 KiB apart).
	.text
	.even
	.globl	partition_ch
	.type	partition_ch, @function
partition_ch:
	movem.l	%d2-%d7/%a2-%a6,-(%sp)
	move.l	48(%sp),%a0
	move.l	%a0,%a1
	move.w	58(%sp),%d6		| count > 0; scores = moves - 32768
	move.w	%d6,%d0
	subq.w	#1,%d6
	add.w	%d0,%d0
	lea	(%a0,%d0.w),%a2
	move.l	60(%sp),%a3
	move.l	64(%sp),%a5
	move.l	68(%sp),%a6
	move.w	74(%sp),%d3
	move.w	78(%sp),%d4
	moveq	#0x77,%d7
	moveq	#0,%d0
	moveq	#1,%d1
	swap	%d1
.Lch_loop:
	move.w	(%a0),%d5
	move.w	%d5,%d0
	and.w	#0x7777,%d0
	add.b	%d0,%d0			| to88 << 8 | 2 * from88
	move.w	(%a3,%d0.w),%d2
	add.w	%d2,%d2
	move.w	%d5,%d1
	and.w	%d7,%d1
	move.b	(%a5,%d1.w),%d0		| overwrite origin with piece
	add.b	%d0,%d0			| to88 << 8 | 2 * piece
	move.w	%d0,%d1
	eor.w	%d3,%d0
	eor.w	%d4,%d1
	add.w	(%a6,%d0.l),%d2
	add.w	(%a6,%d1.l),%d2
	asr.w	#2,%d2
	bmi.s	.Lch_neg
	beq.s	.Lch_zero
.Lch_pos:
	move.w	(%a1),(%a0)
	move.w	%d5,(%a1)
	move.w	%d2,-32768(%a1)
	addq.l	#2,%a1
	addq.l	#2,%a0
	dbra	%d6,.Lch_loop
	bra.s	.Lch_done
.Lch_zero:
	addq.l	#2,%a0
	dbra	%d6,.Lch_loop
	bra.s	.Lch_done
.Lch_neg:
	move.w	-(%a2),(%a0)
	move.w	%d5,(%a2)
	move.w	%d2,-32768(%a2)
	dbra	%d6,.Lch_loop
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
