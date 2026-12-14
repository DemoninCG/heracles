| Hand-written Motorola MC68000 assembly hot kernels for Heracles.
| Matches struct Board offsets verified by _Static_assert in board.c:
|   sq = 64, nplist = 256, npcount = 288, pwlist = 290, pwcount = 306,
|   side = 438, ep_sq = 440.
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
	move.b	438(%a5), %d4		| d4.w = us (0 or 1)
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
	move.b	440(%a5), %d3		| d3.w = ep_sq (0x80 if none)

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
	move.b	438(%a5), %d4		| d4.w = us (0 or 1)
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
	| Note: a1 = b->sq = b + 64, so b->side (offset 438) is at 374(%a1)!
	tst.b	374(%a1)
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

	movem.l	(%sp)+, %d2-%d7/%a2-%a4
	rts
	.size	nnue_upd_cap_m68k, .-nnue_upd_cap_m68k


| int32_t nnue_eval_m68k(const int32_t *acc_us, const int32_t *acc_th,
|                        const int16_t *lut_bkt, int32_t bias)
|   4(%sp)  = acc_us (16 SWAR-32 longs = 32 pre-doubled neurons)
|   8(%sp)  = acc_th (16 SWAR-32 longs = 32 pre-doubled neurons)
|   12(%sp) = lut_bkt (64 x 128-byte rows of SCReLU int16_t)
|   16(%sp) = bias (int32_t)
| ZERO MULS! Uses ADDA.W into %a3 for single-instruction 16->32 sign-extended accumulate!
	.globl	nnue_eval_m68k
	.type	nnue_eval_m68k, @function
nnue_eval_m68k:
	movem.l	%d2-%d5/%a2-%a3, -(%sp)	| 6 regs = 24 bytes
	move.l	28(%sp), %a0		| a0 = acc_us
	move.l	32(%sp), %a2		| a2 = acc_th
	move.l	36(%sp), %a1		| a1 = lut_bkt
	lea	128(%a1), %a1		| a1 = lut_bkt + 128 (row 2k at -128, row 2k+1 at 0)
	move.l	40(%sp), %a3		| a3 = 32-bit running sum = bias

	moveq	#126, %d3		| d3.w = max even byte offset (63 * 2 = 126)
	move.l	#0x00008000, %d4	| d4.l = SWAR borrow constant
	move.w	#256, %d5		| d5.w = 2 rows = 256 bytes

	| ---- Perspective 1: acc_us (16 SWAR-32 longs = 32 neurons) ----
	moveq	#15, %d2
.ne_loop1:
	move.l	(%a0)+, %d0
	tst.w	%d0
	ble.s	.ne_hi1
	cmp.w	%d3, %d0
	ble.s	.ne_lo1_ok
	move.w	%d3, %d0
.ne_lo1_ok:
	adda.w	-128(%a1, %d0.w), %a3
.ne_hi1:
	add.l	%d4, %d0
	swap	%d0
	tst.w	%d0
	ble.s	.ne_next1
	cmp.w	%d3, %d0
	ble.s	.ne_hi1_ok
	move.w	%d3, %d0
.ne_hi1_ok:
	adda.w	0(%a1, %d0.w), %a3
.ne_next1:
	adda.w	%d5, %a1
	dbra	%d2, .ne_loop1

	| ---- Perspective 2: acc_th (16 SWAR-32 longs = 32 neurons) ----
	move.l	%a2, %a0
	moveq	#15, %d2
.ne_loop2:
	move.l	(%a0)+, %d0
	tst.w	%d0
	ble.s	.ne_hi2
	cmp.w	%d3, %d0
	ble.s	.ne_lo2_ok
	move.w	%d3, %d0
.ne_lo2_ok:
	adda.w	-128(%a1, %d0.w), %a3
.ne_hi2:
	add.l	%d4, %d0
	swap	%d0
	tst.w	%d0
	ble.s	.ne_next2
	cmp.w	%d3, %d0
	ble.s	.ne_hi2_ok
	move.w	%d3, %d0
.ne_hi2_ok:
	adda.w	0(%a1, %d0.w), %a3
.ne_next2:
	adda.w	%d5, %a1
	dbra	%d2, .ne_loop2

	move.l	%a3, %d0
	movem.l	(%sp)+, %d2-%d5/%a2-%a3
	rts
	.size	nnue_eval_m68k, .-nnue_eval_m68k
