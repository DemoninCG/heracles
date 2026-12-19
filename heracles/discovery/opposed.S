| D05: two 129-word rows meeting at one zero word.
| P = -2L + (2H << 16). A1 starts at offset 256 of a 514-byte pair.
| D3=256, D4=514, D5=-256. The incoming bias already includes +8.
	.macro	NEG_LOW
	cmp.w	%d5, %d0
	bge.s	.xlo_\@
	move.w	%d5, %d0
.xlo_\@:
	adda.w	0(%a1, %d0.w), %a3
	.endm

	.macro	POS_HIGH
	cmp.w	%d3, %d0
	ble.s	.xhi_\@
	move.w	%d3, %d0
.xhi_\@:
	adda.w	0(%a1, %d0.w), %a3
	.endm

	.macro	NE_PAIR
	move.l	(%a0)+, %d0
	bpl.s	.xhigh_\@
	tst.w	%d0
	bpl.s	.xnext_\@
	NEG_LOW
	bra.s	.xnext_\@
.xhigh_\@:
	tst.w	%d0
	bmi.s	.xboth_\@
	swap	%d0
	POS_HIGH
	bra.s	.xnext_\@
.xboth_\@:
	NEG_LOW
	swap	%d0
	addq.w	#1, %d0
	POS_HIGH
.xnext_\@:
	adda.w	%d4, %a1
	.endm
