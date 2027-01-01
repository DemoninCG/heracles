| An extra board judgment on .Lnm_cached, MC68000. A5 is Board+192.
| Return directly to the normal correction-history step with H+change.
| The maps contain a byte per 0x88 square per side. Only occupied squares
| are read. Padded edges take off-board writes without any bounds checks.
    .text
    .set    SQ,-128
    .set    NPL,64
    .set    NPC,96
    .set    PWL,98
    .set    PWC,114
    .set    SIDE,244
    .set    PHASE,254
    .set    MAT,256

    move.w  2(%a0),%d0
    move.w  %d0,-(%sp)
    movem.l %d3-%d7/%a2-%a6,-(%sp)
    addq.l  #1,counter
    moveq   #0,%d2
    move.b  PHASE(%a5),%d2
    cmpi.b  #63,%d2
    bls.s   5f
    moveq   #63,%d2
5:
    lea     TABLE,%a4
    move.b  (%a4,%d2.w),%d2
    lea     64(%a4,%d2.w),%a1
    muls.w  2(%a1),%d0
    move.w  MAT(%a5),%d1
    tst.b   SIDE(%a5)
    beq.s   1f
    neg.w   %d1
1:  muls.w  4(%a1),%d1
    add.l   %d1,%d0
    addi.l  #128,%d0
    asr.l   #8,%d0
    move.l  %d0,%a6
    adda.w  (%a1),%a6
    .if     HAS_GRAPH
    bsr.w   board_terms
    .endif
    move.l  %a6,%d0
    addq.l  #8,%d0
    asr.l   #4,%d0
    cmpi.l  #-192,%d0
    bge.s   2f
    move.w  #-192,%d0
2:  cmpi.l  #192,%d0
    ble.s   3f
    move.w  #192,%d0
3:  movem.l (%sp)+,%d3-%d7/%a2-%a6
    add.w   (%sp)+,%d0
    jmp     RESUME
    .balign 4
counter: .long 0

    .if HAS_GRAPH
| Check only the first six cells of an unobstructed ray. An empty seventh
| may get an unused bit. A nonempty seventh must get it. The 0x80 border
| terminates any shorter line at the first off-board step.
    .macro RAY step
    tst.b  \step(%a2)
    bne.s  1f
    tst.b  (2*\step)(%a2)
    bne.s  2f
    tst.b  (3*\step)(%a2)
    bne.s  3f
    tst.b  (4*\step)(%a2)
    bne.s  4f
    tst.b  (5*\step)(%a2)
    bne.s  5f
    tst.b  (6*\step)(%a2)
    bne.s  6f
    or.b   %d1,(7*\step)(%a1)
    bra.s  7f
1:  or.b   %d1,\step(%a1)
    bra.s  7f
2:  or.b   %d1,(2*\step)(%a1)
    bra.s  7f
3:  or.b   %d1,(3*\step)(%a1)
    bra.s  7f
4:  or.b   %d1,(4*\step)(%a1)
    bra.s  7f
5:  or.b   %d1,(5*\step)(%a1)
    bra.s  7f
6:  or.b   %d1,(6*\step)(%a1)
7:
    .endm

    .macro PAWNS off,which,step
    lea    PWL+\off(%a5),%a3
    move.b PWC+\which(%a5),%d3
    subq.w #1,%d3
    bmi.s  2f
    moveq  #1,%d1
1:  move.b (%a3)+,%d0
    lea    (%a0,%d0.w),%a1
    or.b   %d1,(15*\step)(%a1)
    or.b   %d1,(17*\step)(%a1)
    dbra   %d3,1b
2:  moveq  #0,%d3
    .endm

board_terms:
    moveq  #0,%d0
    moveq  #0,%d1
    moveq  #0,%d2
    moveq  #0,%d3
    moveq  #0,%d4
    moveq  #0,%d5
    moveq  #0,%d6
    moveq  #0,%d7
    lea    white+120(%pc),%a0
    lea    black+120(%pc),%a1
    movem.l %d0-%d7,-(%a0)
    movem.l %d0-%d7,-(%a0)
    movem.l %d0-%d7,-(%a0)
    movem.l %d0-%d5,-(%a0)
    movem.l %d0-%d7,-(%a1)
    movem.l %d0-%d7,-(%a1)
    movem.l %d0-%d7,-(%a1)
    movem.l %d0-%d5,-(%a1)

    PAWNS 0,0,1
    lea    NPL(%a5),%a3
    move.b NPC(%a5),%d3
    bsr.w  pieces
    lea    black(%pc),%a0
    moveq  #0,%d3
    PAWNS 8,1,-1
    lea    NPL+16(%a5),%a3
    move.b NPC+1(%a5),%d3
    bsr.w  pieces

| A3 points at 64 defender codes followed by 64 attack codes (x11).
| Record of 4 bytes per nonempty target type and pair of codes:
| risk contribution to a joint index, pad, signed correction.
    lea    TABLE+544,%a3
    lea    128(%a3),%a4
    move.l %a4,%d6
    addi.l #2904,%d6
    tst.b  SIDE(%a5)
    beq.s  1f
    exg    %d6,%a4
1:  lea    white(%pc),%a0
    lea    black(%pc),%a1
    moveq  #0,%d4
    moveq  #0,%d1
    lea    NPL(%a5),%a2
    move.b NPC(%a5),%d3
    bsr.w  assess
    lea    PWL(%a5),%a2
    move.b PWC(%a5),%d3
    bsr.w  assess
    move.w %d4,%d5
    moveq  #0,%d4
    exg    %a0,%a1
    move.l %d6,%a4
    lea    NPL+16(%a5),%a2
    move.b NPC+1(%a5),%d3
    bsr.w  assess
    lea    PWL+8(%a5),%a2
    move.b PWC+1(%a5),%d3
    bsr.w  assess
    add.w  %d5,%d4
    lea    TABLE+112,%a0
    cmpi.b #6,PHASE(%a5)
    ble.s  2f
    lea    200(%a0),%a0
2:  adda.w (%a0,%d4.w),%a6
    rts

assess:
    andi.w #255,%d3
    subq.w #1,%d3
    bmi.s  3f
1:  move.b (%a2)+,%d0
    move.b (%a1,%d0.w),%d1
    moveq  #0,%d2
    move.b 64(%a3,%d1.w),%d2
    move.b (%a0,%d0.w),%d1
    add.b  (%a3,%d1.w),%d2
    beq.s  2f
    add.w  %d2,%d2
    add.w  %d2,%d2
    move.b SQ(%a5,%d0.w),%d1
    add.w  %d1,%d1
    add.w  -32(%a3,%d1.w),%d2
    cmp.b  (%a4,%d2.w),%d4
    bcc.s  4f
    move.b (%a4,%d2.w),%d4
4:  adda.w 2(%a4,%d2.w),%a6
2:  dbra   %d3,1b
3:  rts

piece_bits: .byte 0,1,2,4,8,16,32,0,0,1,2,4,8,16,32,0
pieces:
    move.b (%a3)+,%d0
    lea    (%a0,%d0.w),%a1
    moveq  #32,%d1
    .irp   offset,-17,-16,-15,-1,1,15,16,17
    or.b   %d1,\offset(%a1)
    .endr
    subq.w #2,%d3
    bpl.s  more
    rts
next:
    dbra   %d3,more
    rts
more:
    move.b (%a3)+,%d0
    lea    (%a0,%d0.w),%a1
    move.b SQ(%a5,%d0.w),%d2
    move.b piece_bits(%pc,%d2.w),%d1
    cmpi.b #2,%d1
    bne.s  slide
    .irp   offset,-33,-31,-18,-14,14,18,31,33
    or.b   %d1,\offset(%a1)
    .endr
    bra.s  next
slide:
    lea    SQ(%a5,%d0.w),%a2
    cmpi.b #8,%d1
    beq.w  orthogonal
    RAY    17
    RAY    -17
    RAY    15
    RAY    -15
    cmpi.b #4,%d1
    beq.w  next
orthogonal:
    RAY    16
    RAY    -16
    RAY    1
    RAY    -1
    bra.w  next

    .balign 4
    .space 36
white: .space 120+36
    .space 36
black: .space 120+36
    .endif
