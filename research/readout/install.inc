| Called in the start stub after BSS is cleared and the stack is in place.
| a3 points just past the final raw table in the boot buffer, at half RAM.
| Use the aligned byte immediately following it. The disk buffer will be
| reclaimed by the application heap, so finish before _InitApplZone.
	move.l %a3,%d1
	addq.l #1,%d1
	andi.l #-2,%d1
	move.l %d1,%a3
	lea NNUE_B1,%a2
	moveq #3,%d0
1:	move.l (%a3)+,(%a2)+
	dbra %d0,1b
| The ordinary initialization borrows the beginning of the LUT for Rice
| decoding. Let it finish first; nnue_init is guarded against a second run.
	move.l %a3,-(%sp)
	jsr nnue_init
	move.l (%sp)+,%a3
	lea g_nnue_lut,%a2
	move.w #28671,%d0
1:	move.l (%a3)+,(%a2)+
	move.l (%a3)+,(%a2)+
	move.l (%a3)+,(%a2)+
	move.l (%a3)+,(%a2)+
	dbra %d0,1b
