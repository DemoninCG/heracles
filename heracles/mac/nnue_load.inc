| W2 startup. Decode the same Rice stream as engine/rice.h. Each piece
| and lane starts a new predictor. The previous rank occupies eight bytes
| at SP. The cursor counts down, so it reaches SP after the eighth file.
| D7.b has a marker below the unread bits. Shifting out the marker
| produces zero and sets X; MOVE leaves X alone for the refill.
	.macro RICE_BIT
	add.b %d7,%d7
	bne.s .Lhave_bit\@
	move.b (%a0)+,%d7
	addx.b %d7,%d7		| restore marker and return the next bit in X,C
.Lhave_bit\@:
	.endm

	.globl rice_unpack_m68k
	.type rice_unpack_m68k,@function
rice_unpack_m68k:
	movem.l %d3-%d7/%a2-%a6,-(%sp)
	move.l 44(%sp),%a0	| compressed indices
	move.l 48(%sp),%a1	| signed codebook
	move.l 52(%sp),%a2	| first row of this piece, initially zero
	move.l 56(%sp),%a3	| destination lane and scale per input
	move.l 60(%sp),%a6	| 8 KiB of the as-yet unused output LUT
	| Expand the 256 signed values once, at both signs, scales and
	| word positions. The inner loop now adds one pre-shifted long.
	move.l %a6,%a4
	move.w #255,%d0
1:	move.w (%a1)+,%d1
	ext.l %d1
	lsl.l #2,%d1
	move.l %d1,%d2
	swap %d2
	clr.w %d2
	move.l %d1,(%a4)
	move.l %d2,1024(%a4)
	neg.l %d1
	neg.l %d2
	move.l %d1,4096(%a4)
	move.l %d2,5120(%a4)
	add.l %d1,%d1
	add.l %d2,%d2
	move.l %d1,6144(%a4)
	move.l %d2,7168(%a4)
	neg.l %d1
	neg.l %d2
	move.l %d1,2048(%a4)
	move.l %d2,3072(%a4)
	addq.l #4,%a4
	dbra %d0,1b
	pea NNUE_H(%a3)
	lea -12(%sp),%sp	| rank buffer, rank count, piece count, lane limit
	move.w #11,10(%sp)
	moveq #-128,%d7
.Lrice_piece:
	moveq #7,%d6
	cmp.w #11,10(%sp)
	beq.s 1f
	cmp.w #5,10(%sp)
	bne.s 2f
1:	moveq #5,%d6		| six ranks for pawns
2:	move.w %d6,8(%sp)
.Lrice_lane:
	moveq #0,%d0
	moveq #12,%d1
1:	RICE_BIT
	addx.w %d0,%d0
	dbra %d1,1b
	moveq #7,%d3
	and.w %d0,%d3
	subq.w #1,%d3		| k - 1, for DBRA
	lsr.w #3,%d0
	moveq #3,%d4
	and.w %d0,%d4		| prediction mode
	lsr.w #2,%d0
	move.w %d0,%d5		| center, also above the first rank
	lea 8(%sp),%a5
	moveq #7,%d1
2:	move.b %d5,-(%a5)
	dbra %d1,2b

	move.l %a6,%a1
	move.b (%a3)+,%d0
	bmi.s 3f
	lea 2048(%a1),%a1	| scale eight
3:	btst #0,%d0
	beq.s 4f
	lea 1024(%a1),%a1	| upper half
4:	and.w #126,%d0
	cmp.w #88,%d0
	bcc.s 5f
	btst #2,%d0
	bne.s 5f
	lea 4096(%a1),%a1	| backward tile
5:	add.w %d0,%d0
	lea (%a2,%d0.w),%a4
	move.w 8(%sp),%d6
	cmp.w #7,%d6
	beq.s .Lrice_rank
	lea 8*ACC_B0(%a4),%a4
.Lrice_rank:
	lea 8(%sp),%a5
	move.w %d5,%d2		| left of the first file
.Lrice_square:
	moveq #0,%d1
	move.b -(%a5),%d1	| above
	tst.w %d4
	beq.s 1f
	cmp.w #2,%d4
	bcs.s 2f		| mode 1: above
	add.w %d2,%d1
	lsr.w #1,%d1		| mode 3: average of above and left
	cmp.w #2,%d4
	bne.s 2f
	add.w %d5,%d1
	lsr.w #1,%d1		| mode 2: (above + left + 2*center) >> 2
	bra.s 2f
1:	move.w %d5,%d1		| mode 0: center
2:	move.w %d1,%d2

	moveq #-1,%d0
3:	addq.w #1,%d0
	RICE_BIT
	bcc.s 3b		| unary quotient
	move.w %d3,%d1
	bmi.s 5f
4:	RICE_BIT
	addx.w %d0,%d0		| append k remainder bits
	dbra %d1,4b
5:	lsr.w #1,%d0
	bcc.s 6f
	not.w %d0		| odd codes represent negative differences
6:	add.b %d0,%d2		| index modulo 256
	move.b %d2,(%a5)
	move.w %d2,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a1,%d0.w),%d0
	add.l %d0,(%a4)		| add each half once, including low lane's sign
	lea ACC_B0(%a4),%a4
	cmpa.l %sp,%a5
	bne.s .Lrice_square
	dbra %d6,.Lrice_rank
	cmpa.l 12(%sp),%a3
	bne.w .Lrice_lane
	lea -NNUE_H(%a3),%a3
	lea 64*ACC_B0(%a2),%a2
	subq.w #1,10(%sp)
	bpl.w .Lrice_piece
	lea 16(%sp),%sp
	movem.l (%sp)+,%d3-%d7/%a2-%a6
	rts
	.size rice_unpack_m68k,.-rice_unpack_m68k

#ifdef NNUE_LANE_CURVES
| nnue_lanes.h selects the curved loader for assembly, which doesn't
| include the C weight declarations. D0 = 2*num fits even for -32768
| entries, where 4*num could wrap. ADD sets X from the sign of 2*num;
| SUBX with D7=-32768 forms 4*num + 32768 - (num < 0), modulo 2^32.
| Thus the high word rounds ties away from zero on either side of a root.
	.macro CURVE_ROWS
1:	move.l %d0,%d3
	add.l %d3,%d3
	subx.l %d7,%d3
	swap %d3
	move.w %d3,(%a4)
	adda.w %a5,%a4
	add.l %d1,%d0
	add.l %d2,%d1
	dbra %d6,1b
	.endm
#endif

| Fill both perspectives of all buckets. The high word of 4*w*q*q
| plus the rounding bias gives round(w*q*q / 16384), ties away from zero.
| D0 numerator plus bias, D1 first difference, D2 second difference.
	.globl nnue_lut_m68k
	.type nnue_lut_m68k,@function
nnue_lut_m68k:
	movem.l %d3-%d7/%a2-%a5,-(%sp)
	move.l 40(%sp),%a0	| destination tile
	move.l 44(%sp),%a1	| W1
	move.l 48(%sp),%a2	| lane order
	move.l 52(%sp),%a3	| first useful q
	moveq #2*NNUE_N_BUCKETS-1,%d5
#ifdef NNUE_LANE_CURVES
	move.l %a1,-(%sp)	| packed W1, U1, H1 stream
	lea -6*NNUE_H(%sp),%sp	| one view, discarded after startup
#endif
.Llut_view:
#ifdef NNUE_LANE_CURVES
	move.l %a0,%a4
	move.l 6*NNUE_H(%sp),%a0
	move.l %sp,%a1
	moveq #2,%d4
.Lcurve_plane:
	moveq #-128,%d7		| byte-aligned block, fresh marker
	moveq #0,%d2
	move.b (%a0)+,%d2
	subq.w #1,%d2		| Rice remainder length minus one
	moveq #NNUE_H-1,%d3
.Lcurve_word:
	moveq #-1,%d0
1:	addq.w #1,%d0
	RICE_BIT
	bcc.s 1b
	move.w %d2,%d1
	bmi.s 3f
2:	RICE_BIT
	addx.w %d0,%d0
	dbra %d1,2b
3:	lsr.w #1,%d0
	bcc.s 4f
	not.w %d0
4:	move.w %d0,(%a1)+
	dbra %d3,.Lcurve_word
	dbra %d4,.Lcurve_plane
	move.l %a0,6*NNUE_H(%sp)
	move.l %a4,%a0
	move.l %sp,%a1
#endif
	moveq #NNUE_H-1,%d4
.Llut_lane:
	moveq #127,%d0
	and.b (%a2)+,%d0
	moveq #0,%d3
	move.b (%a3,%d0.w),%d3
	add.w %d0,%d0
	move.w (%a1,%d0.w),%d1
	ext.l %d1
#ifdef NNUE_LANE_CURVES
	lea (%a1,%d0.w),%a4
	add.l %d1,%d1
	move.l %d1,%d2
	add.l %d2,%d2		| second difference = 4*W1
	move.w 2*NNUE_H(%a4),%d0
	ext.l %d0
	lsl.l #8,%d0
	add.l %d0,%d1		| first difference = 2*W1 + 256*U1
	move.w 4*NNUE_H(%a4),-(%sp)
	moveq #0,%d0
#else
	lsl.l #2,%d1
	move.l %d1,%d2
	add.l %d2,%d2		| X is the sign of the weight
	move.l #32768,%d0
	moveq #0,%d7
	subx.l %d7,%d0		| subtract one for negative weights
#endif
	move.l %a0,%a4
	move.w #8,%a5
	| D4 counts down from 111. Lanes 0..3, 8..11, ... 80..83
	| start at the far end of their tile. Both sparse groups go forward.
	cmp.w #24,%d4
	bcs.s 4f
	btst #2,%d4
	beq.s 4f
	lea 1016(%a4),%a4
	move.w #-8,%a5
4:
#ifdef NNUE_LANE_CURVES
	moveq #63,%d6
	sub.w %d3,%d6
	subq.w #1,%d3
	move.w %d3,-(%sp)
	move.l #-32768,%d7
#else
	moveq #127,%d6
	sub.w %d3,%d6
	subq.w #1,%d3
	move.w %d3,%d7
#endif
1:	add.l %d1,%d0		| skip one to three all-zero rows
	add.l %d2,%d1
	dbra %d3,1b
#ifdef NNUE_LANE_CURVES
	CURVE_ROWS		| first .. 63
	move.w 2(%sp),%d3
	ext.l %d3
	add.l %d3,%d3
	add.l %d3,%d1		| at q=64, the next step adds 2*H1
	add.l %d3,%d3
	add.l %d3,%d2		| and 4*H1 to each subsequent difference
	moveq #63,%d6
	CURVE_ROWS		| 64 .. 127
	move.w (%sp)+,%d7
	addq.l #2,%sp
#else
2:	swap %d0
	move.w %d0,(%a4)
	swap %d0
	adda.w %a5,%a4
	add.l %d1,%d0
	add.l %d2,%d1
	dbra %d6,2b
#endif
	suba.w %a5,%a4
	move.w (%a4),%d0
	adda.w %a5,%a4
3:	move.w %d0,(%a4)
	adda.w %a5,%a4
	dbra %d7,3b		| repeat q=127 for saturated inputs
	addq.l #2,%a0
	moveq #3,%d0
	and.w %d4,%d0
	bne.s 4f
	lea 1016(%a0),%a0	| next tile, four lanes by 128 rows
4:	dbra %d4,.Llut_lane
	lea -NNUE_H(%a2),%a2
#ifdef NNUE_LANE_CURVES
	dbra %d5,.Llut_view
	lea 6*NNUE_H+4(%sp),%sp
#else
	lea 2*NNUE_H(%a1),%a1
	dbra %d5,.Llut_view
#endif
	movem.l (%sp)+,%d3-%d7/%a2-%a5
	rts
	.size nnue_lut_m68k,.-nnue_lut_m68k

| Append one packed to - from vector, returning the next free word.
	.globl edge_delta
	.type edge_delta,@function
edge_delta:
	move.l %a2,-(%sp)
	movem.l 8(%sp),%a0-%a2
	moveq #NNUE_H2/4-1,%d1
1:	.rept 4
	move.l (%a1)+,%d0
	sub.l (%a2)+,%d0
	move.l %d0,(%a0)+
	.endr
	dbra %d1,1b
	move.l %a0,%d0
	move.l (%sp)+,%a2
	rts
	.size edge_delta,.-edge_delta
