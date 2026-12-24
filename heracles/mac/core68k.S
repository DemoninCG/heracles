| Zero-window search core for the MC68000.
|
| ab_entry and q_entry in search.c are the reference. This file repeats them
| for the case that makes up 98.5% of all nodes: beta = alpha + 1, both bounds
| outside the mate range. There alpha never moves without a cutoff, no score is
| exact, and every child has the window ~alpha. Nodes of the principal variation
| take the same stages but search their moves in pv_try. The root, mate windows
| and quiescence with an open window stay in C and enter here through via_gate
| and q_gate. Moves, scores and node counts are identical.
|
| Inside the core: a5 = board + 192, a6 = this ply's record, d7 = alpha,
| d6 = depth on entry to a node. A node returns its score in d0.w and preserves
| a5, a6 and sp only. Callers keep everything else in their record. C functions
| preserve d3-d7/a2-a6: d2 is scratch in the Macintosh convention.

#include "../engine/tune.h"

	.set	S, 176			| sizeof(PlyRec)
| shared with C
	.set	K0, 0
	.set	CUT, 2			| byte: -1 where a cutoff is expected. KEEP clears the child's
	.set	EV, 4			| static evaluation or 32767
	.set	MV, 6			| move being searched, 0 for a null move
	.set	DEST, 10		| piece * 64 + destination of MV
	.set	PLYN, 12
	.set	DEEP, 14		| byte: negative from ply 63 on
	.set	KX, 15			| byte: MV took the king across the d/e line
	.set	LISTP, 16		| move buffer; scores lie 32768 below
| core locals. Groups that one movem writes: INCHK-SEX, HLIM-LEGAL, OKSQ-SPB.
	.set	INCHK, 20		| byte: bit 7 in check, bit 0 principal variation
	.set	IMPR, 21		| byte: improving
	.set	SEV, 22			| static evaluation for futility
	.set	RAW, 24			| uncorrected evaluation or -31000 (next to SEV)
	.set	SEX, 26			| extension of the hash move
	.set	EXCL, 30		| excluded move, from the caller
	.set	UPR, 30			| byte, quiet stage: bit 0 own pawn on rank six, 1 on seven
	.set	HLIM, 32		| prune quiet moves with less history
	.set	SEEQ, 34		| what a quiet move may lose, plus one
	.set	QL, 36			| ordinary quiet moves left; BIAS more until PRN
	.set	PRNOK, 38		| byte: not in check; < 0 from depth 3 on
	.set	PRN, 39			| byte: PRNOK and a legal move with a non-mate score
	.set	TTM, 40			| hash move (or excluded move): skipped by the pickers
	.set	EXF, 42			| 1 normal, 0 after a null move, -1 excluded search
	.set	DEPTH, 44
	.set	ALPHA, 46
	.set	BEST, 48
	.set	BMOVE, 50
	.set	LEGAL, 52
	.set	CM, 54
	.set	OKSQ, 56		| own king
	.set	EKSQ, 58		| enemy king
	.set	CHST, 60		| ST after a quiet move of a piece
	.set	ACCP, 64-S		| accumulator: the parent keeps it for its children
	.set	ST, 68			| side, castling, ep, halfmove clock
	.set	BADE, 72		| end of the deferred captures at LISTP
	.set	SPB, 76			| sp before the list of searched moves
	.set	PTR, 80
	.set	END, 84
	.set	TTP, 88			| hash entry, if there is a hash move
	.set	UNDO, 92		| for moves made by p8_regs_make_move_search
	.set	RH, 112			| hash of this position: low long
	.set	RHH, 116		| and high word
	.set	LIDX, 118		| list slot of the moved piece from NPL+32; 0 if p8_regs made
					| the move or a king crossed the d/e line (KX)
	.set	POSE, 120
	.set	NEGS, 124
	.set	SPE, 128
	.set	CHKR, 132		| checking square, 0x80 two, 0xff none, -1 unknown
	.set	HV, 134			| history value of the quiet move
	.set	HPH, 136		| this ply in the repetition history: high word
	.set	HPL, 140		| and low long
	.set	GP, 144			| plies from the start of the game
	.set	COF, 146		| captured piece: its list's counter, from the list
	.set	CLI, 148		| its slot
	.set	CLL, 150		| the last slot
	.set	CPC, 152		| the piece
	.set	CLO, 154		| its list from NPL+32
	.set	PHM, 156		| phase and material before the capture
	.set	ND, 160			| try: child depth
	.set	RED, 162
	.set	KF, 164			| byte: killer or countermove stage
	.set	NSK, 165		| byte, quiet stage: moves already tried that may still come
	.set	ALPHA0, 166		| principal variation: alpha on entry
	.set	PND, 168		| depth of a first move
	.set	PGIV, 170		| result of make
	.set	BETA, 172		| principal variation only
	.set	NEED, 174		| quiescence: alpha - stand, unsigned

| board, relative to a5
	.set	NPL, 256-192
	.set	NPCNT, 288-192
	.set	PWL, 290-192
	.set	PWCNT, 306-192
	.set	SIDE, 436-192
	.set	PIDX, 308-192
	.set	EPSQ, 438-192
	.set	HM, 439-192
	.set	HASHL, 440-192
	.set	HASHH, 444-192
	.set	PHASE, 446-192
	.set	MAT, 448-192
	.set	ACC, 450-192
	.set	GPLY, 454-192
	.set	HISTL, 456-192
	.set	HISTH, 2504-192
	.set	SQ, -128		| 8-bit displacement: SQ(a5,Dn.w)
| core globals, relative to a5
	.set	PULSE, 3528-192
	.set	COREOK, 3529
	.set	XPLY, 3530-192
	.set	CSP, 3532-192
	.set	CREC, 3536-192
	.set	APPA5, 3540-192
	.set	TTB, 3548-192
	.set	TTMASK, 3554-192	| low word
| SearchCtx
	.set	CTX_NODES, 0x24
	.set	CTX_STOP, 0x28
	.set	CTX_HIST, 0x2c		| to88 << 8 | side << 4 | 2 * from88
	.set	CTX_CM, 0x82c		| the same, in the holes at bit 11
	.set	CTX_CAP, 0x802c
| NnueAcc
	.set	ACC_SIZE, 464
	.set	ACC_DIRTY, 450
	.set	ACC_MV, 452		| piece, from, piece, to
	.set	ACC_TO, 454
	.set	ACC_CAP, 456		| captured piece, square, castling rook
	.set	ACC_KEY, 462		| pawn structure, even

	.set	MIM, 28872		| SCORE_MATE_IN_MAX
	.set	NOEV, 32767
	.set	BIAS, 0x4000

	.text
	.even

| State d4 of this node -> state after a quiet move of a piece. Uses d3.
.macro	NEXTST
	move.b	%d4,%d3
	addq.b	#1,%d3
	move.w	#0x8000,%d4		| no ep square
	move.b	%d3,%d4
	eor.l	#0x1000000,%d4
.endm

| Before the first move of a node: its state (a2), its children's (d4), the kings
| (d3) and the children's accumulator (a1), then "movem.l d3-d4/a1-a2,OKSQ(a6)".
| An ep square marks the castling byte of CHST: "rights" takes care of both.
| With \cm, a0 comes 16 bytes lower if black is to move.
.macro	STATES cm
	move.l	ACCP(%a6),%a1
	lea	ACC_SIZE(%a1),%a1
	move.l	SIDE(%a5),%d4
	move.l	%d4,%a2
	tst.w	%d4
	jmi	.Lo0\@
	bset	#23,%d4
	and.w	#0xff,%d4
	or.w	#0x8000,%d4
.Lo0\@:
	addq.b	#1,%d4
	moveq	#0,%d3
	move.b	NPL(%a5),%d3
	swap	%d3
	move.b	NPL+16(%a5),%d3
	bchg	#24,%d4
	jeq	.Lo1\@
	swap	%d3
	.ifnb	\cm
	lea	-16(%a0),%a0
	.endif
.Lo1\@:
.endm
.macro	OPEN
	STATES
	movem.l	%d3-%d4/%a1-%a2,OKSQ(%a6)
.endm

| Decode the capture d0 = MV: d5 = from, d0 = to, d2 = attacker, d4 = victim in
| the attacker's colour, 8 for en passant.
.macro	CAPTURE
	moveq	#0x77,%d5
	and.w	%d0,%d5
	moveq	#0x77,%d0
	and.b	MV(%a6),%d0
	moveq	#0,%d2
	move.b	SQ(%a5,%d5.w),%d2
	moveq	#0,%d4
	move.b	SQ(%a5,%d0.w),%d4
	eor.w	#8,%d4
.endm

| Quiescence: go to \no if capture d0 = MV cannot reach alpha or loses material.
.macro	WORTH no, promo, generated=0
	tst.b	%d0
	jmi	\promo			| promotion
	CAPTURE
	.if	\generated
	| Every generated victim is worth at least a pawn, including EP.
	| NEED is unsigned even when NEED - T_QDELTA wrapped during generation.
	cmp.w	#T_QDELTA+95,NEED(%a6)
	jls	.Lw_see\@
	.endif
	move.w	%d4,%d3
	add.w	%d3,%d3
	lea	.Lt_val(%pc),%a1
	move.w	(%a1,%d3.w),%d3
	cmp.w	NEED(%a6),%d3		| value + T_QDELTA < alpha - stand
	jcs	\no
.Lw_see\@:
	cmp.w	%d2,%d4
	jcc	.Lw1\@
	jbsr	cap_holds
	jeq	\no
.Lw1\@:
.endm

| Take the best of [a2, a3), the first of the largest scores: move to d0, score
| to d1. The front element fills its place and a2 moves on. Uses d2-d4/a0-a1.
.macro	PICK
	lea	-32768(%a2),%a0
	move.w	%a3,%d2
	sub.w	%a2,%d2
	lsr.w	#1,%d2
	move.w	(%a2)+,%d0
	move.w	(%a0)+,%d1
	subq.w	#2,%d2
	jmi	.Li3\@
	move.w	%d1,%d4
	moveq	#0,%d3
.Li1\@:
	cmp.w	(%a0)+,%d1
	dblt	%d2,.Li1\@
	jge	.Li2\@
	move.w	-2(%a0),%d1
	move.l	%a0,%d3
	dbra	%d2,.Li1\@
.Li2\@:
	tst.l	%d3
	jeq	.Li3\@
	move.l	%d3,%a1
	lea	32766(%a1),%a0
	move.w	%d4,-(%a1)
	move.w	(%a0),%d2
	move.w	%d0,(%a0)
	move.w	%d2,%d0
.Li3\@:
.endm

| The same, but \tie if the best score occurs more than once: which of them
| comes first depends on how partition_ch would have moved them. Uses d5.
.macro	PICKT tie
	lea	-32768(%a2),%a0
	move.w	%a3,%d2
	sub.w	%a2,%d2
	lsr.w	#1,%d2
	move.w	(%a2)+,%d0
	move.w	(%a0)+,%d1
	subq.w	#2,%d2
	jmi	.Lj3\@
	move.w	%d1,%d4
	moveq	#0,%d3
	moveq	#0,%d5			| the last score met twice
.Lj1\@:
	cmp.w	(%a0)+,%d1
	dble	%d2,.Lj1\@
	jgt	.Lj2\@
	jeq	.Lj4\@
	move.w	-2(%a0),%d1
	move.l	%a0,%d3
	dbra	%d2,.Lj1\@
	jra	.Lj2\@
.Lj4\@:
	move.w	%d1,%d5
	dbra	%d2,.Lj1\@
.Lj2\@:
	cmp.w	%d5,%d1
	jeq	\tie
	tst.l	%d3
	jeq	.Lj3\@
	move.l	%d3,%a1
	lea	32766(%a1),%a0
	move.w	%d4,-(%a1)
	move.w	(%a0),%d2
	move.w	%d0,(%a0)
	move.w	%d2,%d0
.Lj3\@:
.endm

| ---------------------------------------------------------------------------
| Score via_gate(Board *, Score alpha, Score beta, int ply, int16_t depth,
|                int16_t in_chk, int allow)
| 4 b, 8 alpha, 10 beta, 12 ply.l, 16 depth, 18 in_chk, 20 allow.l with an
| excluded move in its high word. Depth 0 without check is quiescence.
	.globl	via_gate
	.type	via_gate, @function
via_gate:
	tst.b	core_area+COREOK
	jeq	.Lg_c
	move.w	8(%sp),%d0
	addq.w	#1,%d0
	cmp.w	10(%sp),%d0
	jne	.Lg_open
	add.w	#28870,%d0		| -28870 <= beta <= 28871
	cmp.w	#57741,%d0
	jhi	.Lg_c
	tst.w	14(%sp)
	jne	.Lg_core
.Lg_c:
	tst.l	16(%sp)
	jeq	.Lg_cq
	jmp	ab_entry
.Lg_cq:
	jmp	q_entry

.Lg_open:
	cmp.w	#-28871,8(%sp)
	jlt	.Lg_c
	cmp.w	#28871,10(%sp)
	jgt	.Lg_c
	tst.w	14(%sp)
	jeq	.Lg_c
	movem.l	%d2-%d7/%a2-%a6,-(%sp)
	jbsr	.Lg_enter
	move.w	54+8(%sp),BETA(%a6)
	tst.w	62+8(%sp)
	jne	1f
	tst.w	%d6
	jeq	3f
	jbsr	zpv
	jra	2f
3:	jbsr	zqo0
	jra	2f
1:	jbsr	zpv_chk
gate_pv_ret:
2:	jbsr	to_board
	jra	.Lg_out

.Lg_core:
	movem.l	%d2-%d7/%a2-%a6,-(%sp)	| 44 bytes
	jbsr	.Lg_enter
	tst.w	62+8(%sp)
	jne	.Lg_chk
	tst.w	%d6
	jeq	.Lg_q0
	move.w	64+8(%sp),%d0
	jne	.Lg_se
	tst.w	66+8(%sp)
	jeq	.Lg_nonull
	jbsr	zab
	jra	.Lg_ret
.Lg_nonull:
	jbsr	zab_null
	jra	.Lg_ret
.Lg_q0:
	jbsr	zq0
	jra	.Lg_ret
.Lg_se:
	move.w	%d0,EXCL(%a6)
	jbsr	zab_se
	jra	.Lg_ret
.Lg_chk:
	move.w	64+8(%sp),%d0
	jne	.Lg_chkse
	jbsr	zab_chk
	jra	.Lg_ret
.Lg_chkse:
	move.w	%d0,EXCL(%a6)
	jbsr	zab_chk_se
gate_ret:
.Lg_ret:
	jbsr	to_board
.Lg_out:
	move.l	(%sp)+,CREC(%a5)
	move.l	(%sp)+,CSP(%a5)
	ext.l	%d0
	movem.l	(%sp)+,%d2-%d7/%a2-%a6
	rts
	.size	via_gate, .-via_gate

| Common entry. Leaves the outer core's stack and record on the stack, for
| nested use through C.
.Lg_enter:
	move.l	(%sp)+,%a1
	move.l	48(%sp),%a0
	move.w	52(%sp),%d7
	move.w	58(%sp),%d0
	move.w	60(%sp),%d6
	move.l	%a5,APPA5+192(%a0)
	lea	192(%a0),%a5
	mulu	#S,%d0
	lea	ply_rec+2*S,%a6
	add.l	%d0,%a6
	move.l	CSP(%a5),-(%sp)
	move.l	CREC(%a5),-(%sp)
	move.l	%sp,CSP(%a5)
	move.l	%a6,CREC(%a5)
	move.l	HASHL(%a5),RH(%a6)
	move.w	HASHH(%a5),RHH(%a6)
	move.l	ACC(%a5),ACCP(%a6)
	move.b	#0x80,PHASE+1(%a5)	| PLACEX: takes carries
	clr.w	-S+LIDX(%a6)		| the caller's move may be any kind
	jmp	(%a1)

| Between core nodes the board's hash, accumulator, ply and history are stale:
| each record holds its own. Bring them up to date for code that reads the board.
| Keeps all but a0.
to_board:
	move.l	RH(%a6),HASHL(%a5)
	move.w	RHH(%a6),HASHH(%a5)
	move.l	ACCP(%a6),ACC(%a5)
	move.w	GP(%a6),GPLY(%a5)
to_hist:
	move.l	HPH(%a6),%a0
	move.w	RHH(%a6),(%a0)
	move.l	HPL(%a6),%a0
	move.l	RH(%a6),(%a0)
	rts

| Score q_gate(Board *, Score alpha, Score beta, int ply, int mode)
	.globl	q_gate
	.type	q_gate, @function
q_gate:
	tst.b	core_area+COREOK
	jeq	.Lg_cq
	move.w	8(%sp),%d0
	addq.w	#1,%d0
	cmp.w	10(%sp),%d0
	jne	.Lg_qopen
	add.w	#28870,%d0
	cmp.w	#57741,%d0
	jhi	.Lg_cq
	movem.l	%d2-%d7/%a2-%a6,-(%sp)
	jbsr	.Lg_enter
	cmp.w	#1,18+52(%sp)
	jne	1f
	jbsr	zq1
	jra	.Lg_ret
1:	jbsr	zqc
	jra	.Lg_ret
.Lg_qopen:
	cmp.w	#1,18(%sp)
	jne	.Lg_cq
	cmp.w	#-28871,8(%sp)
	jlt	.Lg_cq
	cmp.w	#28871,10(%sp)
	jgt	.Lg_cq
	movem.l	%d2-%d7/%a2-%a6,-(%sp)
	jbsr	.Lg_enter
	move.w	54+8(%sp),BETA(%a6)
	jbsr	zqo1
	jra	.Lg_ret
	.size	q_gate, .-q_gate

| ---------------------------------------------------------------------------
| Every 64 nodes. Keeps all registers but d0-d2/a0/a1. On a stop, takes back
| the moves on the path and returns from the core.
core_poll:
	move.b	#64,PULSE(%a5)
core_poll_n:
	add.l	#64,g_ctx+CTX_NODES
	move.l	APPA5(%a5),%a5
	jsr	check_time_slow
	lea	core_area+192,%a5
	tst.l	g_ctx+CTX_STOP
	jne	core_unwind
	rts

core_unwind:
	move.l	CREC(%a5),%a4
.Lu_next:
	cmp.l	%a4,%a6
	jeq	.Lu_done
	lea	-S(%a6),%a6
	tst.w	MV(%a6)
	jeq	.Lu_null
	jbsr	take_back
	jra	.Lu_next
.Lu_null:
	move.l	ST(%a6),SIDE(%a5)
	jra	.Lu_next
.Lu_done:
	move.l	CSP(%a5),%sp
	moveq	#0,%d0
	jra	.Lg_ret

| Null move. The child shares this node's accumulator.
make_null:
	jbsr	to_hist
	move.l	RH(%a6),%d0
	move.w	RHH(%a6),%d1
	move.l	SIDE(%a5),%d4
	move.l	%d4,ST(%a6)
	move.w	%d4,%d2
	jmi	1f			| no ep square
	lsr.w	#8,%d2
	and.w	#7,%d2
	add.w	%d2,%d2
	lea	ZOB_EP_HI,%a0
	move.w	(%a0,%d2.w),%d3
	eor.w	%d3,%d1
	add.w	%d2,%d2
	lea	ZOB_EP,%a0
	move.l	(%a0,%d2.w),%d3
	eor.l	%d3,%d0
1:	move.l	ZOB_SIDE,%d3
	eor.l	%d3,%d0
	move.w	ZOB_SIDE_HI,%d3
	eor.w	%d3,%d1
	move.l	%d0,S+RH(%a6)
	move.w	%d1,S+RHH(%a6)
	move.l	ACCP(%a6),S+ACCP(%a6)
	clr.w	LIDX(%a6)		| the accumulator may be up to date already
	NEXTST
	move.l	%d4,SIDE(%a5)
	rts

| Z clear: draw by repetition or the fifty-move rule. Halfmove clock >= 4.
rep_scan:
	moveq	#0,%d0
	move.b	HM(%a5),%d0
	cmp.w	#100,%d0
	jcc	.Lr_draw
	move.w	GP(%a6),%d1
	cmp.w	%d1,%d0
	jls	1f
	move.w	%d1,%d0			| clock from the FEN, fewer recorded plies
	cmp.w	#4,%d0
	jcs	.Lr_no
1:	subq.w	#2,%d0
	lsr.w	#1,%d0
	subq.w	#1,%d0
	move.l	HPH(%a6),%a0
	subq.l	#8,%a0			| four plies back
	move.w	RHH(%a6),%d2
.Lr_loop:
	cmp.w	(%a0),%d2
	subq.l	#4,%a0
	dbeq	%d0,.Lr_loop
	jne	.Lr_no
	move.l	%a0,%d1			| 16 bits agree: compare the rest
	lea	HISTH-4(%a5),%a1
	sub.l	%a1,%d1
	add.l	%d1,%d1
	lea	HISTL(%a5),%a1
	add.l	%d1,%a1
	move.l	(%a1),%d1
	cmp.l	RH(%a6),%d1
	jeq	.Lr_draw
	dbra	%d0,.Lr_loop
.Lr_no:
	moveq	#0,%d0
	rts
.Lr_draw:
	moveq	#1,%d0
	rts

| Z clear: no pawns and not enough material.
bare_scan:
	move.b	NPCNT(%a5),%d0
	add.b	NPCNT+1(%a5),%d0
	subq.b	#2,%d0
	jeq	.Lr_draw
	subq.b	#1,%d0
	jne	.Lr_no
	lea	NPL+1(%a5),%a0
	cmp.b	#2,NPCNT(%a5)
	jeq	1f
	lea	16(%a0),%a0
1:	moveq	#0,%d0
	move.b	(%a0),%d0
	move.b	SQ(%a5,%d0.w),%d0
	and.w	#7,%d0
	subq.w	#2,%d0			| knight or bishop
	cmp.w	#1,%d0
	jls	.Lr_draw
	jra	.Lr_no

| ---------------------------------------------------------------------------
| Hash entry of this position: a0, bound type in d2. Falls through on a hit.
.macro	PROBE miss
	moveq	#0,%d0
	move.w	RH+2(%a6),%d0
	and.w	TTMASK(%a5),%d0
	lsl.l	#4,%d0
	add.l	TTB(%a5),%d0
	move.l	%d0,%a0
	move.w	RHH(%a6),%d1
	cmp.w	(%a0),%d1
	jeq	.Lp1\@
.Lp2\@:
	cmp.w	8(%a0),%d1
	jne	\miss
	moveq	#3,%d2
	and.b	15(%a0),%d2
	jeq	\miss
	addq.l	#8,%a0
	jra	.Lp3\@
.Lp1\@:
	moveq	#3,%d2
	and.b	7(%a0),%d2
	jeq	.Lp2\@
.Lp3\@:
.endm

| Entry score at \an, mate distances from this node, to \dn. Uses d0.
.macro	TSCORE an, dn
	move.w	4(\an),\dn
	move.w	\dn,%d0
	add.w	%d0,%d0
	jvc	.Ls2\@			| within 16384: no mate score
	move.w	\dn,%d0
	add.w	#MIM,%d0
	cmp.w	#2*MIM,%d0
	jls	.Ls2\@
	tst.w	\dn
	jmi	.Ls1\@
	sub.w	PLYN(%a6),\dn
	jra	.Ls2\@
.Ls1\@:
	add.w	PLYN(%a6),\dn
.Ls2\@:
.endm

| A node keeps its evaluation in registers until it has passed the cutoffs:
| d3 = evaluation for the cutoffs, a0 = EV, a1 = SEV, a2 = RAW, d2.w = improving,
| 0 or 255. Only d3 follows a better score in the hash entry.

| From the network's value d0: add the correction cells of the pawn structure and
| the last two moves. Improving: better than two plies ago. No evaluation comes
| near the mate range: the network stays within 12200, or 27800 with nothing but
| pawns on the board, and the correction within 150. Uses d0, d1, a0.
.macro	CORR
	move.w	%d0,%a2
	move.w	%d0,%d3
	move.l	ACCP(%a6),%a0
	move.w	ACC_KEY(%a0),%d1
	or.b	SIDE(%a5),%d1
	add.w	%d1,%d1
	lea	correction+32768,%a0
	move.w	(%a0,%d1.w),%d2
	move.w	-S+DEST(%a6),%d0
	jeq	.Lh1\@
	move.w	-2*S+DEST(%a6),%d1
	jeq	.Lh1\@
	lsl.w	#4,%d0
	eor.w	%d1,%d0
	add.w	%d0,%d0
	lea	correction+65536,%a0	| the colour is part of the index
	add.w	(%a0,%d0.w),%d2
.Lh1\@:
	add.w	%d2,%d2
	lea	corr_scale+4096,%a0
	add.w	(%a0,%d2.w),%d3
	move.w	%d3,%a0
	move.w	%d3,%a1
	moveq	#0,%d2
	cmp.w	-2*S+EV(%a6),%d3
	sgt	%d2
.endm

| Depth 4 or less and more than 4 phase points: material alone (d3) is the
| evaluation if it is far outside the window; go on at \done. Otherwise \full.
.macro	LAZY full, done
	move.w	%d6,%d1
	subq.w	#4,%d1
	jgt	\full
	cmp.b	#4,PHASE(%a5)
	jle	\full
	add.w	%d1,%d1
	move.w	MAT(%a5),%d3
	tst.b	SIDE(%a5)
	jeq	.Lv1\@
	neg.w	%d3
.Lv1\@:
	move.w	%d3,%d0
	sub.w	%d7,%d0
	add.w	.Lv2\@+6(%pc,%d1.w),%d0
	cmp.w	.Lv3\@+6(%pc,%d1.w),%d0
	jcs	\full
	NOEVAL
	jra	\done
.Lv2\@:
	.word	602-1,662-1,722-1,782-1	| margins at depth 1 to 4
.Lv3\@:
	.word	2*602,2*662,2*722,2*782
.endm
.macro	NOEVAL
	move.w	#NOEV,%a0
	move.w	%d3,%a1
	move.w	#-31000,%a2
	moveq	#0,%d2
.endm

| Once per node that goes on to search moves: its evaluation, not in
| check, no extension, no killer and no expected cutoff for the children. Leaves a4 = 0.
.macro	KEEP
	move.w	%a0,EV(%a6)
	sub.l	%a4,%a4
	movem.w	%d2/%a1-%a2/%a4,INCHK(%a6)
	move.l	%a4,S+K0(%a6)
.endm

| Update the network by the last move and read it out: d0.l = 16 times its value.
| The parent's accumulator is up to date and LIDX is not 0. a1 = accumulator.
| d5.w: 0 defers quiet moves; 256 + parent's NEED suggests a capture cutoff.
| The caller saves all live registers and reloads a5.
.macro	NETWORK
	jsr	n1_sync_regs
.endm

| ---------------------------------------------------------------------------
| Principal variation, depth >= 1 or in check. BETA is set. No cut from the hash
| table and no pruning of the node.
.Lpv_poll:
	jbsr	core_poll
	jra	.Lpv_polled
.Lpv_rep:
	jbsr	rep_scan
	jeq	.Lpv_norep
	jra	.Lret0
.Lpv_bare:
	jbsr	bare_scan
	jeq	.Lpv_mat
	jra	.Lret0
zpv_chk:
	move.w	#0x8100,INCHK(%a6)	| and not improving
	jra	.Lpv_go
zpv:
	move.w	#0x0100,INCHK(%a6)
.Lpv_go:
	clr.b	CUT(%a6)
	subq.b	#1,PULSE(%a5)
	jeq	.Lpv_poll
.Lpv_polled:
	cmp.b	#4,HM(%a5)
	jcc	.Lpv_rep
.Lpv_norep:
	tst.w	PWCNT(%a5)
	jeq	.Lpv_bare
.Lpv_mat:
	move.w	PLYN(%a6),%d0
	cmp.w	#63,%d0
	jcc	.Ldeep
	tst.b	INCHK(%a6)
	jpl	1f
	cmp.w	XPLY(%a5),%d0
	jge	2f
	addq.w	#1,%d6
2:	tst.w	%d6
	jgt	1f
	moveq	#2,%d0
	move.w	BETA(%a6),%d5
	jra	c_quiesce_open
1:	move.w	%d7,ALPHA0(%a6)
	clr.l	S+K0(%a6)
	clr.w	SEX(%a6)
	moveq	#0,%d4
	moveq	#1,%d5
	PROBE	3f
	move.l	%a0,TTP(%a6)
	move.w	2(%a0),%d4
3:	tst.b	INCHK(%a6)
	jpl	4f
	move.w	#NOEV,EV(%a6)
	move.w	#-31000,RAW(%a6)
	move.w	#-1,CHKR(%a6)
	jra	.Lmeet
4:	jbsr	evaluate
	CORR
	move.w	%a1,EV(%a6)
	move.w	%a2,RAW(%a6)
	subq.b	#1,%d2			| reductions are one ply less
	move.b	%d2,IMPR(%a6)
	jra	.Lmeet

| ---------------------------------------------------------------------------
| Alpha-beta, side to move in check.
zab_chk_se:
	moveq	#-1,%d5
	jra	.Lc_go
.Lc_poll:
	jbsr	core_poll
	jra	.Lc_polled
.Lc_rep:
	jbsr	rep_scan
	jeq	.Lc_norep
	jra	.Lret0
.Lc_bare:
	jbsr	bare_scan
	jeq	.Lc_mat
	jra	.Lret0
zab_chk:
	moveq	#1,%d5
.Lc_go:
	subq.b	#1,PULSE(%a5)
	jeq	.Lc_poll
.Lc_polled:
	cmp.b	#4,HM(%a5)
	jcc	.Lc_rep
.Lc_norep:
	tst.w	PWCNT(%a5)
	jeq	.Lc_bare
.Lc_mat:
	move.w	PLYN(%a6),%d0
	cmp.w	#63,%d0
	jcc	.Ldeep
	cmp.w	XPLY(%a5),%d0
	jge	1f
	addq.w	#1,%d6
1:	tst.w	%d6
	jle	.Lc_q
	clr.l	S+K0(%a6)
	move.w	#NOEV,EV(%a6)
	move.l	#0x86e886e8,SEV(%a6)	| SEV = RAW = -31000
	move.w	#0x8000,INCHK(%a6)	| in check, not improving
	clr.w	SEX(%a6)
	move.w	#-1,CHKR(%a6)
	moveq	#0,%d4
	PROBE	.Lmeet
	move.l	%a0,TTP(%a6)
	tst.w	%d5
	jmi	.Lmeet
	move.w	2(%a0),%d4
	cmp.b	6(%a0),%d6
	jgt	.Lmeet
	TSCORE	%a0,%d3
	cmp.w	%d7,%d3
	jgt	2f
	cmp.b	#2,%d2
	jeq	.Lmeet
	move.w	%d3,%d0
	rts
2:	cmp.b	#3,%d2
	jeq	.Lmeet
	move.w	%d3,%d0
	rts

| Depth used up while in check, past the extension limit.
.Lc_q:
	jra	zqc

| Ply 63: evaluate.
.Ldeep:

| Static evaluation of this node, in d0. Keeps the low words of d4-d7, a5 and a6.
evaluate:
	cmp.b	#6,PHASE(%a5)
	ble.s	.Lv_low
.Lv_net:
	move.l	RH(%a6),%d0
	and.l	#0x1ffff,%d0
	lsl.l	#2,%d0
	lea	g_eval_tt,%a0
	add.l	%d0,%a0
	moveq	#1,%d1
	or.w	RHH(%a6),%d1
	cmp.w	(%a0),%d1
	jne	.Lv_miss
	move.w	2(%a0),%d0
	rts
| One quiet move or capture away from an accumulator that is up to date.
.Lv_miss:
	move.l	ACCP(%a6),%a1
	cmp.w	#0x0101,ACC_DIRTY(%a1)
	jne	.Lv_c
	tst.w	ACC_DIRTY-ACC_SIZE(%a1)
	jne	.Lv_chain
	tst.w	-S+LIDX(%a6)
	jeq	.Lv_chain
	move.w	%d1,(%a0)+
	| Only the low words of the move, mode, depth and alpha are live.
	| The core always searches on core_area.b.
	movem.w	%d4-%d7,-(%sp)
	movem.l	%a0/%a6,-(%sp)
	| Keep the first quiescence ply lazy. Elsewhere predict a cutoff
	| after a quiet move if -EV(parent) reaches beta + 50.
	| Excluded searches (D5 = -1) keep a nonzero high byte.
	tst.w	%d5
	jeq	2f
	add.w	#50,%d7
	add.w	-S+EV(%a6),%d7
	sge	%d5
2:
	NETWORK
	movem.l	(%sp)+,%a0/%a6
	movem.w	(%sp)+,%d4-%d7
	lea	core_area+192,%a5
	asr.l	#4,%d0
	move.w	MAT(%a5),%d1
	tst.b	SIDE(%a5)
	jeq	1f
	neg.w	%d1
1:	add.w	%d1,%d0
	move.w	%d0,(%a0)
	rts
| Pawnless endings and king and pawn against king have their own rules.
.Lv_low:
	move.b	PWCNT(%a5),%d0
	add.b	PWCNT+1(%a5),%d0
	jeq	.Lv_c
	subq.b	#1,%d0
	jne	.Lv_net
	cmp.w	#0x0101,NPCNT(%a5)
	jne	.Lv_net
.Lv_c:
	jbsr	to_board
	pea	-192(%a5)
	jsr	eval_position
	addq.l	#4,%sp
	rts
| More than one pending move, or an incoming move made outside the core.
| Keep the cache untouched until the complete evaluation succeeds.
.Lv_chain:
	movem.w	%d1/%d4-%d7,-(%sp)
	movem.l	%a0/%a6,-(%sp)
	jsr	n1_chain_regs
	movem.l	(%sp)+,%a0/%a6
	movem.w	(%sp)+,%d1/%d4-%d7
	lea	core_area+192,%a5
	jmi	.Lv_c
	asr.l	#4,%d0
	tst.b	SIDE(%a5)
	jeq	1f
	sub.w	MAT(%a5),%d0
	jra	2f
1:	add.w	MAT(%a5),%d0
2:	move.w	%d1,(%a0)
	move.w	%d0,2(%a0)
	rts
.Lret0:
	moveq	#0,%d0
	rts

| ---------------------------------------------------------------------------
| Alpha-beta, not in check, depth >= 1.
.Ln_poll:
	jbsr	core_poll
	jra	.Ln_polled
.Ln_rep:
	jbsr	rep_scan
	jeq	.Ln_norep
	jra	.Lret0
.Ln_bare:
	jbsr	bare_scan
	jeq	.Ln_mat
	jra	.Lret0
.Lnq_poll:
	jbsr	core_poll
	jra	.Lnq_polled
.Lnq_rep:
	jbsr	rep_scan
	jeq	.Ln_mat
	jra	.Lret0
.Ln_deep:
	jra	.Ldeep
.Lnm_lazy:
	NOEVAL
	jra	.Ln_eval
.Lnm_few:				| at most one pawn a side
	jbsr	.Lv_low
	jra	.Lnm_have
.Lnm_slow:
	jbsr	.Lv_miss
	jra	.Lnm_have
.Lnm_cached:
	move.w	2(%a0),%d0
	jra	.Lnm_have

| This node once more without its hash move. It has passed the tests for draws;
| there is nothing to cut before the moves.
zab_se:
	moveq	#-1,%d5
	subq.b	#1,PULSE(%a5)
	jne	1f
	jbsr	core_poll
1:	moveq	#0,%d4
	LAZY	2f, 3f
2:	jbsr	evaluate
	CORR
3:	KEEP
	jra	.Lloop

zab_null:
	moveq	#0,%d5
	jra	.Ln_go
zab:
	moveq	#1,%d5
.Ln_go:
	subq.b	#1,PULSE(%a5)
	jeq	.Ln_poll
.Ln_polled:
	cmp.b	#4,HM(%a5)
	jcc	.Ln_rep
.Ln_norep:
	tst.w	PWCNT(%a5)
	jeq	.Ln_bare
	jra	.Ln_mat
zab_x:					| after a capture: no repetition
	moveq	#1,%d5
	subq.b	#1,PULSE(%a5)
	jeq	.Ln_poll
	tst.w	PWCNT(%a5)
	jne	.Ln_mat
	jra	.Ln_bare
zab_q:					| after a quiet move: enough material is left
	moveq	#1,%d5
	subq.b	#1,PULSE(%a5)
	jeq	.Lnq_poll
.Lnq_polled:
	cmp.b	#4,HM(%a5)
	jcc	.Lnq_rep
.Ln_mat:
	tst.b	DEEP(%a6)
	jmi	.Ln_deep
	moveq	#0,%d4
	PROBE	.Ln_miss
	move.w	2(%a0),%d4
	cmp.b	6(%a0),%d6
	jgt	.Ln_hit
	TSCORE	%a0,%d3
	cmp.w	%d7,%d3
	jgt	1f
	cmp.b	#2,%d2
	jeq	.Ln_hit
	move.w	%d3,%d0
	rts
1:	cmp.b	#3,%d2
	jeq	.Ln_hit
	move.w	%d3,%d0
	rts

| Evaluate. The hash entry may know better.
.Ln_hit:
	move.l	%a0,TTP(%a6)
	LAZY	1f, 2f
1:	jbsr	evaluate
	CORR
2:	move.l	TTP(%a6),%a3
	TSCORE	%a3,%d1
	moveq	#3,%d0
	and.b	7(%a3),%d0
	subq.b	#2,%d0
	jmi	4f			| exact
	jeq	3f
	cmp.w	%d3,%d1
	jlt	4f
	jra	.Ln_eval
3:	cmp.w	%d3,%d1
	jle	.Ln_eval
4:	move.w	%d1,%d3
	jra	.Ln_eval

.Lnm_low:
	.word	602-1,662-1,722-1,782-1	| margins at depth 1 to 4
.Lnm_span:
	.word	2*602,2*662,2*722,2*782
| No hash entry, the most frequent case: LAZY and "evaluate" in line. d4 = 0.
.Ln_miss:
	move.w	MAT(%a5),%d3
	tst.b	SIDE(%a5)
	jeq	1f
	neg.w	%d3
1:	move.b	PHASE(%a5),%d2
	cmp.b	#4,%d2
	jle	2f
	move.w	%d6,%d1
	subq.w	#4,%d1
	jgt	3f
	add.w	%d1,%d1
	move.w	%d3,%d0
	sub.w	%d7,%d0
	add.w	.Lnm_low+6(%pc,%d1.w),%d0
	cmp.w	.Lnm_span+6(%pc,%d1.w),%d0
	jcc	.Lnm_lazy
3:	cmp.b	#6,%d2
	jgt	4f
2:	move.w	#0xfefe,%d0
	and.w	PWCNT(%a5),%d0
	jeq	.Lnm_few
4:	move.l	RH(%a6),%d0
	and.l	#0x1ffff,%d0
	lsl.l	#2,%d0
	lea	g_eval_tt,%a0
	add.l	%d0,%a0
	moveq	#1,%d1
	or.w	RHH(%a6),%d1
	cmp.w	(%a0),%d1
	jeq	.Lnm_cached
	tst.w	-S+LIDX(%a6)
	jeq	.Lnm_slow
	move.l	ACCP(%a6),%a1
	tst.w	ACC_DIRTY-ACC_SIZE(%a1)
	jne	.Lnm_slow
	move.w	%d1,(%a0)+
	movem.w	%d3/%d5-%d7,-(%sp)
	movem.l	%a0/%a6,-(%sp)
	add.w	#50,%d7			| the vector is worth storing unless the parent's
	add.w	-S+EV(%a6),%d7		| evaluation predicts a cutoff here
	sge	%d5
	NETWORK
	movem.l	(%sp)+,%a0/%a6
	movem.w	(%sp)+,%d3/%d5-%d7
	lea	core_area+192,%a5
	asr.l	#4,%d0
	add.w	%d3,%d0
	move.w	%d0,(%a0)
	moveq	#0,%d4
	jra	.Lnm_have
.Lnm_have:
	CORR
.Ln_eval:
	cmp.w	%d7,%d3
	jle	.Ln_low

| Reverse futility: eval - margin >= beta. Smaller margins when improving.
	cmp.w	#6,%d6
	jgt	.Ln_null
	moveq	#14,%d0
	and.w	%d2,%d0
	add.w	%d6,%d0
	add.w	%d6,%d0
	move.w	.Lt_rfp(%pc,%d0.w),%d0
	add.w	%d7,%d0
	cmp.w	%d0,%d3
	jle	.Ln_null
	move.w	%d3,%d0
	rts
.Lt_rfp:
	.word	0,T_RFP,2*T_RFP,3*T_RFP,4*T_RFP,5*T_RFP,6*T_RFP
	.word	0,T_RFP-T_RFPI,2*T_RFP-T_RFPI,3*T_RFP-T_RFPI,4*T_RFP-T_RFPI,5*T_RFP-T_RFPI,6*T_RFP-T_RFPI
.Lt_razor:
	.word	191,316,441

| Razoring: quiescence at this ply when far below alpha.
.Ln_low:
	cmp.w	#2,%d6
	jgt	.Ln_open
	move.w	%d6,%d0
	add.w	%d0,%d0
	move.w	%d7,%d1
	sub.w	.Lt_razor(%pc,%d0.w),%d1
	cmp.w	%d1,%d3
	jgt	.Ln_open
	move.w	%a0,EV(%a6)
	movem.l	%d2-%d7/%a0-%a2,-(%sp)
	jbsr	zq1
	movem.l	(%sp)+,%d2-%d7/%a0-%a2
	cmp.w	%d7,%d0
	jgt	.Ln_open
	rts

| No null move here: straight to the moves.
.Ln_open:
	KEEP
	tst.w	%d4
	jne	1f
	cmp.w	#4,%d6
	jlt	.Lopen
	subq.w	#1,%d6			| no hash move: reduce
	jra	.Lopen
1:	cmp.w	#6,%d6
	jlt	.Lopen
	jra	.Lse

.Lt_nmp:
	.byte	3,3,3,3,3,4,4,4,4,4,5,5,5,5,5,6,6,6,6,6,7,7,7,7,7,8,8,8,8,8,9,9

| Null move.
.Ln_null:
	cmp.w	#3,%d6
	jlt	.Ln_open
	tst.w	%d5
	jeq	.Ln_open
	move.w	%d3,%d0
	sub.w	%d7,%d0
	cmp.w	#T_NMPG,%d0		| eval - beta below the margin
	jls	.Ln_open
	moveq	#0,%d0
	move.b	SIDE(%a5),%d0
	cmp.b	#1,NPCNT(%a5,%d0.w)
	jls	.Ln_open
	KEEP
	move.w	%d3,%d0
	sub.w	%d7,%d0
	subq.w	#1,%d0			| eval - beta, unsigned
	moveq	#3,%d1			| (eval - beta) * T_NMPX / 1024, up to 3
	cmp.w	#(3072+T_NMPX-1)/T_NMPX,%d0
	jcc	2f
	moveq	#2,%d1
	cmp.w	#(2048+T_NMPX-1)/T_NMPX,%d0
	jcc	2f
	moveq	#1,%d1
	cmp.w	#(1024+T_NMPX-1)/T_NMPX,%d0
	jcc	2f
	moveq	#0,%d1
2:	move.w	%d6,%d0
	cmp.w	#31,%d0
	jle	3f
	moveq	#31,%d0
3:	moveq	#0,%d2
	move.b	.Lt_nmp(%pc,%d0.w),%d2
	add.w	%d1,%d2
	movem.w	%d4-%d7,-(%sp)
	subq.w	#1,%d6
	sub.w	%d2,%d6
	jpl	4f
	moveq	#0,%d6
4:	move.w	%a4,MV(%a6)
	move.w	%a4,DEST(%a6)
	jbsr	make_null
	not.w	%d7
	lea	S(%a6),%a6
	tst.w	%d6
	jeq	5f
	jbsr	zab_null
	jra	6f
5:	jbsr	zq0
null_ret:
6:	lea	-S(%a6),%a6
	neg.w	%d0
	move.l	ST(%a6),SIDE(%a5)
	movem.w	(%sp)+,%d4-%d7
	cmp.w	%d7,%d0
	jle	.Lmeet
	cmp.w	#MIM,%d0
	jlt	8f
	move.w	%d7,%d0
	addq.w	#1,%d0
8:	rts

| ---------------------------------------------------------------------------
| Both kinds of node meet here: d4 = hash move, TTP = its entry, d5 = mode.
.Lmeet:
	tst.w	%d4
	jne	.Lse
	tst.w	%d5
	jmi	.Lloop
	cmp.w	#4,%d6
	jlt	.Lloop
	subq.w	#1,%d6			| no hash move: reduce
	jra	.Lloop

| Singular extension of the hash move. The entry is read again: the null-move
| search and razoring may have replaced it.
.Lse:
	cmp.w	#6,%d6
	jlt	.Lloop
	move.l	TTP(%a6),%a4
	moveq	#3,%d2
	and.b	7(%a4),%d2
	subq.b	#1,%d2
	cmp.b	#1,%d2
	jhi	.Lloop
	move.b	6(%a4),%d0
	addq.b	#3,%d0
	cmp.b	%d0,%d6
	jgt	.Lloop
	move.w	PLYN(%a6),%d0
	cmp.w	XPLY(%a5),%d0
	jge	.Lloop
	TSCORE	%a4,%d3
	move.w	%d3,%d0
	add.w	#MIM-1,%d0
	cmp.w	#2*MIM-1,%d0
	jcc	.Lloop
	movem.l	%d3-%d5,-(%sp)
	move.w	%d4,%d0
	move.w	%d0,MV(%a6)
	jbsr	pseudo
	movem.l	(%sp)+,%d3-%d5
	jeq	.Lloop
	move.l	INCHK(%a6),-(%sp)	| and IMPR, SEV
	move.l	RAW(%a6),-(%sp)		| and SEX
	movem.l	%d3-%d7,-(%sp)
	sub.w	%d6,%d3
	sub.w	%d6,%d3			| sbeta
	move.w	%d3,-(%sp)
	move.w	%d3,%d7
	subq.w	#1,%d7
	subq.w	#1,%d6
	asr.w	#1,%d6
	cmp.w	#1-MIM,%d7
	jlt	3f
	move.w	%d4,EXCL(%a6)
	tst.b	INCHK(%a6)
	jmi	1f
	jbsr	zab_se
	jra	2f
1:	jbsr	zab_chk_se
	jra	2f
3:	jbsr	c_alphabeta		| mate-range window: the C node
se_ret:
2:	move.w	(%sp)+,%d2
	movem.l	(%sp)+,%d3-%d7
	move.l	(%sp)+,RAW(%a6)
	move.l	(%sp)+,INCHK(%a6)
	btst	#0,INCHK(%a6)
	jne	.Lse_pv
	cmp.w	%d2,%d0
	jge	4f
	moveq	#1,%d1
	sub.w	#20,%d2
	cmp.w	%d2,%d0
	jge	5f
	moveq	#2,%d1
5:	move.w	%d1,SEX(%a6)
	jra	.Lloop
4:	cmp.w	%d7,%d2
	jle	6f
	move.w	%d2,%d0			| multi-cut
	rts
6:	cmp.w	%d7,%d3
	jle	.Lloop
	move.w	#-2,SEX(%a6)
	jra	.Lloop
.Lse_pv:
	cmp.w	%d2,%d0
	jge	1f
	move.w	#1,SEX(%a6)
	jra	.Lloop
1:	cmp.w	BETA(%a6),%d2
	jlt	2f
	move.w	%d2,%d0
	rts
2:	cmp.w	BETA(%a6),%d3
	jlt	.Lloop
	move.w	#-2,SEX(%a6)
	jra	.Lloop

| ---------------------------------------------------------------------------
| Move loop.

| What the moves of this node share. First the limits: d0 = HLIM, d1 = SEEQ,
| d2 = QL, d3 = PRNOK and PRN (a0 = this depth's row, a1 = SEV, d2 = improving).
.macro	LIMITS
	move.w	(%a0)+,%d3
	add.w	%a1,%d3
	movem.w	(%a0)+,%d0-%d1
	cmp.w	%d7,%d3			| every child would return at once: none
	jle	.Lm1\@
	and.w	#2,%d2
	move.w	(%a0,%d2.w),%d2
	move.w	4(%a0),%d3
	jpl	.Lm2\@
	lea	T_RFP(%a1),%a1		| not even a child at depth 1 returns at once:
	cmp.w	%a1,%d7			| reduced_futile has nothing to find
	jge	.Lm2\@
	move.w	#0x0100,%d3
	jra	.Lm2\@
.Lm1\@:
	move.w	#BIAS-0x2000,%d2
	move.w	#0xff00,%d3
.Lm2\@:
.endm
.macro	DEEP
	move.w	#-32768,%d0
	move.w	#32000,%d1
	move.w	#0x7000,%d2
	move.w	#T_RFP,%d3
	add.w	SEV(%a6),%d3
	cmp.w	%d3,%d7
	jge	.Lm4\@
	move.w	#0x0100,%d3
	jra	.Lm5\@
.Lm4\@:
	move.w	#0xff00,%d3
.Lm5\@:
.endm
| Then all the rest: the bounds, no best move, no legal move; the states, the empty
| list of deferred captures (a3) and the stack; the countermove to the parent's
| move; this position in the repetition history. a4 = 0.
.macro	SETUP
	lea	-30000.w,%a0
	sub.l	%a1,%a1
	movem.w	%d0-%d7/%a0-%a1/%a4,HLIM(%a6)
	move.l	LISTP(%a6),%a3
	lea	g_ctx+CTX_CM+16,%a0
	STATES	cm
	movem.l	%d3-%d4/%a1-%a3/%sp,OKSQ(%a6)
	move.w	-S+MV(%a6),%d0
	jeq	.Lm3\@
	and.w	#0x7777,%d0
	add.b	%d0,%d0
	move.w	(%a0,%d0.w),%d0
.Lm3\@:
	move.w	%d0,CM(%a6)
	movem.l	HPH(%a6),%a0-%a1
	move.w	RHH(%a6),(%a0)
	move.l	RH(%a6),(%a1)
	UNCUT	%d0
.endm
| What a child that is not reduced expects: the reverse of this node. On the
| principal variation CUT is 0.
.macro	UNCUT	tmp
	move.b	CUT(%a6),\tmp
	not.b	\tmp
	move.b	\tmp,S+CUT(%a6)
.endm

| By depth: margin of a child one ply below (see R1 in search.c), history limit,
| exchange loss + 1, move count, the same when improving, PRNOK.
.Lt_quiet:
	.word	0,0,1,BIAS+T_LMPN0,BIAS+T_LMPI0,0x0100,0,0
	.word	T_QMARGIN,-T_HPRUNE,T_SEEQ+1,BIAS+T_LMPN1,BIAS+T_LMPI1,0x0100,0,0
	.word	T_RFP,-2*T_HPRUNE,2*T_SEEQ+1,BIAS+T_LMPN2,BIAS+T_LMPI2,0x0100,0,0
	.word	2*T_RFP,-3*T_HPRUNE,3*T_SEEQ+1,BIAS+T_LMPN3,BIAS+T_LMPI3,0xff00,0,0
	.word	3*T_RFP,-32768,4*T_SEEQ+1,BIAS+T_LMPN4,BIAS+T_LMPI4,0xff00,0,0
	.word	4*T_RFP,-32768,32000,0x7000,0x7000,0xff00,0,0
	.word	5*T_RFP,-32768,32000,0x7000,0x7000,0xff00,0,0
	.word	6*T_RFP,-32768,32000,0x7000,0x7000,0xff00,0,0

| Any node.
.Lloop:
	tst.w	%d5
	jpl	1f
	move.w	EXCL(%a6),%d4
1:	sub.l	%a4,%a4
	move.w	#0x7000,%d2
	moveq	#0,%d3
	tst.b	INCHK(%a6)
	jne	2f
	cmp.w	#7,%d6
	jgt	3f
	move.w	%d6,%d0
	lsl.w	#4,%d0
	lea	.Lt_quiet(%pc),%a0
	add.w	%d0,%a0
	moveq	#0,%d2
	move.b	IMPR(%a6),%d2
	move.w	SEV(%a6),%a1
	LIMITS
	jra	2f
3:	DEEP
2:	SETUP
	tst.w	EXF(%a6)
	jmi	.Ltact_gen
	move.w	TTM(%a6),%d0
	jeq	.Ltact_gen
	jra	.Lhash

| Not in check, no null move tried, no excluded move, evaluation in registers.
.Lopen_deep:
	DEEP
	jra	2f
.Lopen:
	cmp.w	#7,%d6
	jgt	.Lopen_deep
	move.w	%d6,%d0
	lsl.w	#4,%d0
	lea	.Lt_quiet(%pc),%a0
	add.w	%d0,%a0
	LIMITS
2:	SETUP
	move.w	TTM(%a6),%d0
	jeq	.Ltact_open

| Hash move.
.Lhash:
	move.w	%d0,MV(%a6)
	jbsr	pseudo
	jeq	.Ltact_gen
	move.w	MV(%a6),%d0
	move.w	SEX(%a6),%d1
	jne	2f			| extended
	tst.w	%d0
	jmi	1f
	tst.b	%d0
	jmi	2f			| promotion
	pea	.Ltact_gen(%pc)
	jra	tryq
1:	pea	.Ltact_gen(%pc)
	jra	tryx
2:	add.w	DEPTH(%a6),%d1
	subq.w	#1,%d1
	jbsr	try
	jra	.Ltact_gen
| Captures and queen promotions, best first; losing captures are deferred.
.Ltact_gen:
	tst.b	INCHK(%a6)
	jmi	.Lev_tact
.Ltact_ref:
	move.l	LISTP(%a6),%a3
.Ltact_open:
	move.l	%a3,%a0
	lea	SQ(%a5),%a1
	jsr	n1_gen_regs
	move.w	%a0,%d0
	sub.w	%a3,%d0
	jeq	.Lkillers
	move.l	%a0,END(%a6)
	move.l	%a3,%a0
	lsr.w	#1,%d0
	cmp.w	#1,%d0
	jeq	1f			| the only move never needs a score
	moveq	#0,%d4
	jbsr	n1_score
1:
.Ltact_first:
	move.w	(%a0)+,%d0
	move.l	%a0,PTR(%a6)
	jra	3f
.Ltact:
	move.l	PTR(%a6),%a2
	move.l	END(%a6),%a3
	cmp.l	%a3,%a2
	jcc	.Lkillers
	PICK
	move.l	%a2,PTR(%a6)
3:	cmp.w	TTM(%a6),%d0
	jeq	.Ltact
	move.w	%d0,MV(%a6)
	tst.b	%d0
	jmi	2f			| promotion
	CAPTURE
	cmp.w	%d2,%d4			| victim < attacker: exchange must not lose
	jcc	2f
	jbsr	cap_holds
	jne	2f
	move.l	BADE(%a6),%a0
	move.w	MV(%a6),(%a0)+
	move.l	%a0,BADE(%a6)
	jra	.Ltact
2:	jbsr	tryx
	jra	.Ltact

| Killer and countermove.
.Lkillers:
	move.w	#0xff00,KF(%a6)		| and NSK
	move.w	K0(%a6),%d0
	jeq	1f
	cmp.w	TTM(%a6),%d0
	jeq	1f
	jbsr	quiet_early
1:	move.w	CM(%a6),%d0
	jeq	3f
	cmp.w	TTM(%a6),%d0
	jeq	3f
	cmp.w	K0(%a6),%d0
	jeq	3f
	jbsr	quiet_early
3:	sf	KF(%a6)
	tst.b	INCHK(%a6)
	jmi	.Lev_quiet

| Quiet moves. Generate them in the order of movegen_quiet and score each on the
| way. With a pawn on the sixth or seventh, take the longer way.
	tst.w	QL(%a6)
	jle	.Lq_ref
	jra	.Lqg_go

| Move in d1, history value in d2. Score as in partition_ch: a2 = history +
| from, d5 = parent's prefix ^ 2 * piece ^ from, d6 = XOR of the two prefixes.
| Piece, origin and table bias cancel when going from one index to the other.
| The score goes 32766 bytes below the move. Positive ones are also pushed down
| from a6. Uses d1 and d2.
.macro	QSCORE next
	eor.w	%d5,%d1
	add.w	(%a3,%d1.w),%d2
	eor.w	%d6,%d1
	add.w	(%a4,%d1.w),%d2
	asr.w	#2,%d2
	move.w	%d2,-32768(%a0)
	jle	\next
	move.w	-2(%a0),-(%a6)
	move.w	%d2,-32768(%a6)
.endm
| Pieces: a5 points at the piece on the board, d7 = its square in both bytes.
.macro	QTO offs, blocked
	.set	QO, \offs
	tst.b	QO(%a5)
	jne	\blocked
	move.w	%d7,%d1
	add.w	#QO*256,%d1
	move.w	%d1,(%a0)+
	move.w	(%a2,%d1.w),%d2
	add.w	%d2,%d2
	QSCORE	.Lqt\@
.Lqt\@:
.endm
.macro	QSTEP offsets:vararg
	.irp	o,\offsets
	QTO	\o, 1f
1:
	.endr
.endm
.macro	QSLIDE steps:vararg
	.irp	o,\steps
	QTO	\o, 2f
	QTO	2*\o, 2f
	QTO	3*\o, 2f
	QTO	4*\o, 2f
	QTO	5*\o, 2f
	QTO	6*\o, 2f
	QTO	7*\o, 2f
2:
	.endr
.endm
| Pawn: d0 = to, the low byte of the move in \low. Here a2 = history.
.macro	QPAWN low, next
	move.b	%d0,(%a0)+
	move.b	\low,(%a0)+
	move.w	-2(%a0),%d1
	.ifnc	\low,%d7
	move.b	%d7,%d1			| strip the double-push flag
	.endif
	add.b	%d7,%d1
	move.w	(%a2,%d1.w),%d2
	add.w	%d2,%d2
	clr.b	%d1			| only the target enters continuation
	QSCORE	\next
.endm
	.set	QK1, 0			| parent's biased prefix
	.set	QHB, 2			| history of the side to move
	.set	QN, 6			| pieces left
	.set	QREC, 8
	.set	QFRAME, 12

| A pawn on rank six. Its push is tried before the ordinary moves: it takes the
| place of the first of them, which moves to the end of the list with its score.
| Bit 31 of d4 marks such a node. A pawn on the seventh takes the old path.
.macro	QSIX
	movem.l	%a1-%a2,-(%sp)
	move.l	QREC+8(%sp),%a1
	move.l	NEGS(%a1),%a2
	move.w	(%a2)+,(%a0)+
	move.w	-32768(%a2),-32768(%a0)
	move.b	%d0,-2(%a2)
	move.b	%d7,-1(%a2)
	move.l	%a2,NEGS(%a1)
	movem.l	(%sp)+,%a1-%a2
	bset	#31,%d4
.endm
.Lqg_wsix:
	cmp.b	#0x60,%d7
	jcc	.Lqg_bail
	moveq	#16,%d0
	add.w	%d7,%d0
	tst.b	SQ(%a5,%d0.w)
	jne	.Lqg_wnext
	QSIX
	jra	.Lqg_wnext
.Lqg_bsix:
	cmp.b	#0x20,%d7
	jcs	.Lqg_bail
	moveq	#-16,%d0
	add.w	%d7,%d0
	tst.b	SQ(%a5,%d0.w)
	jne	.Lqg_bnext
	QSIX
	jra	.Lqg_bnext
.Lqg_bail:
	move.l	QREC(%sp),%a6
	lea	QFRAME(%sp),%sp
	jra	.Lq_ref
.Lqg_go:
	move.l	%a6,-(%sp)
	moveq	#0,%d4
	moveq	#0,%d0
	move.b	SIDE(%a5),%d4
	move.b	NPCNT(%a5,%d4.w),%d0
	move.w	%d0,-(%sp)
	lea	g_ctx+CTX_HIST,%a2
	move.w	%d4,%d3
	lsl.w	#4,%d3
	add.w	%d3,%a2
	move.l	%a2,-(%sp)
	lea	ch_prefix,%a0
	move.w	-2*S+DEST(%a6),%d1
	add.w	%d1,%d1
	move.w	(%a0,%d1.w),%d6
	add.w	%d6,%d6
	move.w	-S+DEST(%a6),%d1
	add.w	%d1,%d1
	move.w	(%a0,%d1.w),%d5
	add.w	%d5,%d5
	eor.w	%d5,%d6
	eor.w	#0x8000,%d5		| from the middle of each table
	move.w	%d5,-(%sp)
	lea	continuation+32768,%a3
	lea	continuation+98304,%a4
	move.l	BADE(%a6),%a0
	move.l	%a0,NEGS(%a6)		| first ordinary move
	move.l	LISTP(%a6),%a6
	lea	512(%a6),%a6
	moveq	#0,%d7
	move.b	PWCNT(%a5,%d4.w),%d7
	move.w	%d7,%d4
	moveq	#0,%d7
	tst.b	SIDE(%a5)
	jne	.Lqg_black
	lea	PWL(%a5),%a1
	eor.w	#2,%d5
	jra	3f
1:	move.b	(%a1)+,%d7
	cmp.b	#0x50,%d7
	jcc	.Lqg_wsix
	tst.b	SQ+16(%a5,%d7.w)
	jne	3f
	moveq	#16,%d0
	add.w	%d7,%d0
	QPAWN	%d7, 2f
2:	cmp.b	#0x20,%d7
	jcc	3f
	tst.b	SQ+32(%a5,%d7.w)
	jne	3f
	moveq	#32,%d0
	add.w	%d7,%d0
	moveq	#8,%d2
	or.b	%d7,%d2
	QPAWN	%d2, 3f
.Lqg_wnext:
3:	dbra	%d4,1b
	jra	.Lqg_men
.Lqg_black:
	lea	PWL+8(%a5),%a1
	moveq	#18,%d0
	eor.w	%d0,%d5
	jra	3f
1:	move.b	(%a1)+,%d7
	cmp.b	#0x30,%d7
	jcs	.Lqg_bsix
	moveq	#-16,%d0
	add.w	%d7,%d0
	tst.b	SQ(%a5,%d0.w)
	jne	3f
	QPAWN	%d7, 2f
2:	cmp.b	#0x60,%d7
	jcs	3f
	moveq	#-32,%d0
	add.w	%d7,%d0
	tst.b	SQ(%a5,%d0.w)
	jne	3f
	moveq	#8,%d2
	or.b	%d7,%d2
	QPAWN	%d2, 3f
.Lqg_bnext:
3:	dbra	%d4,1b

.Lqg_men:
	lea	NPL(%a5),%a1
	tst.b	SIDE(%a5)
	jeq	1f
	lea	16(%a1),%a1
1:	move.w	QN(%sp),%d4
	move.l	QHB(%sp),%d0
	lea	SQ(%a5),%a5
	move.l	%a5,%d3
.Lqg_next:
	dbra	%d4,1f
	jra	.Lqg_done
1:	moveq	#0,%d7
	move.b	(%a1)+,%d7
	move.l	%d0,%a2
	add.w	%d7,%a2
	move.l	%d3,%a5
	add.w	%d7,%a5
	moveq	#0,%d1
	move.b	(%a5),%d1
	add.w	%d1,%d1
	move.w	(%sp),%d5		| QK1
	eor.w	%d1,%d5
	eor.w	%d7,%d5
	move.b	%d7,-(%sp)
	move.w	(%sp)+,%d2
	move.b	%d7,%d2
	move.w	%d2,%d7
	move.w	.Lqg_type(%pc,%d1.w),%d1
	jmp	.Lqg_type(%pc,%d1.w)
.Lqg_type:
	.word	0, 0, .Lqg_n-.Lqg_type, .Lqg_b-.Lqg_type, .Lqg_r-.Lqg_type, .Lqg_q-.Lqg_type, .Lqg_k-.Lqg_type, 0
	.word	0, 0, .Lqg_n-.Lqg_type, .Lqg_b-.Lqg_type, .Lqg_r-.Lqg_type, .Lqg_q-.Lqg_type, .Lqg_k-.Lqg_type, 0
.Lqg_n:
	QSTEP	-33, -31, -18, -14, 14, 18, 31, 33
	jra	.Lqg_next
.Lqg_b:
	QSLIDE	-17, -15, 15, 17
	jra	.Lqg_next
.Lqg_r:
	QSLIDE	-16, -1, 1, 16
	jra	.Lqg_next
.Lqg_q:
	QSLIDE	-17, -16, -15, -1, 1, 15, 16, 17
	jra	.Lqg_next
.Lqg_k:
	QSTEP	-17, -16, -15, -1, 1, 15, 16, 17
	moveq	#3,%d1
	tst.b	core_area+192+SIDE
	jeq	1f
	moveq	#12,%d1
1:	and.b	core_area+192+SIDE+1,%d1
	jeq	.Lqg_next
	tst.b	1(%a5)
	jne	2f
	tst.b	2(%a5)
	jeq	3f
2:	tst.b	-1(%a5)
	jne	.Lqg_next
	tst.b	-2(%a5)
	jne	.Lqg_next
3:	move.l	%a1,-(%sp)
	move.l	%a0,-(%sp)
	pea	core_area
	jsr	gen_castles
	addq.l	#4,%sp
	move.l	(%sp)+,%a0
	move.l	(%sp)+,%a1
	move.w	%d0,%d7
	jra	5f
4:	move.w	(%a0)+,%d1
	and.w	#0x7777,%d1
	move.w	(%a2,%d1.w),%d2
	add.w	%d2,%d2
	QSCORE	5f
5:	dbra	%d7,4b
	move.l	QHB(%sp),%d0
	jra	.Lqg_next

| Ordinary moves from NEGS to SPE, positive ones from END to POSE.
.Lqg_done:
	lea	core_area+192,%a5
	move.l	%a6,%a2
	move.l	QREC(%sp),%a6
	move.l	LISTP(%a6),%a3
	lea	512(%a3),%a3
	move.l	%a0,%a1
	add.l	%a0,%a1
	sub.l	BADE(%a6),%a1		| all moves must fit once more behind them
	cmp.l	%a3,%a1
	jcs	1f
	lea	QFRAME(%sp),%sp
	jra	.Lq_ref
1:	lea	QFRAME(%sp),%sp
	move.l	%a0,SPE(%a6)
	move.l	%a2,END(%a6)
	move.l	%a3,POSE(%a6)
	move.l	%a2,PTR(%a6)
	move.b	NSK(%a6),%d0		| the hash move, if quiet, comes once more
	move.w	TTM(%a6),%d1
	jle	2f
	tst.b	%d1
	jmi	2f			| promotion
	addq.b	#1,%d0
	move.b	%d0,NSK(%a6)
2:	tst.l	%d4
	jmi	3f
	tst.b	%d0
	jeq	.LqfB_go
	jra	.LqfA_go
3:	move.l	BADE(%a6),PTR(%a6)
.Lqs_next:
	move.l	PTR(%a6),%a2
	cmp.l	NEGS(%a6),%a2
	jcc	2f
	move.w	(%a2)+,%d0
	move.l	%a2,PTR(%a6)
	jbsr	tried_before
	jeq	.Lqs_next
	move.w	%d0,MV(%a6)
	move.w	DEPTH(%a6),%d1
	subq.w	#1,%d1
	jbsr	try
	jra	.Lqs_next
2:	move.l	END(%a6),PTR(%a6)
	jra	.Lqf_next

| The other quiet moves: specials first. With nothing left to search but those
| generate only if one can exist.
.Lq_ref:
	st	NSK(%a6)
	moveq	#0,%d2			| scan own pawns: one rank and two ranks to go
	moveq	#0,%d0
	move.b	SIDE(%a5),%d0
	lea	PWCNT(%a5),%a0
	move.b	(%a0,%d0.w),%d2
	moveq	#0x50,%d3
	moveq	#0x60,%d4
	tst.b	%d0
	jeq	1f
	moveq	#0x20,%d3
	moveq	#0x10,%d4
1:	lsl.w	#3,%d0
	lea	PWL(%a5),%a0
	add.w	%d0,%a0
	moveq	#0,%d5			| bit 0: rank six, bit 1: rank seven
	jra	4f
2:	moveq	#0x70,%d1
	and.b	(%a0)+,%d1
	cmp.b	%d3,%d1
	jne	3f
	or.b	#1,%d5
3:	cmp.b	%d4,%d1
	jne	4f
	or.b	#2,%d5
4:	dbra	%d2,2b
	move.b	%d5,UPR(%a6)
	tst.w	QL(%a6)
	jgt	.Lq_all
	btst	#0,%d5
	jeq	.Lbad			| nothing special can exist
	jbsr	gen_quiet
	jeq	.Lbad
	subq.w	#1,%d0
	move.l	BADE(%a6),%a2		| keep the special ones
	move.l	%a2,%a3
	move.l	%a2,PTR(%a6)
7:	move.w	(%a2)+,%d1
	jbsr	is_special
	jeq	8f
	move.w	%d1,(%a3)+
8:	dbra	%d0,7b
	move.l	%a3,SPE(%a6)
	move.l	%a3,POSE(%a6)
	move.l	%a3,NEGS(%a6)
	move.l	%a3,END(%a6)
	jra	.Lq_spec

.Lq_all:
	jbsr	gen_quiet
	jeq	.Lbad
	move.l	BADE(%a6),%a2
	move.l	%a2,PTR(%a6)
	move.l	%a2,%a3			| end of the special moves
	move.w	%d0,%d1
	add.w	%d1,%d1
	lea	(%a2,%d1.w),%a0
	move.l	%a0,END(%a6)
	btst	#0,UPR(%a6)
	jeq	3f
	subq.w	#1,%d0
2:	move.w	(%a2)+,%d1
	jbsr	is_special
	jeq	4f
	move.w	(%a3),-2(%a2)
	move.w	%d1,(%a3)+
4:	dbra	%d0,2b
3:	move.l	%a3,SPE(%a6)
	move.l	%a3,POSE(%a6)
	move.l	%a3,NEGS(%a6)
	move.l	END(%a6),%d0
	sub.l	%a3,%d0
	lsr.w	#1,%d0			| ordinary moves
	jeq	.Lq_spec
	jbsr	order
	move.l	SPE(%a6),%a3
	moveq	#0,%d1
	move.w	%d0,%d1
	add.w	%d1,%d1
	lea	(%a3,%d1.w),%a0
	move.l	%a0,POSE(%a6)
	swap	%d0
	add.w	%d0,%d0
	lea	(%a3,%d0.w),%a0
	move.l	%a0,NEGS(%a6)

| Special moves are neither pruned nor reduced.
.Lq_spec:
	move.l	PTR(%a6),%a2
	cmp.l	SPE(%a6),%a2
	jcc	.Lq_plain
	move.w	(%a2)+,%d0
	move.l	%a2,PTR(%a6)
	jbsr	tried_before
	jeq	.Lq_spec
	move.w	%d0,MV(%a6)
	move.w	DEPTH(%a6),%d1
	subq.w	#1,%d1
	jbsr	try
	jra	.Lq_spec

| Then positive history from the best down, zero as generated, and negative.
| Once ordinary quiet moves are used up the stage ends.
.macro	QTRY next
	move.l	%a2,PTR(%a6)
	cmp.w	TTM(%a6),%d0		| tried before?
	jeq	\next
	cmp.w	(%a6),%d0
	jeq	\next
	cmp.w	CM(%a6),%d0
	jeq	\next
	move.w	%d1,HV(%a6)
	move.w	%d0,MV(%a6)
	tst.b	PRN(%a6)
	jeq	.Ly1\@
	jpl	.Ly3\@
	jbsr	reduced_futile
	jeq	.Lbad
	move.w	HV(%a6),%d1
.Ly3\@:
	jbsr	quiet_holds
	jeq	\next
	jbsr	tryq_zw
	jra	\next
.Ly1\@:
	jbsr	tryq
	jra	\next
.endm

| The first of two copies of each loop skips moves tried before. Once none of them
| can come any more, the second goes on. A search returns with the flags of QL.
.macro	QSEL again, skip, neg=0
	move.l	%a2,PTR(%a6)
	.ifnb	\skip
	cmp.w	TTM(%a6),%d0
	jeq	\skip
	cmp.w	(%a6),%d0
	jeq	\skip
	cmp.w	CM(%a6),%d0
	jeq	\skip
	.endif
	move.w	%d1,HV(%a6)
	move.w	%d0,MV(%a6)
	tst.b	PRN(%a6)
	jeq	.Ly1\@
	jpl	.Ly3\@
	jbsr	reduced_futile
	jeq	.Lbad
	move.w	HV(%a6),%d1
.Ly3\@:
	.if	\neg
	cmp.w	#4,LEGAL(%a6)
	jlt	.Ly2\@
	cmp.w	HLIM(%a6),%d1
	jlt	.Lbad			| the others have no more
.Ly2\@:
	.endif
	jbsr	quiet_zw
	jgt	\again
	jra	.Lbad
.Ly1\@:
	jbsr	tryq
	jgt	\again
	jra	.Lbad
.endm

.Lqf_next:
	tst.w	QL(%a6)
	jle	.Lbad
	tst.b	NSK(%a6)
	jeq	.LqfB_next
.LqfA_next:
	move.l	PTR(%a6),%a2
	move.l	POSE(%a6),%a3
.LqfA_go:
	cmp.l	%a3,%a2
	jcc	.Lqf_rest
	PICKT	.Lqf_tie
	QSEL	.LqfA_next, .LqfA_skip
.LqfA_skip:
	subq.b	#1,NSK(%a6)
	jne	.LqfA_next
.LqfB_next:
	move.l	PTR(%a6),%a2
	move.l	POSE(%a6),%a3
.LqfB_go:
	cmp.l	%a3,%a2
	jcc	.Lqf_rest
	PICKT	.Lqf_tie
	QSEL	.LqfB_next

| Two equal scores. Order the positive moves as partition_ch would and repeat
| the choices made so far.
.Lqf_tie:
	move.l	NEGS(%a6),%a0
	move.l	SPE(%a6),%a2
	move.l	END(%a6),%a1
	move.w	%a2,%d6
	sub.w	%a0,%d6
	lsr.w	#1,%d6
	subq.w	#1,%d6
1:	move.w	(%a0)+,%d0
	move.w	-32768(%a0),%d1
	jmi	3f
2:	jeq	4f
	move.w	%d1,-32768(%a1)
	move.w	%d0,(%a1)+
4:	dbra	%d6,1b
	jra	5f
3:	subq.w	#1,%d6			| next comes the last of the list
	jmi	5f
	move.w	-(%a2),%d0
	move.w	-32766(%a2),%d1
	jmi	3b
	jra	2b
5:	move.l	END(%a6),%a2
	move.l	POSE(%a6),%a3
	jra	7f
6:	PICK
7:	cmp.l	PTR(%a6),%a2
	jcs	6b
	jra	.Lqt_go
.Lqt_next:
	tst.w	QL(%a6)
	jle	.Lbad
	move.l	PTR(%a6),%a2
	move.l	POSE(%a6),%a3
.Lqt_go:
	cmp.l	%a3,%a2
	jcc	.Lqf_rest
	PICK
	QTRY	.Lqt_next

| No positive move is left. Order the others as partition_ch would: it takes
| moves from the front and, after each negative one, from the back. Negative
| ones fill the list from its end; a positive one sends the first zero to the
| back of the zeros.
.Lqf_rest:
	move.l	NEGS(%a6),%a0
	move.l	SPE(%a6),%a2
	move.w	%a2,%d6
	sub.w	%a0,%d6
	jeq	.Lbad
	lsr.w	#1,%d6
	subq.w	#1,%d6
	move.l	%a2,%a3			| zeros
	move.l	%a2,%a4
	move.l	POSE(%a6),%a1		| negative ones
1:	move.w	(%a0)+,%d0
	move.w	-32768(%a0),%d1
	jmi	3f
2:	jeq	4f
	cmp.l	%a3,%a4
	jeq	5f
	move.w	(%a3)+,(%a4)+
5:	dbra	%d6,1b
	jra	6f
4:	move.w	%d0,(%a4)+
	dbra	%d6,1b
	jra	6f
3:	move.w	%d0,-(%a1)
	move.w	%d1,-32768(%a1)
	subq.w	#1,%d6
	jmi	6f
	move.w	-(%a2),%d0
	move.w	-32766(%a2),%d1
	jmi	3b
	jra	2b
6:	move.l	%a3,%a2
	move.l	%a4,NEGS(%a6)
	move.l	%a1,SPE(%a6)
	move.l	POSE(%a6),END(%a6)
	tst.b	NSK(%a6)
	jeq	.LqrB_go
	jra	.LqrA_go
.LqrA_next:
	move.l	PTR(%a6),%a2
.LqrA_go:
	cmp.l	NEGS(%a6),%a2
	jcc	.LqrA_neg
	move.w	(%a2)+,%d0
	moveq	#0,%d1
	QSEL	.LqrA_next, .LqrA_skip
.LqrA_neg:
	move.l	SPE(%a6),%a2
	jra	.Lqn_go
.LqrA_skip:
	subq.b	#1,NSK(%a6)
	jne	.LqrA_next
.LqrB_next:
	move.l	PTR(%a6),%a2
.LqrB_go:
	cmp.l	NEGS(%a6),%a2
	jcc	.LqrB_neg
	move.w	(%a2)+,%d0
	moveq	#0,%d1
	QSEL	.LqrB_next
.LqrB_neg:
	move.l	SPE(%a6),%a2
	jra	.LqnB_go

.Lq_plain:
	btst	#1,UPR(%a6)
	jne	.Lq_next
.Lqp_next:
	tst.w	QL(%a6)
	jle	.Lbad
	move.l	PTR(%a6),%a2
	move.l	POSE(%a6),%a3
	cmp.l	%a3,%a2
	jcc	.Lqz_go
	PICK
	QTRY	.Lqp_next
.Lqz_next:
	tst.w	QL(%a6)
	jle	.Lbad
	move.l	PTR(%a6),%a2
.Lqz_go:
	cmp.l	NEGS(%a6),%a2
	jcc	.Lqn_go
	move.w	(%a2)+,%d0
	moveq	#0,%d1
	QTRY	.Lqz_next
.Lqn_next:
	move.l	PTR(%a6),%a2
.Lqn_go:
	move.l	END(%a6),%a3
	cmp.l	%a3,%a2
	jcc	.Lbad
	PICK
	QSEL	.Lqn_next, .Lqn_skip, 1
.Lqn_skip:
	subq.b	#1,NSK(%a6)
	jne	.Lqn_next
.LqnB_next:
	move.l	PTR(%a6),%a2
.LqnB_go:
	move.l	END(%a6),%a3
	cmp.l	%a3,%a2
	jcc	.Lbad
	PICK
	QSEL	.LqnB_next, , 1

| The same with a pawn on the seventh: the list may hold underpromotions, which
| are never pruned.
.Lq_next:
	move.l	PTR(%a6),%a2
	move.l	POSE(%a6),%a3
	cmp.l	%a3,%a2
	jcs	3f
	cmp.l	NEGS(%a6),%a2
	jcc	2f
	move.w	(%a2)+,%d0
	moveq	#0,%d1
	jra	4f
2:	move.l	END(%a6),%a3
	cmp.l	%a3,%a2
	jcc	.Lbad
3:	PICK
4:	move.l	%a2,PTR(%a6)
	move.w	%d1,HV(%a6)
	jbsr	tried_before
	jeq	.Lq_next
	move.w	%d0,MV(%a6)
	tst.b	%d0
	jmi	.Lq_promo
	tst.w	QL(%a6)
	jle	.Lbad
	tst.b	PRN(%a6)
	jeq	5f
	jpl	7f
	jbsr	reduced_futile
	jeq	.Lbad
	move.w	HV(%a6),%d1
7:	cmp.w	#4,LEGAL(%a6)
	jlt	6f
	cmp.w	HLIM(%a6),%d1
	jlt	.Lq_next
6:	jbsr	quiet_holds
	jeq	.Lq_next
	move.w	MV(%a6),%d0
5:	jbsr	tryq
	jra	.Lq_next
.Lq_promo:
	move.w	DEPTH(%a6),%d1
	subq.w	#1,%d1
	jbsr	try
	jra	.Lq_next

| Deferred captures.
.Lbad:
	cmp.w	#-0x1000,QL(%a6)
	jge	5f
	move.w	SEV(%a6),%d0		| quiet moves skipped: worth no more than this
	cmp.w	#1,DEPTH(%a6)
	jne	4f
	move.w	ALPHA(%a6),%d0
4:	cmp.w	BEST(%a6),%d0
	jle	5f
	move.w	%d0,BEST(%a6)
5:	move.l	LISTP(%a6),%a2
	cmp.l	BADE(%a6),%a2
	jcc	.Ldone
	lea	64(%a2),%a0		| the reference keeps 32
	cmp.l	BADE(%a6),%a0
	jcc	6f
	move.l	%a0,BADE(%a6)
	jra	6f
1:	move.l	PTR(%a6),%a2
	cmp.l	BADE(%a6),%a2
	jcc	.Ldone
6:	move.w	(%a2)+,%d0
	move.l	%a2,PTR(%a6)
	move.w	%d0,MV(%a6)
	tst.b	PRN(%a6)
	jeq	2f
	cmp.w	#4,DEPTH(%a6)
	jgt	2f
	CAPTURE
	lea	.Lt_price(%pc),%a1
	add.w	%d2,%d2
	add.w	%d4,%d4
	move.w	(%a1,%d2.w),%d7
	sub.w	(%a1,%d4.w),%d7
	move.w	DEPTH(%a6),%d2
	add.w	%d2,%d2
	add.w	.Lt_seec(%pc,%d2.w),%d7
	jle	2f
	jbsr	exchange
	jeq	1b
2:	jbsr	tryx
	jra	1b
.Lt_seec:
	.word	0,-T_SEEC,-2*T_SEEC,-3*T_SEEC,-4*T_SEEC

| No move here was good enough: credit the quiet move that led here, from depth
| two on, as learn does for a cutoff. Keeps d0, d3, d4.
.macro	CREDIT
	move.w	DEPTH(%a6),%d1
	cmp.w	#2,%d1
	jlt	.Lx3\@
	move.w	-S+MV(%a6),%d2
	jeq	.Lx3\@
	move.w	%d2,%d5
	and.w	#0x8080,%d5
	jne	.Lx3\@
	and.w	#0x7777,%d2
	add.b	%d2,%d2
	lea	g_ctx+CTX_HIST,%a0
	tst.b	SIDE(%a5)
	jne	.Lx1\@
	lea	16(%a0),%a0
.Lx1\@:
	add.w	%d2,%a0
	cmp.w	#15,%d1
	jle	.Lx2\@
	moveq	#15,%d1
.Lx2\@:
	add.w	%d1,%d1
	move.w	.Lt_credit-4(%pc,%d1.w),%d1
	move.w	(%a0),%d5
	move.w	%d1,%d2
	lsl.w	#3,%d2
	muls	%d5,%d2
	swap	%d2
	add.w	%d1,%d5
	sub.w	%d2,%d5
	cmp.w	#8000,%d5
	jle	.Lx4\@
	move.w	#8000,%d5
.Lx4\@:
	move.w	%d5,(%a0)
.Lx3\@:
.endm

.Ldone:
	move.l	SPB(%a6),%sp
	tst.w	LEGAL(%a6)
	jne	.Lstore
	move.w	ALPHA(%a6),%d0
	tst.w	EXF(%a6)
	jmi	1f			| only the excluded move
	moveq	#0,%d0
	tst.b	INCHK(%a6)
	jpl	1f
	move.w	PLYN(%a6),%d0
	sub.w	#29000,%d0
1:	rts

| Cutoff: d0 = score, sp at try's return address.
.Lcutoff:
	addq.l	#4,%sp
	move.l	%sp,%a2
	jbsr	learn
	move.l	SPB(%a6),%sp
.Lstore:
	move.w	BMOVE(%a6),%d3
	tst.w	EXF(%a6)
	jmi	9f
	move.w	BEST(%a6),%d0
	btst	#0,INCHK(%a6)
	jne	.Lpv_store
	moveq	#2,%d4
	cmp.w	ALPHA(%a6),%d0
	jgt	.Lteach
.Lupper:
	moveq	#3,%d4			| upper bound
	.if	T_PCM
	CREDIT
	.endif
.Lteach:
	move.w	RAW(%a6),%d1
	cmp.w	#-31000,%d1
	jeq	3f
	move.w	%d3,%d2
	and.w	#0x8080,%d2
	jne	3f
	move.w	%d0,%d2
	add.w	#MIM-1,%d2
	cmp.w	#2*MIM-1,%d2
	jcc	3f
	cmp.b	#2,%d4
	jeq	2f
	jlt	4f			| exact
	cmp.w	%d1,%d0
	jge	3f
4:	jbsr	corr_teach
	jra	3f
2:	cmp.w	%d1,%d0
	jle	3f
	jbsr	corr_teach
3:	move.b	DEPTH+1(%a6),-(%sp)	| depth * 256 + bound
	move.w	(%sp)+,%d1
	move.b	%d4,%d1
	move.w	BEST(%a6),%d0
	jbsr	stamp
9:	move.w	BEST(%a6),%d0
	rts
	.if	T_PCM
.Lt_credit:				| by depth, from two on
	.irp	d,2,3,4,5,6,7,8,9,10,11,12,13,14,15
	.set	HB, T_HBM*\d*\d
	.if	HB > T_HBX
	.set	HB, T_HBX
	.endif
	.word	HB*T_PCM/2
	.endr
	.endif
.Lpv_store:
	cmp.w	ALPHA0(%a6),%d0
	jle	.Lupper
	moveq	#2,%d4
	cmp.w	BETA(%a6),%d0
	jge	.Lteach
	moveq	#1,%d4
	jra	.Lteach

| ---------------------------------------------------------------------------
| Parts of making a move. All tests look at the position before the move, so an
| illegal move costs no undo.
|
| While a move is made: d2 = from, d3 = to, d5 = piece, a2 = DELTA_ATK+128,
| d7 = 0 or 1 = gives check.

| Is d2 on a line with the king at d6 (d0 = d2 - d6 or the reverse, d7 = its
| line bits), with a slider of the given colour behind it and nothing between?
| Then falls through with the step in d4, else jumps to \miss. \dir = sub or add
| moves d0 away from the king.
.macro	BEHIND dir, back, black, miss
	lea	DELTA_STEP+128,%a0
	move.b	(%a0,%d0.w),%d4
	ext.w	%d4
	move.w	%d2,%d0
	moveq	#0,%d1
.Lb1\@:
	\dir\().w	%d4,%d0
	move.b	SQ(%a5,%d0.w),%d1
	jeq	.Lb1\@
	jmi	\miss
	lea	.Lt_line(%pc),%a1
	tst.b	SIDE(%a5)
	\black	.Lb2\@
	lea	16(%a1),%a1
.Lb2\@:
	and.b	(%a1,%d1.w),%d7
	jeq	\miss
	move.w	%d2,%d0
.Lb3\@:
	\back\().w	%d4,%d0
	cmp.w	%d6,%d0
	jeq	.Lb4\@
	tst.b	SQ(%a5,%d0.w)
	jeq	.Lb3\@
	jra	\miss
.Lb4\@:
.endm
| Go to \hit if the king at d2 would be attacked on d3. Keeps d2, d3, d5, d6, a2.
.macro	KSAFE hit
	moveq	#0,%d0
	move.b	%d0,SQ(%a5,%d2.w)	| it no longer blocks lines
	move.l	%d5,%a4
	moveq	#0,%d4
	lea	SQ(%a5),%a3
	tst.b	SIDE(%a5)
	jne	.Lk1\@
	moveq	#9,%d1			| black pawns above
	cmp.b	17(%a3,%d3.w),%d1
	jeq	.Lk7\@
	cmp.b	15(%a3,%d3.w),%d1
	jeq	.Lk7\@
	lea	NPL+16(%a5),%a1
	move.b	NPCNT+1(%a5),%d4
	jra	.Lk2\@
.Lk1\@:
	moveq	#1,%d1			| white pawns below
	cmp.b	-17(%a3,%d3.w),%d1
	jeq	.Lk7\@
	cmp.b	-15(%a3,%d3.w),%d1
	jeq	.Lk7\@
	lea	NPL(%a5),%a1
	move.b	NPCNT(%a5),%d4
.Lk2\@:
	move.l	%a2,%a0
	sub.w	%d3,%a0			| by the attacker's square: king - attacker, mirrored
	moveq	#0,%d5
	subq.w	#1,%d4
.Lk3\@:
	move.b	(%a1)+,%d0
	move.b	(%a0,%d0.w),%d1
	jne	.Lk5\@
.Lk4\@:
	dbra	%d4,.Lk3\@
	move.l	%a4,%d5
	move.b	%d5,(%a3,%d2.w)
	jra	.Lk9\@
.Lk5\@:
	move.b	(%a3,%d0.w),%d5
	and.b	.Lk8\@(%pc,%d5.w),%d1
	jeq	.Lk4\@
	and.b	#0x38,%d1
	jeq	.Lk7\@
	move.w	%d3,%d1
	sub.w	%d0,%d1
	lea	DELTA_STEP+128,%a0
	move.b	(%a0,%d1.w),%d1
	ext.w	%d1
.Lk6\@:
	add.w	%d1,%d0
	cmp.w	%d3,%d0
	jeq	.Lk7\@
	tst.b	(%a3,%d0.w)
	jeq	.Lk6\@
	move.l	%a2,%a0
	sub.w	%d3,%a0
	moveq	#0,%d0
	jra	.Lk4\@
| Attacks seen from the target: pawn bits swapped.
.Lk8\@:
	.byte	0,1,4,8,16,32,64,0,0,2,4,8,16,32,64,0
.Lk7\@:
	move.l	%a4,%d5
	move.b	%d5,(%a3,%d2.w)
	jra	\hit
.Lk9\@:
.endm

| Decode the move d0 = MV, test it and go on at \place with d7 set. \cross takes
| king moves that castle or change the mirrored half of the board. A routine
| (no \cross) handles them here. With \gives, checks go there instead
| of \place so the nonchecking path can defer the board update. \king
| exposes the ordinary king path to a caller that already decoded the move.
.macro	TESTS place, illegal=.Lk_illegal, cross, gives, king, decoded
	moveq	#0x77,%d2
	and.w	%d0,%d2
	moveq	#0x77,%d3
	and.b	MV(%a6),%d3
	moveq	#0,%d5
	move.b	SQ(%a5,%d2.w),%d5
	.ifnb	\decoded
\decoded:
	.endif
	lea	DELTA_ATK+128,%a2
	moveq	#24,%d7
	move.w	OKSQ(%a6),%d6
	move.w	%d2,%d0
	sub.w	%d6,%d0
	jeq	.Lt_king\@
	move.b	(%a2,%d0.w),%d1
	and.b	%d7,%d1
	jne	.Lt_pin\@
.Lt_free\@:
	move.w	EKSQ(%a6),%d6
	move.w	%d6,%d0
	sub.w	%d3,%d0
	move.b	(%a2,%d0.w),%d1
	jne	.Lt_direct\@
.Lt_nodirect\@:
	move.w	%d6,%d0
	sub.w	%d2,%d0
	and.b	(%a2,%d0.w),%d7
	jeq	\place

| The enemy king may be uncovered.
	BEHIND	sub, add, jeq, .Lt_nochk\@
	sub.w	%d3,%d6			| staying on the line keeps it covered
	cmp.b	(%a0,%d6.w),%d4
	jne	.Lt_chk\@
.Lt_nochk\@:
	moveq	#0,%d7
	jra	\place
| The moved piece may attack the king.
.Lt_bits\@:
	| PC_ATK_BIT in piece order (the pawn bits in KSAFE are reversed).
	.byte	0,1,4,8,16,32,64,0, 0,2,4,8,16,32,64,0
.Lt_direct\@:
	and.b	.Lt_bits\@(%pc,%d5.w),%d1
	jeq	.Lt_nodirect\@
	and.b	#0x38,%d1
	jeq	.Lt_chk\@
	lea	DELTA_STEP+128,%a0
	move.b	(%a0,%d0.w),%d1
	ext.w	%d1
	move.w	%d3,%d0
.Lt_ray\@:
	add.w	%d1,%d0
	cmp.w	%d6,%d0
	jeq	.Lt_chk\@
	tst.b	SQ(%a5,%d0.w)
	jeq	.Lt_ray\@
	jra	.Lt_nodirect\@
.Lt_chk\@:
	moveq	#1,%d7
	.ifnb	\gives
	jra	\gives
	.else
	jra	\place
	.endif
| The piece may be pinned.
.Lt_pin\@:
	move.b	%d1,%d7
	BEHIND	add, sub, jne, .Lt_nopin\@
	move.w	%d3,%d0
	sub.w	%d6,%d0
	cmp.b	(%a0,%d0.w),%d4		| along the line it may move
	jne	\illegal
.Lt_nopin\@:
	moveq	#24,%d7
	jra	.Lt_free\@
| King moves. They cannot attack the other king.
.Lt_king\@:
	.ifb	\cross
	.ifnb	\king
\king:
	.endif
	btst	#3,MV(%a6)
	jne	make_special		| castling
	jbsr	king_safe
	jmi	.Lk_illegal
	pea	.Lt_kdone(%pc)
	.else
	move.w	%d2,%d0
	eor.w	%d3,%d0
	btst	#2,%d0
	jne	\cross
	subq.w	#2,%d0
	jeq	\cross
	KSAFE	\illegal
	.endif
	move.w	EKSQ(%a6),%d6
	jra	.Lt_nodirect\@
.endm

| The board and the child's lazy update for a quiet move. Called either
| from the parent (child = S) or from the child after its probe (child = 0).
.macro	PUTQ slot, acc, child
	moveq	#0,%d0
	move.b	%d0,SQ(%a5,%d2.w)
	move.b	%d5,SQ(%a5,%d3.w)
	moveq	#0,\slot
	move.b	PIDX(%a5,%d2.w),\slot
	move.b	\slot,PIDX(%a5,%d3.w)
	move.l	\child+ACCP(%a6),\acc
	lea	ACC_DIRTY(\acc),\acc
	move.w	#0x0101,(\acc)+
	move.b	%d5,(\acc)+
	move.b	%d2,(\acc)+
	move.b	%d5,(\acc)+
	move.b	%d3,(\acc)+
	move.l	%d0,(\acc)+
	move.w	2-ACC_SIZE(\acc),2(\acc)	| pawn structure
.endm

| Child hash after a quiet move by piece \pc. Leaves a3 and a2 at the
| two PCSQ pads, so the list and pawn key can be updated later.
.macro	HASHQ pc, high, rows
	add.w	\pc,\pc
	add.w	\pc,\pc
	.ifnb	\rows
	move.l	\rows(%pc,\pc\().w),%a2
	.else
	lea	PCSQ_ROW,%a2
	move.l	(%a2,\pc\().w),%a2
	.endif
	move.l	RH(%a6),%d6
	move.w	RHH(%a6),\high
	lsl.w	#3,%d2
	lea	64(%a2,%d2.w),%a3	| remove, with the change of side
	move.l	(%a3)+,%d0
	eor.l	%d0,%d6
	move.w	(%a3)+,%d0
	eor.w	%d0,\high
	move.w	%d3,%d0
	lsl.w	#3,%d0
	add.w	%d0,%a2
	move.l	(%a2)+,%d0
	eor.l	%d0,%d6
	move.w	(%a2)+,%d0
	eor.w	%d0,\high
	move.l	%d6,S+RH(%a6)
	move.w	\high,S+RHH(%a6)
.endm

| Place a quiet move, no promotion, after TESTS. Pawn moves go on at \pawn, and
| \rights drops castling rights and an expired ep square.
.macro	PLACEQ pawn, rights
	PUTQ	%d4, %a1, S
	HASHQ	%d5, %d5
	add.w	(%a2),%d4
	move.b	%d3,NPL+32(%a5,%d4.w)
	move.w	%d4,LIDX(%a6)
	jpl	\pawn
	move.w	64(%a2),DEST(%a6)
	move.l	CHST(%a6),SIDE(%a5)
	tst.b	CHST+1(%a6)
	jne	\rights
.endm

.macro	PAWNKEY acc
	move.w	(%a3),%d0
	move.w	64(%a2),%d1
	eor.w	%d1,%d0
	eor.w	%d0,2(\acc)
.endm

| Pawn: structure key, clock, and the en passant square if a pawn stands ready.
.macro	PAWNQ made, rights, defer=0
	.if	!\defer
	PAWNKEY	%a1
	.endif
	move.l	CHST(%a6),%d4
	clr.b	%d4
	lea	SQ64_TBL,%a0
	moveq	#64,%d0
	or.b	(%a0,%d3.w),%d0
	btst	#24,%d4
	jne	.Lq1\@
	or.w	#512,%d0		| black
.Lq1\@:	move.w	%d0,DEST(%a6)
	btst	#3,MV+1(%a6)
	jne	.Lq3\@
.Lq2\@:
	move.l	%d4,SIDE(%a5)
	tst.b	CHST+1(%a6)
	jne	\rights
	jra	\made
.Lq3\@:
	moveq	#9,%d0			| enemy pawn beside it?
	moveq	#16,%d1
	btst	#24,%d4
	jne	.Lq4\@
	moveq	#1,%d0
	moveq	#-16,%d1
.Lq4\@:	move.w	%d3,%d2
	subq.w	#1,%d2
	cmp.b	SQ(%a5,%d2.w),%d0
	jeq	.Lq5\@
	cmp.b	SQ+2(%a5,%d2.w),%d0
	jne	.Lq2\@
.Lq5\@:	moveq	#0x77,%d0
	and.b	MV+1(%a6),%d0
	add.b	%d1,%d0			| the square passed over
	ror.w	#8,%d4
	move.b	%d0,%d4
	rol.w	#8,%d4
	and.w	#7,%d0
	add.w	%d0,%d0
	lea	ZOB_EP_HI,%a0
	move.w	(%a0,%d0.w),%d1
	eor.w	%d1,S+RHH(%a6)
	add.w	%d0,%d0
	lea	ZOB_EP,%a0
	move.l	(%a0,%d0.w),%d1
	eor.l	%d1,S+RH(%a6)
	jra	.Lq2\@
.endm

| Castling rights exist: drop those that MV ends. Or an ep square expires.
.macro	RIGHTS made, tmp=%d3
	moveq	#0,%d0
	move.b	CHST+1(%a6),%d0
	jpl	.Lr1\@
	moveq	#7,%d1
	and.b	ST+2(%a6),%d1
	add.w	%d1,%d1
	lea	ZOB_EP_HI,%a0
	move.w	(%a0,%d1.w),%d2
	eor.w	%d2,S+RHH(%a6)
	add.w	%d1,%d1
	lea	ZOB_EP,%a0
	move.l	(%a0,%d1.w),%d2
	eor.l	%d2,S+RH(%a6)
	and.w	#15,%d0
.Lr1\@:	lea	CASTLE_MASK,%a0
	moveq	#0x77,%d1
	and.b	MV(%a6),%d1
	move.b	(%a0,%d1.w),%d2
	moveq	#0x77,%d1
	and.b	MV+1(%a6),%d1
	and.b	(%a0,%d1.w),%d2
	and.w	%d0,%d2
	move.b	%d2,SIDE+1(%a5)
	cmp.b	%d0,%d2
	jeq	\made
	add.w	%d0,%d0
	add.w	%d2,%d2
	lea	ZOB_CASTLE_HI,%a0
	move.w	(%a0,%d0.w),%d1
	move.w	(%a0,%d2.w),\tmp
	eor.w	\tmp,%d1
	eor.w	%d1,S+RHH(%a6)
	add.w	%d0,%d0
	add.w	%d2,%d2
	lea	ZOB_CASTLE,%a0
	move.l	(%a0,%d0.w),%d1
	move.l	(%a0,%d2.w),\tmp
	eor.l	\tmp,%d1
	eor.l	%d1,S+RH(%a6)
	jra	\made
.endm

| Place a capture, no promotion, not en passant, after TESTS. A pawn's own data is
| set at \pawn, which comes back to \back.
.macro	PLACEX pawn, back, rights
	moveq	#0,%d4
	move.b	SQ(%a5,%d3.w),%d4	| victim
	moveq	#0,%d1
	move.b	PIDX(%a5,%d3.w),%d1	| its slot
	move.b	%d5,SQ(%a5,%d3.w)
	moveq	#0,%d6
	move.b	%d6,SQ(%a5,%d2.w)
	move.l	S+ACCP(%a6),%a1
	lea	ACC_DIRTY(%a1),%a1
	move.w	#0x0101,(%a1)+
	move.b	%d5,(%a1)+
	move.b	%d2,(%a1)+
	move.b	%d5,(%a1)+
	move.b	%d3,(%a1)+
	move.b	%d4,(%a1)+
	move.b	%d3,(%a1)+
	move.w	%d6,(%a1)+
	move.w	2-ACC_SIZE(%a1),2(%a1)	| pawn structure
	move.b	PIDX(%a5,%d2.w),%d6	| the mover's slot
	move.b	%d6,PIDX(%a5,%d3.w)
	lea	PCSQ_ROW,%a0
	add.w	%d5,%d5
	add.w	%d5,%d5
	move.l	(%a0,%d5.w),%a2
	move.w	%d4,%d0
	add.w	%d0,%d0
	add.w	%d0,%d0
	move.w	%d0,%a4			| 4 * victim
	move.l	(%a0,%d0.w),%a0
	lsl.w	#3,%d2
	lea	64(%a2,%d2.w),%a3	| remove, with the change of side
	move.w	%d3,%d0
	lsl.w	#3,%d0
	add.w	%d0,%a2
	add.w	%d0,%a0
	move.l	RH(%a6),%d2
	move.w	RHH(%a6),%d5
	move.l	(%a3)+,%d0
	eor.l	%d0,%d2
	move.w	(%a3)+,%d0
	eor.w	%d0,%d5
	move.l	(%a2)+,%d0
	eor.l	%d0,%d2
	move.w	(%a2)+,%d0
	eor.w	%d0,%d5
	move.l	(%a0)+,%d0
	eor.l	%d0,%d2
	move.w	(%a0)+,%d0
	eor.w	%d0,%d5
	move.l	%d2,S+RH(%a6)
	move.w	%d5,S+RHH(%a6)
	add.w	(%a2),%d6
	move.b	%d3,NPL+32(%a5,%d6.w)
	move.w	%d6,LIDX(%a6)
	jpl	\pawn
	move.w	64(%a2),DEST(%a6)
\back:
| The victim leaves its list: the last piece fills the gap.
	move.w	(%a0),%d6
	jmi	.Lz1\@
	move.w	64(%a0),%d0		| pawn: structure key
	eor.w	%d0,2(%a1)
.Lz1\@:
	move.l	PHASE(%a5),%d0
	move.l	%d0,PHM(%a6)
	sub.l	.Lz3\@(%pc,%a4.w),%d0
	move.l	%d0,PHASE(%a5)
	lea	NPL+32(%a5,%d6.w),%a0
	move.w	.Lz4\@(%pc,%a4.w),%d0
	subq.b	#1,(%a0,%d0.w)
	moveq	#0,%d2
	move.b	(%a0,%d0.w),%d2		| last slot
	movem.w	%d0-%d2/%d4/%d6,COF(%a6)
	cmp.w	%d2,%d1
	jeq	.Lz2\@
	moveq	#0,%d0
	move.b	(%a0,%d2.w),%d0
	move.b	%d0,(%a0,%d1.w)
	move.b	%d1,PIDX(%a5,%d0.w)
.Lz2\@:
	move.l	CHST(%a6),%d4
	clr.b	%d4
	move.l	%d4,SIDE(%a5)
	tst.b	CHST+1(%a6)
	jne	\rights
	jra	.Lz5\@
| By piece: phase and material in one long. The byte between them takes the carry.
.Lz3\@:
	.long	0, T_MP, 0x1000000+T_MN, 0x1000000+T_MB, 0x2000000+T_MR, 0x4000000+T_MQ, 0, 0
	.long	0,-T_MP, 0x1000000-T_MN, 0x1000000-T_MB, 0x2000000-T_MR, 0x4000000-T_MQ, 0, 0
| From the list to its counter.
.Lz4\@:
	.word	0,0, 16,0, 32,0, 32,0, 32,0, 32,0, 0,0, 0,0
	.word	0,0,  9,0, 17,0, 17,0, 17,0, 17,0, 0,0, 0,0
.Lz5\@:
.endm

| A pawn captures: structure key and destination.
.macro	PAWNX back
	move.w	(%a3),%d0
	move.w	64(%a2),%d5
	eor.w	%d5,%d0
	eor.w	%d0,2(%a1)
	lea	SQ64_TBL,%a3
	moveq	#64,%d0
	or.b	(%a3,%d3.w),%d0
	tst.b	SIDE(%a5)
	jeq	.Lz6\@
	or.w	#512,%d0
.Lz6\@:	move.w	%d0,DEST(%a6)
	jra	\back
.endm

| Take back what PLACEX did. Keeps d0.
.macro	UNDOX
	moveq	#0x77,%d2
	and.b	MV+1(%a6),%d2
	moveq	#0x77,%d3
	and.b	MV(%a6),%d3
	move.w	LIDX(%a6),%d1
	move.b	SQ(%a5,%d3.w),SQ(%a5,%d2.w)
	move.b	PIDX(%a5,%d3.w),PIDX(%a5,%d2.w)
	move.b	%d2,NPL+32(%a5,%d1.w)
	move.l	ST(%a6),SIDE(%a5)
	UNDOV
.endm
| The victim's part. d3 = to.
.macro	UNDOV
	move.l	PHM(%a6),PHASE(%a5)
	movem.w	COF(%a6),%d1-%d2/%d4-%d6	| counter, slot, last slot, piece, list
	move.b	%d5,SQ(%a5,%d3.w)
	lea	NPL+32(%a5,%d6.w),%a0
	addq.b	#1,(%a0,%d1.w)
	cmp.w	%d4,%d2
	jeq	.Lz7\@
	moveq	#0,%d1
	move.b	(%a0,%d2.w),%d1		| back to the end of the list
	move.b	%d1,(%a0,%d4.w)
	move.b	%d4,PIDX(%a5,%d1.w)
.Lz7\@:
	move.b	%d3,(%a0,%d2.w)
	move.b	%d2,PIDX(%a5,%d3.w)
.endm

| Search the child at \node, d6 deep. Its score for this side is in d0.
.macro	DOWN node, back
	move.w	ALPHA(%a6),%d7
	not.w	%d7
	lea	S(%a6),%a6
	jbsr	\node
\back:
	lea	-S(%a6),%a6
	neg.w	%d0
.endm

| ---------------------------------------------------------------------------
| Search MV to a given depth. d1 = child depth. Returns if
| there is no cutoff, with a searched quiet move or capture pushed on the stack.
try:
	move.w	%d1,ND(%a6)
	tst.b	INCHK(%a6)
	jeq	1f
	btst	#0,INCHK(%a6)
	jne	pv_try
	jbsr	evades
	jeq	.Ltry_no
	move.w	MV(%a6),%d0
	jbsr	make_evasion
	jra	2f
try_ev:					| quiet move known to meet the check
	move.w	%d1,ND(%a6)
	btst	#0,INCHK(%a6)
	jne	pv_try
	move.w	MV(%a6),%d0
	jbsr	make_quiet
	jra	2f
1:	move.w	MV(%a6),%d0
	jbsr	make
2:	tst.w	%d0
	jmi	.Ltry_no
	addq.w	#1,LEGAL(%a6)
	move.w	ND(%a6),%d6
	jbsr	child
	jbsr	take_back
	cmp.w	BEST(%a6),%d0
	jle	2f
	move.w	%d0,BEST(%a6)
	move.w	MV(%a6),BMOVE(%a6)
	cmp.w	ALPHA(%a6),%d0
	jgt	.Lcutoff
	moveq	#0,%d1
	move.b	PRNOK(%a6),%d1
	jeq	2f
	cmp.w	#-MIM,%d0
	jle	2f
	move.w	%d1,PRNOK(%a6)		| and PRN
	sub.w	#BIAS,QL(%a6)
2:	move.w	MV(%a6),%d0
	jmi	3f			| capture
	tst.b	%d0
	jmi	.Ltry_no		| plain promotion: not recorded
	subq.w	#1,QL(%a6)
3:	move.l	(%sp)+,%a0
	move.w	%d0,-(%sp)
	jmp	(%a0)
.Ltry_no:
	tst.w	QL(%a6)
	rts

| The same for a capture or promotion MV at full depth.
.Ltx_pv:				| later moves share the way of other nodes
	btst	#0,INCHK(%a6)
	jeq	.Ltx_other
	tst.w	LEGAL(%a6)
	jeq	.Ltx_other
	tst.b	INCHK(%a6)
	jpl	.Ltx_go
.Ltx_other:
	move.w	DEPTH(%a6),%d1
	subq.w	#1,%d1
	jra	try
.Ltx_no:
	rts
.Ltx_pawn:
	PAWNX	.Ltx_back
.Ltx_rights:
	RIGHTS	.Ltx_made
tryx:
	tst.b	INCHK(%a6)
	jne	.Ltx_pv
.Ltx_go:
	move.w	MV(%a6),%d0
	moveq	#0x88-256,%d1		| promotion, en passant
	and.b	%d0,%d1
	jne	.Ltx_other
	TESTS	.Ltx_place, .Ltx_no, .Ltx_other
.Ltx_place:
	PLACEX	.Ltx_pawn, .Ltx_back, .Ltx_rights
.Ltx_made:
	addq.w	#1,LEGAL(%a6)
	move.w	DEPTH(%a6),%d6
	tst.w	%d7
	jne	.Ltx_check
	subq.w	#1,%d6
	jeq	.Ltx_leaf
	DOWN	zab_x, tx_ret
.Ltx_undo:
	UNDOX
	cmp.w	BEST(%a6),%d0
	jgt	.Ltx_better
.Ltx_next:
	move.l	(%sp)+,%a0
	move.w	MV(%a6),-(%sp)
	jmp	(%a0)
.Ltx_better:
	cmp.w	ALPHA(%a6),%d0
	jgt	.Lhigh
	move.w	%d0,BEST(%a6)
	move.w	MV(%a6),BMOVE(%a6)
	moveq	#0,%d1
	move.b	PRNOK(%a6),%d1
	jeq	.Ltx_next
	cmp.w	#-MIM,%d0
	jle	.Ltx_next
	move.w	%d1,PRNOK(%a6)		| and PRN
	sub.w	#BIAS,QL(%a6)
	jra	.Ltx_next
.Ltx_leaf:
	DOWN	zq0_x, tx_ret_q
	jra	.Ltx_undo
.Ltx_check:
	subq.w	#1,%d6
	DOWN	zab_chk, tx_ret_chk
	jra	.Ltx_undo

| The same for a quiet move with late-move reduction, all in one piece. HV is set;
| tryq_zw knows that the node is neither in check nor on the principal variation,
| tryq has the move in d0.
| quiet_zw does the same unless quiet_holds fails. Has the move in d0.
| All return with the flags of QL or, if it did not change, with Z and N clear.
quiet_zw:
	moveq	#0x77,%d2
	and.w	%d0,%d2
	moveq	#0,%d5
	move.b	SQ(%a5,%d2.w),%d5
	move.w	%d5,%d1
	add.w	%d1,%d1
	lea	.Lt_quiet_price(%pc),%a0
	move.w	(%a0,%d1.w),%d7
	sub.w	SEEQ(%a6),%d7
	jgt	1f
	moveq	#0x77,%d3
	and.b	MV(%a6),%d3
	jra	.Ltq_dec
1:	move.w	%d2,%d5
	move.w	%d1,%d2
	moveq	#0x77,%d0
	and.b	MV(%a6),%d0
	jbsr	exchange
	jne	tryq_zw
	moveq	#1,%d0
	rts
tryq_zw:
	move.w	MV(%a6),%d0
	jra	.Ltq_go
.Ltq_slow:
	jbsr	.Lq_king		| d2/d3/d5, a2 and d7 still set by TESTS
.Ltq_any:
	move.w	%d0,%d7
	jmi	.Ltq_no
	addq.w	#1,LEGAL(%a6)
	move.w	DEPTH(%a6),%d6
	subq.w	#1,%d6
	cmp.w	#2,%d6
	jlt	.Ltq_placed
	bset	#8,%d7			| already placed; low byte still gives check
	jra	.Ltq_lmr
.Ltq_no:
	tst.w	QL(%a6)
	rts
.Ltq_pv:				| later moves share the way of other nodes
	tst.w	LEGAL(%a6)
	jeq	pv_tryq
	tst.b	INCHK(%a6)
	jpl	.Ltq_go
	jra	pv_tryq
.Ltq_other:
	btst	#0,INCHK(%a6)
	jne	.Ltq_pv
	jbsr	evades
	jeq	.Ltq_no
	move.w	MV(%a6),%d0
	jbsr	make_evasion
	move.w	%d0,%d7
	jmi	.Ltq_no
	addq.w	#1,LEGAL(%a6)
	move.w	DEPTH(%a6),%d6
	subq.w	#1,%d6
	jra	.Ltq_placed
.Ltq_pawn:
	PAWNQ	.Ltq_made, .Ltq_rights, 1
.Ltq_rights:
	RIGHTS	.Ltq_made, %d6
.Ltq_gives:
	jbsr	.Lq_place
	jra	.Ltq_any
tryq:
	tst.b	INCHK(%a6)
	jne	.Ltq_other
.Ltq_go:
	TESTS	.Ltq_place, .Ltq_no, .Ltq_slow, .Ltq_gives, , .Ltq_dec
| Local PCSQ_ROW for the deferred path. TESTS always branches away.
| Each relocated pointer addresses 128 eight-byte entries for one piece.
.Ltq_rows:
	.irp	p,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
	.long	PCSQ_TBL+1024*\p
	.endr
.Ltq_place:
| Until the child needs its board, change just the state and the keys.
| Keep the mover in d5, from in a4, to in d3, and the two PCSQ pads in
| a3/a2. LMR, rep_scan and PROBE leave these alone.
	move.w	%d2,%a4
	move.w	%d5,%d0
	HASHQ	%d0, %d1, .Ltq_rows
	tst.w	(%a2)
	jpl	.Ltq_pawn
	move.l	CHST(%a6),SIDE(%a5)
	tst.b	CHST+1(%a6)
	jne	.Ltq_rights
.Ltq_made:
	addq.w	#1,LEGAL(%a6)
	move.w	DEPTH(%a6),%d6
	subq.w	#1,%d6
	jne	.Ltq_node
	DOWN	tq_leaf, tq_ret_q
.Ltq_back:
	move.w	MV(%a6),%d4
	move.w	LIDX(%a6),%d1
	moveq	#0x77,%d2
	and.w	%d4,%d2
	moveq	#0x77,%d3
	and.b	MV(%a6),%d3
	move.b	SQ(%a5,%d3.w),SQ(%a5,%d2.w)
	move.b	PIDX(%a5,%d3.w),PIDX(%a5,%d2.w)
	clr.b	SQ(%a5,%d3.w)
	move.b	%d2,NPL+32(%a5,%d1.w)
	move.l	ST(%a6),SIDE(%a5)
.Ltq_undone:
	cmp.w	BEST(%a6),%d0
	jgt	.Ltq_better
.Ltq_next:
	move.l	(%sp)+,%a0
	move.w	%d4,-(%sp)
	subq.w	#1,QL(%a6)
	jmp	(%a0)
.Ltq_better:
	cmp.w	ALPHA(%a6),%d0
	jgt	.Lhigh
	move.w	%d0,BEST(%a6)
	move.w	%d4,BMOVE(%a6)
	moveq	#0,%d1
	move.b	PRNOK(%a6),%d1
	jeq	.Ltq_next
	cmp.w	#-MIM,%d0
	jle	.Ltq_next
	move.w	%d1,PRNOK(%a6)		| and PRN
	sub.w	#BIAS,QL(%a6)
	jra	.Ltq_next
.Ltq_special:				| already placed or searched a second time
	jbsr	take_back
	move.w	MV(%a6),%d4
	jra	.Ltq_undone
| Above alpha at full depth, and MV is taken back. On the principal variation it
| is made once more and searched with the open window, unless it reaches beta.
.Lhigh:
	tst.b	INCHK(%a6)
	jne	2f
1:	move.w	%d0,BEST(%a6)
	move.w	MV(%a6),BMOVE(%a6)
	jra	.Lcutoff
2:	btst	#0,INCHK(%a6)
	jeq	1b
	cmp.w	BETA(%a6),%d0
	jge	1b
	move.w	MV(%a6),%d0
	jbsr	make
	move.w	DEPTH(%a6),%d6
	subq.w	#1,%d6
	jbsr	child_pv
	jra	.Lpv_back

.Ltq_clamp:
	cmp.w	#63,%d2
	jle	1f
	moveq	#63,%d2
1:	cmp.w	#63,%d1
	jle	.Ltq_look
	moveq	#63,%d1
	jra	.Ltq_look
.Ltq_node:
	cmp.w	#2,%d6
	jlt	.Ltq_full
.Ltq_lmr:				| d7 = 0 deferred, 256 placed, 257 check
	move.w	LEGAL(%a6),%d1
	cmp.w	#3,%d1
	jlt	.Ltq_plain
	move.w	%d6,%d2
	addq.w	#1,%d2
	move.w	%d2,%d0
	or.w	%d1,%d0
	cmp.w	#63,%d0
	jhi	.Ltq_clamp
.Ltq_look:
	lsl.w	#6,%d2
	add.w	%d1,%d2
	lea	LMR_TBL,%a0
	moveq	#1,%d0
	add.b	(%a0,%d2.w),%d0
	add.b	IMPR(%a6),%d0		| each 0 or -1; on the principal variation
	add.b	KF(%a6),%d0		| IMPR is one less
	move.w	HV(%a6),%d1		| history value * T_LMRH / 16384, most often
	cmp.w	#65535/(4*T_LMRH)+1,%d1	| 0 or -1
	jcs	2f
	cmp.w	#-(65536/(4*T_LMRH)),%d1
	jcs	1f
	addq.b	#1,%d0
	jra	2f
1:	muls	#4*T_LMRH,%d1
	swap	%d1
	sub.b	%d1,%d0
2:	sub.b	%d7,%d0
	sub.b	CUT(%a6),%d0
	jle	.Ltq_plain
	st	S+CUT(%a6)
	sub.w	%d0,%d6
	jgt	4f
	moveq	#1,%d6
4:	tst.w	%d7
	jne	5f
	DOWN	tq_node, tq_ret_red
	UNCUT	%d1
	cmp.w	ALPHA(%a6),%d0
	jle	.Ltq_back
	moveq	#0,%d0
	jra	7f
5:	tst.b	%d7
	jeq	.Ltq_placed_red
	DOWN	zab_chk, tq_ret_redchk
	UNCUT	%d1
	cmp.w	ALPHA(%a6),%d0
	jle	.Ltq_special
	moveq	#1,%d0
	jra	7f
.Ltq_placed_red:
	DOWN	zab_q, tq_ret_placed_red
	UNCUT	%d1
	cmp.w	ALPHA(%a6),%d0
	jle	.Ltq_special
	moveq	#0,%d0
7:	move.w	DEPTH(%a6),%d6		| reduced and fails high: full depth
	subq.w	#1,%d6
	jbsr	child
	jra	.Ltq_special
.Ltq_plain:
	tst.w	%d7
	jne	.Ltq_placed
.Ltq_full:
	DOWN	tq_node, tq_ret_full
	jra	.Ltq_back
.Ltq_placed:
	tst.b	%d7
	jne	.Ltq_check
	tst.w	%d6
	jeq	1f
	DOWN	zab_q, tq_ret_placed
	jra	.Ltq_special
1:	DOWN	zq0_q, tq_ret_placed_q
	jra	.Ltq_special
.Ltq_check:
	DOWN	zab_chk, tq_ret_chk
	jra	.Ltq_special

| A nonchecking quiet child. Check draws, ply limit and pulse just as
| zab_q and zq0_q do. Take the ordinary entry if a poll or the last
| ply needs the board, so core_unwind always sees a fully made move.
tq_leaf:
	cmp.b	#4,HM(%a5)
	jcc	.Ld_repq
.Ld_qmat:
	tst.b	DEEP(%a6)
	jmi	.Ld_qslow
	subq.b	#2,PULSE(%a5)
	jle	.Ld_qpoll
	lea	.Ld_stand(%pc),%a1
	jra	.Ld_probe
.Ld_repq:
	jbsr	rep_scan
	jeq	.Ld_qmat
	subq.b	#1,PULSE(%a5)
	jne	.Ld_draw
	addq.b	#1,PULSE(%a5)
	jra	.Ld_qslow
.Ld_qpoll:
	addq.b	#2,PULSE(%a5)
.Ld_qslow:
	lea	zq0_q(%pc),%a1
	jra	.Ld_place
.Ld_poll:
	lea	.Lnq_poll(%pc),%a1
	jra	.Ld_place
.Ld_deep:
	lea	.Ldeep(%pc),%a1
	jra	.Ld_place
.Ld_rep:
	jbsr	rep_scan
	jeq	.Ld_mat
.Ld_draw:
	moveq	#0,%d0
	jra	.Ld_result
tq_node:
	subq.b	#1,PULSE(%a5)
	jeq	.Ld_poll
	cmp.b	#4,HM(%a5)
	jcc	.Ld_rep
.Ld_mat:
	tst.b	DEEP(%a6)
	jmi	.Ld_deep
	lea	.Ln_miss(%pc),%a1
.Ld_probe:
	PROBE	.Ld_miss
	cmp.b	6(%a0),%d6
	jle	1f
	tst.w	%d6			| no depth test at the horizon
	jne	.Ld_hit
1:
	TSCORE	%a0,%d1
	cmp.w	%d7,%d1
	jgt	1f
	cmp.b	#2,%d2
	jeq	.Ld_hit
	move.w	%d1,%d0
	jra	.Ld_again
1:	cmp.b	#3,%d2
	jeq	.Ld_hit
	move.w	%d1,%d0
	jra	.Ld_return
.Ld_hit:
	move.w	2(%a0),%d4
	tst.w	%d6
	jeq	.Ld_place
	lea	.Ln_hit(%pc),%a1
	jra	.Ld_place
.Ld_miss:
	moveq	#0,%d4
.Ld_place:
| a1 selects the continuation. Leave the TT entry in a0 and its move
| in d4 for a hit which didn't cut. No second probe after placement.
	move.w	%a4,%d2
	PUTQ	%d1, %a4, 0
	add.w	(%a2),%d1
	move.b	%d3,NPL+32(%a5,%d1.w)
	move.w	%d1,-S+LIDX(%a6)
	jpl	.Ld_pawn
	move.w	64(%a2),-S+DEST(%a6)
.Ld_ready:
	moveq	#1,%d5
	jmp	(%a1)
.Ld_pawn:
	PAWNKEY	%a4
	jra	.Ld_ready

| The parent searches a reduced fail-high again at full depth.
.Ld_result:
	cmp.w	%d7,%d0
	jgt	.Ld_return
.Ld_again:
	move.w	%d6,%d1
	addq.w	#1,%d1
	cmp.w	-S+DEPTH(%a6),%d1
	jlt	.Ld_full
.Ld_return:
	addq.l	#4,%sp			| bypass DOWN and the take-back
	lea	-S(%a6),%a6
	neg.w	%d0
	UNCUT	%d1
	move.l	ST(%a6),SIDE(%a5)
	move.w	MV(%a6),%d4
	jra	.Ltq_undone
.Ld_full:
| A6 and the window are already the child's. Return as from the full
| search, since a second return to tq_ret_red would repeat the search.
	move.w	-S+DEPTH(%a6),%d6
	subq.w	#1,%d6
	move.b	-S+CUT(%a6),%d1
	not.b	%d1
	move.b	%d1,CUT(%a6)
	lea	zab(%pc),%a1
	lea	tq_ret_full(%pc),%a0
	move.l	%a0,(%sp)
	jra	.Ld_place

| Principal variation: the first legal move gets the whole window, the others
| must beat alpha before they do. The stack holds searched moves as in try.
pv_tryq:
	move.w	DEPTH(%a6),%d1
	subq.w	#1,%d1
pv_try:
	move.w	%d1,PND(%a6)
	tst.b	INCHK(%a6)
	jpl	2f
	jbsr	evades
	jeq	.Ltry_no
	move.w	MV(%a6),%d0
	jbsr	make_evasion
	jra	3f
2:	move.w	MV(%a6),%d0
	jbsr	make
3:	move.w	%d0,PGIV(%a6)
	jmi	.Ltry_no
	move.w	LEGAL(%a6),%d1
	addq.w	#1,LEGAL(%a6)
	tst.w	%d1
	jne	4f
	move.w	PND(%a6),%d6
	jbsr	child_pv
	jra	.Lpv_back
4:	move.w	DEPTH(%a6),%d6
	subq.w	#1,%d6
	jbsr	child
	cmp.w	ALPHA(%a6),%d0
	jle	.Lpv_back
	cmp.w	BETA(%a6),%d0
	jge	.Lpv_back
	move.w	DEPTH(%a6),%d6
	subq.w	#1,%d6
	move.w	PGIV(%a6),%d0
	jbsr	child_pv
.Lpv_back:
	jbsr	take_back
	cmp.w	BEST(%a6),%d0
	jle	5f
	move.w	%d0,BEST(%a6)
	move.w	MV(%a6),BMOVE(%a6)
	cmp.w	ALPHA(%a6),%d0
	jle	5f
	cmp.w	BETA(%a6),%d0
	jge	.Lcutoff
	move.w	%d0,ALPHA(%a6)
	add.w	#MIM-1,%d0		| one ply less for the other moves
	cmp.w	#2*MIM-1,%d0
	jcc	5f
	move.w	DEPTH(%a6),%d1
	subq.w	#4,%d1
	cmp.w	#8,%d1
	jcc	5f
	subq.w	#1,DEPTH(%a6)
5:	move.w	MV(%a6),%d0
	jmi	6f			| capture
	tst.b	%d0
	jmi	.Ltry_no
6:	move.l	(%sp)+,%a0
	move.w	%d0,-(%sp)
	tst.w	QL(%a6)
	jmp	(%a0)

| Child with the rest of a principal variation's window. d0 = 1 if the move
| gives check, d6 = depth.
child_pv:
	move.w	BETA(%a6),%d7
	move.w	ALPHA(%a6),%d1
	move.w	%d7,%d2
	sub.w	%d1,%d2
	subq.w	#1,%d2
	jeq	child			| nothing left between the bounds
	neg.w	%d7
	neg.w	%d1
	lea	S(%a6),%a6
	move.w	%d1,BETA(%a6)
	tst.w	%d0
	jne	2f
	tst.w	%d6
	jeq	1f
	jbsr	zpv
	jra	3f
1:	jbsr	zqo0
	jra	3f
2:	jbsr	zpv_chk
pv_ret:
3:	lea	-S(%a6),%a6
	st	S+CUT(%a6)		| zpv cleared it
	neg.w	%d0
	rts

| Child node. d0 = 1 if the move gives check, d6 = depth. Score for this side.
child:
	move.w	ALPHA(%a6),%d7
	not.w	%d7
	lea	S(%a6),%a6
	tst.w	%d0
	jne	2f
	tst.w	%d6
	jeq	1f
	jbsr	zab
	jra	3f
1:	jbsr	zq0
	jra	3f
2:	jbsr	zab_chk
child_ret:
3:	lea	-S(%a6),%a6
	neg.w	%d0
	rts

| ---------------------------------------------------------------------------
| Making moves. d0 = MV on entry. d0 = -1 illegal, 0 legal, 1 gives check. All
| tests look at the position before the move, so an illegal move costs no undo.
|
| While a move is made: d2 = from, d3 = to, d5 = piece, a2 = DELTA_ATK+128,
| d7 = 0 or 1 = gives check.

| Lines on which a piece slides: white, then black.
.Lt_line:
	.byte	0,0,0,8,16,24,0,0, 0,0,0,0,0,0,0,0
	.byte	0,0,0,0,0,0,0,0, 0,0,0,8,16,24,0,0

.Lk_illegal:
	moveq	#-1,%d0
	rts

| The king has moved: its accumulator half is rebuilt if it crossed the d/e line.
.Lt_kdone:
	move.b	MV(%a6),%d1
	move.b	MV+1(%a6),%d2
	eor.b	%d1,%d2
	btst	#2,%d2
	jeq	1f
	moveq	#0,%d1
	move.b	ST(%a6),%d1
	move.l	S+ACCP(%a6),%a1
	lea	ACC_DIRTY(%a1),%a1
	move.b	#2,(%a1,%d1.w)
	clr.w	LIDX(%a6)
	st	KX(%a6)
1:	tst.w	%d0
	rts

| N set: the king at d2 would be attacked on d3. Keeps d2, d3, d5, d6, a2.
king_safe:
	KSAFE	.Lk_illegal
	moveq	#0,%d0
	rts

| ---------------------------------------------------------------------------
| Any move, not in check.
make:
	tst.b	%d0
	jmi	make_promo
	tst.w	%d0
	jpl	make_quiet
	btst	#3,%d0
	jne	make_special		| en passant
	jra	make_capture
| In check: MV is a king move or answers the only check.
make_evasion:
	tst.b	%d0
	jmi	make_promo
	tst.w	%d0
	jpl	make_quiet
	btst	#3,%d0
	jne	make_answer		| en passant
	jra	make_capture

| ---------------------------------------------------------------------------
| Quiet move, no promotion.
make_quiet:
	TESTS	.Lq_place, king=.Lq_king
.Lq_place:
	PLACEQ	.Lq_pawn, rights
.Lq_made:
	move.w	%d7,%d0
	rts
.Lq_pawn:
	PAWNQ	.Lq_made, rights
rights:
	RIGHTS	.Lq_made

| ---------------------------------------------------------------------------
| Capture, no promotion, not en passant.
.Lx_pawn:
	PAWNX	.Lx_back
make_capture:
	TESTS	.Lx_place
.Lx_place:
	PLACEX	.Lx_pawn, .Lx_back, rights
	move.w	%d7,%d0
	rts

| ---------------------------------------------------------------------------
| Promotion, with or without a capture. In check it answers the only check.
| UNDO holds the pawn's slot.
make_promo:
	moveq	#0x77,%d2
	and.w	%d0,%d2
	moveq	#0x77,%d3
	and.b	MV(%a6),%d3
	moveq	#2,%d5			| knight, bishop, rook or queen
	btst	#3,%d0
	jeq	1f
	addq.w	#1,%d5
1:	btst	#3,MV(%a6)
	jeq	2f
	addq.w	#2,%d5
2:	tst.b	SIDE(%a5)
	jeq	3f
	addq.w	#8,%d5
3:	lea	DELTA_ATK+128,%a2
	moveq	#24,%d7
	move.w	OKSQ(%a6),%d6
	move.w	%d2,%d0
	sub.w	%d6,%d0
	move.b	(%a2,%d0.w),%d1
	and.b	%d7,%d1
	jeq	.Lp_free
	move.b	%d1,%d7			| perhaps pinned
	BEHIND	add, sub, jne, .Lp_nopin
	move.w	%d3,%d0
	sub.w	%d6,%d0
	cmp.b	(%a0,%d0.w),%d4
	jne	.Lk_illegal
.Lp_nopin:
	moveq	#24,%d7
.Lp_free:
	clr.b	SQ(%a5,%d2.w)		| lines open through the pawn's square
	move.w	EKSQ(%a6),%d6
	move.w	%d6,%d0
	sub.w	%d3,%d0
	move.b	(%a2,%d0.w),%d1
	lea	PC_ATK_BIT,%a0
	and.b	(%a0,%d5.w),%d1
	jeq	.Lp_nodirect
	and.b	#0x38,%d1
	jeq	.Lp_chk
	lea	DELTA_STEP+128,%a0
	move.b	(%a0,%d0.w),%d1
	ext.w	%d1
	move.w	%d3,%d0
1:	add.w	%d1,%d0
	cmp.w	%d6,%d0
	jeq	.Lp_chk
	tst.b	SQ(%a5,%d0.w)
	jeq	1b
.Lp_nodirect:
	move.w	%d6,%d0
	sub.w	%d2,%d0
	and.b	(%a2,%d0.w),%d7
	jeq	.Lp_place
	BEHIND	sub, add, jeq, .Lp_nochk
	sub.w	%d3,%d6
	cmp.b	(%a0,%d6.w),%d4
	jne	.Lp_chk
.Lp_nochk:
	moveq	#0,%d7
	jra	.Lp_place
.Lp_chk:
	moveq	#1,%d7
.Lp_place:
	moveq	#0,%d4
	move.b	SQ(%a5,%d3.w),%d4	| victim
	moveq	#0,%d1
	move.b	PIDX(%a5,%d3.w),%d1	| its slot
	move.b	%d5,SQ(%a5,%d3.w)
| The pawn leaves its list, the new piece ends the other one.
	moveq	#0,%d6
	move.b	PIDX(%a5,%d2.w),%d6
	move.w	%d6,UNDO(%a6)
	moveq	#0,%d0
	move.b	SIDE(%a5),%d0
	lea	NPL+32(%a5,%d0.w),%a4	| counters: pieces 0, pawns 18
	lsl.w	#3,%d0
	lea	NPL+34(%a5,%d0.w),%a2	| pawns
	add.w	%d0,%d0
	lea	NPL(%a5,%d0.w),%a0	| pieces
	subq.b	#1,18(%a4)
	moveq	#0,%d0
	move.b	18(%a4),%d0
	cmp.w	%d6,%d0
	jeq	1f
	move.b	(%a2,%d0.w),%d0		| the last pawn fills the gap
	move.b	%d0,(%a2,%d6.w)
	move.b	%d6,PIDX(%a5,%d0.w)
1:	moveq	#0,%d0
	move.b	(%a4),%d0
	addq.b	#1,(%a4)
	move.b	%d3,(%a0,%d0.w)
	move.b	%d0,PIDX(%a5,%d3.w)
| Network record.
	move.l	S+ACCP(%a6),%a1
	lea	ACC_DIRTY(%a1),%a1
	move.w	#0x0101,(%a1)+
	moveq	#8,%d0
	and.w	%d5,%d0
	addq.w	#1,%d0			| the pawn
	move.b	%d0,(%a1)+
	move.b	%d2,(%a1)+
	move.b	%d5,(%a1)+
	move.b	%d3,(%a1)+
	move.b	%d4,(%a1)+
	move.b	%d3,(%a1)+
	clr.w	(%a1)+
	move.w	2-ACC_SIZE(%a1),2(%a1)	| pawn structure
| Hash keys.
	lea	PCSQ_ROW,%a0
	add.w	%d0,%d0
	add.w	%d0,%d0
	move.l	(%a0,%d0.w),%a2
	add.w	%d5,%d5
	add.w	%d5,%d5
	move.l	(%a0,%d5.w),%a3
	lsl.w	#3,%d2
	lea	64(%a2,%d2.w),%a2	| remove, with the change of side
	move.w	%d3,%d2
	lsl.w	#3,%d2
	add.w	%d2,%a3
	move.l	RH(%a6),%d0
	move.l	(%a2)+,%d6
	eor.l	%d6,%d0
	move.l	(%a3)+,%d6
	eor.l	%d6,%d0
	move.l	%d0,S+RH(%a6)
	move.w	RHH(%a6),%d0
	move.w	(%a2)+,%d6
	eor.w	%d6,%d0
	move.w	(%a3)+,%d6
	eor.w	%d6,%d0
	move.w	%d0,S+RHH(%a6)
	move.w	(%a2),%d0
	eor.w	%d0,2(%a1)
	move.w	64(%a3),DEST(%a6)
	move.l	.Lp_gain-8(%pc,%d5.w),%a3
	clr.w	LIDX(%a6)
	move.b	#1,KX(%a6)		| for take_back
	move.w	%d4,%d0
	jeq	.Lp_quiet
	add.w	%d0,%d0
	add.w	%d0,%d0
	move.w	%d0,%a4
	move.l	(%a0,%d0.w),%a0
	add.w	%d2,%a0
	move.l	(%a0)+,%d0
	eor.l	%d0,S+RH(%a6)
	move.w	(%a0)+,%d0
	eor.w	%d0,S+RHH(%a6)
	jbsr	.Lx_back
.Lp_done:
	move.l	%a3,%d0
	add.l	%d0,PHASE(%a5)
	move.w	%d7,%d0
	rts
.Lp_quiet:
	move.l	PHASE(%a5),PHM(%a6)
	move.l	CHST(%a6),%d4
	clr.b	%d4
	move.l	%d4,SIDE(%a5)
	tst.b	CHST+1(%a6)
	jeq	.Lp_done
	jbsr	rights
	jra	.Lp_done
| Phase and material gained, from the white knight to the black queen.
.Lp_gain:
	.long	0x1000000+T_MN-T_MP, 0x1000000+T_MB-T_MP, 0x2000000+T_MR-T_MP, 0x4000000+T_MQ-T_MP
	.long	0, 0, 0, 0
	.long	0x1000000-T_MN+T_MP, 0x1000000-T_MB+T_MP, 0x2000000-T_MR+T_MP, 0x4000000-T_MQ+T_MP

| Take back what make_promo did. Keeps d0, a4 (core_unwind).
.Ltb_promo:
	moveq	#0x77,%d2
	and.b	MV+1(%a6),%d2
	moveq	#0x77,%d3
	and.b	MV(%a6),%d3
	clr.b	SQ(%a5,%d3.w)
	move.l	ST(%a6),SIDE(%a5)
	moveq	#0,%d5
	move.b	ST(%a6),%d5
	lea	NPL+32(%a5,%d5.w),%a0
	lsl.w	#3,%d5
	lea	NPL+34(%a5,%d5.w),%a1
	addq.w	#1,%d5
	move.b	%d5,SQ(%a5,%d2.w)
	subq.b	#1,(%a0)
	moveq	#0,%d1
	move.b	18(%a0),%d1
	addq.b	#1,18(%a0)
	move.w	UNDO(%a6),%d6
	cmp.w	%d1,%d6
	jeq	1f
	moveq	#0,%d4
	move.b	(%a1,%d6.w),%d4		| back to the end of the list
	move.b	%d4,(%a1,%d1.w)
	move.b	%d1,PIDX(%a5,%d4.w)
1:	move.b	%d2,(%a1,%d6.w)
	move.b	%d6,PIDX(%a5,%d2.w)
	tst.w	MV(%a6)
	jmi	.Ltb_victim
	move.l	PHM(%a6),PHASE(%a5)
	rts

| ---------------------------------------------------------------------------
| En passant and castling: made, tested and unmade by the general routine.
make_answer:
	moveq	#1,%d1
	jra	1f
make_special:
	moveq	#0,%d1
	move.w	MV(%a6),%d0
1:	jbsr	to_board
	lea	-192(%a5),%a0
	lea	UNDO(%a6),%a1
	jsr	p8_regs_make_move_search
	clr.w	LIDX(%a6)
	sf	KX(%a6)
	subq.w	#1,%d0
	jmi	2f
	move.l	HASHL(%a5),S+RH(%a6)
	move.w	HASHH(%a5),S+RHH(%a6)
	move.l	ACC(%a5),%a0
	move.l	%a0,S+ACCP(%a6)
	moveq	#0,%d1			| moved piece, destination
	move.b	ACC_TO(%a0),%d1
	lsl.w	#6,%d1
	moveq	#0,%d2
	move.b	ACC_TO+1(%a0),%d2
	lea	SQ64_TBL,%a0
	or.b	(%a0,%d2.w),%d1
	move.w	%d1,DEST(%a6)
	tst.w	%d0
2:	rts

| Take back MV. Keeps d0.
.Ltb_odd:
	tst.b	KX(%a6)
	jeq	.Ltb_special
	jpl	.Ltb_promo
	moveq	#-32,%d1
	tst.b	ST(%a6)
	jeq	.Ltb_go
	moveq	#-16,%d1
	jra	.Ltb_go
take_back:
	move.w	LIDX(%a6),%d1
	jeq	.Ltb_odd
.Ltb_go:
	moveq	#0x77,%d3
	and.b	MV(%a6),%d3
	move.w	MV(%a6),%d4
	moveq	#0x77,%d2
	and.w	%d4,%d2
	move.b	SQ(%a5,%d3.w),SQ(%a5,%d2.w)
	move.b	PIDX(%a5,%d3.w),PIDX(%a5,%d2.w)
	move.b	%d2,NPL+32(%a5,%d1.w)
	move.l	ST(%a6),SIDE(%a5)
	tst.w	%d4
	jmi	.Ltb_victim
	clr.b	SQ(%a5,%d3.w)
	rts
.Ltb_victim:
	UNDOV
	rts
.Ltb_special:
	move.w	%d0,-(%sp)
	lea	-192(%a5),%a0
	lea	UNDO(%a6),%a1
	jsr	p8_regs_unmake_move
	move.w	(%sp)+,%d0
	rts

| Z set: the move d0 = MV is not pseudo-legal here. Castling, en passant and
| promotions go to the C function. Uses d0-d5/a0-a1.
pseudo:
	moveq	#0x77,%d2
	and.w	%d0,%d2
	moveq	#0x77,%d3
	and.b	MV(%a6),%d3
	moveq	#0,%d5
	move.b	SQ(%a5,%d2.w),%d5	| own piece?
	tst.b	SIDE(%a5)
	jne	1f
	subq.b	#1,%d5
	cmp.b	#6,%d5
	jcc	.Lpl_no
	addq.b	#1,%d5
	jra	2f
1:	cmp.b	#9,%d5
	jcs	.Lpl_no
2:	move.w	%d0,%d1
	and.w	#0x8888,%d1
	jne	.Lpl_flags
	tst.b	SQ(%a5,%d3.w)
	jne	.Lpl_no
	moveq	#7,%d4
	and.w	%d5,%d4
	subq.w	#1,%d4
	jeq	.Lpl_push
.Lpl_piece:
	move.w	%d3,%d1
	sub.w	%d2,%d1
	lea	DELTA_ATK+128,%a0
	move.b	(%a0,%d1.w),%d4
	lea	PC_ATK_BIT,%a1
	and.b	(%a1,%d5.w),%d4
	jeq	.Lpl_no
	and.b	#0x38,%d4
	jeq	.Lpl_yes
	lea	DELTA_STEP+128,%a0
	move.b	(%a0,%d1.w),%d1
	ext.w	%d1
3:	add.w	%d1,%d2
	cmp.w	%d3,%d2
	jeq	.Lpl_yes
	tst.b	SQ(%a5,%d2.w)
	jeq	3b
.Lpl_no:
	moveq	#0,%d0
	rts
.Lpl_yes:
	moveq	#1,%d0
	rts
| Pawn, one step, not from the seventh.
.Lpl_push:
	moveq	#16,%d1
	moveq	#0x60,%d4
	btst	#3,%d5
	jeq	4f
	moveq	#-16,%d1
	moveq	#0x10,%d4
4:	moveq	#0x70,%d0
	and.w	%d2,%d0
	cmp.w	%d4,%d0
	jeq	.Lpl_no
	add.w	%d1,%d2
	cmp.w	%d3,%d2
	jne	.Lpl_no
	moveq	#1,%d0
	rts
.Lpl_flags:
	moveq	#7,%d4
	and.w	%d5,%d4
	subq.w	#1,%d4
	cmp.w	#0x8000,%d1
	jne	5f
	move.b	SQ(%a5,%d3.w),%d1	| capture: enemy piece?
	jeq	.Lpl_no
	eor.b	%d5,%d1
	btst	#3,%d1
	jeq	.Lpl_no
	tst.w	%d4
	jne	.Lpl_piece
	moveq	#0x70,%d0		| by a pawn, not from the seventh
	and.w	%d2,%d0
	sub.w	%d3,%d2			| from - to
	btst	#3,%d5
	jne	6f
	neg.w	%d2
	cmp.w	#0x60,%d0
	jra	7f
6:	cmp.w	#0x10,%d0
7:	jeq	.Lpl_no
	sub.w	#15,%d2
	jeq	.Lpl_yes
	subq.w	#2,%d2
	jeq	.Lpl_yes
	jra	.Lpl_no
5:	cmp.w	#0x0008,%d1
	jne	.Lpl_c
	tst.w	%d4			| double step
	jne	.Lpl_no
	tst.b	SQ(%a5,%d3.w)
	jne	.Lpl_no
	moveq	#16,%d1
	moveq	#0x10,%d4
	btst	#3,%d5
	jeq	8f
	moveq	#-16,%d1
	moveq	#0x60,%d4
8:	moveq	#0x70,%d0
	and.w	%d2,%d0
	cmp.w	%d4,%d0
	jne	.Lpl_no
	add.w	%d1,%d2
	tst.b	SQ(%a5,%d2.w)
	jne	.Lpl_no
	add.w	%d1,%d2
	cmp.w	%d3,%d2
	jeq	.Lpl_yes
	jra	.Lpl_no
.Lpl_c:
	move.w	%d0,-(%sp)
	pea	-192(%a5)
	jsr	is_pseudo_legal
	addq.l	#6,%sp
	tst.w	%d0
	rts

| ---------------------------------------------------------------------------
| Exchange evaluation, see_ge's rules. d5 = from, d0 = to, d7 = value at risk
| for the side to move, positive: its piece less the victim, plus the
| threshold. d0 = 1 and Z clear if the exchange does not lose. The board is
| unchanged on return. Keeps a5 and a6 only.
|
| The replies alternate between the colours. The first two leave the board
| alone: they skip the piece that moved (a4) and look through its square and
| through that of the first capturer (a0). The rest is rare and takes the
| pieces off the board.

| Prices by piece code. An en passant victim, 0 with the colour bit flipped,
| counts as a pawn.
.Lt_price:
	.word	1,101,321,331,501,951,20001,1
	.word	101,101,321,331,501,951,20001,1

| Pawns of colour \c next to the target: from-square to d5, else to \none.
.macro	SEEPAWN c, none
	.if	\c
	moveq	#9,%d1
	moveq	#17,%d5
	cmp.b	17+SQ(%a5,%d0.w),%d1
	jeq	.Lxp\@
	moveq	#15,%d5
	cmp.b	15+SQ(%a5,%d0.w),%d1
	jne	\none
	.else
	lea	SQ-16(%a5),%a1
	moveq	#1,%d1
	moveq	#-17,%d5
	cmp.b	-1(%a1,%d0.w),%d1
	jeq	.Lxp\@
	moveq	#-15,%d5
	cmp.b	1(%a1,%d0.w),%d1
	jne	\none
	.endif
.Lxp\@:
	add.w	%d0,%d5
	moveq	#101,%d6
.endm

| One reply by colour \c, stage \s. Jumps to \win if the capture pays even
| when it is answered, to \none if there is no capture, else falls through with
| the capturer in d5 and the new value at risk in d7.
.macro	SEEREPLY c, s, win, none
	SEEPAWN	\c, .Lxo\@
.Lxq\@:
	sub.w	%d7,%d6
	jle	\win
	.if	\s > 2
	lea	34(%sp),%a1
	cmp.l	%a4,%a1
	jeq	\win
	.endif
	move.w	%d6,%d7
	jra	.Lxe\@
.Lxo\@:
	lea	NPL+16*\c(%a5),%a2
	moveq	#0,%d3
	move.b	NPCNT+\c(%a5),%d3
	moveq	#0,%d2
	moveq	#0,%d4
	moveq	#6,%d6
	moveq	#0,%d5
	move.b	(%a2)+,%d5		| the king
	subq.w	#2,%d3
	jmi	.Lxk\@
.Lxn\@:
	move.b	(%a2)+,%d2
	move.b	(%a3,%d2.w),%d1
	jne	.Lxc\@
.Lxs\@:
	dbra	%d3,.Lxn\@
	cmp.w	#6,%d6
	jcc	.Lxk\@
	add.w	%d6,%d6
	lea	.Lt_price(%pc),%a1
	move.w	(%a1,%d6.w),%d6
	jra	.Lxq\@
.Lxc\@:
	move.b	SQ(%a5,%d2.w),%d4
	.if	\s > 2
	jeq	.Lxs\@			| gone
	.endif
	.if	\c
	subq.b	#8,%d4
	.endif
	btst	%d4,%d1
	jeq	.Lxs\@
	cmp.w	%d6,%d4
	jcc	.Lxs\@			| not cheaper
	.if	\s == 2
	cmp.w	%a4,%d2
	jeq	.Lxs\@
	.endif
	cmp.w	#2,%d4
	jeq	.Lxh\@
	lea	DELTA_STEP+128,%a1
	move.w	%d2,%d1
	sub.w	%d0,%d1
	move.b	(%a1,%d1.w),%d1
	ext.w	%d1
	move.w	%d0,%a1
.Lxr\@:
	add.w	%d1,%a1
	tst.b	SQ(%a5,%a1.w)
	jeq	.Lxr\@
	cmp.w	%a1,%d2
	jeq	.Lxf\@
	.if	\s <= 2
	cmp.w	%a4,%a1
	jeq	.Lxr\@
	.endif
	.if	\s == 2
	cmp.w	%a0,%a1
	jeq	.Lxr\@
	.endif
	jra	.Lxs\@
.Lxf\@:
	lea	.Lt_price(%pc),%a1
	move.w	%d4,%d1
	add.w	%d1,%d1
	cmp.w	(%a1,%d1.w),%d7
	jge	\win
	move.w	%d4,%d6
	move.w	%d2,%d5
	jra	.Lxs\@
.Lxh\@:
	move.w	%d2,%d5			| a knight: nothing is cheaper
	move.w	#321,%d6
	jra	.Lxq\@
.Lxk\@:
	btst	#6,(%a3,%d5.w)
	jeq	\none
	.if	\s == 2
	cmp.w	%a4,%d5
	jeq	\none
	.endif
	.if	\s > 2
	tst.b	SQ(%a5,%d5.w)
	jeq	\none
	.endif
	.if	\s > 1
	cmp.w	#20001,%d7
	jeq	\win
	.endif
	move.w	#20001,%d7		| fine unless the square is still covered
.Lxe\@:
.endm

| Take the piece on \sq off the board.
.macro	SEEOFF sq
	move.w	\sq,-(%sp)
	move.b	SQ(%a5,\sq\().w),(%sp)
	clr.b	SQ(%a5,\sq\().w)
.endm

exchange:
	lea	DELTA_ATK+128,%a3
	sub.w	%d0,%a3
	move.w	%d5,%a4
	tst.b	SIDE(%a5)
	jne	.Lxw1
	SEEREPLY 1, 1, .Lx_loses, .Lx_holds
	move.w	%d5,%a0
	SEEREPLY 0, 2, .Lx_holds, .Lx_loses
	jbsr	.Lx_clear
	jra	.Lxbn
.Lxw1:
	SEEREPLY 0, 1, .Lx_loses, .Lx_holds
	move.w	%d5,%a0
	SEEREPLY 1, 2, .Lx_holds, .Lx_loses
	jbsr	.Lx_clear
	jra	.Lxwn
.Lx_holds:
	moveq	#1,%d0
	rts
.Lx_loses:
	moveq	#0,%d0
	rts

| Black, then white, until one side has enough.
.Lxbn:
	SEEOFF	%d5
	SEEREPLY 1, 3, .Lx_black, .Lx_white
.Lxwn:
	SEEOFF	%d5
	SEEREPLY 0, 3, .Lx_white, .Lx_black
	jra	.Lxbn
.Lx_white:
	moveq	#1,%d0
	jra	1f
.Lx_black:
	moveq	#0,%d0
1:	move.b	SIDE(%a5),%d1
	eor.b	%d1,%d0
	moveq	#0,%d2
2:	move.b	1(%sp),%d2
	move.b	(%sp),SQ(%a5,%d2.w)
	addq.l	#2,%sp
	cmp.l	%a4,%sp
	jne	2b
	tst.b	%d0
	rts

.Lx_clear:
	move.l	(%sp)+,%a1
	move.w	%a4,%d1
	move.l	%sp,%a4
	SEEOFF	%d1
	move.w	%a0,%d1
	SEEOFF	%d1
	jmp	(%a1)

| Z set: the capture just decoded loses material. en passant by Black holds.
cap_holds:
	lea	.Lt_price(%pc),%a1
	add.w	%d2,%d2
	add.w	%d4,%d4
	move.w	(%a1,%d2.w),%d7
	sub.w	(%a1,%d4.w),%d7
	jgt	exchange
	moveq	#1,%d0
	rts

| Quiet move HV of a node at depth 3 or more. Z set when its reduced child would
| return at once on this evaluation, by reverse futility; the move is not made.
| BEST rises to the evaluation then. Keeps d0, a2 and a3.
reduced_futile:
	move.w	LEGAL(%a6),%d1
	cmp.w	#2,%d1
	jlt	4f
	addq.w	#1,%d1
	move.w	DEPTH(%a6),%d2
	move.w	%d2,%d3
	or.w	%d1,%d3
	cmp.w	#63,%d3
	jls	1f
	cmp.w	#63,%d2
	jle	5f
	moveq	#63,%d2
5:	cmp.w	#63,%d1
	jle	1f
	moveq	#63,%d1
1:	lsl.w	#6,%d2
	add.w	%d1,%d2
	lea	LMR_TBL,%a0
	moveq	#0,%d3
	move.b	(%a0,%d2.w),%d3
	tst.b	IMPR(%a6)
	jne	2f
	addq.w	#1,%d3
2:	tst.b	KF(%a6)
	jeq	3f
	subq.w	#1,%d3
3:	move.w	#4*T_LMRH,%d1		| history value * T_LMRH / 16384
	muls	HV(%a6),%d1
	swap	%d1
	sub.w	%d1,%d3
	jge	6f
	moveq	#0,%d3
6:	move.w	DEPTH(%a6),%d2		| depth of the child, at least 1
	subq.w	#1,%d2
	sub.w	%d3,%d2
	jgt	7f
	moveq	#1,%d2
7:	cmp.w	#6,%d2
	jgt	4f
	add.w	%d2,%d2
	move.w	SEV(%a6),%d1
	move.w	.Lt_r1(%pc,%d2.w),%d3
	add.w	%d1,%d3
	cmp.w	ALPHA(%a6),%d3
	jgt	4f
	cmp.w	BEST(%a6),%d1
	jle	8f
	move.w	%d1,BEST(%a6)
8:	moveq	#0,%d1
	rts
4:	moveq	#1,%d1
	rts
.Lt_r1:
	.word	T_QMARGIN,T_RFP,2*T_RFP,3*T_RFP,4*T_RFP,5*T_RFP,6*T_RFP

| Quiet prices only. A legal king move has no exchange on its target.
| Let TESTS check legality (including castling) for every such move.
.Lt_quiet_price:
	.word	1,101,321,331,501,951,1,1
	.word	101,101,321,331,501,951,1,1

| Z set: quiet move d0 = MV puts more at risk than its depth allows.
quiet_holds:
	moveq	#0x77,%d5
	and.w	%d0,%d5
	moveq	#0x77,%d0
	and.b	MV(%a6),%d0
	moveq	#0,%d2
	move.b	SQ(%a5,%d5.w),%d2
	add.w	%d2,%d2
	move.w	.Lt_quiet_price(%pc,%d2.w),%d7
	sub.w	SEEQ(%a6),%d7
	jgt	exchange
	moveq	#1,%d0
	rts

| Z set: d0 was already searched as hash move, killer or countermove.
tried_before:
	cmp.w	TTM(%a6),%d0
	jeq	1f
	cmp.w	K0(%a6),%d0
	jeq	1f
	cmp.w	CM(%a6),%d0
1:	rts

| Killer or countermove d0. Tail-calls try or tryq, or returns.
quiet_early:
	move.w	%d0,MV(%a6)
	jbsr	pseudo
	jeq	.Lqe_no
	move.w	MV(%a6),%d1
	jbsr	is_special
	jne	.Lqe_spec
	addq.b	#1,NSK(%a6)
	tst.w	QL(%a6)
	jle	.Lqe_no
	move.w	%d1,%d0			| history value
	and.w	#0x7777,%d1
	add.b	%d1,%d1
	lea	g_ctx+CTX_HIST,%a0
	tst.b	SIDE(%a5)
	jeq	1f
	lea	16(%a0),%a0
1:	move.w	(%a0,%d1.w),%d1
	move.w	%d1,HV(%a6)
	tst.b	PRN(%a6)
	jeq	tryq
	jpl	3f
	jbsr	reduced_futile
	jeq	.Lqe_no
	move.w	HV(%a6),%d1
3:	cmp.w	#4,LEGAL(%a6)
	jlt	2f
	cmp.w	HLIM(%a6),%d1
	jlt	.Lqe_no
2:	jra	quiet_zw
.Lqe_no:
	rts
.Lqe_spec:
	move.w	DEPTH(%a6),%d1
	subq.w	#1,%d1
	jra	try

| Z clear: d1 pushes a pawn to the seventh. Keeps d0, d1, a2, a3.
is_special:
	moveq	#0x77,%d2
	and.w	%d1,%d2
	move.b	SQ(%a5,%d2.w),%d2
	and.b	#7,%d2
	subq.b	#1,%d2
	jne	3f
	move.w	%d1,%d2
	lsr.w	#8,%d2
	and.b	#0x70,%d2
	cmp.b	#0x60,%d2
	jeq	2f
	cmp.b	#0x10,%d2
	jeq	2f
3:	moveq	#0,%d2
	rts
2:	moveq	#1,%d2
	rts

| Quiet moves to BADE. d0.w = count, flags set.
gen_quiet:
	move.l	BADE(%a6),-(%sp)
	pea	-192(%a5)
	jsr	movegen_quiet
	addq.l	#8,%sp
	tst.w	%d0
	rts

| Partition d0.w moves at a3 by combined history. d0 = negatives : positives.
order:
	lea	ch_prefix,%a0
	moveq	#0,%d2
	move.w	-2*S+DEST(%a6),%d1
	add.w	%d1,%d1
	move.w	(%a0,%d1.w),%d2
	add.w	%d2,%d2
	move.l	%d2,-(%sp)
	move.w	-S+DEST(%a6),%d1
	add.w	%d1,%d1
	move.w	(%a0,%d1.w),%d2
	add.w	%d2,%d2
	move.l	%d2,-(%sp)
	pea	continuation
	pea	64-192(%a5)
	lea	g_ctx+CTX_HIST,%a0
	tst.b	SIDE(%a5)
	jeq	1f
	lea	16(%a0),%a0
1:	move.l	%a0,-(%sp)
	ext.l	%d0
	move.l	%d0,-(%sp)
	pea	-32768(%a3)
	move.l	%a3,-(%sp)
	jsr	partition_ch
	lea	32(%sp),%sp
	rts

| Countermove cell for the parent's move d0 (nonzero): a0.
cm_cell:
	and.w	#0x7777,%d0
	add.b	%d0,%d0
	lea	g_ctx+CTX_CM,%a0
	tst.b	SIDE(%a5)
	jne	1f
	lea	16(%a0),%a0
1:	add.w	%d0,%a0
	rts

| In check. Z set: MV cannot resolve the check.
evades:
	move.w	MV(%a6),%d0
	move.w	OKSQ(%a6),%d2
	moveq	#0x77,%d1
	and.w	%d0,%d1
	cmp.w	%d2,%d1
	jeq	.Le_yes
	move.w	%d0,%d1
	and.w	#0x8088,%d1
	cmp.w	#0x8008,%d1
	jeq	.Le_yes			| en passant
	move.w	CHKR(%a6),%d3
	jpl	1f
	jbsr	find_checker
	move.w	MV(%a6),%d0
1:	tst.b	%d3
	jpl	3f
	cmp.b	#0x80,%d3		| two: only the king can move
	jeq	.Le_no
	jra	.Le_yes
3:
	lsr.w	#8,%d0
	and.w	#0x77,%d0
	cmp.w	%d0,%d3
	jeq	.Le_yes			| captures it
	move.b	SQ(%a5,%d3.w),%d1
	and.b	#7,%d1
	subq.b	#3,%d1
	cmp.b	#2,%d1
	jhi	.Le_no			| not a slider
	lea	DELTA_STEP+128,%a0
	move.w	%d0,%d1
	sub.w	%d2,%d1
	move.b	(%a0,%d1.w),%d1
	move.w	%d3,%a1
	sub.w	%d2,%a1
	cmp.b	(%a0,%a1.w),%d1
	jne	.Le_no
	cmp.w	%d2,%d3
	jgt	2f
	cmp.w	%d3,%d0
	jlt	.Le_no
	jra	.Le_yes
2:	cmp.w	%d3,%d0
	jgt	.Le_no
.Le_yes:
	moveq	#1,%d0
	rts
.Le_no:
	moveq	#0,%d0
	rts

| Correction cells of this node: a0 pawn structure, a1 last two moves or 0.
corr_addr:
	move.l	ACCP(%a6),%a0
	move.w	ACC_KEY(%a0),%d0
	or.b	SIDE(%a5),%d0
	add.w	%d0,%d0
	lea	correction+32768,%a0
	lea	32767(%a0),%a1
	addq.l	#1,%a1
	add.w	%d0,%a0
	move.w	-S+DEST(%a6),%d0
	jeq	2f
	move.w	-2*S+DEST(%a6),%d1
	jeq	2f
	lsl.w	#4,%d0
	eor.w	%d1,%d0
	add.w	%d0,%d0
	add.w	%d0,%a1
	rts
2:	sub.l	%a1,%a1
	rts

| Teach the correction cells: d0 = best, d1 = raw. Keeps d3, d4.
corr_teach:
	ext.l	%d0
	ext.l	%d1
	sub.l	%d1,%d0
	cmp.l	#2048,%d0
	jge	2f
	cmp.l	#-2048,%d0
	jle	3f
	muls	DEPTH(%a6),%d0
	jpl	1f
	addq.l	#7,%d0			| divide toward zero
1:	asr.l	#3,%d0
	cmp.l	#256,%d0
	jgt	2f
	cmp.l	#-256,%d0
	jge	4f
3:	move.w	#-256,%d0
	jra	4f
2:	move.w	#256,%d0
4:	move.w	%d0,%d5
	jeq	6f
	jpl	5f
	neg.w	%d0
5:	lsl.w	#6,%d0
	move.w	%d0,%d6
	jbsr	corr_addr
	jbsr	7f
	move.l	%a1,%d0
	jeq	6f
	move.l	%a1,%a0
7:	move.w	(%a0),%d0
	move.w	%d0,%d1
	muls	%d6,%d1
	swap	%d1
	add.w	%d5,%d0
	sub.w	%d1,%d0
	move.w	%d0,(%a0)
6:	rts

| ---------------------------------------------------------------------------
| Beta cutoff by MV: killer, countermove, history. a2 = list of the moves
| searched before it, latest first, up to SPB.
| By depth: continuation bonus, history bonus, and the two for the malus.
.Lt_bonus:
	.irp	d,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
	.set	HB, T_HBM*\d*\d
	.if	HB > T_HBX
	.set	HB, T_HBX
	.endif
	.set	HM_, HB*T_MALUS/4
	.word	HB*T_CONTB/4, HB, HM_*T_CONTB/4, HM_
	.endr
| d6 = continuation bonus : history bonus, d7 = eight times their sizes, d5 = the
| malus; later d5 = eight times the capture malus : capture malus.
learn:
	move.w	DEPTH(%a6),%d0
	cmp.w	#15,%d0
	jle	1f
	moveq	#15,%d0
1:	lsl.w	#3,%d0
	lea	.Lt_bonus(%pc),%a0
	add.w	%d0,%a0
	move.l	(%a0)+,%d6
	move.l	(%a0),%d5
	move.l	%d6,%d7
	lsl.l	#3,%d7
	sub.l	%a3,%a3			| captures to skip
	sub.l	%a4,%a4			| quiet moves to skip
	move.l	SPB(%a6),%d0
	sub.l	%a2,%d0
	cmp.w	#64,%d0
	jhi	.Ll_many		| the reference keeps 64 quiets, 32 captures
.Ll_few:
	move.w	MV(%a6),%d4
	move.w	%d4,%d0
	and.w	#0x8080,%d0
	jne	.Ll_tact
	move.w	%d4,K0(%a6)
	move.w	-S+MV(%a6),%d0
	jeq	5f
	jbsr	cm_cell
	move.w	%d4,(%a0)
5:	jbsr	quiet_up
	move.l	%d5,%d0
	move.w	%d7,%d5
	swap	%d5
	move.w	%d6,%d5
	neg.w	%d5
	move.l	%d0,%d7
	lsl.l	#3,%d7
	move.l	%d0,%d6
	neg.w	%d6
	swap	%d6
	neg.w	%d6
	swap	%d6
.Ll_next:
	cmp.l	SPB(%a6),%a2
	jcc	.Ll_done
	move.w	(%a2)+,%d4
	jmi	.Ll_cap
	move.w	%a4,%d0
	jeq	6f
	subq.w	#1,%a4
	jra	.Ll_next
6:	jbsr	quiet_down
	jra	.Ll_next
.Ll_cap:
	move.w	%a3,%d0
	jeq	7f
	subq.w	#1,%a3
	jra	.Ll_next
7:	jbsr	cap_down
	jra	.Ll_next
.Ll_done:
	rts
.Ll_many:
	move.l	%a2,%a0
	moveq	#-64,%d1
	moveq	#-32,%d2
2:	tst.w	(%a0)+
	jmi	3f
	addq.w	#1,%d1
	jra	1f
3:	addq.w	#1,%d2
1:	cmp.l	SPB(%a6),%a0
	jcs	2b
	tst.w	%d1
	jle	1f
	move.w	%d1,%a4
1:	tst.w	%d2
	jle	.Ll_few
	move.w	%d2,%a3
	jra	.Ll_few
| A capture or promotion wins: only captures are updated.
.Ll_tact:
	move.w	%d7,%d5
	swap	%d5
	move.w	%d6,%d5
	tst.w	%d4
	jpl	8f
	jbsr	cap_up
8:	neg.w	%d5
9:	cmp.l	SPB(%a6),%a2
	jcc	.Ll_done
	move.w	(%a2)+,%d4
	jpl	9b
	move.w	%a3,%d0
	jeq	10f
	subq.w	#1,%a3
	jra	9b
10:	jbsr	cap_down
	jra	9b

| cell += d6 - cell * d7 / 65536, within 8000. Uses d0, d1. Captures have both in d5.
| d7 is eight times the size of d6, so a cell never moves against the sign of d6
| and one limit is enough. \dir = up or down.
.macro	CELL	dir, capture=0
	move.w	(%a0),%d0
	move.w	%d0,%d1
	.if	\capture
	swap	%d5
	muls	%d5,%d1
	swap	%d5
	swap	%d1
	add.w	%d5,%d0
	.else
	muls	%d7,%d1
	swap	%d1
	add.w	%d6,%d0
	.endif
	sub.w	%d1,%d0
	.ifc	\dir,up
	cmp.w	#8000,%d0
	jle	.Lx1\@
	move.w	#8000,%d0
	.else
	cmp.w	#-8000,%d0
	jge	.Lx1\@
	move.w	#-8000,%d0
	.endif
.Lx1\@:
	move.w	%d0,(%a0)
.endm

| Learn quiet move d4: the low halves of d6 and d7 for its history cell, the high
| halves for its two continuation cells.
.macro	QLEARN dir
	move.w	%d4,%d2
	and.w	#0x7777,%d2
	move.w	%d2,%d0
	add.b	%d0,%d0			| to88 << 8 | 2 * from88
	lea	g_ctx+CTX_HIST,%a0
	tst.b	SIDE(%a5)
	jeq	1f
	lea	16(%a0),%a0
1:	add.w	%d0,%a0
	CELL	\dir
	swap	%d6
	swap	%d7
	moveq	#0x77,%d0
	and.w	%d4,%d0
	move.b	SQ(%a5,%d0.w),%d2
	add.b	%d2,%d2			| to88 << 8 | 2 * piece
	eor.w	#0x8000,%d2		| from the middle of each table
	lea	ch_prefix,%a1
	move.w	-S+DEST(%a6),%d0
	add.w	%d0,%d0
	move.w	(%a1,%d0.w),%d0
	jeq	2f
	add.w	%d0,%d0
	eor.w	%d2,%d0
	lea	continuation+32768,%a0
	add.w	%d0,%a0
	CELL	\dir
2:	move.w	-2*S+DEST(%a6),%d0
	add.w	%d0,%d0
	move.w	(%a1,%d0.w),%d0
	jeq	3f
	add.w	%d0,%d0
	eor.w	%d2,%d0
	lea	continuation+98304,%a0
	add.w	%d0,%a0
	CELL	\dir
3:	swap	%d6
	swap	%d7
	rts
.endm
quiet_up:
	QLEARN	up
quiet_down:
	QLEARN	down

| The capture-history cell of capture d4: [piece][to64][victim type].
.macro	CLEARN dir
	moveq	#0x77,%d0
	and.w	%d4,%d0
	moveq	#0,%d1
	move.b	SQ(%a5,%d0.w),%d1
	lsl.w	#5,%d1
	lsl.w	#5,%d1			| piece * 1024
	move.w	%d4,%d0
	lsr.w	#8,%d0
	and.w	#0x77,%d0
	moveq	#0,%d2
	move.b	SQ(%a5,%d0.w),%d2
	and.w	#7,%d2
	lea	SQ64_TBL,%a0
	moveq	#0,%d3
	move.b	(%a0,%d0.w),%d3
	lsl.w	#4,%d3
	add.w	%d3,%d1
	move.w	%d4,%d0
	and.w	#0x88,%d0
	cmp.w	#0x08,%d0
	jne	1f
	moveq	#1,%d2			| en passant
1:	add.w	%d2,%d2
	add.w	%d2,%d1
	lea	g_ctx+CTX_CAP,%a0
	add.w	%d1,%a0
	CELL	\dir, 1
	rts
.endm
cap_up:
	CLEARN	up
cap_down:
	CLEARN	down

| ---------------------------------------------------------------------------
| Calls into the C search. d7 = alpha, d6 = depth, d4 = excluded move.
c_alphabeta:
	jbsr	to_board
	clr.w	-(%sp)
	move.w	%d4,-(%sp)
	moveq	#0,%d0
	tst.b	INCHK(%a6)
	jpl	1f
	moveq	#1,%d0
1:	move.w	%d0,-(%sp)
	move.w	%d6,-(%sp)
	move.w	%d7,%d5
	addq.w	#1,%d5
	jbsr	.Lcc_args
	jsr	ab_entry
	jra	.Lcc_done
| d0 = mode. The open form takes beta in d5.
c_quiesce:
	move.w	%d7,%d5
	addq.w	#1,%d5
c_quiesce_open:
	jbsr	to_board
	ext.l	%d0
	move.l	%d0,-(%sp)
	jbsr	.Lcc_args
	jsr	q_entry
	lea	core_area+192,%a5
	lea	16(%sp),%sp
	jra	.Lcc_stop
.Lcc_done:
	lea	core_area+192,%a5
	lea	20(%sp),%sp
.Lcc_stop:
	tst.l	g_ctx+CTX_STOP
	jne	core_unwind
	rts
.Lcc_args:
	move.l	(%sp)+,%a0
	move.w	PLYN(%a6),%d0
	ext.l	%d0
	move.l	%d0,-(%sp)
	move.w	%d5,-(%sp)
	move.w	%d7,-(%sp)
	pea	-192(%a5)
	move.l	APPA5(%a5),%a5
	jmp	(%a0)

| ---------------------------------------------------------------------------
| Quiescence, side to move not in check. zq0 replaces alpha-beta at depth 0:
| it counts two nodes and looks for draws. zq1 follows a capture.
.Lz_rep:
	jbsr	rep_scan
	jeq	.Lz_norep
.Lz_draw:
	subq.b	#1,PULSE(%a5)
	jne	.Lret0
	jbsr	core_poll
	jra	.Lret0
.Lz_bare:
	jbsr	bare_scan
	jeq	.Lz_mat
	jra	.Lz_draw
.Lz_deep:
	subq.b	#1,PULSE(%a5)
	jne	.Ldeep
	jbsr	core_poll
	jra	.Ldeep
.Lz_poll2:
	jmi	1f
	jbsr	core_poll		| due at the second node
	jra	.Lz_polled
1:	jbsr	core_poll		| due at the first
	subq.b	#1,PULSE(%a5)
	jra	.Lz_polled
.Lz_poll1:
	jbsr	core_poll
	jra	.Lz_polled1

.Lz_repq:
	jbsr	rep_scan
	jeq	.Lz_mat
	jra	.Lz_draw
zq0_q:					| after a quiet move: enough material is left
	cmp.b	#4,HM(%a5)
	jcs	.Lz_mat
	jra	.Lz_repq
zq0_x:					| after a capture: no repetition
	tst.w	PWCNT(%a5)
	jne	.Lz_mat
	jra	.Lz_bare
zq0:
	cmp.b	#4,HM(%a5)
	jcc	.Lz_rep
.Lz_norep:
	tst.w	PWCNT(%a5)
	jeq	.Lz_bare
.Lz_mat:
	tst.b	DEEP(%a6)
	jmi	.Lz_deep
	subq.b	#2,PULSE(%a5)
	jle	.Lz_poll2
.Lz_polled:
	moveq	#0,%d5
	jra	.Lz_tt

zq1:
	subq.b	#1,PULSE(%a5)
	jeq	.Lz_poll1
.Lz_polled1:
	tst.b	DEEP(%a6)
	jmi	.Ln_deep
	moveq	#1,%d5
.Lz_tt:
	moveq	#0,%d4
	PROBE	.Lz_stand
	move.w	2(%a0),%d4
	TSCORE	%a0,%d3
	cmp.w	%d7,%d3
	jgt	1f
	cmp.b	#2,%d2
	jeq	.Lz_stand
	move.w	%d3,%d0
	rts
1:	cmp.b	#3,%d2
	jeq	.Lz_stand
	move.w	%d3,%d0
	rts

.Lz_few:				| four phase points or less
	move.w	#0xfefe,%d0
	and.w	PWCNT(%a5),%d0
	jne	.Lz_net
	jbsr	.Lv_low			| at most one pawn a side
	jra	.Lz_have
.Lz_slow:
	jbsr	.Lv_miss
	jra	.Lz_have
.Lz_cached:
	move.w	2(%a0),%d0
	jra	.Lz_have
.Ld_stand:				| tq_leaf already probed
	moveq	#0,%d5
| Stand pat. Material alone decides when it is far outside the window.
.Lz_stand:
	move.w	MAT(%a5),%d0
	tst.b	SIDE(%a5)
	jeq	1f
	neg.w	%d0
1:	move.w	%d0,%d3
	move.b	PHASE(%a5),%d1
	cmp.b	#4,%d1
	jle	.Lz_few
	move.w	%d0,%d2
	sub.w	%d7,%d2
	add.w	#T_QLZ-1,%d2
	cmp.w	#2*T_QLZ,%d2
	jcc	.Lz_have
	cmp.b	#6,%d1
	jle	.Lz_few
	tst.w	%d5
	jne	.Lz_net
	move.l	RH(%a6),%d0
	and.l	#0x1ffff,%d0
	lsl.l	#2,%d0
	lea	g_eval_tt,%a0
	add.l	%d0,%a0
	moveq	#1,%d1
	or.w	RHH(%a6),%d1
	cmp.w	(%a0),%d1
	jeq	.Lz_cached
	move.w	-S+MV(%a6),%d2		| parent's evaluation far above beta
	jeq	2f
	and.w	#0x8880,%d2
	jne	2f
	move.w	-S+EV(%a6),%d0
	neg.w	%d0
	move.w	%d7,%d2
	add.w	#T_QMARGIN,%d2
	cmp.w	%d2,%d0
	jle	2f
	move.w	%d7,%d0
	addq.w	#1,%d0
	rts
.Lz_net:
	move.l	RH(%a6),%d0
	and.l	#0x1ffff,%d0
	lsl.l	#2,%d0
	lea	g_eval_tt,%a0
	add.l	%d0,%a0
	moveq	#1,%d1
	or.w	RHH(%a6),%d1
	cmp.w	(%a0),%d1
	jeq	.Lz_cached
2:	tst.w	-S+LIDX(%a6)
	jeq	.Lz_slow
	move.l	ACCP(%a6),%a1
	tst.w	ACC_DIRTY-ACC_SIZE(%a1)
	jne	.Lz_slow
	move.w	%d1,(%a0)+
	movem.w	%d3-%d4/%d7,-(%sp)
	movem.l	%a0/%a6,-(%sp)
	tst.w	%d5
	jeq	2f			| first quiescence ply
	| After a capture, NEED(parent) = -stand(parent) - beta.
	| Keep it distinct from 0 and 255. A stale value on a razor
	| re-search can affect stores only, never the evaluation.
	move.w	-S+NEED(%a6),%d5
	add.w	#256,%d5
2:
	NETWORK
	movem.l	(%sp)+,%a0/%a6
	movem.w	(%sp)+,%d3-%d4/%d7
	lea	core_area+192,%a5
	asr.l	#4,%d0
	add.w	%d3,%d0
	move.w	%d0,(%a0)
.Lz_have:
	cmp.w	%d7,%d0
	jle	1f
	rts
1:	move.w	%d0,BEST(%a6)
	move.w	%d7,ALPHA(%a6)
	move.w	%d4,TTM(%a6)
	move.w	%d7,%d1
	sub.w	%d0,%d1
	move.w	%d1,NEED(%a6)

| Tactical hash move first.
	move.w	%d4,%d0
	and.w	#0x8080,%d0
	jeq	.Lz_list		| d1 still holds NEED
	move.w	%d4,%d0
	move.w	%d0,MV(%a6)
	jbsr	pseudo
	jeq	.Lz_gen
	move.w	MV(%a6),%d0
	WORTH	.Lz_gen, 1f
1:	jbsr	q_try

.Lz_gen:
	move.w	NEED(%a6),%d1
.Lz_list:
	move.l	LISTP(%a6),%a0
	lea	SQ(%a5),%a1
	sub.w	#T_QDELTA,%d1		| wraps as in the reference
	cmp.w	#95,%d1
	jgt	3f
	jsr	n1_gen_regs
	jra	4f
3:
	moveq	#6,%d0
	cmp.w	#1020,%d1
	jgt	1f
	moveq	#5,%d0
	cmp.w	#500,%d1
	jgt	1f
	moveq	#4,%d0
	cmp.w	#400,%d1
	jgt	1f
	moveq	#2,%d0
1:	jsr	n1_gen_q_regs
4:	move.w	%a0,%d0
	sub.w	%a3,%d0
	jeq	.Lz_done
	move.l	%a0,END(%a6)
	move.l	%a3,%a0
	lsr.w	#1,%d0
	cmp.w	#1,%d0
	jeq	1f
	move.w	TTM(%a6),%d4
	jbsr	n1_score		| also brings the first best to the front
1:	move.w	(%a0)+,%d0
	move.l	%a0,PTR(%a6)
	jra	2f
.Lz_loop:				| no move yet
	move.l	PTR(%a6),%a2
	move.l	END(%a6),%a3
	cmp.l	%a3,%a2
	jcc	.Lz_done
	PICK
	move.l	%a2,PTR(%a6)
2:	cmp.w	TTM(%a6),%d0
	jeq	.Lz_loop
	move.w	%d0,MV(%a6)
	WORTH	.Lz_loop, .Lz_promo1, 1
	OPEN
	jra	.Lz_go
.Lz_promo1:
	OPEN
.Lz_any:				| promotion, en passant, king to the other half
	jbsr	q_go
.Lz_more:
	move.l	PTR(%a6),%a2
	move.l	END(%a6),%a3
	cmp.l	%a3,%a2
	jcc	.Lz_done
	PICK
	move.l	%a2,PTR(%a6)
	cmp.w	TTM(%a6),%d0
	jeq	.Lz_more
	move.w	%d0,MV(%a6)
	WORTH	.Lz_more, .Lz_any, 1
.Lz_go:
	move.w	MV(%a6),%d0
	btst	#3,%d0
	jne	.Lz_any
	TESTS	.Lz_place, .Lz_more, .Lz_any
.Lz_pawn:
	PAWNX	.Lz_back
.Lz_rights:
	RIGHTS	.Lz_made
.Lz_place:
	PLACEX	.Lz_pawn, .Lz_back, .Lz_rights
.Lz_made:
	tst.w	%d7
	jne	.Lz_check
	DOWN	zq1, zq_ret
.Lz_undo:
	UNDOX
	cmp.w	BEST(%a6),%d0
	jle	.Lz_more
	move.w	%d0,BEST(%a6)
	cmp.w	ALPHA(%a6),%d0
	jle	.Lz_more
	moveq	#2,%d1			| cutoff: depth 0, lower bound
	move.w	MV(%a6),%d3
	jbsr	stamp
	move.w	BEST(%a6),%d0
	rts
.Lz_check:
	DOWN	zqc, zq_ret_chk
	jra	.Lz_undo
| Values by piece code, T_QDELTA more than the piece; 8 is en passant.
.Lt_val:
	.set	QD, T_QDELTA
	.word	QD,QD+95,QD+380,QD+400,QD+500,QD+1020,QD,QD
	.word	QD+95,QD+95,QD+380,QD+400,QD+500,QD+1020,QD,QD
.Lz_done:
	move.w	BEST(%a6),%d0
	rts

| Search capture MV. Leaves the node on a cutoff.
q_try:
	OPEN
q_go:
	move.w	MV(%a6),%d0
	jbsr	make
	move.w	ALPHA(%a6),%d7
	not.w	%d7
	tst.w	%d0
	jmi	3f
	jne	1f
	lea	S(%a6),%a6
	jbsr	zq1
	jra	2f
1:	lea	S(%a6),%a6
	jbsr	zqc
q_ret:
2:	lea	-S(%a6),%a6
	neg.w	%d0
	jbsr	take_back
	cmp.w	BEST(%a6),%d0
	jle	3f
	move.w	%d0,BEST(%a6)
	cmp.w	ALPHA(%a6),%d0
	jgt	4f
3:	rts
4:	addq.l	#4,%sp
	moveq	#2,%d1			| depth 0, lower bound
	move.w	MV(%a6),%d3
	jbsr	stamp
	move.w	BEST(%a6),%d0
	rts

| ---------------------------------------------------------------------------
| Quiescence with an open window, not in check: d7 = alpha, beta in BETA. The same
| moves as above, but alpha rises with the best score, and the result may be
| exact. SEV = stand pat, ALPHA0 = alpha on entry. No shortcut at the first ply.
.Lo_rep:
	jbsr	rep_scan
	jeq	.Lo_norep
	jra	.Lz_draw
.Lo_bare:
	jbsr	bare_scan
	jeq	.Lo_mat
	jra	.Lz_draw
.Lo_poll2:
	jmi	1f
	jbsr	core_poll		| due at the second node
	jra	.Lo_go
1:	jbsr	core_poll		| due at the first
	subq.b	#1,PULSE(%a5)
	jra	.Lo_go
.Lo_poll1:
	jbsr	core_poll
	jra	.Lo_polled1
zqo0:
	cmp.b	#4,HM(%a5)
	jcc	.Lo_rep
.Lo_norep:
	tst.w	PWCNT(%a5)
	jeq	.Lo_bare
.Lo_mat:
	tst.b	DEEP(%a6)
	jmi	.Lz_deep
	subq.b	#2,PULSE(%a5)
	jle	.Lo_poll2
	jra	.Lo_go
zqo1:
	subq.b	#1,PULSE(%a5)
	jeq	.Lo_poll1
.Lo_polled1:
	tst.b	DEEP(%a6)
	jmi	.Ln_deep
.Lo_go:
	moveq	#0,%d4
	PROBE	.Lo_stand
	move.w	2(%a0),%d4
	TSCORE	%a0,%d3
	subq.b	#2,%d2
	jmi	2f			| exact
	jeq	1f
	cmp.w	%d7,%d3
	jgt	.Lo_stand
	jra	2f
1:	cmp.w	BETA(%a6),%d3
	jlt	.Lo_stand
2:	move.w	%d3,%d0
	rts

.Lo_stand:
	cmp.b	#4,PHASE(%a5)
	jle	2f
	move.w	MAT(%a5),%d0
	tst.b	SIDE(%a5)
	jeq	1f
	neg.w	%d0
1:	move.w	BETA(%a6),%d1
	add.w	#T_QLZ,%d1
	cmp.w	%d1,%d0
	jge	3f
	move.w	%d7,%d1
	sub.w	#T_QLZ,%d1
	cmp.w	%d1,%d0
	jle	4f
2:	moveq	#-1,%d5			| the vector is worth storing
	jbsr	evaluate
	cmp.w	BETA(%a6),%d0
	jlt	4f
3:	rts
4:	move.w	%d0,SEV(%a6)
	move.w	%d0,BEST(%a6)
	clr.w	BMOVE(%a6)
	move.w	%d7,ALPHA0(%a6)
	move.w	%d4,TTM(%a6)
	cmp.w	%d0,%d7
	jge	5f
	move.w	%d0,%d7
5:	move.w	%d7,ALPHA(%a6)
	sub.w	%d0,%d7
	move.w	%d7,NEED(%a6)

| Tactical hash move first.
	move.w	%d4,%d0
	and.w	#0x8080,%d0
	jeq	.Lo_gen
	move.w	%d4,%d0
	move.w	%d0,MV(%a6)
	jbsr	pseudo
	jeq	.Lo_gen
	move.w	MV(%a6),%d0
	WORTH	.Lo_gen, 1f
1:	OPEN
	jbsr	qo_go

.Lo_gen:
	move.l	LISTP(%a6),%a0
	lea	SQ(%a5),%a1
	move.w	NEED(%a6),%d1
	sub.w	#T_QDELTA,%d1
	cmp.w	#95,%d1
	jgt	3f
	jsr	n1_gen_regs
	jra	4f
3:	moveq	#6,%d0
	cmp.w	#1020,%d1
	jgt	1f
	moveq	#5,%d0
	cmp.w	#500,%d1
	jgt	1f
	moveq	#4,%d0
	cmp.w	#400,%d1
	jgt	1f
	moveq	#2,%d0
1:	jsr	n1_gen_q_regs
4:	move.w	%a0,%d0
	sub.w	%a3,%d0
	jeq	.Lo_none		| nothing listed: nothing stored
	move.l	%a0,END(%a6)
	move.l	%a3,%a0
	lsr.w	#1,%d0
	cmp.w	#1,%d0
	jeq	1f
	move.w	TTM(%a6),%d4
	jbsr	n1_score
1:	move.w	(%a0)+,%d0
	move.l	%a0,PTR(%a6)
	OPEN
	jra	2f
.Lo_next:
	move.l	PTR(%a6),%a2
	move.l	END(%a6),%a3
	cmp.l	%a3,%a2
	jcc	.Lo_done
	PICK
	move.l	%a2,PTR(%a6)
2:	cmp.w	TTM(%a6),%d0
	jeq	.Lo_next
	move.w	%d0,MV(%a6)
	WORTH	.Lo_next, 3f
3:	jbsr	qo_go
	jra	.Lo_next
.Lo_done:
	move.w	BEST(%a6),%d0
	cmp.w	ALPHA0(%a6),%d0
	jle	1f
	moveq	#1,%d1			| depth 0, exact
	move.w	BMOVE(%a6),%d3
	jbsr	stamp
.Lo_none:
	move.w	BEST(%a6),%d0
1:	rts

| Search MV with what is left of the window. Leaves the node on a cutoff.
qo_go:
	move.w	MV(%a6),%d0
	jbsr	make
	tst.w	%d0
	jmi	.Lo_no
	move.w	BETA(%a6),%d7
	move.w	ALPHA(%a6),%d1
	neg.w	%d7
	neg.w	%d1
	lea	S(%a6),%a6
	move.w	%d1,%d5
	sub.w	%d7,%d1
	subq.w	#1,%d1
	jne	2f
	tst.w	%d0			| nothing left between the bounds
	jne	1f
	jbsr	zq1
	jra	4f
1:	jbsr	zqc
	jra	4f
2:	tst.w	%d0
	jne	3f
	move.w	%d5,BETA(%a6)
	jbsr	zqo1
	jra	4f
3:	moveq	#2,%d0
	jbsr	c_quiesce_open		| in check
qo_ret:
4:	lea	-S(%a6),%a6
	neg.w	%d0
	jbsr	take_back
	cmp.w	BEST(%a6),%d0
	jle	.Lo_no
	move.w	%d0,BEST(%a6)
	move.w	MV(%a6),BMOVE(%a6)
	cmp.w	ALPHA(%a6),%d0
	jle	.Lo_no
	cmp.w	BETA(%a6),%d0
	jge	5f
	move.w	%d0,ALPHA(%a6)
	sub.w	SEV(%a6),%d0
	move.w	%d0,NEED(%a6)
.Lo_no:
	rts
5:	addq.l	#4,%sp
	moveq	#2,%d1			| depth 0, lower bound
	move.w	MV(%a6),%d3
	jbsr	stamp
	move.w	BEST(%a6),%d0
	rts

| ---------------------------------------------------------------------------
| Check evasions. The reference lists every move, sorts them and drops those
| that leave the king in check. Here only moves that meet the check are listed.
| By falling score their order is the same, unless two legal ones score alike:
| then it depends on all the others, and the node takes the reference's way.

| Find the piece giving check: CHKR and d3 = its square, 0x80 for two, 0xff for
| none; d2 = own king. Uses d0-d5/a0-a1/a3.
find_checker:
	move.w	OKSQ(%a6),%d2
	lea	DELTA_ATK+128,%a0
	sub.w	%d2,%a0
	lea	SQ(%a5),%a3
	move.w	#0xff,%d3
	moveq	#0,%d4
	tst.b	SIDE(%a5)
	jne	1f
	moveq	#9,%d1
	moveq	#17,%d0
	add.w	%d2,%d0
	cmp.b	(%a3,%d0.w),%d1
	jeq	2f
	subq.w	#2,%d0
	cmp.b	(%a3,%d0.w),%d1
	jne	3f
2:	move.w	%d0,%d3
3:	lea	NPL+17(%a5),%a1
	move.b	NPCNT+1(%a5),%d4
	jra	4f
1:	moveq	#1,%d1
	moveq	#-17,%d0
	add.w	%d2,%d0
	cmp.b	(%a3,%d0.w),%d1
	jeq	2f
	addq.w	#2,%d0
	cmp.b	(%a3,%d0.w),%d1
	jne	3f
2:	move.w	%d0,%d3
3:	lea	NPL+1(%a5),%a1
	move.b	NPCNT(%a5),%d4
4:	moveq	#0,%d0
	moveq	#0,%d5
	subq.w	#1,%d4			| all but the king
	jra	.Lfc_next
.Lfc_loop:
	move.b	(%a1)+,%d0
	move.b	(%a0,%d0.w),%d1
	jne	.Lfc_cand
.Lfc_next:
	dbra	%d4,.Lfc_loop
.Lfc_done:
	move.w	%d3,CHKR(%a6)
	rts
.Lfc_cand:
	move.b	(%a3,%d0.w),%d5
	and.b	.Lt_reach(%pc,%d5.w),%d1
	jeq	.Lfc_next
	and.b	#0x38,%d1
	jeq	.Lfc_hit
	move.w	%d2,%d1
	sub.w	%d0,%d1
	move.l	%a3,-(%sp)
	lea	DELTA_STEP+128,%a3
	move.b	(%a3,%d1.w),%d1
	move.l	(%sp)+,%a3
	ext.w	%d1
	move.w	%d0,%d5
5:	add.w	%d1,%d5
	cmp.w	%d2,%d5
	jeq	6f
	tst.b	(%a3,%d5.w)
	jeq	5b
	moveq	#0,%d5
	jra	.Lfc_next
6:	moveq	#0,%d5
.Lfc_hit:
	tst.b	%d3
	jpl	7f
	move.w	%d0,%d3
	jra	.Lfc_next
7:	move.w	#0x80,%d3
	jra	.Lfc_done
| Attacks by piece code, pawns left out.
.Lt_reach:
	.byte	0,0,4,8,16,32,64,0,0,0,4,8,16,32,64,0

| List own pieces but king and pawns that reach square d3: d6 + origin to a2.
| Uses d0-d1/d4/a0-a1/a3.
reach:
	lea	DELTA_ATK+128,%a0
	sub.w	%d3,%a0
	moveq	#0,%d0
	move.b	SIDE(%a5),%d0
	moveq	#0,%d4
	move.b	NPCNT(%a5,%d0.w),%d4
	lsl.w	#4,%d0
	lea	NPL+1(%a5,%d0.w),%a1
	lea	SQ(%a5),%a3
	moveq	#0,%d0
	subq.w	#1,%d4
	jra	.Lrc_next
.Lrc_loop:
	move.b	(%a1)+,%d0
	move.b	(%a0,%d0.w),%d1
	jne	.Lrc_cand
.Lrc_next:
	dbra	%d4,.Lrc_loop
	rts
.Lrc_cand:
	move.w	%d2,-(%sp)
	moveq	#0,%d2
	move.b	(%a3,%d0.w),%d2
	and.b	.Lt_reach(%pc,%d2.w),%d1
	jeq	2f
	and.b	#0x38,%d1
	jeq	1f
	move.w	%d3,%d1
	sub.w	%d0,%d1
	move.l	%a3,%d2
	lea	DELTA_STEP+128,%a3
	move.b	(%a3,%d1.w),%d1
	move.l	%d2,%a3
	ext.w	%d1
	move.w	%d0,%d2
3:	add.w	%d1,%d2
	cmp.w	%d3,%d2
	jeq	1f
	tst.b	(%a3,%d2.w)
	jeq	3b
	jra	2f
1:	move.w	%d6,%d1
	move.b	%d0,%d1
	move.w	%d1,(%a2)+
2:	move.w	(%sp)+,%d2
	jra	.Lrc_next

| Z clear: a promotion may meet the check: the checker is on the last rank, and
| so is the king, or a pawn can take it. d3 = CHKR. Uses d0/d1.
promotes:
	tst.b	SIDE(%a5)
	jne	1f
	cmp.w	#0x70,%d3
	jcs	3f
	cmp.w	#0x70,OKSQ(%a6)
	jcc	4f
	moveq	#1,%d1
	moveq	#-17,%d0
	jra	2f
1:	cmp.w	#8,%d3
	jcc	3f
	cmp.w	#8,OKSQ(%a6)
	jcs	4f
	moveq	#9,%d1
	moveq	#15,%d0
2:	add.w	%d3,%d0
	cmp.b	SQ(%a5,%d0.w),%d1
	jeq	4f
	cmp.b	SQ+2(%a5,%d0.w),%d1
	jeq	4f
3:	moveq	#0,%d0
	rts
4:	moveq	#1,%d0
	rts

| Captures that meet the check, to a2. d3 = CHKR. No en passant square may be
| set; returns to a4 instead if there may be a promotion. Keeps d3/a4.
ev_captures:
	tst.b	%d3
	jmi	.Lec_many
	move.w	%d3,%d6
	lsl.w	#8,%d6
	or.w	#0x8000,%d6
	jbsr	promotes
	jne	.Lec_ref
	tst.b	SIDE(%a5)
	jne	2f
	moveq	#1,%d1			| white pawns
	moveq	#-17,%d0
	add.w	%d3,%d0
	cmp.b	SQ(%a5,%d0.w),%d1
	jne	1f
	move.b	%d0,%d6
	move.w	%d6,(%a2)+
1:	addq.w	#2,%d0
	cmp.b	SQ(%a5,%d0.w),%d1
	jne	4f
	move.b	%d0,%d6
	move.w	%d6,(%a2)+
	jra	4f
2:	moveq	#9,%d1			| black pawns
	moveq	#17,%d0
	add.w	%d3,%d0
	cmp.b	SQ(%a5,%d0.w),%d1
	jne	3f
	move.b	%d0,%d6
	move.w	%d6,(%a2)+
3:	subq.w	#2,%d0
	cmp.b	SQ(%a5,%d0.w),%d1
	jne	4f
	move.b	%d0,%d6
	move.w	%d6,(%a2)+
4:	jbsr	reach
.Lec_king:
	move.w	OKSQ(%a6),%d2
	lea	SQ(%a5,%d2.w),%a0
	move.w	%d2,%d6
	lsl.w	#8,%d6
	or.w	%d2,%d6
	or.w	#0x8000,%d6
	moveq	#8,%d5
	move.b	SIDE(%a5),%d4
	lsl.b	#3,%d4
	.irp	off,-17,-16,-15,-1,1,15,16,17
	move.b	\off(%a0),%d0		| above 8 with the colour turned: enemy
	eor.b	%d4,%d0
	cmp.b	%d5,%d0
	jle	9f
	move.w	#\off*256,%d1
	add.w	%d6,%d1
	move.w	%d1,(%a2)+
9:
	.endr
	rts
.Lec_many:
	cmp.b	#0x80,%d3
	jeq	.Lec_king
.Lec_ref:
	move.l	%a4,(%sp)
	rts

| Quiet moves that meet the check, to a2. d3 = CHKR. Returns to a4 if a pawn
| could block on the seventh or eighth rank.
ev_quiets:
	move.w	OKSQ(%a6),%d2
	lea	SQ(%a5,%d2.w),%a0
	move.w	%d2,%d6
	lsl.w	#8,%d6
	or.w	%d2,%d6
	.irp	off,-17,-16,-15,-1,1,15,16,17
	tst.b	\off(%a0)
	jne	9f
	move.w	#\off*256,%d1
	add.w	%d6,%d1
	move.w	%d1,(%a2)+
9:
	.endr
	tst.b	%d3
	jpl	1f
	cmp.b	#0x80,%d3
	jne	.Lec_ref
	rts
1:	jbsr	promotes
	jne	.Lec_ref
	move.w	%d2,%d1			| squares between checker and king
	sub.w	%d3,%d1
	lea	DELTA_STEP+128,%a0
	move.b	(%a0,%d1.w),%d5
	jeq	.Leq_done		| a knight
	ext.w	%d5
	move.w	%d3,-(%sp)
.Leq_next:
	add.w	%d5,%d3
	cmp.w	%d2,%d3
	jeq	.Leq_out
	move.w	%d3,%d6
	lsl.w	#8,%d6
	tst.b	SIDE(%a5)
	jne	3f
	moveq	#-16,%d0		| white pawns
	add.w	%d3,%d0
	jmi	5f
	move.b	SQ(%a5,%d0.w),%d1
	jeq	2f
	subq.b	#1,%d1
	jne	5f
	cmp.w	#0x60,%d3
	jcc	.Leq_ref
	move.b	%d0,%d6
	move.w	%d6,(%a2)+
	jra	5f
2:	moveq	#0x70,%d1
	and.w	%d3,%d1
	cmp.w	#0x30,%d1
	jne	5f
	sub.w	#16,%d0
	cmp.b	#1,SQ(%a5,%d0.w)
	jne	5f
	jra	4f
3:	moveq	#16,%d0			| black pawns
	add.w	%d3,%d0
	move.b	SQ(%a5,%d0.w),%d1
	jeq	2f
	cmp.b	#9,%d1
	jne	5f
	cmp.w	#0x20,%d3
	jcs	.Leq_ref
	move.b	%d0,%d6
	move.w	%d6,(%a2)+
	jra	5f
2:	moveq	#0x70,%d1
	and.w	%d3,%d1
	cmp.w	#0x40,%d1
	jne	5f
	add.w	#16,%d0
	cmp.b	#9,SQ(%a5,%d0.w)
	jne	5f
4:	addq.w	#8,%d0			| double push
	move.b	%d0,%d6
	move.w	%d6,(%a2)+
5:	jbsr	reach
	jra	.Leq_next
.Leq_ref:
	addq.l	#2,%sp
	jra	.Lec_ref
.Leq_out:
	move.w	(%sp)+,%d3
.Leq_done:
	rts

| Order value of capture d5, as n1_score: d2. Uses d0/a0.
cap_value:
	moveq	#0x77,%d0
	and.w	%d5,%d0
	moveq	#0,%d2
	move.b	SQ(%a5,%d0.w),%d2
	lsl.w	#4,%d2
	move.w	%d5,%d0
	lsr.w	#8,%d0
	and.w	#0x77,%d0
	add.b	SQ(%a5,%d0.w),%d2
	add.w	%d2,%d2
	add.w	%d2,%d2
	lea	n1_pair,%a0
	move.l	(%a0,%d2.w),%d2
	lea	SQ64_TBL,%a0
	move.b	(%a0,%d0.w),%d0
	lsl.w	#4,%d0
	add.w	%d0,%d2
	lea	g_ctx+CTX_CAP,%a0
	move.w	(%a0,%d2.w),%d0
	asr.w	#5,%d0
	swap	%d2
	add.w	%d0,%d2
	rts

| Z clear: d5 moves the king onto an attacked square. Uses d0 only.
unsafe:
	moveq	#0x77,%d0
	and.w	%d5,%d0
	cmp.w	OKSQ(%a6),%d0
	jne	1f
	movem.l	%d1-%d5/%a0-%a4,-(%sp)
	move.w	%d0,%d2
	move.w	%d5,%d3
	lsr.w	#8,%d3
	and.w	#0x77,%d3
	moveq	#0,%d5
	move.b	SQ(%a5,%d2.w),%d5
	lea	DELTA_ATK+128,%a2
	jbsr	king_safe
	movem.l	(%sp)+,%d1-%d5/%a0-%a4
	rts
1:	moveq	#0,%d0
	rts

| Put a stop value in this ply's own buffer, after any deferred captures.
| At most 8 king moves and 15 other pieces times 3 targets on the check
| line (at most three intersecting queen lines). Even with the generic
| capture list, 16 * 8 deferred moves plus 54 longs fit in 256 words.
| The hash move scores 30000; histories and captures score less.
.macro	SENTINEL
	move.l	#0x7fff0000,(%a1)+
.endm

| Insert move d5 with value d2 before a1, best first, as value * 65536 + move.
| Go to \tie if two legal moves have the same value. Uses d0-d2/a0.
.macro	INSERT tie
	move.w	%d2,%d1
	swap	%d2
	move.w	%d5,%d2
	move.l	%a1,%a0
	addq.l	#4,%a1
.Ln1\@:
	cmp.w	-4(%a0),%d1
	jeq	.Ln5\@
	jlt	.Ln4\@
	move.l	-(%a0),4(%a0)
	jra	.Ln1\@
| Equal: one of them may be a king move into check.
.Ln5\@:
	subq.l	#4,%a0
	jbsr	unsafe
	jne	.Ln6\@
	move.w	2(%a0),%d5
	jbsr	unsafe
	jeq	\tie
	move.l	%d2,(%a0)
.Ln6\@:
	subq.l	#4,%a1
.Ln7\@:
	addq.l	#4,%a0
	cmp.l	%a1,%a0
	jcc	.Ln8\@
	move.l	4(%a0),(%a0)
	jra	.Ln7\@
.Ln4\@:
	move.l	%d2,(%a0)
.Ln8\@:
.endm

| Start a raw list in the score buffer: a2. d3 = CHKR.
.macro	EVADE
	move.w	CHKR(%a6),%d3
	jpl	.Lv1\@
	jbsr	find_checker
.Lv1\@:
	move.l	LISTP(%a6),%a2
	lea	-32768(%a2),%a2
.endm

| Alpha-beta in check: captures, as .Ltact expects them.
.Lev_tact:
	tst.b	EPSQ(%a5)
	jpl	.Ltact_ref
	EVADE
	lea	.Ltact_ref(%pc),%a4
	jbsr	ev_captures
	move.l	LISTP(%a6),%a3
	lea	-32768(%a3),%a4
	move.w	%a2,%d6
	sub.w	%a4,%d6
	jeq	.Lkillers
	move.l	%a2,END(%a6)
	move.l	%a4,%a0
	subq.w	#2,%d6
	jeq	.Ltact_first		| only one: no value needed
	move.l	%a3,PTR(%a6)
	lsr.w	#1,%d6
	move.l	%a3,%a1
	SENTINEL
	move.l	%a4,%a2
2:	move.w	(%a2)+,%d5
	jbsr	cap_value
	INSERT	.Ltact_ref
	dbra	%d6,2b
	move.l	%a3,%a0
	addq.l	#4,%a3			| compact over the sentinel
3:	move.l	(%a3)+,%d0		| moves here, values below
	move.w	%d0,(%a0)+
	swap	%d0
	move.w	%d0,(%a4)+
	cmp.l	%a1,%a3
	jcs	3b
	move.l	%a0,END(%a6)
	jra	.Ltact

| Alpha-beta in check: quiet moves, by combined history as partition_ch.
.Lev_quiet:
	EVADE
	lea	.Lq_ref(%pc),%a4
	jbsr	ev_quiets
	move.l	LISTP(%a6),%a0
	lea	-32768(%a0),%a0
	move.w	%a2,%d6
	sub.w	%a0,%d6
	jeq	.Lbad
	lsr.w	#1,%d6
	subq.w	#1,%d6
	move.l	%a0,%a2
	lea	ch_prefix,%a0
	move.w	-2*S+DEST(%a6),%d1
	add.w	%d1,%d1
	move.w	(%a0,%d1.w),%d4
	add.w	%d4,%d4
	eor.w	#0x8000,%d4		| from the middle of each table
	move.w	-S+DEST(%a6),%d1
	add.w	%d1,%d1
	move.w	(%a0,%d1.w),%d3
	add.w	%d3,%d3
	eor.w	#0x8000,%d3
	lea	continuation+32768,%a4
	lea	g_ctx+CTX_HIST,%a3
	tst.b	SIDE(%a5)
	jeq	1f
	lea	16(%a3),%a3
1:	move.l	BADE(%a6),%a1
	SENTINEL
	move.l	%a1,PTR(%a6)
2:	move.w	(%a2)+,%d5
	cmp.w	TTM(%a6),%d5		| tried before?
	jeq	3f
	cmp.w	(%a6),%d5
	jeq	3f
	cmp.w	CM(%a6),%d5
	jeq	3f
	move.w	%d5,%d0
	and.w	#0x7777,%d0
	add.b	%d0,%d0
	move.w	(%a3,%d0.w),%d2
	add.w	%d2,%d2
	moveq	#0x77,%d1
	and.w	%d5,%d1
	move.b	SQ(%a5,%d1.w),%d0
	add.b	%d0,%d0
	move.w	%d0,%d1
	eor.w	%d3,%d0
	eor.w	%d4,%d1
	lea	continuation+98304,%a0
	add.w	(%a4,%d0.w),%d2
	add.w	(%a0,%d1.w),%d2
	asr.w	#2,%d2
	INSERT	.Lq_ref
3:	dbra	%d6,2b
	move.l	%a1,END(%a6)
.Lev_next:
	move.l	PTR(%a6),%a2
	cmp.l	END(%a6),%a2
	jcc	.Lbad
	move.l	(%a2)+,%d0
	move.l	%a2,PTR(%a6)
	move.w	%d0,MV(%a6)
	move.w	DEPTH(%a6),%d1
	subq.w	#1,%d1
	jbsr	try_ev
	jra	.Lev_next

| Quiescence in check: all evasions, no standing pat.
.Lqc_poll:
	jbsr	core_poll
	jra	.Lqc_polled
.Lqc_rep:
	jbsr	rep_scan
	jeq	.Lqc_norep
	jra	.Lret0
.Lqc_ref:
	addq.b	#1,PULSE(%a5)		| the C node counts itself
	moveq	#2,%d0
	jra	c_quiesce
zqc:
	subq.b	#1,PULSE(%a5)
	jeq	.Lqc_poll
.Lqc_polled:
	cmp.w	#63,PLYN(%a6)
	jcc	.Ldeep
	moveq	#0,%d4
	PROBE	.Lqc_go
	move.w	2(%a0),%d4
	TSCORE	%a0,%d3
	cmp.w	%d7,%d3
	jgt	1f
	cmp.b	#2,%d2
	jeq	.Lqc_go
	move.w	%d3,%d0
	rts
1:	cmp.b	#3,%d2
	jeq	.Lqc_go
	move.w	%d3,%d0
	rts
.Lqc_go:
	cmp.b	#4,HM(%a5)
	jcc	.Lqc_rep
.Lqc_norep:
	tst.b	EPSQ(%a5)
	jpl	.Lqc_ref
	move.w	%d4,TTM(%a6)
	move.w	%d7,ALPHA(%a6)
	move.w	#-30000,BEST(%a6)
	OPEN
	jbsr	to_hist
	move.w	#-1,CHKR(%a6)
	EVADE
	lea	.Lqc_ref(%pc),%a4
	jbsr	ev_captures
	jbsr	ev_quiets
	move.l	LISTP(%a6),%a1
	lea	-32768(%a1),%a0
	move.w	%a2,%d6
	sub.w	%a0,%d6
	jeq	.Lqc_mate
	lsr.w	#1,%d6
	subq.w	#1,%d6
	move.l	%a0,%a2
	lea	g_ctx+CTX_HIST,%a3
	tst.b	SIDE(%a5)
	jeq	1f
	lea	16(%a3),%a3
1:	SENTINEL
	move.l	%a1,PTR(%a6)
2:	move.w	(%a2)+,%d5
	cmp.w	TTM(%a6),%d5
	jne	3f
	move.w	#30000,%d2
	jra	5f
3:	tst.w	%d5
	jpl	4f
	jbsr	cap_value
	add.w	#16000,%d2
	jra	5f
4:	move.w	%d5,%d0
	and.w	#0x7777,%d0
	add.b	%d0,%d0
	move.w	(%a3,%d0.w),%d2
5:	INSERT	.Lqc_ref
	dbra	%d6,2b
	move.l	%a1,END(%a6)
.Lqc_next:
	move.l	PTR(%a6),%a2
	cmp.l	END(%a6),%a2
	jcc	.Lqc_done
	move.l	(%a2)+,%d0
	move.l	%a2,PTR(%a6)
	move.w	%d0,MV(%a6)
	jbsr	q_go
	jra	.Lqc_next
.Lqc_done:
	move.w	BEST(%a6),%d0
	cmp.w	#-30000,%d0
	jne	1f
.Lqc_mate:
	move.w	PLYN(%a6),%d0
	sub.w	#29000,%d0
1:	rts

| Write this node to the hash table, as imprint does: move d3, score d0,
| depth * 256 + bound d1.
stamp:
	moveq	#0,%d2
	move.w	RH+2(%a6),%d2
	and.w	TTMASK(%a5),%d2
	lsl.l	#4,%d2
	add.l	TTB(%a5),%d2
	move.l	%d2,%a0
	move.w	RHH(%a6),%d4
	or.b	g_age,%d1
	cmp.w	(%a0),%d4
	jeq	.Lm_hit
	tst.b	7(%a0)
	jeq	.Lm_new
	cmp.w	8(%a0),%d4
	jeq	.Lm_hit1
	tst.b	15(%a0)
	jeq	.Lm_new1
	move.b	7(%a0),%d2		| below four: written in this search
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	jcc	.Lm_old
	move.b	15(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	jcc	.Lm_new1
	jra	.Lm_depth
.Lm_old:
	move.b	15(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	jcs	.Lm_new
.Lm_depth:
	move.b	6(%a0),%d2
	cmp.b	14(%a0),%d2
	jls	.Lm_new
.Lm_new1:
	addq.l	#8,%a0
.Lm_new:
	move.w	%d4,(%a0)+
	move.w	%d3,(%a0)+
.Lm_score:
	cmp.w	#MIM,%d0
	jgt	5f
	cmp.w	#-MIM,%d0
	jge	6f
	sub.w	PLYN(%a6),%d0
	jra	6f
5:	add.w	PLYN(%a6),%d0
6:	move.w	%d0,(%a0)+
	move.w	%d1,(%a0)
	rts
.Lm_hit1:
	addq.l	#8,%a0
.Lm_hit:
	move.w	6(%a0),%d2
	eor.b	%d1,%d2
	cmp.b	#4,%d2
	jcc	.Lm_full
	clr.b	%d2			| a bound two plies deeper stays
	btst	#1,%d1
	jeq	1f
	sub.w	#512,%d2
1:	cmp.w	%d1,%d2
	jle	.Lm_full
	tst.w	%d3
	jeq	2f
	move.w	%d3,2(%a0)
2:	rts
.Lm_full:
	addq.l	#2,%a0
	tst.w	%d3
	jeq	3f
	move.w	%d3,(%a0)
3:	addq.l	#2,%a0
	jra	.Lm_score

