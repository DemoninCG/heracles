| Interpreter lab. Stack block: board, pair, depth:flag + ply, line, key.
	.text
	.even
	.globl	imprint_checked
	.type	imprint_checked,@function
imprint_checked:
	movem.l	%d3-%d7/%a2-%a6,-(%sp)
	movem.l	.Lim_values(%pc),%d3-%d7/%a2-%a6
	move.l	60(%sp),-(%sp)
	move.l	60(%sp),-(%sp)
	move.l	60(%sp),-(%sp)
	move.l	60(%sp),-(%sp)
	move.l	60(%sp),-(%sp)
	jsr	imprint
	lea	20(%sp),%sp
	movem.l	%d3-%d7/%a2-%a6,-(%sp)
	lea	.Lim_values(%pc),%a0
	move.l	%sp,%a1
	moveq	#9,%d1
.Lim_regs:
	cmpm.l	(%a0)+,(%a1)+
	dbne	%d1,.Lim_regs
	seq	%d0
	and.l	#1,%d0
	lea	40(%sp),%sp
	movem.l	(%sp)+,%d3-%d7/%a2-%a6
	rts
.Lim_values:
	.long	0xbf22042d,0xc9881152,0xd688ab30,0xe0020003,0xfffa3147
	.long	0x417c32ba,0x5eea8bac,0x6061a7d2,0x7287222a,0x839a31ef
	.size	imprint_checked,.-imprint_checked
