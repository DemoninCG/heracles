| H112 readout. a0 reads packed parent pairs, a4 writes the child, a1 is
| the boundary of two dense LUT tiles and a3 holds the signed long sum.
| d0-d5 hold a batch. Preserve d6.w = last LUT row (127 * 8) across views.
| d7.w holds a bounded signed subtotal, zero on entry and exit.
| After its final fold d7 is scratch for the two sparse groups.
| Large weights use a3 throughout.
| The same readout is used without an update for an already-clean view.
	.macro NN_UPDATE step, r
	.ifc \step,plus
	add.l (%a2)+,\r
	.else
	sub.l (%a2)+,\r
	.endif
	.ifc \step,subadd
	add.l (%a6)+,\r
	.endif
	.ifc \step,subsub
	sub.l (%a6)+,\r
	.endif
	.ifc \step,miss
	sub.l (%a5)+,\r
	add.l (%a6)+,\r
	.endif
	.endm

| A forward index in [0,1016] passes an unsigned <= test. The previous
| tile uses [-1024,-1] and unsigned >=. This also catches saturation
| when doubling wraps the sign bit. All conditions are fixed at assembly.
	.macro NN_BRANCH forward, backward, target
	.if .Lnn_back
	\backward\().s \target
	.else
	\forward\().s \target
	.endif
	.endm

	.macro NN_HIGH r, off, dl, dh, sum, limit, one, done
	| SWAP tests the low lane as it brings the high one into place.
	| With low inactive the upper index always selects byte 2
	| within a row. Either lone active lane can use the same add.
	swap \r
	NN_BRANCH bpl,bmi,.Lboth\@
	.if \dh
	add.w \r,\r
	.endif
	cmp.w \limit,\r
	NN_BRANCH bls,bcc,\one
	add.w .Lnn_last+2+\off(%a1),\sum
	bra.s \done
.Lboth\@:
	| When both are active, undo the difference in borrow: one
	| byte in the upper lane, or two after doubling its index.
	.if .Lnn_back
	.set .Lnn_adj,1+\dh
	.else
	.set .Lnn_adj,-1-\dh
	.endif
	.if \dh
	add.w \r,\r
	.endif
	cmp.w \limit,\r
	NN_BRANCH bls,bcc,.Lhi_ok\@
	move.w #.Lnn_last+2-.Lnn_adj,\r
.Lhi_ok\@:
	add.w .Lnn_adj+\off(%a1,\r\().w),\sum
	swap \r
	.if \dl
	add.w \r,\r
	.endif
	cmp.w \limit,\r
	.endm

	.macro NN_TEST r, off, dl, dh, mode, sum, limit
	NN_BRANCH bpl,bmi,.Lhi\@
	| Inactive upper word: only the low lane can contribute. When
	| doubling a scale-four index, C reports the *original* sign.
	.if \mode & 1
	.if \dl
	add.w \r,\r
	NN_BRANCH bcs,bcc,.Ldone\@
	.else
	tst.w \r
	NN_BRANCH bmi,bpl,.Ldone\@
	.endif
	.elseif \dl
	.error "unscaled low index needs the sign-first path"
	.endif
	cmp.w \limit,\r
	.if \mode & 2
	| Fall into the indexed add. Emit the other arms behind the next
	| pair's unconditional branch, still in this tile. They return to
	| this pair before any subsequent update, subtotal or LUT advance.
	.if .Lnn_cold + (.Lnn_pair & 1)
	.error "fall-through must start a dense tile"
	.endif
	NN_BRANCH bhi,bcs,.Lbad\@
	.set .Lnn_delayed,1
	.macro NN_DELAYED
.Lhi\@:
	NN_HIGH \r,\off,\dl,\dh,\sum,\limit,.Lone\@,.Ldone\@
	NN_BRANCH bls,bcc,.Lone\@
.Lbad\@:
	.if !(\mode & 1)
	| Compare-first never doubles the low word. An active index that
	| failed the unsigned test is on the saturated side in signed order.
	NN_BRANCH ble,bge,.Ldone\@
	.endif
	add.w .Lnn_last+\off(%a1),\sum
	bra.s .Ldone\@
	.endm
	.else
	NN_BRANCH bls,bcc,.Lone\@
	.if !(\mode & 1)
	NN_BRANCH ble,bge,.Ldone\@
	.endif
.Llo_sat\@:
	add.w .Lnn_last+\off(%a1),\sum
	bra.s .Ldone\@
	.if .Lnn_delayed
	NN_DELAYED
	.purgem NN_DELAYED
	.set .Lnn_delayed,0
	.endif
.Lhi\@:
	NN_HIGH \r,\off,\dl,\dh,\sum,\limit,.Lone\@,.Ldone\@
	NN_BRANCH bhi,bcs,.Llo_sat\@
	.endif
.Lone\@:
	add.w \off(%a1,\r\().w),\sum
.Ldone\@:
	.endm

| A negative low word already borrowed one from the high word,
| selecting byte 2 of its row. Only mixed groups may need to
| simulate this borrow and restore the low word for its own test.
	.macro NN_UPPER r, off, dh, mixed=0
	tst.l \r
	bmi.s 1f
	swap \r
	.if \mixed
	bmi.s 3f
	subq.w #1,\r
3:
	.endif
	.if \dh
	add.w \r,\r
	.endif
	cmp.w %d6,\r
	bls.s 2f
	move.w #1018,\r
2:	add.w \off(%a1,\r\().w),%a3
	.if \mixed
	swap \r
	.endif
1:
	.endm

	.macro NN_LANE step, r, off, dl, dh, mode, store, sum, back
	.if .Lnn_cold
	NN_UPPER \r,\off,\dh
	.else
	.ifc \step,read
	move.l (%a0)+,\r
	.else
	NN_UPDATE \step,\r
	.if \store
	move.l \r,(%a4)+
	.endif
	.endif
	.set .Lnn_back,((.Lnn_pair & 2) == 0)
	.if .Lnn_back
	.set .Lnn_last,-1024
	NN_TEST \r,\off,\dl,\dh,\mode,\sum,\back
	.else
	.set .Lnn_last,1016
	NN_TEST \r,\off,\dl,\dh,\mode,\sum,%d6
	.endif
	.endif
	.set .Lnn_pair,.Lnn_pair+1
	| Leave A1 at tile 21 after the dense prefix. Within each
	| sparse group advance only between its three tiles.
	.if (.Lnn_pair < 44) && ((.Lnn_pair & 3) == 0)
	lea 2048(%a1),%a1
	.endif
	.if .Lnn_cold && ((.Lnn_pair & 1) == 0) && (.Lnn_pair < .Lnn_end)
	lea 1024(%a1),%a1
	.endif
	.endm

	.macro NN_HOT step
	.set .Lnn_cold,0
	.set .Lnn_end,0
	.ifnc \step,read
	.if .Lnn_pair == 42
	move.l (%a0)+,%d0
	move.l (%a0)+,%d1
	.else
	movem.l (%a0)+,%d0-%d5
	.endif
	.endif
	.endm

| Sparse low words, optionally with their upper partners. The
| carry from doubling a scale-four index tests its original sign.
	.macro NN_LOW r, dl, dh, mixed
	.if \mixed
	NN_UPPER %d\r,((\r&1)*4),\dh,1
	.endif
	.if \dl
	add.w %d\r,%d\r
	bcs.s 1f
	.else
	tst.w %d\r
	bmi.s 1f
	.endif
	cmp.w %d6,%d\r
	bls.s 2f
	move.w %d6,%d\r
2:	add.w ((\r&1)*4)(%a1,%d\r\().w),%a3
1:	.if (\r & 1) && (\r < 5)
	lea 1024(%a1),%a1
	.endif
	.endm

	.macro NN_LOW_GROUP offset, mixed
	.set .Lnn_emit,0
#define HOT()
#define L(r,lo,hi,dl,dh,mode)
#define W(r,lo,hi,dl,dh,mode) .if .Lnn_emit ; NN_LOW r,dl,dh,\mixed ; .endif
#define FOLD()
#define COLD(k) .set .Lnn_emit,((k) == (\offset))
#define END_COLD() .set .Lnn_emit,0
#include "../engine/nnue_lanes.h"
#undef HOT
#undef L
#undef W
#undef FOLD
#undef COLD
#undef END_COLD
	.endm

| Share mixed groups across all eight readouts. Like the inline
| paths, consume D0-D5 and advance A1 by two tiles. This also keeps
| the chain's calls to .Ltwo_apply in signed word range.
	.macro NN_MIXED offset
.Lnn_mix\offset:
	NN_LOW_GROUP \offset,1
	rts
	.endm

| Each surviving sign bit excludes an entire half of this group.
| Emit the low-only path first for the short BPL. The upper-only
| path falls into NN_LANE. All three paths advance A1 equally.
	.macro NN_COLD step, offset, store
	.set .Lnn_cold,1
	.set .Lnn_end,.Lnn_pair+6
	movem.l (%a0)+,%d0-%d5
	.ifnc \step,read
	.irp r,%d0,%d1,%d2,%d3,%d4,%d5
	NN_UPDATE \step,\r
	.endr
	.if \store
	movem.l %d0-%d5,\offset(%a4)
	.endif
	.endif
	move.l %d0,%d7
	and.l %d1,%d7
	and.l %d2,%d7
	and.l %d3,%d7
	and.l %d4,%d7
	and.l %d5,%d7
	bpl.s 81f
	tst.w %d7
	bmi.w 82f
	lea 1024+128*(\offset)(%a1),%a1
	NN_LOW_GROUP \offset,0
	bra.w 83f
81:
	.if .Lnn_pair != 44+(\offset)/4
	.error "expected two sparse groups after 44 dense pairs"
	.endif
	lea 1024+128*(\offset)(%a1),%a1
	tst.w %d7
	bmi.s 84f
	bsr.w .Lnn_mix\offset
	bra.w 83f
84:
	.endm

	.macro NN_END_COLD step
83:
	| Only a clean read advances A1 to the next view. All update
	| paths reload it or return after the last sparse group.
	.ifc \step,read
	lea -512*(.Lnn_pair-44)(%a1),%a1
	.elseif .Lnn_pair < 56
	lea -512*(.Lnn_pair-44)(%a1),%a1
	.endif
82:
	.endm

	.macro NN_FOLD
	adda.w %d7,%a3
	.if .Lnn_pair < 44
	moveq #0,%d7
	.endif
	.endm

| Use a spare address register for the negative limit: A6 for a
| single edge, A4 without stores, A5 for two rows. The rare three-row
| path needs all three pointers and uses an immediate instead.
	.macro NN_VIEW step, store=1, back=%a6
	.set .Lnn_pair,0
	.set .Lnn_delayed,0
	.ifnc \back,#-1024
	move.w #-1024,\back
	.endif
#define HOT() NN_HOT \step
#define L(r,lo,hi,dl,dh,mode) NN_LANE \step,%d##r,((r&1)*4),dl,dh,mode,\store,%d7,\back
#define W(r,lo,hi,dl,dh,mode) NN_LANE \step,%d##r,((r&1)*4),dl,dh,mode,\store,%a3,\back
#define FOLD() NN_FOLD
#define COLD(offset) NN_COLD \step,offset,\store
#define END_COLD() NN_END_COLD \step
#include "../engine/nnue_lanes.h"
#undef HOT
#undef L
#undef W
#undef FOLD
#undef COLD
#undef END_COLD
	moveq #0,%d7
	.ifnc \step,read
	.if \store
	lea 48(%a4),%a4
	.endif
	.else
	| Only the two-view read loop needs the next LUT in A1.
	lea 8192(%a1),%a1
	.endif
	.endm
