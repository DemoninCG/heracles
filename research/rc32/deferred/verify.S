| Deferred, unmeasured. Each invocation runs from a disposable boot snapshot.
| Use the fast loop's actual post-add code, including the two overflow arms.
	.text
	.even
	.globl	rc_selftest
	.type	rc_selftest,@function
.macro	RCRESULT next
| @division
.endm
rc_selftest:
	movem.l	%d2-%d7/%a2-%a6,-(%sp)
	move.l	#-38000,%d7
.Ltestq:
	lea	continuation+32772,%a0
	lea	continuation+32778,%a6
	move.w	#123,-2(%a0)
	move.w	%d7,%d2
	move.w	#6000,%d0
	tst.l	%d7
	jpl	1f
	neg.w	%d0
1:	sub.w	%d0,%d2
	RCRESULT	.Ltestout
.Ltestout:
	move.l	%d7,%d3
	divs.w	#5,%d3
	cmp.w	-32768(%a0),%d3
	jne	.Ltestbad
	tst.w	%d3
	jle	2f
	cmp.w	#123,(%a6)
	jne	.Ltestbad
	cmp.w	-32768(%a6),%d3
	jne	.Ltestbad
	jra	3f
2:	lea	continuation+32778,%a0
	cmp.l	%a6,%a0
	jne	.Ltestbad
3:	addq.l	#1,%d7
	cmp.l	#38000,%d7
	jle	.Ltestq

| All six cells equal in unweighted units. Both sequence indices are zero.
	lea	core_area+192,%a5
	clr.b	SIDE(%a5)
	lea	ply_rec+8*S,%a6
	clr.l	RCK(%a6)
	clr.l	RCK+4(%a6)
	move.w	#16,-S+DEST(%a6)
	move.w	#1,-2*S+DEST(%a6)
	move.w	#1,-4*S+DEST(%a6)
	move.l	#-1024,%d7
.Ltestc:
	.irp	bank,0,1,2,3,8,9
	move.w	%d7,%d1
	.if	\bank==0
	muls.w	#15,%d1
	.elseif	\bank==1
	muls.w	#11,%d1
	.elseif	\bank<4
	muls.w	#13,%d1
	.else
	muls.w	#9,%d1
	.endif
	move.w	%d1,correction+32768*\bank
	.endr
	moveq	#0,%d0
	RCREAD
	move.w	%d7,%d4
	muls.w	#70,%d4
	asr.l	#8,%d4
	cmp.w	%d4,%d0
	jne	.Ltestbad
	addq.l	#1,%d7
	cmp.l	#1024,%d7
	jle	.Ltestc
	move.l	#78050,%d0
	jra	.Ltestend
.Ltestbad:
	move.l	%d7,%d0
.Ltestend:
	movem.l	(%sp)+,%d2-%d7/%a2-%a6
	rts
	.size	rc_selftest, .-rc_selftest
