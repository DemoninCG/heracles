| Dispatch sites in the 3.6 assembly reference these five fixed offsets.
    .text
    bra.w fresh
    bra.w slow
    bra.w few
    bra.w wide
    bra.w fallback

| In the fast path the last three original instructions give H in D0.W
| and store it through A0. Compute the extra judgment before that store.
fresh:
    asr.l #4,%d0
    add.w %d3,%d0
    bra.s put
slow:
    move.l %a0,-(%sp)
    jsr MISS
    move.l (%sp)+,%a0
    addq.l #2,%a0
put:
    .ifdef BAND
    bsr.w within
    jmp HAVE
within:
    move.w %d0,%d1
    sub.w %d7,%d1
    addi.w #BAND-1,%d1
    cmpi.w #2*BAND,%d1
    bcs.s save_value
    move.w %d0,(%a0)
    rts
    .else
    bsr.w save_value
    jmp HAVE
    .endif
save_value:
    move.l %a0,-(%sp)
    bsr.w apply
    move.l (%sp)+,%a0
    move.w %d0,(%a0)
    rts

| In the less common joint paths, a new cache entry is exactly a miss
| before the ordinary call and a hit after it. The second test excludes
| special endings. A prior hit still goes through the old evaluator.
few:
    bsr.s normal
    jmp HAVE
wide:
    bsr.s normal
wide_back:
    cmp.w 172(%a6),%d0
    jmp WIDE_RETURN
normal:
    move.l 112(%a6),%d0
    moveq #1,%d1
    or.w 116(%a6),%d1
    bsr.s probe
    bne.s delayed
    jmp EVALUATE
delayed:
    move.w %d1,-(%sp)
    move.l %a0,-(%sp)
    jsr EVALUATE
recover:
    move.l (%sp)+,%a0
    move.w (%sp)+,%d1
    cmp.w (%a0)+,%d1
    .ifdef BAND
    bne.s no_store
    lea wide_back(%pc),%a1
    cmpa.l (%sp),%a1
    bne.s within
    bra.s save_value
no_store:
    .else
    beq.s save_value
    .endif
    rts
probe:
    andi.l #0x1ffff,%d0
    lsl.l #2,%d0
    lea G_EVAL_TT,%a0
    adda.l %d0,%a0
    cmp.w (%a0),%d1
    rts

| An ordinary Macintosh ABI call from q_entry; the board is an argument.
fallback:
    move.l %a5,-(%sp)
    move.l 8(%sp),%a5
    lea 192(%a5),%a5
    move.l 248(%a5),%d0
    moveq #1,%d1
    or.w 252(%a5),%d1
    bsr.s probe
    bne.s new_c
    move.l (%sp)+,%a5
    jmp C_EVAL
new_c:
    move.w %d1,-(%sp)
    move.l %a0,-(%sp)
    pea -192(%a5)
    jsr C_EVAL
    addq.l #4,%sp
    move.l (%sp)+,%a0
    move.w (%sp)+,%d1
    cmp.w (%a0)+,%d1
    bne.s done_c
    .ifdef BAND
    | In release q_entry, alpha and beta use A4 and A3 here. Preserve
    | the H value just installed by eval_position if no upgrade is due.
    move.w %a4,%d1
    addq.w #1,%d1
    cmp.w %a3,%d1
    bne.s open_c
    move.w %d0,%d1
    sub.w %a3,%d1
    addi.w #BAND,%d1
    cmpi.w #2*BAND,%d1
    bcc.s done_c
open_c:
    .endif
    bsr.w save_value
done_c:
    move.l (%sp)+,%a5
    rts
apply:
