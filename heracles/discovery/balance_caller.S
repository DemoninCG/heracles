| Interpreter lab only. Unique incoming patterns in all 11 saved regs.
	.text
	.even
	.globl	checked_exchange
	.type	checked_exchange,@function
checked_exchange:
	movem.l	%d2-%d7/%a2-%a6,-(%sp)
	movem.l	.Lseeds(%pc),%d2-%d7/%a2-%a6
	move.l	52(%sp),-(%sp)		| two words
	move.l	52(%sp),-(%sp)		| board
	jsr	see_ge
	addq.l	#8,%sp
	movem.l	%d2-%d7/%a2-%a6,-(%sp)
	lea	.Lseeds(%pc),%a0
	move.l	%sp,%a1
	moveq	#10,%d1
.Lcheckreg:
	cmpm.l	(%a0)+,(%a1)+
	dbne	%d1,.Lcheckreg
	beq.s	.Lclean
	moveq	#-1,%d0
.Lclean:
	lea	44(%sp),%sp
	movem.l	(%sp)+,%d2-%d7/%a2-%a6
	rts
.Lseeds:
	.long	0xa1193201,0xbf22042d,0xc9881152,0xd688ab30,0xe0020003,0xfffa3147
	.long	0x417c32ba,0x5eea8bac,0x6061a7d2,0x7287222a,0x839a31ef
	.size	checked_exchange,.-checked_exchange
