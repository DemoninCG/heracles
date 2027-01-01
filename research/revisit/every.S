| Five store sites use the four entries below. A0 points to the score
| on a fast store; the two slower forms still have to write the tag.
    .text
    bra.w one
    bra.w chain
    bra.w fast
    bra.w cstore
one:
    add.w %d1,%d0
    bra.s put
chain:
    move.w %d1,(%a0)+
    bra.s put
fast:
    asr.l #4,%d0
    add.w %d3,%d0
put:
    move.l %a0,-(%sp)
    bsr.w apply
    move.l (%sp)+,%a0
    move.w %d0,(%a0)
    rts
cstore:
    move.w %d1,(%a1)+
    move.l %a5,-(%sp)
    lea 192(%a0),%a5
    move.l %a1,%a0
    bsr.s put
    move.l (%sp)+,%a5
    rts
apply:
