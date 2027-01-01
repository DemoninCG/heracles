| Boot blocks. They load the rest of the used disk, decompress it to IMAGE
| and jump there. The compressed data follows directly after this code.
|
| The Macintosh Plus ROM reads the first 1,024 bytes of the disk to half of
| memory (A6). Byte 6 = $44 makes it call offset 2 instead of looking for a
| System file. $0D in byte 7 requests the same from later ROMs.
|
| build.py supplies IMAGE, CODE_END, IMAGE_END and DISK_BYTES. pack.c
| describes the format and holds the same decoder in C.
|
|	d0, d2  scratch
|	d1  1.0 as a probability, $8000
|	d3  number being read
|	d4  bits being read, below a marker bit
|	d5  range, d6 value, d7 unread bits above a marker bit
|	a0, a1  shared and near slot
|	a2  output, a3 input
|	a4  distance from a shared slot to its near slot
|	a5  shared slots, a6 last offset
|	(sp)  token history, newest in bit 15
|	2(sp) literal mask, 4(sp) end of this part. Another such pair follows.

	| Heracles needs 4 MB. The image grows up from IMAGE to the boot stack below
	| $200000, where the ROM puts the disk data. Even a full disk ends below this.
	.equ	MODEL, 0x300000
	.equ	SETS, 2+17*2+3*256	| of 256 slots, 4 bytes each
	.equ	LIT, MODEL		| two sets, for even and odd addresses
	.equ	LIT_NEAR, 2+17*2	| the first of 768 sets
	| one() reads the slot 512 bytes below a5
	.equ	SHARED, MODEL+2*1024+512
	.equ	REPEAT, SHARED+46*4
	.equ	FLAG, SHARED+48*4	| near flags use 16 slots
	.equ	LEN_MATCH, SHARED+64*4
	.equ	OFFSET, LEN_MATCH	| plus 256, 512, 768 or 1,024
	.equ	LEN_REPEAT, SHARED+384*4

	.text
boot:	.short	0x4C4B			| "LK"
	moveq	#1,%d5			| range. The decoder starts by filling it.
	bra.s	1f
	.short	0x440D
	| The ROM's parameter block still describes the boot block read.
1:	lea	4(%sp),%a0
	move.l	#DISK_BYTES,36(%a0)	| ioReqCount
	.short	0xA002			| _Read, again from the start
	bne	return			| the ROM ejects the disk and starts again

	lea	packed(%pc),%a3
	lea	IMAGE-2:w,%a2
	clr.w	(%a2)+			| context of the first literal
	move.l	#IMAGE_END,-(%sp)
	clr.w	-(%sp)
	move.l	#CODE_END,-(%sp)
	st	-(%sp)
	clr.w	-(%sp)
	move.w	#0x8000,%d1
	moveq	#0,%d6
	moveq	#-128,%d7
	move.l	%d7,%d4			| makes this return after one round
	bsr	fill

part:	lea	MODEL,%a0
	move.l	#0x40000008,%d0		| probability 1/2, eight fast updates
	move.w	#SETS*64-1,%d2
1:	move.l	%d0,(%a0)+
	move.l	%d0,(%a0)+
	move.l	%d0,(%a0)+
	move.l	%d0,(%a0)+
	dbra	%d2,1b

token:	moveq	#0,%d0
	move.b	(%sp),%d0
	lsr.b	#5,%d0			| last three tokens
	move.w	%a2,%d3
	lsr.w	#1,%d3
	addx.w	%d0,%d0			| parity
	moveq	#1,%d2
	and.w	%d0,%d2
	addq.w	#1,%d0
	moveq	#11,%d3
	lsl.l	%d3,%d0
	move.l	%d0,%d3
	move.b	-2(%a2,%d2.w),%d2	| last high byte, its upper half
	lsr.b	#2,%d2
	and.b	#0x3C,%d2
	or.b	%d2,%d0
	move.l	%d0,%a4
	lea	FLAG,%a5
	bsr	one
	roxr.w	(%sp)
	bmi.s	match

	lea	LIT-FLAG(%a5),%a5
	moveq	#0,%d0
	moveq	#LIT_NEAR,%d3
	btst	#6,(%sp)
	bne.s	2f
	move.b	-1(%a2),%d0		| high byte of this word
	move.w	%a2,%d4
	lsr.w	#1,%d4
	bcc.s	1f
	lea	1024(%a5),%a5
	add.w	#255,%d3
	bra.s	4f
1:	lsr.b	#4,%d0			| upper halves of the previous word
	moveq	#-16,%d4
	and.b	-2(%a2),%d4
	or.b	%d4,%d0
4:	and.b	2(%sp),%d0
	bra.s	3f
2:	move.l	%a2,%a0			| the byte that did not match
	sub.l	%a6,%a0
	move.b	(%a0),%d0
	add.w	#512,%d3
3:	add.w	%d3,%d0
	moveq	#10,%d3
	lsl.l	%d3,%d0
	move.l	%d0,%a4
	moveq	#1,%d4
	bsr.s	bits
	move.b	%d4,(%a2)+
	bra.s	next

match:	move.l	%d3,%a4
	subq.l	#FLAG-REPEAT,%a5
	bsr.s	one
	bcs.s	repeat
	lea	LEN_MATCH-REPEAT(%a5),%a5
	bsr.s	number
	move.l	%d3,-(%sp)
	moveq	#4,%d0			| offset slots for lengths 2, 3, 4, more
	cmp.l	%d0,%d3
	bcs.s	1f
	move.l	%d0,%d3
1:	lsl.w	#8,%d3
	lea	4+OFFSET-LEN_MATCH(%a5,%d3.w),%a5	| number() left it 4 bytes below
	bsr.s	number
	move.l	%d3,%a6
	move.l	(%sp)+,%d3
	addq.l	#1,%d3
	bra.s	copy

repeat:	lea	LEN_REPEAT-REPEAT(%a5),%a5
	bsr.s	number
copy:	move.l	%a2,%a0
	sub.l	%a6,%a0
1:	move.b	(%a0)+,(%a2)+
	subq.l	#1,%d3
	bne.s	1b
next:	cmpa.l	4(%sp),%a2
	bne	token
	tst.b	2(%sp)
	beq.s	1f
	move.w	(%sp),6(%sp)		| keep the history for the last part
	addq.l	#6,%sp
	bra	part
1:	jmp	IMAGE:w			| a2 = IMAGE_END, a3 = raw tables

| Elias gamma code to d3. Slots alternate between the length and the bits
| below the first. Each number's slots start on a multiple of 256 bytes.
number:	bsr.s	one
	addq.l	#8,%a5
	bcs.s	number
	subq.l	#4,%a5
	moveq	#1,%d3
1:	subq.l	#8,%a5
	move.w	%a5,%d0
	addq.b	#4,%d0
	beq.s	return
	bsr.s	one
	addx.l	%d3,%d3
	bra.s	1b

| Decode one bit to X and C.
one:	moveq	#-128,%d4
	bsr.s	bits
	lsr.b	#1,%d4
return:	rts

| Decode bits below the marker in d4.b until it drops out.
bits:	move.w	%d4,%d0
	add.w	%d0,%d0
	add.w	%d0,%d0
	lea	(%a5,%d0.w),%a0
	lea	(%a0,%a4.l),%a1
	move.w	(%a0),%d0
	move.w	2(%a1),%d2
	beq.s	1f
	subq.w	#1,2(%a1)
	subq.w	#8,%d2
	bne.s	2f
	move.w	%d0,(%a1)		| first use
2:	add.w	(%a1),%d0		| equal weight
	move.b	rates+7(%pc,%d2.w),%d2
	bra.s	3f
1:	moveq	#4,%d2			| usual rate
	add.w	(%a1),%d0
	lsr.w	#1,%d0
	add.w	(%a1),%d0		| 1 to 3
3:	mulu.w	%d5,%d0
	swap	%d0
	sub.w	%d0,%d5
	sub.w	%d0,%d6
	bcs.s	4f
	move.w	(%a0),%d0
	lsr.w	#4,%d0
	sub.w	%d0,(%a0)
	move.w	(%a1),%d0
	lsr.w	%d2,%d0
	sub.w	%d0,(%a1)
	bra.s	fill			| d2.b is positive
4:	add.w	%d0,%d6
	move.w	%d0,%d5
	move.w	%d1,%d0
	sub.w	(%a0),%d0
	lsr.w	#4,%d0
	add.w	%d0,(%a0)
	move.w	%d1,%d0
	sub.w	(%a1),%d0
	lsr.w	%d2,%d0
	add.w	%d0,(%a1)
	moveq	#-1,%d2
fill:	tst.w	%d5
	bmi.s	6f
7:	add.b	%d7,%d7
	bne.s	5f
	move.b	(%a3)+,%d7
	addx.b	%d7,%d7
5:	addx.w	%d6,%d6
	add.w	%d5,%d5
	bpl.s	7b
6:	add.b	%d2,%d2
	addx.b	%d4,%d4
	bcc.s	bits
	rts
rates:	.byte	3,3,3,3,2,2,1,1
packed:
