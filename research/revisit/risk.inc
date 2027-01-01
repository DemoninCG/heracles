| Only the largest exposed amount per side matters. Skip kings, skip
| unthreatened pieces, and once a non-pawn loses at least one unit it
| is impossible for a pawn to raise the maximum. A4 chooses the side.
    lea     white(%pc),%a0
    lea     black(%pc),%a1
    lea     TABLE+512,%a4
    move.l  %a4,%d6
    addi.l  #1024,%d6
    tst.b   SIDE(%a5)
    beq.s   1f
    exg     %d6,%a4
1:  moveq   #0,%d4
    lea     NPL+1(%a5),%a2
    move.b  NPC(%a5),%d3
    bsr.w   risk_piece
    tst.b   %d4
    bne.s   2f
    lea     PWL(%a5),%a2
    move.b  PWC(%a5),%d3
    bsr.w   risk_pawn
2:  move.w  %d4,%d5
    moveq   #0,%d4
    exg     %a0,%a1
    move.l  %d6,%a4
    lea     NPL+17(%a5),%a2
    move.b  NPC+1(%a5),%d3
    bsr.w   risk_piece
    tst.b   %d4
    bne.s   3f
    lea     PWL+8(%a5),%a2
    move.b  PWC+1(%a5),%d3
    bsr.w   risk_pawn
3:  add.w   %d5,%d4
    lea     TABLE+112,%a0
    cmpi.b  #6,PHASE(%a5)
    ble.s   4f
    lea     200(%a0),%a0
4:  adda.w  (%a0,%d4.w),%a6
    rts

risk_piece:
    andi.w  #255,%d3
    subq.w  #2,%d3
    bmi.s   4f
1:  move.b  (%a2)+,%d0
    moveq   #0,%d1
    move.b  (%a1,%d0.w),%d1
    beq.s   3f
    tst.b   (%a0,%d0.w)
    bne.s   2f
    moveq   #0,%d1
2:  moveq   #0,%d2
    move.b  SQ(%a5,%d0.w),%d2
    lsl.w   #6,%d2
    add.w   %d2,%d1
    move.b  (%a4,%d1.w),%d1
    cmp.b   %d1,%d4
    bcc.s   3f
    move.b  %d1,%d4
3:  dbra    %d3,1b
4:  rts
risk_pawn:
    andi.w  #255,%d3
    subq.w  #1,%d3
    bmi.s   3f
1:  move.b  (%a2)+,%d0
    tst.b   (%a1,%d0.w)
    beq.s   2f
    tst.b   (%a0,%d0.w)
    bne.s   2f
    move.b  64(%a4),%d4
    rts
2:  dbra    %d3,1b
3:  rts

