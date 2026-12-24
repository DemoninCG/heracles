| Interpreter test only. Preserve the caller's frame, substitute nine
| different dirty register values, and compare all eleven after each call.
| Retain the ambient A5 and A6 (their real values are also checked).
	.text
	.align 2
	.globl abi_search
abi_search:
	lea make_move_search,%a0
	bra.s .abi_make
	.globl abi_fast
abi_fast:
	lea make_move_fast,%a0
.abi_make:
	movem.l %d2-%d7/%a2-%a6,-(%sp)
	movem.l .abi_pattern(%pc),%d2-%d7/%a2-%a4
	move.l 58(%sp),-(%sp)
	move.l 58(%sp),-(%sp)
	move.w 60(%sp),-(%sp)
	move.l 58(%sp),-(%sp)
	jsr (%a0)
	lea 14(%sp),%sp
	bra.s .abi_check
	.globl abi_undo
abi_undo:
	movem.l %d2-%d7/%a2-%a6,-(%sp)
	movem.l .abi_pattern(%pc),%d2-%d7/%a2-%a4
	move.l 52(%sp),-(%sp)
	move.l 52(%sp),-(%sp)
	jsr unmake_move
	addq.l #8,%sp
	moveq #0,%d0
.abi_check:
	movem.l %d2-%d7/%a2-%a6,-(%sp)
	lea .abi_pattern(%pc),%a0
	lea (%sp),%a1
	moveq #8,%d1
.abi_next:
	cmpm.l (%a0)+,(%a1)+
	bne.s .abi_bad
	dbra %d1,.abi_next
	lea 80(%sp),%a0
	cmpm.l (%a0)+,(%a1)+
	bne.s .abi_bad
	cmpm.l (%a0)+,(%a1)+
	beq.s .abi_ok
.abi_bad:
	moveq #-1,%d0
.abi_ok:
	lea 44(%sp),%sp
	movem.l (%sp)+,%d2-%d7/%a2-%a6
	rts
.abi_pattern:
	.long 0xf2ef12fe,0x13de38ed,0x94dc54dc
	.long 0x45cb75cb,0xe61ac6ba,0x378907a9
	.long 0x58988998,0xca70b287,0x6b61e476
