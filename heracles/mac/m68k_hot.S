#include "../engine/nnue_config.h"

#ifdef FAST_PROOF
| Exact Scope port of tt.c. Retro68 volatile registers: d0-d2/a0-a1.
| No calls, no state outside this frame and tt_proof[ply].
	.text
	.even
.pf_bits:
	.word	1,2,4,8,16,32,64,128,256,512,1024,2048,1,2,4,8

| Expand a span-one singleton into its one-bit mask. Nonempty low
| masks are the multi-key span-one form; zero means no dependencies.
	.macro	PF_EXPAND reg
	cmp.w	#0x2000, \reg
	bhs.s	.Lexpanded\@
	tst.w	\reg
	beq.s	.Lexpanded\@
	cmp.w	#0x1000, \reg
	blo.s	.Lone\@
	and.w	#15, \reg
	add.w	\reg, \reg
	move.w	(%a1,\reg\().w), \reg
.Lone\@:
	or.w	#0x1000, \reg
.Lexpanded\@:
	.endm

	.globl	tt_proof_edge
	.type	tt_proof_edge, @function
tt_proof_edge:
	move.l	4(%sp), %a1		| child
	move.w	10(%sp), %d0		| low half of int ply
	add.w	%d0, %d0
	lea	tt_proof, %a0
	adda.w	%d0, %a0
	moveq	#0, %d0
	tst.w	14(%sp)			| cutoff keeps only this child
	bne.s	.pf_child
	move.w	(%a0), %d0
.pf_child:
	tst.b	439(%a1)		| pawn move/capture
	beq.s	.pf_done
	move.w	2(%a0), %d1
	move.w	442(%a1), %d2		| low hash word
	tst.w	%d0
	bne.s	.pf_merge
	tst.w	%d1
	bne.s	.pf_merge
	move.w	%d2, %d0
	and.w	#4095, %d0
	or.w	#0x1000, %d0
.pf_done:
	move.w	%d0, (%a0)
	rts
.pf_merge:
	cmp.w	#0xf000, %d0
	bhi.w	.pf_special
	cmp.w	#0xf000, %d1
	bhi.w	.pf_special
	cmp.w	#0xe000, %d1
	bhs.s	.pf_long
	cmp.w	#0xf000, %d0
	beq.s	.pf_long
	lea	.pf_bits(%pc), %a1
	PF_EXPAND %d0
	PF_EXPAND %d1
	add.w	#0x1000, %d1
	cmp.w	%d1, %d0
	bhs.s	.pf_max
	exg	%d0, %d1
.pf_max:
	and.w	#4095, %d1
	or.w	%d1, %d0
	and.w	#15, %d2
	add.w	%d2, %d2
	or.w	(%a1,%d2.w), %d0
	cmp.w	#0x2000, %d0
	bhs.w	.pf_done
	and.w	#4095, %d0
	bra.w	.pf_done
.pf_long:
	move.w	#0xf000, (%a0)
	rts
.pf_special:
	cmp.w	#0xf200, %d0
	bhs.s	.pf_dirty
	cmp.w	#0xf200, %d1
	bhs.s	.pf_dirty
	cmp.w	#0xf001, %d0
	beq.s	.pf_dirty
	cmp.w	#0xf001, %d1
	beq.s	.pf_dirty
	cmp.w	#0xf100, %d1
	bls.s	.pf_max_need
	subq.w	#1, %d1
.pf_max_need:
	cmp.w	%d1, %d0
	bhs.s	.pf_need
	move.w	%d1, %d0
.pf_need:
	cmp.w	#0xf100, %d0
	beq.s	.pf_long
	bra.w	.pf_done
.pf_dirty:
	move.w	#-1, (%a0)
	rts
	.size	tt_proof_edge, .-tt_proof_edge

	.globl	tt_usable
	.type	tt_usable, @function
tt_usable:
	move.l	8(%sp), %a0		| board
	move.l	4(%sp), %a1		| entry
	moveq	#0, %d0
	move.b	439(%a0), %d0
	cmp.w	#100, %d0
	bhs.s	.pf_no
	move.w	454(%a0), %d2
	cmp.w	#512, %d2
	bhs.s	.pf_no
	move.w	10(%a1), %d1
	sub.w	3528(%a0), %d2		| ply - rep_start
	bcs.s	.pf_pass
	cmp.w	#0xf001, %d1
	bhi.s	.pf_no
	tst.w	%d0
	beq.s	.pf_yes
	tst.w	%d1
	beq.s	.pf_yes
	cmp.w	#0xf001, %d1
	beq.s	.pf_no
	cmp.w	%d2, %d0
	bls.s	.pf_flag
	move.w	%d2, %d0		| known suffix length; clock reloaded below
	bra.s	.pf_flag
.pf_pass:
	add.w	#0xf200, %d0
	cmp.w	%d1, %d0
	beq.s	.pf_yes
.pf_no:
	moveq	#0, %d0
	rts
.pf_yes:
	moveq	#1, %d0
	rts
.pf_flag:
	move.b	9(%a1), %d2
	and.b	#3, %d2
	cmp.b	#2, %d2
	bne.s	.pf_upper
	tst.w	6(%a1)
	ble.s	.pf_yes
	bra.s	.pf_span
.pf_upper:
	cmp.b	#3, %d2
	bne.s	.pf_span
	tst.w	6(%a1)
	bge.s	.pf_yes
.pf_span:
	move.w	%d1, %d2
	rol.w	#4, %d2
	and.w	#15, %d2
	bne.s	.pf_clock
	moveq	#1, %d2
.pf_clock:
	cmp.w	#15, %d2
	beq.s	.pf_no
	add.b	439(%a0), %d2
	cmp.w	#100, %d2
	bhs.s	.pf_no
	cmp.w	#4, %d2
	blo.s	.pf_yes
	move.w	454(%a0), %d2
	add.w	%d2, %d2
	add.w	%d2, %d2
	lea	458(%a0), %a0
	adda.w	%d2, %a0
	lea	.pf_bits(%pc), %a1
	cmp.w	#0x2000, %d1
	bhs.s	.pf_many
	subq.w	#3, %d0
	bmi.s	.pf_yes
	cmp.w	#0x1000, %d1
	blo.s	.pf_mask1
.pf_single:
	move.w	-12(%a0), %d2
	eor.w	%d1, %d2
	and.w	#4095, %d2
	beq.w	.pf_no
	subq.l	#8, %a0
	subq.w	#2, %d0
	bpl.s	.pf_single
	bra.w	.pf_yes
.pf_mask1:
	move.w	-12(%a0), %d2
	and.w	#15, %d2
	add.w	%d2, %d2
	move.w	(%a1,%d2.w), %d2
	and.w	%d1, %d2
	bne.w	.pf_no
	subq.l	#8, %a0
	subq.w	#2, %d0
	bpl.s	.pf_mask1
	bra.w	.pf_yes
.pf_many:
	cmp.w	#0x3000, %d1
	bhs.s	.pf_test
	subq.l	#4, %a0
	subq.w	#1, %d0
.pf_test:
	subq.w	#1, %d0
	bmi.w	.pf_yes
.pf_scan:
	move.w	-4(%a0), %d2
	and.w	#15, %d2
	add.w	%d2, %d2
	move.w	(%a1,%d2.w), %d2
	and.w	%d1, %d2
	bne.w	.pf_no
	subq.l	#4, %a0
	dbra	%d0, .pf_scan
	bra.w	.pf_yes
	.size	tt_usable, .-tt_usable
#endif

#if NNUE_H == 32
#define ACC_B0        64
#define ACC_B1        96
#define ACC_WXOR_OFF  128
#define ACC_BXOR_OFF  129
#define ACC_DW_OFF    130
#define ACC_MVPC_OFF  132
#define ACC_MVFR_OFF  133
#define ACC_MVPR_OFF  134
#define ACC_MVTO_OFF  135
#define ACC_CAPPC_OFF 136
#define ACC_CAPSQ_OFF 137
#define ACC_RKPC_OFF  138
#define ACC_SIZE      144
#define NE_LOOPS      3
#elif NNUE_H == 48
#define ACC_B0        96
#define ACC_B1        128
#define ACC_B2        160
#define ACC_WXOR_OFF  192
#define ACC_BXOR_OFF  193
#define ACC_DW_OFF    194
#define ACC_MVPC_OFF  196
#define ACC_MVFR_OFF  197
#define ACC_MVPR_OFF  198
#define ACC_MVTO_OFF  199
#define ACC_CAPPC_OFF 200
#define ACC_CAPSQ_OFF 201
#define ACC_RKPC_OFF  202
#define ACC_SIZE      208
#define NE_LOOPS      5
#elif NNUE_H == 64
#define ACC_B0        128
#define ACC_B1        160
#define ACC_B2        192
#define ACC_B3        224
#define ACC_WXOR_OFF  256
#define ACC_BXOR_OFF  257
#define ACC_DW_OFF    258
#define ACC_MVPC_OFF  260
#define ACC_MVFR_OFF  261
#define ACC_MVPR_OFF  262
#define ACC_MVTO_OFF  263
#define ACC_CAPPC_OFF 264
#define ACC_CAPSQ_OFF 265
#define ACC_RKPC_OFF  266
#define ACC_SIZE      272
#define NE_LOOPS      7
#else
#error "m68k_hot.S supports NNUE_H == 32, 48, or 64"
#endif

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


| Direction tables (signed bytes) for movegen_tactical
.mt_knight_off:
	.byte	-33, -31, -18, -14, 14, 18, 31, 33
.mt_bishop_off:
	.byte	-17, -15, 15, 17
.mt_rook_off:
	.byte	-16, -1, 1, 16
.mt_queen_off:
	.byte	-17, -16, -15, -1, 1, 15, 16, 17
	.align	2

| ============================================================================
| int movegen_tactical(const Board *b, HMove *moves)
|   4(%sp) = const Board *b
|   8(%sp) = HMove *moves
| ============================================================================
	.globl	movegen_tactical
	.type	movegen_tactical, @function
movegen_tactical:
	movem.l	%d2-%d7/%a2-%a5, -(%sp)	| 10 regs = 40 bytes
	move.l	44(%sp), %a5		| a5 = b
	move.l	48(%sp), %a0		| a0 = out = moves
	lea	64(%a5), %a1		| a1 = b->sq

	moveq	#0, %d4
	move.b	436(%a5), %d4		| d4.w = us (0 or 1)
	move.b	%d4, %d5
	eor.b	#1, %d5
	lsl.b	#3, %d5			| d5.b = them_bit (8 for WHITE, 0 for BLACK)

	| ---- 1. Pawns ----
	lea	290(%a5), %a2		| a2 = b->pwlist[0] (pwcount at +16)
	moveq	#0, %d7
	move.b	16(%a2, %d4.w), %d7	| d7.w = pcnt
	subq.w	#1, %d7
	bmi.w	.mt_king		| skip pawns if pcnt == 0
	move.w	%d4, %d0
	lsl.w	#3, %d0
	add.w	%d0, %a2		| a2 = b->pwlist[us]

	moveq	#0, %d3
	move.b	438(%a5), %d3		| d3.w = ep_sq (0x80 if none)

	tst.w	%d4
	bne.w	.mt_bpawns

	| -- White pawns (fwd = +16, promo_rank = 6 -> from >= 0x60) --
.mt_wp_loop:
	moveq	#0, %d6
	move.b	(%a2)+, %d6		| d6.w = from
	cmp.b	#0x60, %d6
	bhs.s	.mt_wp_promo

	| Normal White pawn captures: from+15 and from+17
	move.w	%d6, %d2
	add.w	#15, %d2		| c1 = from + 15
	move.b	(%a1, %d2.w), %d1
	bgt.s	.mt_wp_c1_piece
	bne.s	.mt_wp_c2		| <0 = offboard
	cmp.w	%d3, %d2		| empty: EP?
	bne.s	.mt_wp_c2
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8008, %d1		| MF_EP
	move.w	%d1, (%a0)+
	bra.s	.mt_wp_c2
.mt_wp_c1_piece:
	and.b	#8, %d1
	cmp.b	%d5, %d1
	bne.s	.mt_wp_c2
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8000, %d1		| MF_CAPTURE
	move.w	%d1, (%a0)+

.mt_wp_c2:
	addq.w	#2, %d2			| c2 = from + 17
	move.b	(%a1, %d2.w), %d1
	bgt.s	.mt_wp_c2_piece
	bne.s	.mt_wp_next
	cmp.w	%d3, %d2
	bne.s	.mt_wp_next
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8008, %d1		| MF_EP
	move.w	%d1, (%a0)+
	bra.s	.mt_wp_next
.mt_wp_c2_piece:
	and.b	#8, %d1
	cmp.b	%d5, %d1
	bne.s	.mt_wp_next
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8000, %d1
	move.w	%d1, (%a0)+
.mt_wp_next:
	dbra	%d7, .mt_wp_loop
	bra.w	.mt_king

.mt_wp_promo:
	move.w	%d6, %d2
	add.w	#16, %d2		| to = from + 16
	tst.b	(%a1, %d2.w)
	bne.s	.mt_wp_pc1
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x0888, %d1		| MF_PROMO_Q
	move.w	%d1, (%a0)+
.mt_wp_pc1:
	subq.w	#1, %d2			| c1 = from + 15
	move.b	(%a1, %d2.w), %d1
	ble.s	.mt_wp_pc2
	and.b	#8, %d1
	cmp.b	%d5, %d1
	bne.s	.mt_wp_pc2
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8888, %d1		| MF_PCAP_Q
	move.w	%d1, (%a0)+
.mt_wp_pc2:
	addq.w	#2, %d2			| c2 = from + 17
	move.b	(%a1, %d2.w), %d1
	ble.s	.mt_wp_next
	and.b	#8, %d1
	cmp.b	%d5, %d1
	bne.s	.mt_wp_next
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8888, %d1
	move.w	%d1, (%a0)+
	dbra	%d7, .mt_wp_loop
	bra.w	.mt_king

	| -- Black pawns (fwd = -16, promo_rank = 1 -> from < 0x20) --
.mt_bpawns:
.mt_bp_loop:
	moveq	#0, %d6
	move.b	(%a2)+, %d6
	cmp.b	#0x20, %d6
	blo.s	.mt_bp_promo

	move.w	%d6, %d2
	sub.w	#17, %d2		| c1 = from - 17
	move.b	(%a1, %d2.w), %d1
	bgt.s	.mt_bp_c1_piece
	bne.s	.mt_bp_c2
	cmp.w	%d3, %d2
	bne.s	.mt_bp_c2
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8008, %d1
	move.w	%d1, (%a0)+
	bra.s	.mt_bp_c2
.mt_bp_c1_piece:
	and.b	#8, %d1
	cmp.b	%d5, %d1
	bne.s	.mt_bp_c2
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8000, %d1
	move.w	%d1, (%a0)+

.mt_bp_c2:
	addq.w	#2, %d2			| c2 = from - 15
	move.b	(%a1, %d2.w), %d1
	bgt.s	.mt_bp_c2_piece
	bne.s	.mt_bp_next
	cmp.w	%d3, %d2
	bne.s	.mt_bp_next
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8008, %d1
	move.w	%d1, (%a0)+
	bra.s	.mt_bp_next
.mt_bp_c2_piece:
	and.b	#8, %d1
	cmp.b	%d5, %d1
	bne.s	.mt_bp_next
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8000, %d1
	move.w	%d1, (%a0)+
.mt_bp_next:
	dbra	%d7, .mt_bp_loop
	bra.s	.mt_king

.mt_bp_promo:
	move.w	%d6, %d2
	sub.w	#16, %d2		| to = from - 16
	tst.b	(%a1, %d2.w)
	bne.s	.mt_bp_pc1
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x0888, %d1
	move.w	%d1, (%a0)+
.mt_bp_pc1:
	subq.w	#1, %d2			| c1 = from - 17
	move.b	(%a1, %d2.w), %d1
	ble.s	.mt_bp_pc2
	and.b	#8, %d1
	cmp.b	%d5, %d1
	bne.s	.mt_bp_pc2
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8888, %d1
	move.w	%d1, (%a0)+
.mt_bp_pc2:
	addq.w	#2, %d2			| c2 = from - 15
	move.b	(%a1, %d2.w), %d1
	ble.s	.mt_bp_next
	and.b	#8, %d1
	cmp.b	%d5, %d1
	bne.s	.mt_bp_next
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8888, %d1
	move.w	%d1, (%a0)+
	dbra	%d7, .mt_bp_loop

	| ---- 2. King captures (nplist[us][0]) ----
.mt_king:
	lea	256(%a5), %a2		| a2 = nplist[0] (npcount at +32)
	moveq	#0, %d7
	move.b	32(%a2, %d4.w), %d7	| d7.w = npcount[us]
	lsl.w	#4, %d4
	add.w	%d4, %a2		| a2 = &nplist[us][0]

	moveq	#0, %d6
	move.b	(%a2)+, %d6		| d6.w = king sq
	move.w	%d6, %d0
	or.w	#0x8000, %d0		| d0.w = from | MF_CAPTURE
	lea	.mt_queen_off(%pc), %a3
	moveq	#7, %d4
.mt_k_loop:
	move.b	(%a3)+, %d2
	ext.w	%d2
	add.w	%d6, %d2
	move.b	(%a1, %d2.w), %d1
	ble.s	.mt_k_next
	and.b	#8, %d1
	cmp.b	%d5, %d1
	bne.s	.mt_k_next
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d0, %d1
	move.w	%d1, (%a0)+
.mt_k_next:
	dbra	%d4, .mt_k_loop

	| ---- 3. Other non-pawns (nplist[us][1..npcount-1]) ----
	subq.w	#2, %d7			| remaining non-king pieces = npcount - 1; dbra count = npcount - 2
	bmi.w	.mt_done

.mt_np_loop:
	moveq	#0, %d6
	move.b	(%a2)+, %d6		| d6.w = from
	move.w	%d6, %d0
	or.w	#0x8000, %d0		| d0.w = from | MF_CAPTURE
	move.b	(%a1, %d6.w), %d1
	and.b	#7, %d1			| pt = PC_TYPE(sq[from])
	cmp.b	#2, %d1			| PT_KNIGHT?
	beq.s	.mt_knight
	cmp.b	#3, %d1			| PT_BISHOP?
	beq.s	.mt_bishop
	cmp.b	#4, %d1			| PT_ROOK?
	beq.s	.mt_rook
	| PT_QUEEN (8 dirs)
	lea	.mt_queen_off(%pc), %a3
	moveq	#7, %d4
	bra.s	.mt_slider
.mt_bishop:
	lea	.mt_bishop_off(%pc), %a3
	moveq	#3, %d4
	bra.s	.mt_slider
.mt_rook:
	lea	.mt_rook_off(%pc), %a3
	moveq	#3, %d4

.mt_slider:
.mt_dir_loop:
	move.b	(%a3)+, %d3
	ext.w	%d3			| d3.w = step
	move.w	%d6, %d2		| to = from
.mt_ray:
	add.w	%d3, %d2		| 4 cyc: to += step
	move.b	(%a1, %d2.w), %d1	| 14 cyc: cap = sq[to] (sets Z & N)
	beq.s	.mt_ray			| 10 cyc: empty -> keep sliding!
	bmi.s	.mt_next_dir		| 8 cyc: 0x80 offboard -> next dir
	and.b	#8, %d1
	cmp.b	%d5, %d1
	bne.s	.mt_next_dir
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d0, %d1
	move.w	%d1, (%a0)+
.mt_next_dir:
	dbra	%d4, .mt_dir_loop
	dbra	%d7, .mt_np_loop
	bra.s	.mt_done

.mt_knight:
	lea	.mt_knight_off(%pc), %a3
	moveq	#7, %d4
.mt_n_loop:
	move.b	(%a3)+, %d2
	ext.w	%d2
	add.w	%d6, %d2
	move.b	(%a1, %d2.w), %d1
	ble.s	.mt_n_next
	and.b	#8, %d1
	cmp.b	%d5, %d1
	bne.s	.mt_n_next
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d0, %d1
	move.w	%d1, (%a0)+
.mt_n_next:
	dbra	%d4, .mt_n_loop
	dbra	%d7, .mt_np_loop

.mt_done:
	move.l	%a0, %d0
	sub.l	48(%sp), %d0		| bytes written
	lsr.l	#1, %d0			| / sizeof(HMove)
	movem.l	(%sp)+, %d2-%d7/%a2-%a5
	rts
	.size	movegen_tactical, .-movegen_tactical


| ============================================================================
| uint8_t find_lva(const uint8_t *occ, const Board *b, int sq, int side, uint8_t *out_pt)
|   4(%sp)  = occ (pointer to b->sq with 64-byte 0x80 guards)
|   8(%sp)  = b
|   14(%sp) = int16 sq
|   18(%sp) = int16 side (0 or 1)
|   20(%sp) = uint8_t *out_pt
| ============================================================================
	.globl	find_lva
	.type	find_lva, @function
find_lva:
	move.l	4(%sp), %a0		| a0 = occ
	move.w	14(%sp), %d0		| d0.w = sq
	move.w	18(%sp), %d1		| d1.w = side

	| 1. Pawn attackers (cheapest -> immediate return, ZERO callee regs saved!)
	tst.w	%d1
	bne.s	.flva_bpawn
	cmp.b	#1, -17(%a0, %d0.w)
	bne.s	.flva_wp2
	move.l	20(%sp), %a1
	move.b	#1, (%a1)
	sub.w	#17, %d0
	and.l	#0xFF, %d0
	rts
.flva_wp2:
	cmp.b	#1, -15(%a0, %d0.w)
	bne.s	.flva_np
	move.l	20(%sp), %a1
	move.b	#1, (%a1)
	sub.w	#15, %d0
	and.l	#0xFF, %d0
	rts
.flva_bpawn:
	cmp.b	#9, 17(%a0, %d0.w)
	bne.s	.flva_bp2
	move.l	20(%sp), %a1
	move.b	#1, (%a1)
	add.w	#17, %d0
	and.l	#0xFF, %d0
	rts
.flva_bp2:
	cmp.b	#9, 15(%a0, %d0.w)
	bne.s	.flva_np
	move.l	20(%sp), %a1
	move.b	#1, (%a1)
	add.w	#15, %d0
	and.l	#0xFF, %d0
	rts

	| 2. Non-pawn scan
.flva_np:
	movem.l	%d2-%d6/%a2-%a3, -(%sp)	| 7 regs = 28 bytes
	move.l	36(%sp), %a1		| a1 = b (8 + 28)
	lea	256(%a1), %a2		| nplist[0] (npcount at +32)
	moveq	#0, %d3
	move.b	32(%a2, %d1.w), %d3	| cnt = npcount[side]
	move.w	#0x80, %d5		| d5.w = best_sq = SQ_NONE
	moveq	#7, %d6			| d6.b = best_pt = 7
	subq.w	#1, %d3
	bmi.w	.flva_done
	lsl.w	#4, %d1
	add.w	%d1, %a2		| a2 = nplist[side]
	lea	DELTA_ATK+128, %a3
	sub.w	%d0, %a3		| a3 = DELTA_ATK + 128 - sq
	lea	PC_ATK_BIT, %a1		| a1 = PC_ATK_BIT
	moveq	#0, %d2

.flva_loop:
	move.b	(%a2)+, %d2		| d2.w = psq
	move.b	(%a3, %d2.w), %d1	| mask = atk_row[psq]
	bne.s	.flva_cand
.flva_next:
	dbra	%d3, .flva_loop
	bra.s	.flva_done

.flva_cand:
	moveq	#0, %d4
	move.b	(%a0, %d2.w), %d4	| pc = occ[psq]
	beq.s	.flva_next		| piece already captured in SEE sim
	and.b	(%a1, %d4.w), %d1	| mask & PC_ATK_BIT[pc]
	beq.s	.flva_next
	and.b	#7, %d4			| pt = pc & 7
	cmp.b	%d6, %d4		| pt < best_pt?
	bhs.s	.flva_next
	cmp.b	#3, %d4			| < PT_BISHOP (N=2)?
	blo.s	.flva_upd
	cmp.b	#5, %d4			| > PT_QUEEN (K=6)?
	bhi.s	.flva_upd

	| Slider ray walk
	move.w	%d0, %d1
	sub.w	%d2, %d1		| sq - psq
	lea	DELTA_STEP+128, %a1
	move.b	(%a1, %d1.w), %d1
	ext.w	%d1			| d1.w = step
	move.w	%d1, %a1		| a1 = sign-extended step
	move.w	%d2, %d1		| cur = psq
.flva_ray:
	add.w	%a1, %d1		| cur += step
	cmp.w	%d0, %d1
	beq.s	.flva_unblk
	tst.b	(%a0, %d1.w)
	beq.s	.flva_ray
	lea	PC_ATK_BIT, %a1		| restore PC_ATK_BIT
	dbra	%d3, .flva_loop
	bra.s	.flva_done

.flva_unblk:
	lea	PC_ATK_BIT, %a1		| restore PC_ATK_BIT
.flva_upd:
	move.b	%d4, %d6		| best_pt = pt
	move.w	%d2, %d5		| best_sq = psq
	cmp.b	#2, %d6			| PT_KNIGHT? Can't beat Knight!
	beq.s	.flva_done
	dbra	%d3, .flva_loop

.flva_done:
	move.l	48(%sp), %a1		| out_pt (20 + 28)
	move.b	%d6, (%a1)
	moveq	#0, %d0
	move.b	%d5, %d0
	movem.l	(%sp)+, %d2-%d6/%a2-%a3
	rts
	.size	find_lva, .-find_lva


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
	ble.w	movegen_tactical	| tail-call movegen_tactical directly!

	movem.l	%d2-%d7/%a2-%a6, -(%sp)	| 11 regs = 44 bytes
	move.l	48(%sp), %a5		| a5 = b (4 + 44)
	move.l	52(%sp), %a0		| a0 = out = moves (8 + 44)
	lea	64(%a5), %a1		| a1 = b->sq

	moveq	#0, %d4
	move.b	436(%a5), %d4		| d4.w = us (0 or 1)
	move.w	%d4, %d5
	eor.w	#1, %d5			| d5.w = them

	| ---- 1. Queen promotions (scan pwlist[us]) ----
	lea	290(%a5), %a2		| pwlist[0] (pwcount at +16)
	moveq	#0, %d7
	move.b	16(%a2, %d4.w), %d7	| pcnt
	subq.w	#1, %d7
	bmi.w	.mtq_targets
	move.w	%d4, %d0
	lsl.w	#3, %d0
	add.w	%d0, %a2		| pwlist[us]
	tst.w	%d4
	bne.s	.mtq_bp_loop

	| White promo pawns (from >= 0x60)
.mtq_wp_loop:
	moveq	#0, %d6
	move.b	(%a2)+, %d6
	cmp.b	#0x60, %d6
	blo.s	.mtq_wp_next
	move.w	%d6, %d2
	add.w	#16, %d2
	tst.b	(%a1, %d2.w)
	bne.s	.mtq_wp_c1
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x0888, %d1		| MF_PROMO_Q
	move.w	%d1, (%a0)+
.mtq_wp_c1:
	subq.w	#1, %d2
	move.b	(%a1, %d2.w), %d1
	ble.s	.mtq_wp_c2
	btst	#3, %d1			| Black piece has bit 3 set!
	beq.s	.mtq_wp_c2
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8888, %d1
	move.w	%d1, (%a0)+
.mtq_wp_c2:
	addq.w	#2, %d2
	move.b	(%a1, %d2.w), %d1
	ble.s	.mtq_wp_next
	btst	#3, %d1
	beq.s	.mtq_wp_next
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8888, %d1
	move.w	%d1, (%a0)+
.mtq_wp_next:
	dbra	%d7, .mtq_wp_loop
	bra.s	.mtq_targets

	| Black promo pawns (from < 0x20)
.mtq_bp_loop:
	moveq	#0, %d6
	move.b	(%a2)+, %d6
	cmp.b	#0x20, %d6
	bhs.s	.mtq_bp_next
	move.w	%d6, %d2
	sub.w	#16, %d2
	tst.b	(%a1, %d2.w)
	bne.s	.mtq_bp_c1
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x0888, %d1
	move.w	%d1, (%a0)+
.mtq_bp_c1:
	subq.w	#1, %d2
	move.b	(%a1, %d2.w), %d1
	ble.s	.mtq_bp_c2
	btst	#3, %d1			| White piece has bit 3 clear!
	bne.s	.mtq_bp_c2
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8888, %d1
	move.w	%d1, (%a0)+
.mtq_bp_c2:
	addq.w	#2, %d2
	move.b	(%a1, %d2.w), %d1
	ble.s	.mtq_bp_next
	btst	#3, %d1
	bne.s	.mtq_bp_next
	move.w	%d2, %d1
	lsl.w	#8, %d1
	or.w	%d6, %d1
	or.w	#0x8888, %d1
	move.w	%d1, (%a0)+
.mtq_bp_next:
	dbra	%d7, .mtq_bp_loop

	| ---- 2. Target-first captures of enemy non-pawns (nplist[them][1..ecnt-1]) ----
.mtq_targets:
	lea	256(%a5), %a2		| nplist[0] (npcount at +32)
	moveq	#0, %d7
	move.b	32(%a2, %d5.w), %d7	| ecnt = npcount[them]
	subq.w	#2, %d7			| skip king (index 0); dbra count = ecnt - 2
	bmi.w	.mtq_done

	move.w	%d5, %d0
	lsl.w	#4, %d0
	lea	1(%a2, %d0.w), %a4	| a4 = &nplist[them][1]

	moveq	#0, %d6
	move.b	32(%a2, %d4.w), %d6	| ocnt = npcount[us]
	subq.w	#1, %d6			| d6.w = ocnt - 1 (dbra count for inner loop)
	move.w	%d4, %d0
	lsl.w	#4, %d0
	lea	(%a2, %d0.w), %a6	| a6 = &nplist[us][0]

	| Keep: a0=out, a1=b->sq, a4=enp ptr, a5=b (not needed anymore -> use a5=PC_ATK_BIT!),
	|       a6=our_np base, d4.w=us, d6.w=ocnt-1, d7.w=ecnt-2
	lea	PC_ATK_BIT, %a5

.mtq_t_loop:
	moveq	#0, %d0
	move.b	(%a4)+, %d0		| d0.w = tsq
	move.b	(%a1, %d0.w), %d1
	and.b	#7, %d1			| vpt
	cmp.b	59(%sp), %d1		| low byte of min_vic_pt (15 + 44 = 59)
	blo.w	.mtq_t_next

	| Precompute cap_to = (tsq << 8) | 0x8000 in d5.w!
	move.w	%d0, %d5
	lsl.w	#8, %d5
	or.w	#0x8000, %d5

	| Pawn captures onto tsq (skip promo rank since promos emitted above!)
	| Note: a1 = b->sq = b + 64, so b->side (offset 436) is at 372(%a1)!
	tst.b	372(%a1)
	bne.s	.mtq_bp_cap
	| White pawn captures: tsq - 17, tsq - 15 (skip if tsq >= 0x70, i.e., pawn on rank 6!)
	cmp.b	#0x70, %d0
	bhs.s	.mtq_np_scan
	cmp.b	#1, -17(%a1, %d0.w)
	bne.s	.mtq_wp_cap2
	move.w	%d0, %d1
	sub.w	#17, %d1
	or.w	%d5, %d1
	move.w	%d1, (%a0)+
.mtq_wp_cap2:
	cmp.b	#1, -15(%a1, %d0.w)
	bne.s	.mtq_np_scan
	move.w	%d0, %d1
	sub.w	#15, %d1
	or.w	%d5, %d1
	move.w	%d1, (%a0)+
	bra.s	.mtq_np_scan

.mtq_bp_cap:
	| Black pawn captures: tsq + 15, tsq + 17 (skip if tsq < 0x10, i.e., pawn on rank 1!)
	cmp.b	#0x10, %d0
	blo.s	.mtq_np_scan
	cmp.b	#9, 15(%a1, %d0.w)
	bne.s	.mtq_bp_cap2
	move.w	%d0, %d1
	add.w	#15, %d1
	or.w	%d5, %d1
	move.w	%d1, (%a0)+
.mtq_bp_cap2:
	cmp.b	#9, 17(%a1, %d0.w)
	bne.s	.mtq_np_scan
	move.w	%d0, %d1
	add.w	#17, %d1
	or.w	%d5, %d1
	move.w	%d1, (%a0)+

	| Non-pawn captures onto tsq (d0.w) via DELTA_ATK
.mtq_np_scan:
	move.l	%a6, %a2		| a2 = &nplist[us][0]
	move.w	%d6, %d3		| d3.w = ocnt - 1
	bmi.s	.mtq_t_next
	lea	DELTA_ATK+128, %a3
	sub.w	%d0, %a3		| a3 = DELTA_ATK + 128 - tsq
	moveq	#0, %d2

.mtq_o_loop:
	move.b	(%a2)+, %d2		| d2.w = fsq
	move.b	(%a3, %d2.w), %d1	| mask
	bne.s	.mtq_o_cand
.mtq_o_next:
	dbra	%d3, .mtq_o_loop
	bra.s	.mtq_t_next

.mtq_o_cand:
	moveq	#0, %d4
	move.b	(%a1, %d2.w), %d4	| pc = sq[fsq]
	and.b	(%a5, %d4.w), %d1	| mask & PC_ATK_BIT[pc]
	beq.s	.mtq_o_next
	and.b	#7, %d4			| pt
	cmp.b	#3, %d4
	blo.s	.mtq_o_emit
	cmp.b	#5, %d4
	bhi.s	.mtq_o_emit

	| Slider ray walk from fsq (d2.w) to tsq (d0.w)
	move.w	%d0, %d1
	sub.w	%d2, %d1		| tsq - fsq
	lea	DELTA_STEP+128, %a5
	move.b	(%a5, %d1.w), %d4
	ext.w	%d4			| step
	lea	PC_ATK_BIT, %a5		| restore PC_ATK_BIT
	move.w	%d2, %d1		| cur = fsq
.mtq_ray:
	add.w	%d4, %d1
	cmp.w	%d0, %d1
	beq.s	.mtq_o_emit
	tst.b	(%a1, %d1.w)
	beq.s	.mtq_ray
	dbra	%d3, .mtq_o_loop
	bra.s	.mtq_t_next

.mtq_o_emit:
	move.w	%d2, %d1
	or.w	%d5, %d1		| fsq | (tsq << 8) | 0x8000
	move.w	%d1, (%a0)+
	dbra	%d3, .mtq_o_loop

.mtq_t_next:
	dbra	%d7, .mtq_t_loop

.mtq_done:
	move.l	%a0, %d0
	sub.l	52(%sp), %d0
	lsr.l	#1, %d0
	movem.l	(%sp)+, %d2-%d7/%a2-%a6
	rts
	.size	movegen_tactical_q, .-movegen_tactical_q


| ============================================================================
| 68K-NNUE SWAR-32 + RAM-LUT MC68000 Assembly Kernels (H=32 -> 16 SWAR-32 longs)
| ============================================================================

| void nnue_upd_quiet_m68k(int32_t *dst, const int32_t *src,
|                          const int32_t *w_sub, const int32_t *w_add)
|   4(%sp)  = dst
|   8(%sp)  = src
|   12(%sp) = w_sub
|   16(%sp) = w_add
	.globl	nnue_upd_quiet_m68k
	.type	nnue_upd_quiet_m68k, @function
nnue_upd_quiet_m68k:
	movem.l	%d2-%d7/%a2-%a3, -(%sp)	| 8 regs = 32 bytes
	move.l	36(%sp), %a3		| a3 = dst
	move.l	40(%sp), %a0		| a0 = src
	move.l	44(%sp), %a1		| a1 = w_sub
	move.l	48(%sp), %a2		| a2 = w_add

	| Chunk 0: 8 SWAR-32 longs (16 neurons!)
	movem.l	(%a0)+, %d0-%d7
	sub.l	(%a1)+, %d0
	sub.l	(%a1)+, %d1
	sub.l	(%a1)+, %d2
	sub.l	(%a1)+, %d3
	sub.l	(%a1)+, %d4
	sub.l	(%a1)+, %d5
	sub.l	(%a1)+, %d6
	sub.l	(%a1)+, %d7
	add.l	(%a2)+, %d0
	add.l	(%a2)+, %d1
	add.l	(%a2)+, %d2
	add.l	(%a2)+, %d3
	add.l	(%a2)+, %d4
	add.l	(%a2)+, %d5
	add.l	(%a2)+, %d6
	add.l	(%a2)+, %d7
	movem.l	%d0-%d7, (%a3)

	| Chunk 1: 8 SWAR-32 longs (16 neurons!)
	movem.l	(%a0)+, %d0-%d7
	sub.l	(%a1)+, %d0
	sub.l	(%a1)+, %d1
	sub.l	(%a1)+, %d2
	sub.l	(%a1)+, %d3
	sub.l	(%a1)+, %d4
	sub.l	(%a1)+, %d5
	sub.l	(%a1)+, %d6
	sub.l	(%a1)+, %d7
	add.l	(%a2)+, %d0
	add.l	(%a2)+, %d1
	add.l	(%a2)+, %d2
	add.l	(%a2)+, %d3
	add.l	(%a2)+, %d4
	add.l	(%a2)+, %d5
	add.l	(%a2)+, %d6
	add.l	(%a2)+, %d7
	movem.l	%d0-%d7, 32(%a3)

#if NNUE_H >= 48
	| Chunk 2: 8 SWAR-32 longs (16 more neurons -> 48!)
	movem.l	(%a0)+, %d0-%d7
	sub.l	(%a1)+, %d0
	sub.l	(%a1)+, %d1
	sub.l	(%a1)+, %d2
	sub.l	(%a1)+, %d3
	sub.l	(%a1)+, %d4
	sub.l	(%a1)+, %d5
	sub.l	(%a1)+, %d6
	sub.l	(%a1)+, %d7
	add.l	(%a2)+, %d0
	add.l	(%a2)+, %d1
	add.l	(%a2)+, %d2
	add.l	(%a2)+, %d3
	add.l	(%a2)+, %d4
	add.l	(%a2)+, %d5
	add.l	(%a2)+, %d6
	add.l	(%a2)+, %d7
	movem.l	%d0-%d7, 64(%a3)
#endif
#if NNUE_H >= 64
	| Chunk 3: 8 SWAR-32 longs (16 more neurons -> 64!)
	movem.l	(%a0)+, %d0-%d7
	sub.l	(%a1)+, %d0
	sub.l	(%a1)+, %d1
	sub.l	(%a1)+, %d2
	sub.l	(%a1)+, %d3
	sub.l	(%a1)+, %d4
	sub.l	(%a1)+, %d5
	sub.l	(%a1)+, %d6
	sub.l	(%a1)+, %d7
	add.l	(%a2)+, %d0
	add.l	(%a2)+, %d1
	add.l	(%a2)+, %d2
	add.l	(%a2)+, %d3
	add.l	(%a2)+, %d4
	add.l	(%a2)+, %d5
	add.l	(%a2)+, %d6
	add.l	(%a2)+, %d7
	movem.l	%d0-%d7, 96(%a3)
#endif

	movem.l	(%sp)+, %d2-%d7/%a2-%a3
	rts
	.size	nnue_upd_quiet_m68k, .-nnue_upd_quiet_m68k


| void nnue_upd_cap_m68k(int32_t *dst, const int32_t *src,
|                        const int32_t *w_sub1, const int32_t *w_add,
|                        const int32_t *w_sub2)
|   4(%sp)  = dst
|   8(%sp)  = src
|   12(%sp) = w_sub1
|   16(%sp) = w_add
|   20(%sp) = w_sub2
	.globl	nnue_upd_cap_m68k
	.type	nnue_upd_cap_m68k, @function
nnue_upd_cap_m68k:
	movem.l	%d2-%d7/%a2-%a4, -(%sp)	| 9 regs = 36 bytes
	move.l	40(%sp), %a3		| a3 = dst
	move.l	44(%sp), %a0		| a0 = src
	move.l	48(%sp), %a1		| a1 = w_sub1
	move.l	52(%sp), %a2		| a2 = w_add
	move.l	56(%sp), %a4		| a4 = w_sub2

	| Chunk 0: 8 SWAR-32 longs (16 neurons!)
	movem.l	(%a0)+, %d0-%d7
	sub.l	(%a1)+, %d0
	sub.l	(%a1)+, %d1
	sub.l	(%a1)+, %d2
	sub.l	(%a1)+, %d3
	sub.l	(%a1)+, %d4
	sub.l	(%a1)+, %d5
	sub.l	(%a1)+, %d6
	sub.l	(%a1)+, %d7
	add.l	(%a2)+, %d0
	add.l	(%a2)+, %d1
	add.l	(%a2)+, %d2
	add.l	(%a2)+, %d3
	add.l	(%a2)+, %d4
	add.l	(%a2)+, %d5
	add.l	(%a2)+, %d6
	add.l	(%a2)+, %d7
	sub.l	(%a4)+, %d0
	sub.l	(%a4)+, %d1
	sub.l	(%a4)+, %d2
	sub.l	(%a4)+, %d3
	sub.l	(%a4)+, %d4
	sub.l	(%a4)+, %d5
	sub.l	(%a4)+, %d6
	sub.l	(%a4)+, %d7
	movem.l	%d0-%d7, (%a3)

	| Chunk 1: 8 SWAR-32 longs (16 neurons!)
	movem.l	(%a0)+, %d0-%d7
	sub.l	(%a1)+, %d0
	sub.l	(%a1)+, %d1
	sub.l	(%a1)+, %d2
	sub.l	(%a1)+, %d3
	sub.l	(%a1)+, %d4
	sub.l	(%a1)+, %d5
	sub.l	(%a1)+, %d6
	sub.l	(%a1)+, %d7
	add.l	(%a2)+, %d0
	add.l	(%a2)+, %d1
	add.l	(%a2)+, %d2
	add.l	(%a2)+, %d3
	add.l	(%a2)+, %d4
	add.l	(%a2)+, %d5
	add.l	(%a2)+, %d6
	add.l	(%a2)+, %d7
	sub.l	(%a4)+, %d0
	sub.l	(%a4)+, %d1
	sub.l	(%a4)+, %d2
	sub.l	(%a4)+, %d3
	sub.l	(%a4)+, %d4
	sub.l	(%a4)+, %d5
	sub.l	(%a4)+, %d6
	sub.l	(%a4)+, %d7
	movem.l	%d0-%d7, 32(%a3)

#if NNUE_H >= 48
	| Chunk 2: 8 SWAR-32 longs (16 more neurons -> 48!)
	movem.l	(%a0)+, %d0-%d7
	sub.l	(%a1)+, %d0
	sub.l	(%a1)+, %d1
	sub.l	(%a1)+, %d2
	sub.l	(%a1)+, %d3
	sub.l	(%a1)+, %d4
	sub.l	(%a1)+, %d5
	sub.l	(%a1)+, %d6
	sub.l	(%a1)+, %d7
	add.l	(%a2)+, %d0
	add.l	(%a2)+, %d1
	add.l	(%a2)+, %d2
	add.l	(%a2)+, %d3
	add.l	(%a2)+, %d4
	add.l	(%a2)+, %d5
	add.l	(%a2)+, %d6
	add.l	(%a2)+, %d7
	sub.l	(%a4)+, %d0
	sub.l	(%a4)+, %d1
	sub.l	(%a4)+, %d2
	sub.l	(%a4)+, %d3
	sub.l	(%a4)+, %d4
	sub.l	(%a4)+, %d5
	sub.l	(%a4)+, %d6
	sub.l	(%a4)+, %d7
	movem.l	%d0-%d7, 64(%a3)
#endif
#if NNUE_H >= 64
	| Chunk 3: 8 SWAR-32 longs (16 more neurons -> 64!)
	movem.l	(%a0)+, %d0-%d7
	sub.l	(%a1)+, %d0
	sub.l	(%a1)+, %d1
	sub.l	(%a1)+, %d2
	sub.l	(%a1)+, %d3
	sub.l	(%a1)+, %d4
	sub.l	(%a1)+, %d5
	sub.l	(%a1)+, %d6
	sub.l	(%a1)+, %d7
	add.l	(%a2)+, %d0
	add.l	(%a2)+, %d1
	add.l	(%a2)+, %d2
	add.l	(%a2)+, %d3
	add.l	(%a2)+, %d4
	add.l	(%a2)+, %d5
	add.l	(%a2)+, %d6
	add.l	(%a2)+, %d7
	sub.l	(%a4)+, %d0
	sub.l	(%a4)+, %d1
	sub.l	(%a4)+, %d2
	sub.l	(%a4)+, %d3
	sub.l	(%a4)+, %d4
	sub.l	(%a4)+, %d5
	sub.l	(%a4)+, %d6
	sub.l	(%a4)+, %d7
	movem.l	%d0-%d7, 96(%a3)
#endif

	movem.l	(%sp)+, %d2-%d7/%a2-%a4
	rts
	.size	nnue_upd_cap_m68k, .-nnue_upd_cap_m68k


| int32_t nnue_eval_m68k(const int32_t *acc_us, const int32_t *acc_th,
|                        const int16_t *lut_bkt, int32_t bias)
| 4x unrolled loops + SWAR-32 bit-31 sign fast-skip (skips hi<=0 without add/swap/tst!).
| ZERO MULS! Uses ADDA.W into %a3 for single-instruction 16->32 sign-extended accumulate!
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
	| Zero-cycle QA=128 interleaved pair RAM-LUT: [pair][q 0..127][lo=0, hi=2] (512 B/pair).
	| Pre-quadrupled SWAR-32 accumulators (4*w) -> even 4-byte offsets 0,4,...,508!
	movem.l	%d2-%d4/%a2-%a3, -(%sp)	| 5 regs = 20 bytes
	move.l	24(%sp), %a0		| a0 = acc_us
	move.l	28(%sp), %a2		| a2 = acc_th
	move.l	32(%sp), %a1		| a1 = lut_bkt (pair 0)
	move.l	36(%sp), %a3		| a3 = 32-bit running sum = bias

	move.w	#508, %d3
	move.w	#512, %d4

	.macro	NE_PAIR_Q128
	move.l	(%a0)+, %d0		| sign set for hi<0 or (hi==0 and lo<0)
	bmi.s	.Lq_nohi_\@
	tst.w	%d0
	bmi.s	.Lq_hip1_\@
	cmp.w	%d3, %d0
	ble.s	.Lq_lok1_\@
	move.w	%d3, %d0
.Lq_lok1_\@:
	adda.w	0(%a1, %d0.w), %a3
	swap	%d0
	bra.s	.Lq_hido_\@
.Lq_hip1_\@:
	swap	%d0
	addq.w	#1, %d0
.Lq_hido_\@:
	cmp.w	%d3, %d0
	ble.s	.Lq_hok_\@
	move.w	%d3, %d0
.Lq_hok_\@:
	adda.w	2(%a1, %d0.w), %a3
	bra.s	.Lq_nx_\@
.Lq_nohi_\@:
	tst.w	%d0
	ble.s	.Lq_nx_\@
	cmp.w	%d3, %d0
	ble.s	.Lq_lok2_\@
	move.w	%d3, %d0
.Lq_lok2_\@:
	adda.w	0(%a1, %d0.w), %a3
.Lq_nx_\@:
	adda.w	%d4, %a1
	.endm

	| Perspective 1: NNUE_H2 SWAR-32 longs (4x unrolled)
	moveq	#NE_LOOPS, %d2
.nq_loop1:
	NE_PAIR_Q128
	NE_PAIR_Q128
	NE_PAIR_Q128
	NE_PAIR_Q128
	dbra	%d2, .nq_loop1

	| Perspective 2: NNUE_H2 SWAR-32 longs (4x unrolled)
	move.l	%a2, %a0
	moveq	#NE_LOOPS, %d2
.nq_loop2:
	NE_PAIR_Q128
	NE_PAIR_Q128
	NE_PAIR_Q128
	NE_PAIR_Q128
	dbra	%d2, .nq_loop2

	move.l	%a3, %d0
	movem.l	(%sp)+, %d2-%d4/%a2-%a3
	rts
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
| Score eval_position(const Board *b)
| Pure MC68000 fast path for middlegame/opening (phase > 6, ~85% of all evals!):
|   - Cache HIT (~40%): ZERO callee-saved regs pushed (~65 cycles total!)
|   - Cache MISS: inline dirty check -> nnue_apply_both_m68k -> nnue_eval_m68k -> store cache!
|   - Endgame (phase <= 6): tail-jumps to eval_position_eg_c(b) (KPK + pawnless + scaling).
| ============================================================================
	.globl	eval_position
	.type	eval_position, @function
eval_position:
	move.l	4(%sp), %a0		| a0 = b
	cmp.b	#6, 446(%a0)		| b->phase <= 6? (signed int8_t)
	bgt.s	.ev_mg
	jmp	eval_position_eg_c
.ev_mg:
#ifdef EVAL_DIRECT
	move.l	440(%a0), %d0
	and.l	#131071, %d0
	move.l	%d0, %d1
	add.l	%d0, %d0
	add.l	%d1, %d0
	add.l	%d0, %d0		| index * 6
#else
	moveq	#0, %d0
	move.w	442(%a0), %d0		| low 16 bits of big-endian b->hash
#if defined(TT_TRAIL) || defined(TT_WITNESS)
	cmp.w	#54613, %d0
	blo.s	.ev_double
	add.l	#54613, %d0
	move.l	%d0, %d1
	add.l	%d0, %d0
	add.l	%d1, %d0
	add.l	%d0, %d0
	bra.s	.ev_add
.ev_double:
#endif
	move.l	%d0, %d1
	add.l	%d0, %d0
	add.l	%d1, %d0
	lsl.l	#2, %d0			| index * 12 (two six-byte entries)
#endif
.ev_add:
	lea	g_eval_tt, %a1
	adda.l	%d0, %a1		| a1 = ee
	move.l	440(%a0), %d1
	move.w	444(%a0), %d1		| high 16 bits of hash, then hash_hi
	tst.l	%d1
	beq.s	.ev_miss
	cmp.l	(%a1), %d1
#ifndef EVAL_DIRECT
	beq.s	.ev_hit
#if defined(TT_TRAIL) || defined(TT_WITNESS)
	cmpa.l	#g_eval_tt+655356, %a1
	bhs.s	.ev_miss
#endif
	cmp.l	6(%a1), %d1
	bne.s	.ev_miss
	move.w	10(%a1), %d0
	move.l	(%a1), 6(%a1)
	move.w	4(%a1), 10(%a1)
	move.l	%d1, (%a1)
	move.w	%d0, 4(%a1)
.ev_hit:
#else
	bne.s	.ev_miss
#endif
	move.w	4(%a1), %d0
	ext.l	%d0
	rts

.ev_miss:
	movem.l	%d3/%a2-%a4, -(%sp)	| 4 regs = 16 bytes
	move.l	%a0, %a2		| a2 = b
	move.l	%a1, %a4		| a4 = ee
	move.l	%d1, %d3

	move.l	450(%a2), %d0		| cur = b->acc
	beq.s	.ev_sync_slow
	move.l	%d0, %a3
	tst.w	ACC_DW_OFF(%a3)		| (dirty_w | dirty_b) == 0?
	beq.s	.ev_synced
	cmp.w	#0x0101, ACC_DW_OFF(%a3)
	bne.s	.ev_sync_slow
	lea	g_nnue_acc, %a0
	cmpa.l	%a0, %a3		| cur > g_nnue_acc?
	bls.s	.ev_sync_slow
	tst.w	-14(%a3)		| (cur[-1].dirty_w | cur[-1].dirty_b) == 0?
	bne.s	.ev_sync_slow
	tst.b	ACC_RKPC_OFF(%a3)	| cur->rk_pc == 0?
	bne.s	.ev_sync_slow
	move.l	%a3, -(%sp)
	pea	-ACC_SIZE(%a3)
	jsr	nnue_apply_both_m68k
	addq.l	#8, %sp
	bra.s	.ev_synced

.ev_sync_slow:
	move.l	%a2, -(%sp)
	jsr	nnue_sync_slow
	addq.l	#4, %sp
	move.l	%d0, %a3

.ev_synced:
	moveq	#0, %d0
	move.b	446(%a2), %d0		| b->phase (> 6)
	cmp.w	#24, %d0
	ble.s	.ev_pok
	moveq	#24, %d0
.ev_pok:
	lea	NNUE_PHASE_BKT, %a0
	move.b	(%a0, %d0.w), %d0	| bkt (0..7; high byte stays 0!)
#if NNUE_N_BUCKETS == 12
	cmp.b	#4, %d0
	blo.s	.ev_bkt_ok
	move.b	256(%a2), %d1
	move.b	272(%a2), %d2
	eor.b	%d2, %d1
	btst	#2, %d1
	beq.s	.ev_bkt_ok
	addq.w	#4, %d0
.ev_bkt_ok:
#elif NNUE_N_BUCKETS == 16
	move.b	256(%a2), %d1
	move.b	272(%a2), %d2
	eor.b	%d2, %d1
	btst	#2, %d1
	beq.s	.ev_bkt_ok
	addq.w	#8, %d0
.ev_bkt_ok:
#endif
	add.w	%d0, %d0		| bkt * 2
	lea	g_nnue_b1, %a0
	move.w	(%a0, %d0.w), %d1
	ext.l	%d1
	move.l	%d1, -(%sp)		| bias = (int32_t)g_nnue_b1[bkt]
	add.w	%d0, %d0		| bkt * 4
	lea	g_nnue_lut_bkt, %a0
	move.l	(%a0, %d0.w), -(%sp)	| lut_bkt
	lea	ACC_B0(%a3), %a1	| acc->b
	tst.b	436(%a2)		| b->side == WHITE?
	bne.s	.ev_blk_side
	move.l	%a1, -(%sp)		| acc_th = acc->b
	move.l	%a3, -(%sp)		| acc_us = acc->w
	jsr	nnue_eval_m68k
	lea	16(%sp), %sp
	asr.l	#4, %d0
	add.w	448(%a2), %d0		| + b->mat
	bra.s	.ev_store
.ev_blk_side:
	move.l	%a3, -(%sp)		| acc_th = acc->w
	move.l	%a1, -(%sp)		| acc_us = acc->b
	jsr	nnue_eval_m68k
	lea	16(%sp), %sp
	asr.l	#4, %d0
	sub.w	448(%a2), %d0		| - b->mat
.ev_store:
#ifndef EVAL_DIRECT
#if defined(TT_TRAIL) || defined(TT_WITNESS)
	cmpa.l	#g_eval_tt+655356, %a4
	bhs.s	.ev_store_front
#endif
	move.l	(%a4), 6(%a4)
	move.w	4(%a4), 10(%a4)
.ev_store_front:
#endif
	move.l	%d3, (%a4)
	move.w	%d0, 4(%a4)
	ext.l	%d0
	movem.l	(%sp)+, %d3/%a2-%a4
	rts
	.size	eval_position, .-eval_position


| ============================================================================
| void nnue_refresh_m68k(int32_t *dst, const int32_t *b0, const int32_t **ptrs, int nf)
| Register-blocked outer-chunk-inner-piece MOVEM.L accumulator refresh (~4x faster than C!).
| Mutates ptrs[i] in place (caller's stack scratch array) to auto-advance chunks!
| ============================================================================
	.globl	nnue_refresh_m68k
	.type	nnue_refresh_m68k, @function
nnue_refresh_m68k:
	movem.l	%d2-%d7/%a2-%a5, -(%sp)	| 10 regs = 40 bytes
	move.l	44(%sp), %a3		| a3 = dst
	move.l	48(%sp), %a2		| a2 = b0
	move.l	52(%sp), %a4		| a4 = ptrs
	move.w	58(%sp), %d0		| d0.w = nf
	lsl.w	#2, %d0
	lea	0(%a4, %d0.w), %a5	| a5 = ptrs + nf

	.macro	NR_CHUNK dst_off
	movem.l	(%a2)+, %d0-%d7
	move.l	%a4, %a0
	cmpa.l	%a5, %a0
	beq.s	.Lnr_dn_\@
.Lnr_lp_\@:
	move.l	(%a0), %a1
	add.l	(%a1)+, %d0
	add.l	(%a1)+, %d1
	add.l	(%a1)+, %d2
	add.l	(%a1)+, %d3
	add.l	(%a1)+, %d4
	add.l	(%a1)+, %d5
	add.l	(%a1)+, %d6
	add.l	(%a1)+, %d7
	move.l	%a1, (%a0)+
	cmpa.l	%a5, %a0
	bne.s	.Lnr_lp_\@
.Lnr_dn_\@:
	movem.l	%d0-%d7, \dst_off(%a3)
	.endm

	NR_CHUNK	0
	NR_CHUNK	32
#if NNUE_H >= 48
	NR_CHUNK	64
#endif
#if NNUE_H >= 64
	NR_CHUNK	96
#endif

	movem.l	(%sp)+, %d2-%d7/%a2-%a5
	rts
	.size	nnue_refresh_m68k, .-nnue_refresh_m68k


| ============================================================================
| uint32_t score_quiets_part_m68k(HMove *moves, int16_t *scores, int cnt, const int16_t *hist_us)
| In-place 3-way Dutch National Flag partition (>0 | ==0 | <0) with big-endian byte decode!
| Skips ALL swaps & score writes for ~80% zero-history quiets -> eliminates O(N^2) pick_best_move!
| Returns (neg_start << 16) | pos_end.
| ============================================================================
	.globl	score_quiets_part_m68k
	.type	score_quiets_part_m68k, @function
score_quiets_part_m68k:
	movem.l	%d2-%d6/%a2-%a6, -(%sp)	| 10 regs = 40 bytes
	move.l	44(%sp), %a0		| a0 = &moves[i] = moves
	move.l	%a0, %a1		| a1 = &moves[pos_end]
	move.l	%a0, %d4		| d4 = moves base
	move.l	48(%sp), %a6		| a6 = &scores[pos_end] = scores
	move.l	%a6, %d6
	sub.l	%d4, %d6		| d6 = scores - moves (byte delta)
	moveq	#0, %d0
	move.w	54(%sp), %d0		| cnt (low word of int at 52(%sp))
	add.w	%d0, %d0		| cnt * 2
	lea	0(%a0, %d0.w), %a2	| a2 = &moves[neg_start] = moves + cnt*2
	move.l	56(%sp), %a3		| a3 = hist_us
	lea	SQ64_HI_OFF, %a4
	lea	SQ64_LO_OFF, %a5
	moveq	#0x77, %d3
	moveq	#0, %d0
	moveq	#0, %d1

.sqp_loop:
	cmpa.l	%a2, %a0
	bhs.s	.sqp_done
	move.b	(%a0), %d0		| to_byte (big-endian high byte)
	and.w	%d3, %d0
	move.b	1(%a0), %d1		| from_byte (big-endian low byte)
	and.w	%d3, %d1
	add.w	%d1, %d1		| from88 * 2
	move.b	(%a5, %d0.w), %d0	| to64 * 2 (0..126; high byte stays 0)
	add.w	(%a4, %d1.w), %d0	| + from64 * 128
	move.w	(%a3, %d0.w), %d2	| sc = hist_us[from64][to64] (sets N & Z!)
	bne.s	.sqp_nz
	addq.l	#2, %a0			| sc == 0 (~80%): zero swaps, zero writes!
	bra.s	.sqp_loop
.sqp_nz:
	bmi.s	.sqp_neg
	| sc > 0:
	move.w	(%a0), %d5
	cmpa.l	%a1, %a0
	beq.s	.sqp_pos_ns
	move.w	(%a1), (%a0)
	move.w	%d5, (%a1)
.sqp_pos_ns:
	move.w	%d2, (%a6)+		| scores[pos_end++] = sc
	addq.l	#2, %a1
	addq.l	#2, %a0
	bra.s	.sqp_loop
.sqp_neg:
	move.w	(%a0), %d5
	move.w	-(%a2), (%a0)
	move.w	%d5, (%a2)
	move.w	%d2, 0(%a2, %d6.l)	| scores[neg_start] = sc
	bra.s	.sqp_loop

.sqp_done:
	move.l	%a2, %d0
	sub.l	%d4, %d0
	lsr.l	#1, %d0			| neg_start
	swap	%d0
	move.l	%a1, %d1
	sub.l	%d4, %d1
	lsr.l	#1, %d1			| pos_end
	or.w	%d1, %d0
	movem.l	(%sp)+, %d2-%d6/%a2-%a6
	rts
	.size	score_quiets_part_m68k, .-score_quiets_part_m68k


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
	bge.s	.pbm_next		| skip if best_s >= scores[i]
	move.w	-2(%a0), %d0
	lea	-2(%a0), %a3
.pbm_next:
	dbra	%d2, .pbm_loop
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
| Fast path for 99% of lazy NNUE syncs (both perspectives dirty==1, no castle).
|   4(%sp) = prev, 8(%sp) = cur
| ============================================================================
	.globl	nnue_apply_both_m68k
	.type	nnue_apply_both_m68k, @function
nnue_apply_both_m68k:
	movem.l	%d2-%d7/%a2-%a6, -(%sp)	| 11 regs = 44 bytes
	move.l	48(%sp), %a0		| a0 = prev (auto-advances w -> b!)
	move.l	52(%sp), %a3		| a3 = cur
	lea	g_nnue_wrow, %a5
	lea	g_nnue_sqoff, %a6

	move.w	ACC_WXOR_OFF(%a0), ACC_WXOR_OFF(%a3)	| copy w_xor + b_xor
	clr.w	ACC_DW_OFF(%a3)				| clear dirty_w + dirty_b

	.macro	LOAD_W0 reg_ptr, pc_off, sq_off, xor_off, flip_pc
	moveq	#0, %d0
	move.b	\pc_off(%a3), %d0
	.if \flip_pc
	eor.b	#8, %d0
	.endif
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	0(%a5, %d0.w), \reg_ptr
	moveq	#0, %d0
	move.b	\sq_off(%a3), %d0
	move.b	\xor_off(%a3), %d1
	eor.b	%d1, %d0
	add.w	%d0, %d0
	adda.w	0(%a6, %d0.w), \reg_ptr
	.endm

	.macro	SWAR_QUIET_8 dst_off
	movem.l	(%a0)+, %d0-%d7
	sub.l	(%a1)+, %d0
	sub.l	(%a1)+, %d1
	sub.l	(%a1)+, %d2
	sub.l	(%a1)+, %d3
	sub.l	(%a1)+, %d4
	sub.l	(%a1)+, %d5
	sub.l	(%a1)+, %d6
	sub.l	(%a1)+, %d7
	add.l	(%a2)+, %d0
	add.l	(%a2)+, %d1
	add.l	(%a2)+, %d2
	add.l	(%a2)+, %d3
	add.l	(%a2)+, %d4
	add.l	(%a2)+, %d5
	add.l	(%a2)+, %d6
	add.l	(%a2)+, %d7
	movem.l	%d0-%d7, \dst_off(%a3)
	.endm

	.macro	SWAR_CAP_8 dst_off
	movem.l	(%a0)+, %d0-%d7
	sub.l	(%a1)+, %d0
	sub.l	(%a1)+, %d1
	sub.l	(%a1)+, %d2
	sub.l	(%a1)+, %d3
	sub.l	(%a1)+, %d4
	sub.l	(%a1)+, %d5
	sub.l	(%a1)+, %d6
	sub.l	(%a1)+, %d7
	add.l	(%a2)+, %d0
	add.l	(%a2)+, %d1
	add.l	(%a2)+, %d2
	add.l	(%a2)+, %d3
	add.l	(%a2)+, %d4
	add.l	(%a2)+, %d5
	add.l	(%a2)+, %d6
	add.l	(%a2)+, %d7
	sub.l	(%a4)+, %d0
	sub.l	(%a4)+, %d1
	sub.l	(%a4)+, %d2
	sub.l	(%a4)+, %d3
	sub.l	(%a4)+, %d4
	sub.l	(%a4)+, %d5
	sub.l	(%a4)+, %d6
	sub.l	(%a4)+, %d7
	movem.l	%d0-%d7, \dst_off(%a3)
	.endm

	tst.b	ACC_CAPPC_OFF(%a3)
	bne.w	.nab_cap

	LOAD_W0	%a1, ACC_MVPC_OFF, ACC_MVFR_OFF, ACC_WXOR_OFF, 0
	LOAD_W0	%a2, ACC_MVPR_OFF, ACC_MVTO_OFF, ACC_WXOR_OFF, 0
	SWAR_QUIET_8	0
	SWAR_QUIET_8	32
#if NNUE_H >= 48
	SWAR_QUIET_8	64
#endif
#if NNUE_H >= 64
	SWAR_QUIET_8	96
#endif

	LOAD_W0	%a1, ACC_MVPC_OFF, ACC_MVFR_OFF, ACC_BXOR_OFF, 1
	LOAD_W0	%a2, ACC_MVPR_OFF, ACC_MVTO_OFF, ACC_BXOR_OFF, 1
	SWAR_QUIET_8	ACC_B0
	SWAR_QUIET_8	ACC_B1
#if NNUE_H >= 48
	SWAR_QUIET_8	ACC_B2
#endif
#if NNUE_H >= 64
	SWAR_QUIET_8	ACC_B3
#endif

	movem.l	(%sp)+, %d2-%d7/%a2-%a6
	rts

.nab_cap:
	LOAD_W0	%a1, ACC_MVPC_OFF, ACC_MVFR_OFF, ACC_WXOR_OFF, 0
	LOAD_W0	%a2, ACC_MVPR_OFF, ACC_MVTO_OFF, ACC_WXOR_OFF, 0
	LOAD_W0	%a4, ACC_CAPPC_OFF, ACC_CAPSQ_OFF, ACC_WXOR_OFF, 0
	SWAR_CAP_8	0
	SWAR_CAP_8	32
#if NNUE_H >= 48
	SWAR_CAP_8	64
#endif
#if NNUE_H >= 64
	SWAR_CAP_8	96
#endif

	LOAD_W0	%a1, ACC_MVPC_OFF, ACC_MVFR_OFF, ACC_BXOR_OFF, 1
	LOAD_W0	%a2, ACC_MVPR_OFF, ACC_MVTO_OFF, ACC_BXOR_OFF, 1
	LOAD_W0	%a4, ACC_CAPPC_OFF, ACC_CAPSQ_OFF, ACC_BXOR_OFF, 1
	SWAR_CAP_8	ACC_B0
	SWAR_CAP_8	ACC_B1
#if NNUE_H >= 48
	SWAR_CAP_8	ACC_B2
#endif
#if NNUE_H >= 64
	SWAR_CAP_8	ACC_B3
#endif

	movem.l	(%sp)+, %d2-%d7/%a2-%a6
	rts
	.size	nnue_apply_both_m68k, .-nnue_apply_both_m68k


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
	movem.l	%d2-%d4/%a2/%a4, -(%sp)	| 5 regs = 20 bytes
	move.l	24(%sp), %a0		| a0 = b
	move.l	28(%sp), %a1		| a1 = u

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

	moveq	#0, %d2
	move.b	1(%a1), %d2		| m_lo (bit 7 = PROMO)
	moveq	#0, %d3
	move.b	0(%a1), %d3		| m_hi (bit 7 = CAP, bit 3 = CASTLE if non-promo)
	move.w	%d2, %d0
	and.w	#0x77, %d0		| from
	move.w	%d3, %d1
	and.w	#0x77, %d1		| to
	lea	64(%a0), %a2		| b->sq
	lea	256(%a0), %a4		| nplist(+0), npcount(+32), pwlist(+34), pwcount(+50), pidx(+52)

	tst.b	%d2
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

	btst	#3, %d3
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
	movem.l	(%sp)+, %d2-%d4/%a2/%a4
	rts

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
	lea	64(%a0), %a2		| restore a2 = b->sq for cap_chk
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
	movem.l	%d2-%d7/%a2-%a5, -(%sp)	| 10 regs = 40 bytes
	moveq	#-1, %d4		| bit 31 = 1 -> fuse check detection!
	bra.s	.mm_entry
	.size	make_move_search, .-make_move_search

	.globl	make_move_fast
	.type	make_move_fast, @function
make_move_fast:
	movem.l	%d2-%d7/%a2-%a5, -(%sp)	| 10 regs = 40 bytes
	moveq	#0, %d4			| bit 31 = 0 -> standard make_move_fast

.mm_entry:
	move.l	44(%sp), %a5		| a5 = b
	move.l	50(%sp), %a4		| a4 = u
	lea	64(%a5), %a3		| a3 = b->sq
	lea	256(%a5), %a2		| a2 = nplist(+0), npcount(+32), pwlist(+34), pwcount(+50), pidx(+52)

	| Big-endian load of m, from, to (ZERO LSR.W #8!)
	move.w	48(%sp), %d4		| low 16 bits = m (high 16 bits preserved!)
	move.w	%d4, (%a4)		| u->move = m
	moveq	#0, %d2
	move.b	49(%sp), %d2		| m_lo
	moveq	#0, %d3
	move.b	48(%sp), %d3		| m_hi
	and.w	#0x77, %d2		| d2.w = from
	and.w	#0x77, %d3		| d3.w = to

	| Save Undo header + 14-byte contiguous Board[436..449] via MOVEM.L!
	| Preloads d6 = b->hash and d7.w = b->hash_hi for register-only Zobrist XORs!
	move.w	%d3, 2(%a4)		| u->captured = 0, u->cap_sq = to (d3 high byte is 0!)
	clr.w	4(%a4)			| u->cap_idx = 0, u->promo_pidx = 0
	movem.l	436(%a5), %d0/%d6/%d7	| d0=side|castle|ep|hm, d6=hash, d7=hash_hi|phase|pad
	movem.l	%d0/%d6/%d7, 6(%a4)
	move.w	448(%a5), 18(%a4)	| u->mat = b->mat
	swap	%d7			| d7.w = hash_hi!

	moveq	#0, %d5
	move.b	(%a3, %d2.w), %d5	| d5.w = pc

	| Lazy NNUE delta push (lea ACC_SIZE(%a0), ZERO MULU!)
	move.l	450(%a5), %d0
	beq.s	.mm_noacc
	move.l	%d0, %a0
	lea	ACC_SIZE(%a0), %a0
	move.l	%a0, 450(%a5)
	move.w	#0x0101, ACC_DW_OFF(%a0)
	move.w	%d5, %d0
	and.w	#7, %d0
	cmp.b	#6, %d0			| pt == PT_KING?
	bne.s	.mm_acc_fill
	move.w	%d2, %d1
	eor.w	%d3, %d1
	btst	#2, %d1
	beq.s	.mm_acc_fill
	moveq	#0, %d0
	move.b	436(%a5), %d0		| us
	lea	ACC_DW_OFF(%a0), %a1
	move.b	#2, (%a1, %d0.w)
.mm_acc_fill:
#ifdef TT_TRAIL
	move.b	437(%a5), ACC_SIZE-3(%a0)
	tst.b	438(%a5)
	bmi.s	.mm_trail
	st	ACC_SIZE-3(%a0)
.mm_trail:
	clr.w	ACC_SIZE-2(%a0)
#endif
	move.b	%d5, ACC_MVPC_OFF(%a0)
	move.b	%d2, ACC_MVFR_OFF(%a0)
	move.b	%d5, ACC_MVPR_OFF(%a0)
	move.b	%d3, ACC_MVTO_OFF(%a0)
	moveq	#0, %d0
	move.l	%d0, ACC_CAPPC_OFF(%a0)	| clears cap_pc, cap_sq, rk_pc, rk_from in 1 write!
.mm_noacc:

	| Clear old EP if present
	move.b	438(%a5), %d0
	bmi.s	.mm_no_oldep
	and.w	#7, %d0
	move.b	#0x80, 438(%a5)
	add.w	%d0, %d0
	lea	ZOB_EP_HI, %a0
	move.w	(%a0, %d0.w), %d1
	eor.w	%d1, %d7
	add.w	%d0, %d0
	lea	ZOB_EP, %a0
	move.l	(%a0, %d0.w), %d1
	eor.l	%d1, %d6
.mm_no_oldep:

	addq.b	#1, 439(%a5)		| b->halfmove++
	bcc.s	.mm_hm_ok
	subq.b	#1, 439(%a5)
.mm_hm_ok:

	| Capture check (bit 15 of m -> tst.w %d4 < 0; quiet moves fall straight through!)
	tst.w	%d4
	bmi.w	.mm_cap

.mm_nocap:
	| Remove moving piece from origin: a1 = prow = PCSQ_ROW[pc]
	move.w	%d5, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	lea	PCSQ_ROW, %a0
	move.l	(%a0, %d0.w), %a1	| a1 = prow
	move.w	%d2, %d0
	lsl.w	#3, %d0
	lea	(%a1, %d0.w), %a0
	clr.b	(%a3, %d2.w)
	move.l	(%a0)+, %d1
	eor.l	%d1, %d6
	move.w	(%a0), %d0
	eor.w	%d0, %d7

	move.w	%d5, %d1
	and.w	#7, %d1			| d1.b = pt
	cmp.b	#1, %d1
	bne.s	.mm_not_p_from
	clr.b	439(%a5)		| pawn move resets halfmove
.mm_not_p_from:

	| Place piece at destination (check promo bit 7 of m_lo!)
	tst.b	%d4
	bmi.w	.mm_promo

	move.b	%d5, (%a3, %d3.w)
	move.w	%d3, %d0
	lsl.w	#3, %d0
	lea	(%a1, %d0.w), %a0
	move.l	(%a0)+, %d0
	eor.l	%d0, %d6
	move.w	(%a0), %d0
	eor.w	%d0, %d7

	moveq	#0, %d0
	move.b	52(%a2, %d2.w), %d0	| idx = pidx[from]
	move.b	%d0, 52(%a2, %d3.w)	| pidx[to] = idx

	cmp.b	#1, %d1			| pt == PT_PAWN?
	beq.s	.mm_pawn_to

	moveq	#0, %d1
	move.b	436(%a5), %d1		| us
	lsl.w	#4, %d1
	add.w	%d0, %d1
	move.b	%d3, 0(%a2, %d1.w)	| nplist[us][idx] = to

	btst	#11, %d4
	bne.w	.mm_castle
	bra.s	.mm_post_place

.mm_pawn_to:
	moveq	#0, %d1
	move.b	436(%a5), %d1		| us
	lsl.w	#3, %d1
	add.w	%d0, %d1
	move.b	%d3, 34(%a2, %d1.w)	| pwlist[us][idx] = to

	btst	#3, %d4
	beq.s	.mm_post_place
	tst.w	%d4
	bmi.s	.mm_post_place
	move.b	436(%a5), %d1
	eor.b	#1, %d1
	lsl.b	#3, %d1
	or.b	#1, %d1			| ep_cap = MAKE_PC(them, PT_PAWN)
	cmp.b	-1(%a3, %d3.w), %d1
	beq.s	.mm_set_ep
	cmp.b	1(%a3, %d3.w), %d1
	bne.s	.mm_post_place
.mm_set_ep:
	move.w	%d2, %d0
	tst.b	436(%a5)
	bne.s	.mm_ep_blk
	add.w	#16, %d0
	bra.s	.mm_ep_do
.mm_ep_blk:
	sub.w	#16, %d0
.mm_ep_do:
	move.b	%d0, 438(%a5)
	and.w	#7, %d0
	add.w	%d0, %d0
	lea	ZOB_EP_HI, %a0
	move.w	(%a0, %d0.w), %d1
	eor.w	%d1, %d7
	add.w	%d0, %d0
	lea	ZOB_EP, %a0
	move.l	(%a0, %d0.w), %d1
	eor.l	%d1, %d6

.mm_post_place:
	| Update castling rights if b->castle != 0
	moveq	#0, %d0
	move.b	437(%a5), %d0
	beq.s	.mm_nocastle_upd
	lea	CASTLE_MASK, %a0
	move.w	%d0, %d1
	and.b	(%a0, %d2.w), %d1
	and.b	(%a0, %d3.w), %d1
	cmp.b	%d0, %d1
	beq.s	.mm_nocastle_upd
	move.b	%d1, 437(%a5)
	move.l	%d5, -(%sp)
	add.w	%d0, %d0
	add.w	%d1, %d1
	lea	ZOB_CASTLE_HI, %a0
	move.w	(%a0, %d0.w), %d5
	eor.w	%d5, %d7
	move.w	(%a0, %d1.w), %d5
	eor.w	%d5, %d7
	add.w	%d0, %d0
	add.w	%d1, %d1
	lea	ZOB_CASTLE, %a0
	move.l	(%a0, %d0.w), %d5
	eor.l	%d5, %d6
	move.l	(%a0, %d1.w), %d5
	eor.l	%d5, %d6
	move.l	(%sp)+, %d5
.mm_nocastle_upd:

	| Flip side & XOR ZOB_SIDE in registers, then commit hash/hash_hi ONCE!
	move.l	ZOB_SIDE, %d0
	eor.l	%d0, %d6
	move.w	ZOB_SIDE_HI, %d0
	eor.w	%d0, %d7
	move.l	%d6, 440(%a5)
	move.w	%d7, 444(%a5)

	moveq	#0, %d1
	move.b	436(%a5), %d1		| d1.w = us
	move.b	%d1, %d0
	eor.b	#1, %d0
	move.b	%d0, 436(%a5)		| b->side = them

	| Increment b->ply and record hist_hash / hist_hash_hi directly from d6/d7!
	move.w	454(%a5), %d0
	addq.w	#1, %d0
	move.w	%d0, 454(%a5)
	cmp.w	#512, %d0
	bhs.s	.mm_nohist
	add.w	%d0, %d0		| ply * 2
	lea	2504(%a5), %a0
	move.w	%d7, (%a0, %d0.w)
	add.w	%d0, %d0		| ply * 4
	lea	456(%a5), %a0
	move.l	%d6, (%a0, %d0.w)
.mm_nohist:

	| Fast legality check: skip is_square_attacked on ~82% of moves!
	| Keep d2=from, d3=to, d4=flag|m, d5=pc intact for fused make_move_search!
	lsl.w	#4, %d1			| us * 16
	moveq	#0, %d6
	move.b	0(%a2, %d1.w), %d6	| d6.w = ksq = nplist[us][0]

	tst.w	56(%sp)			| in_chk != 0? (16+40 = 56)
	bne.s	.mm_chk_leg
	move.w	%d5, %d0
	and.w	#7, %d0
	cmp.b	#6, %d0			| pt == PT_KING?
	beq.s	.mm_chk_leg
	move.w	%d4, %d0
	and.w	#0x8888, %d0
	cmp.w	#0x8008, %d0		| fl == MF_EP?
	beq.s	.mm_chk_leg
	move.w	%d2, %d0
	sub.w	%d6, %d0		| from - ksq
	lea	DELTA_ATK+128, %a0
	move.b	(%a0, %d0.w), %d0
	and.b	#24, %d0		| ATK_B | ATK_R
	beq.s	.mm_legal

.mm_chk_leg:
	moveq	#0, %d1
	move.b	436(%a5), %d1		| them
	move.l	%d1, -(%sp)
	move.l	%d6, -(%sp)		| ksq
	move.l	%a5, -(%sp)		| b
	jsr	is_square_attacked
	lea	12(%sp), %sp
	tst.l	%d0
	beq.s	.mm_legal

	move.l	%a4, -(%sp)
	move.l	%a5, -(%sp)
	jsr	unmake_move
	addq.l	#8, %sp
	moveq	#0, %d0
	movem.l	(%sp)+, %d2-%d7/%a2-%a5
	rts

.mm_legal:
	cmp.b	#0x80, 438(%a5)
	beq.s	.mm_ep_done
	move.l	%d2, -(%sp)		| C may clobber from; needed for discovered checks
	move.l	%a5, -(%sp)
	jsr	record_ep_history
	addq.l	#4, %sp
	move.l	(%sp)+, %d2
.mm_ep_done:
	tst.l	%d4			| make_move_search (bit 31 set)?
	bmi.s	.mm_gives_chk
	moveq	#1, %d0
	movem.l	(%sp)+, %d2-%d7/%a2-%a5
	rts

	| ---- Fused move_gives_check() for make_move_search (returns 1 or 2) ----
.mm_gives_chk:
	moveq	#0, %d0
	move.b	436(%a5), %d0		| them (0 or 1)
	lsl.w	#4, %d0
	moveq	#0, %d6
	move.b	0(%a2, %d0.w), %d6	| d6.w = enemy king sq (eks)

	move.w	%d6, %d0
	sub.w	%d3, %d0		| eks - to
	lea	DELTA_ATK+128, %a0
	move.b	(%a0, %d0.w), %d1
	beq.s	.mm_gc_disc
	lea	PC_ATK_BIT, %a1
	and.b	(%a1, %d5.w), %d1
	beq.s	.mm_gc_disc
	| Direct attack matches moved piece: non-slider (P/N) is GUARANTEED check!
	and.b	#0x38, %d1		| ATK_B | ATK_R | ATK_Q
	beq.s	.mm_ret2
	| Direct slider ray walk from to (%d3) to eks (%d6):
	lea	DELTA_STEP+128, %a1
	move.b	(%a1, %d0.w), %d7
	ext.w	%d7			| step (to -> eks)
	move.w	%d3, %d0		| cur = to
.mm_gc_ray:
	add.w	%d7, %d0
	cmp.w	%d6, %d0
	beq.s	.mm_ret2
	tst.b	(%a3, %d0.w)
	beq.s	.mm_gc_ray

.mm_gc_disc:
	move.w	%d6, %d0
	sub.w	%d2, %d0		| eks - from
	move.b	(%a0, %d0.w), %d1
	and.b	#24, %d1		| ATK_B | ATK_R
	bne.s	.mm_gc_full
	move.w	%d4, %d1
	and.w	#0x8888, %d1
	cmp.w	#0x8008, %d1		| MF_EP?
	beq.s	.mm_gc_full
	cmp.w	#0x0800, %d1		| MF_CASTLE_K?
	beq.s	.mm_gc_full
	cmp.w	#0x0808, %d1		| MF_CASTLE_Q?
	beq.s	.mm_gc_full
	moveq	#1, %d0
	movem.l	(%sp)+, %d2-%d7/%a2-%a5
	rts

.mm_gc_full:
	moveq	#0, %d1
	move.b	436(%a5), %d1
	eor.b	#1, %d1			| us = them ^ 1
	move.l	%d1, -(%sp)
	move.l	%d6, -(%sp)		| eks
	move.l	%a5, -(%sp)		| b
	jsr	is_square_attacked
	lea	12(%sp), %sp
	addq.l	#1, %d0			| 0->1, 1->2
	movem.l	(%sp)+, %d2-%d7/%a2-%a5
	rts

.mm_ret2:
	moveq	#2, %d0
	movem.l	(%sp)+, %d2-%d7/%a2-%a5
	rts

	| ---- Out-of-line capture path ----
.mm_cap:
	move.l	%d5, -(%sp)		| save moving pc
	move.w	%d3, %d0		| csq = to
	move.b	%d4, %d1
	and.b	#0x88, %d1
	cmp.b	#0x08, %d1		| MF_EP?
	bne.s	.mm_cap_noep
	tst.b	436(%a5)
	bne.s	.mm_ep_b
	sub.w	#16, %d0
	bra.s	.mm_ep_set
.mm_ep_b:
	add.w	#16, %d0
.mm_ep_set:
	move.b	%d0, 3(%a4)
.mm_cap_noep:
	moveq	#0, %d5
	move.b	(%a3, %d0.w), %d5	| cap
	move.b	%d5, 2(%a4)		| u->captured = cap
	clr.b	(%a3, %d0.w)		| sq[csq] = 0
	clr.b	439(%a5)		| halfmove = 0

	move.l	450(%a5), %d1
	beq.s	.mm_cap_noacc
	move.l	%d1, %a0
	move.b	%d5, ACC_CAPPC_OFF(%a0)
	move.b	%d0, ACC_CAPSQ_OFF(%a0)
.mm_cap_noacc:

	| b->mat -= MAT_SKIP_PC[cap]
	move.w	%d5, %d1
	add.w	%d1, %d1
	lea	MAT_SKIP_PC, %a0
	move.w	(%a0, %d1.w), %d1
	sub.w	%d1, 448(%a5)

	| ec = PCSQ_ROW[cap] + (csq << 3)
	move.w	%d5, %d1
	add.w	%d1, %d1
	add.w	%d1, %d1
	lea	PCSQ_ROW, %a0
	move.l	(%a0, %d1.w), %a0
	move.w	%d0, %d1
	lsl.w	#3, %d1
	adda.w	%d1, %a0		| ec
	move.l	(%a0)+, %d1		| ec->zob
	eor.l	%d1, %d6
	move.w	(%a0), %d1
	eor.w	%d1, %d7

	| Remove cap from them's piece list using a2 = b + 256 (pidx at +52)
	moveq	#0, %d1
	move.b	436(%a5), %d1
	eor.b	#1, %d1			| them
	and.w	#7, %d5			| cpt
	move.b	52(%a2, %d0.w), %d0	| idx = pidx[csq]
	move.b	%d0, 4(%a4)		| u->cap_idx = idx
	and.w	#0xFF, %d0

	cmp.b	#1, %d5
	beq.s	.mm_cap_pawn

	lea	PHASE_WT, %a0
	move.b	(%a0, %d5.w), %d5
	sub.b	%d5, 446(%a5)
	subq.b	#1, 32(%a2, %d1.w)	| --npcount[them]
	moveq	#0, %d5
	move.b	32(%a2, %d1.w), %d5	| last
	cmp.w	%d0, %d5
	beq.s	.mm_cap_done
	lsl.w	#4, %d1
	lea	0(%a2, %d1.w), %a0	| nplist[them]
	moveq	#0, %d1
	move.b	(%a0, %d5.w), %d1
	move.b	%d1, (%a0, %d0.w)
	move.b	%d0, 52(%a2, %d1.w)
	bra.s	.mm_cap_done

.mm_cap_pawn:
	subq.b	#1, 50(%a2, %d1.w)	| --pwcount[them]
	moveq	#0, %d5
	move.b	50(%a2, %d1.w), %d5	| last
	cmp.w	%d0, %d5
	beq.s	.mm_cap_done
	lsl.w	#3, %d1
	lea	34(%a2, %d1.w), %a0	| pwlist[them]
	moveq	#0, %d1
	move.b	(%a0, %d5.w), %d1
	move.b	%d1, (%a0, %d0.w)
	move.b	%d0, 52(%a2, %d1.w)

.mm_cap_done:
	move.l	(%sp)+, %d5
	bra.w	.mm_nocap

.mm_promo:
	move.l	%d6, 440(%a5)		| flush hash for C make_move_promo
	move.w	%d7, 444(%a5)
	move.l	%d2, -(%sp)		| d2 is caller-saved in Retro68 C ABI!
	moveq	#0, %d0
	move.w	%d3, %d0
	move.l	%d0, -(%sp)
	moveq	#0, %d0
	move.w	%d2, %d0
	move.l	%d0, -(%sp)
	moveq	#0, %d0
	move.b	436(%a5), %d0		| us
	move.l	%d0, -(%sp)
	moveq	#0, %d0
	move.w	%d4, %d0
	move.l	%d0, -(%sp)
	move.l	%a4, -(%sp)
	move.l	%a5, -(%sp)
	jsr	make_move_promo
	lea	24(%sp), %sp
	move.l	(%sp)+, %d2
	move.l	440(%a5), %d6		| reload hash
	move.w	444(%a5), %d7
	move.b	(%a3, %d3.w), %d5	| update d5 = promoted piece (for make_move_search!)
	move.l	450(%a5), %d0
	beq.w	.mm_post_place
	move.l	%d0, %a0
	move.b	%d5, ACC_MVPR_OFF(%a0)
	bra.w	.mm_post_place

.mm_castle:
	move.l	%d6, 440(%a5)		| flush hash for C make_move_castle
	move.w	%d7, 444(%a5)
	move.l	%d2, -(%sp)
	moveq	#0, %d0
	move.w	%d4, %d0
	and.w	#0x8888, %d0
	move.l	%d0, -(%sp)
	moveq	#0, %d0
	move.w	%d2, %d0
	move.l	%d0, -(%sp)
	moveq	#0, %d0
	move.b	436(%a5), %d0		| us
	move.l	%d0, -(%sp)
	move.l	%a5, -(%sp)
	jsr	make_move_castle
	lea	16(%sp), %sp
	move.l	(%sp)+, %d2
	move.l	440(%a5), %d6		| reload hash
	move.w	444(%a5), %d7
	bra.w	.mm_post_place
	.size	make_move_fast, .-make_move_fast
