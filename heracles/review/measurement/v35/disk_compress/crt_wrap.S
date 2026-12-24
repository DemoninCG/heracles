| Heracles 3.5 §19: Zero-overhead Pascal-ABI wrapper around RETRO68LOADSEGMENT.
| PATCHEDLOADSEG already saves d0-d2/a0-a1 and passes jtEntry at 4(%sp)
| (with the 4-byte Pascal return slot at 8(%sp)).
| We inspect/decompress 'CODE' segID in plain C, restore %sp identically,
| and tail-jump straight to __real_RETRO68LOADSEGMENT!
	.text
	.even
	.globl	__wrap_RETRO68LOADSEGMENT
	.type	__wrap_RETRO68LOADSEGMENT, @function
__wrap_RETRO68LOADSEGMENT:
	move.l	4(%sp), -(%sp)
	jsr	heracles_unpack_seg
	addq.l	#4, %sp
	jmp	__real_RETRO68LOADSEGMENT
	.size	__wrap_RETRO68LOADSEGMENT, .-__wrap_RETRO68LOADSEGMENT
