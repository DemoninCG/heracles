| .Lz_have: D0 = stand, D7 = alpha, D4 = table move, A5 = board+192.
| Preserve the exact H response whenever both comparisons agree.
    .text
    .set SIDE,244
    .set PHASE,254
    .set MAT,256
    .macro BIN reg
    asr.w  #6,\reg
    addq.w #8,\reg
    bpl.s  1f
    moveq  #0,\reg
    bra.s  2f
1:  cmpi.w #15,\reg
    ble.s  2f
    moveq  #15,\reg
2:
    .endm

    move.w  %d0,%d1
    sub.w   %d7,%d1
    addi.w  #159,%d1
    cmpi.w  #320,%d1
    bhi.s   ordinary
    cmpi.b  #6,PHASE(%a5)
    ble.s   ordinary
    move.w  %d7,%d2
    addi.w  #2001,%d2
    cmpi.w  #4000,%d2
    bls.s   consider
ordinary:
    cmp.w   %d7,%d0
    bgt.s   cut
resume:
    jmp     RESUME
cut:
    rts
consider:
    addq.l  #1,counter
    .if MODE<0
    bra.s   ordinary
    .else
    subi.w  #160,%d1
    .if MODE==0
    cmpi.w  #THRESHOLD,%d1
    .else
    move.w  %d0,%d2
    BIN     %d2
    lsl.w   #5,%d2
    move.w  MAT(%a5),%d3
    tst.b   SIDE(%a5)
    beq.s   3f
    neg.w   %d3
3:  sub.w   %d0,%d3
    BIN     %d3
    add.w   %d3,%d3
    add.w   %d3,%d2
    lea     TABLE,%a0
    moveq   #0,%d3
    move.b  PHASE(%a5),%d3
    add.w   %d3,%d3
    add.w   (%a0,%d3.w),%d2
    .if MODE==2
    | The C quiescence fallback does not always write the preceding
    | PlyRec.move. The accumulator describes every real move. A pass
    | shares its parent's record; the last mover is then the current side.
    move.l  -112(%a6),%a1
    moveq   #0,%d3
    move.b  454(%a1),%d3
    btst    #3,%d3
    beq.s   6f
    tst.b   SIDE(%a5)
    bne.s   5f
    bra.s   7f
6:  tst.b   SIDE(%a5)
    beq.s   5f
7:  tst.b   456(%a1)
    beq.s   4f
    addi.w  #14336,%d2
4:  andi.w  #7,%d3
    ror.w   #5,%d3
    add.w   %d3,%d2
5:
    .endif
    cmp.w   (%a0,%d2.w),%d1
    .endif
    bge.s   yes
    cmp.w   %d7,%d0
    ble.w   resume
    move.w  %d7,%d0
    bra.w   resume
yes:
    cmp.w   %d7,%d0
    bgt.w   cut
    move.w  %d7,%d0
    addq.w  #1,%d0
    rts
    .endif
    .balign 4
counter: .long 0
