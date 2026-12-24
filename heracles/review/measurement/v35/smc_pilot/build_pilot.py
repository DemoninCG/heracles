#!/usr/bin/env python3
"""Build and verify Heracles 3.5 Pilot 1: Boot-Time 68000 Codegen + True Root-Time SMC.

Starts from a clean private restore of locked Heracles 3.4 (W112_s2-loop-p1-joined),
applies the Pilot 1 patch cleanly without touching the repository working tree, and
compiles Mac Plus 800 KiB boot disks + host probe via Retro68.

Arms:
  - smc_boot     : Boot-time RAM codegen (7 unrolled MOVEM-7 + Lazy-%a1 K=2 kernels),
                   unified phase<=6 ASM eval_position, Q-search read-only leaf evals,
                   and boot-time SMC (g_tt, g_mask, jsr abs.l links). Zero runtime SMC.
  - smc_full     : smc_boot + True Root-Time SMC (root->castle==0 in make_move,
                   unmake_move, eval_position; g_age in imprint).
  - smc_full-mem : smc_full with -DMEMDIAG to inspect exact FreeMem/MaxBlock on Mac Plus.
"""
import argparse
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile
from pathlib import Path

LAB = Path("/home/corban/heracles/heracles")
HERE = Path(__file__).resolve().parent
OUT = LAB / "build/v35/smc_pilot"

sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(LAB / "soft"))
import disks  # noqa: E402
from v34.package import installed  # noqa: E402

BASE_FLAGS = list(engine34.FLAGS)  # ['-DHERACLES_V33', '-DC3=3', '-DQ_MARGIN=32']


def edit(path: Path, old: str, new: str):
    txt = path.read_text()
    assert txt.count(old) == 1, f"expected 1 occurrence in {path.name}: {old[:80]!r}"
    path.write_text(txt.replace(old, new, 1))


def edit_span(path: Path, start_marker: str, end_marker: str, replacement: str):
    txt = path.read_text()
    i = txt.index(start_marker)
    j = txt.index(end_marker, i) + len(end_marker)
    path.write_text(txt[:i] + replacement + txt[j:])


ASM_UPD_WRAPPERS = r"""	.globl	nnue_upd_quiet_m68k
	.type	nnue_upd_quiet_m68k, @function
nnue_upd_quiet_m68k:
	movem.l	%d2-%d7/%a2-%a3, -(%sp)
	move.l	36(%sp), %a3
	move.l	40(%sp), %a0
	move.l	44(%sp), %a1
	move.l	48(%sp), %a2
	.globl	smc_call_upd_q_1
smc_call_upd_q_1:
	jsr	0x12345678
	movem.l	(%sp)+, %d2-%d7/%a2-%a3
	rts
	.size	nnue_upd_quiet_m68k, .-nnue_upd_quiet_m68k

	.globl	nnue_upd_cap_m68k
	.type	nnue_upd_cap_m68k, @function
nnue_upd_cap_m68k:
	movem.l	%d2-%d7/%a2-%a4, -(%sp)
	move.l	40(%sp), %a3
	move.l	44(%sp), %a0
	move.l	48(%sp), %a1
	move.l	52(%sp), %a2
	move.l	56(%sp), %a4
	.globl	smc_call_upd_c_1
smc_call_upd_c_1:
	jsr	0x12345678
	movem.l	(%sp)+, %d2-%d7/%a2-%a4
	rts
	.size	nnue_upd_cap_m68k, .-nnue_upd_cap_m68k
"""

ASM_EVAL_AND_SYNC = r"""	.globl	nnue_eval_m68k
	.type	nnue_eval_m68k, @function
nnue_eval_m68k:
	movem.l	%d4/%a2-%a3, -(%sp)	| 3 regs = 12 bytes (VMODE_EVAL only uses d0!)
	move.l	16(%sp), %a0		| a0 = acc_us
	move.l	20(%sp), %a2		| a2 = acc_th
	move.l	24(%sp), %a1		| a1 = lut_bkt
	move.l	28(%sp), %a3		| a3 = bias
	move.w	#508, %d4
	.globl	smc_call_eval_1
smc_call_eval_1:
	jsr	0x12345678		| RAM unrolled Lazy-%a1 K=2 (returns a1 = lut + 56*512)
	movea.l	%a2, %a0		| a0 = acc_th
	.globl	smc_call_eval_2
smc_call_eval_2:
	jsr	0x12345678
	move.l	%a3, %d0
	movem.l	(%sp)+, %d4/%a2-%a3
	rts
	.size	nnue_eval_m68k, .-nnue_eval_m68k

| ============================================================================
| Unified eval_position & eval_position_q (covers BOTH phase>6 AND phase<=6
| whenever pwcount[W]+pwcount[B] > 1; only KPK/pawnless take eval_position_eg_c!)
| ============================================================================
	.globl	eval_position_q
	.type	eval_position_q, @function
eval_position_q:
	move.l	4(%sp), %a0
	cmp.b	#6, 446(%a0)
	bgt.s	.evq_tt
	move.b	306(%a0), %d0
	add.b	307(%a0), %d0
	cmp.b	#1, %d0
	bhi.s	.evq_tt
	jmp	eval_position_eg_c
.evq_tt:
	moveq	#0, %d0
	move.w	442(%a0), %d0
	lsl.l	#2, %d0
	lea	g_eval_tt, %a1
	adda.l	%d0, %a1
	move.w	444(%a0), %d1
	or.w	#1, %d1
	cmp.w	(%a1), %d1
	bne.s	.evq_miss
	move.w	2(%a1), %d0
	ext.l	%d0
	rts
.evq_miss:
	movem.l	%d3/%a2-%a4, -(%sp)
	moveq	#-1, %d3		| bit 31 = 1 -> read-only leaf eval!
	move.w	%d1, %d3		| low 16 bits = k16
	bra.s	.ev_miss_join
	.size	eval_position_q, .-eval_position_q

	.globl	eval_position
	.type	eval_position, @function
eval_position:
	move.l	4(%sp), %a0
	cmp.b	#6, 446(%a0)
	bgt.s	.ev_tt
	move.b	306(%a0), %d0
	add.b	307(%a0), %d0
	cmp.b	#1, %d0
	bhi.s	.ev_tt
	jmp	eval_position_eg_c
.ev_tt:
	moveq	#0, %d0
	move.w	442(%a0), %d0
	lsl.l	#2, %d0
	lea	g_eval_tt, %a1
	adda.l	%d0, %a1
	move.w	444(%a0), %d1
	or.w	#1, %d1
	cmp.w	(%a1), %d1
	bne.s	.ev_miss
	move.w	2(%a1), %d0
	ext.l	%d0
	rts
.ev_slow_t:
	bra.w	.ev_sync_slow
.ev_sync_t:
	bra.w	.ev_synced
.ev_miss:
	movem.l	%d3/%a2-%a4, -(%sp)
	moveq	#0, %d3			| bit 31 = 0 -> normal write-back eval
	move.w	%d1, %d3		| low 16 bits = k16
.ev_miss_join:
	move.l	%a0, %a2		| a2 = b
	move.l	%a1, %a4		| a4 = ee

	move.l	450(%a2), %d0		| cur = b->acc
	beq.s	.ev_slow_t
	move.l	%d0, %a3
	tst.w	ACC_DW_OFF(%a3)		| (dirty_w | dirty_b) == 0?
	beq.s	.ev_sync_t
	cmp.w	#0x0101, ACC_DW_OFF(%a3)
	bne.s	.ev_slow_t
	lea	g_nnue_acc, %a0
	cmpa.l	%a0, %a3		| cur > g_nnue_acc?
	bls.s	.ev_slow_t
	tst.w	-14(%a3)		| prev dirty_w | dirty_b == 0?
	bne.s	.ev_slow_t
	.globl	smc_ev_castle
smc_ev_castle:
	tst.b	ACC_RKPC_OFF(%a3)	| SMC-patched to bra.s when root->castle == 0!
	bne.s	.ev_slow_t
	.globl	smc_ev_after_rk_lbl
smc_ev_after_rk_lbl:
	| Single-step fused sync+eval (shared setup for all 4 variants: saves ~400 B & ~60 cyc!)
	movem.l	%d2-%d7/%a5-%a6, -(%sp)		| save d2-d7/a5-a6 (MUST save d3: MOVEM-7 clobbers d3 = ro|k16!)
	move.l	%a4, -(%sp)			| save ee (4 B) -> sp+0=ee, sp+4=a2.. -> total +32 B
	move.l	%a2, -(%sp)			| save b  (4 B) -> sp+0=b, sp+4=ee
	move.l	%a3, -(%sp)			| save cur(4 B) -> sp+0=cur, sp+4=b, sp+8=ee
	move.l	%a3, %a4			| a4 = cur
	moveq	#0, %d0
	move.b	446(%a2), %d0
	bge.s	.evf_p0
	moveq	#0, %d0
.evf_p0:
	cmp.w	#24, %d0
	ble.s	.evf_pok
	moveq	#24, %d0
.evf_pok:
	lea	NNUE_PHASE_BKT, %a0
	move.b	(%a0, %d0.w), %d0
	add.w	%d0, %d0
	lea	g_nnue_b1, %a0
	move.w	(%a0, %d0.w), %d1
	ext.l	%d1
	move.l	%d1, %a3			| a3 = bias (running sum)
	add.w	%d0, %d0
	lea	g_nnue_lut_bkt, %a1
	move.l	(%a1, %d0.w), %a1		| a1 = lut_bkt
	lea	-ACC_SIZE(%a4), %a0		| a0 = prev
	tst.b	436(%a2)
	beq.s	.evf_w
	lea	(NNUE_H2*512)(%a1), %a1
.evf_w:
	move.w	#508, %d4
	lea	edge_direct, %a5
	tst.b	ACC_CAPPC_OFF(%a4)
	bne.w	.evf_cap
	tst.l	%d3				| bit 31 = ro_flag!
	bmi.s	.evf_q_ro

	| 1. Quiet write-back
	move.w	ACC_WXOR_OFF(%a0), ACC_WXOR_OFF(%a4)
	clr.w	ACC_DW_OFF(%a4)
	moveq	#0, %d1
	move.b	ACC_WXOR_OFF(%a4), %d1
	move.w	ACC_MVPC_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	move.w	ACC_MVPR_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a6
	.globl	smc_call_q_wr_1
smc_call_q_wr_1:
	jsr	0x12345678
	move.l	4(%sp), %a2			| b
	tst.b	436(%a2)
	beq.s	.evf_qw_b
	suba.l	#(NNUE_H*512), %a1
.evf_qw_b:
	move.w	#0x0800, %d1
	move.b	(ACC_BXOR_OFF-ACC_B0)(%a4), %d1
	move.w	(ACC_MVPC_OFF-ACC_B0)(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	move.w	(ACC_MVPR_OFF-ACC_B0)(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a6
	.globl	smc_call_q_wr_2
smc_call_q_wr_2:
	jsr	0x12345678
	bra.w	.evf_done

.evf_q_ro:
	| 2. Quiet read-only leaf eval
	moveq	#0, %d1
	move.b	ACC_WXOR_OFF(%a0), %d1
	move.w	ACC_MVPC_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	move.w	ACC_MVPR_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a6
	.globl	smc_call_q_ro_1
smc_call_q_ro_1:
	jsr	0x12345678
	move.l	4(%sp), %a2
	tst.b	436(%a2)
	beq.s	.evf_qr_b
	suba.l	#(NNUE_H*512), %a1
.evf_qr_b:
	move.w	#0x0800, %d1
	move.b	(ACC_BXOR_OFF-ACC_B0)(%a0), %d1
	move.w	ACC_MVPC_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	move.w	ACC_MVPR_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a6
	.globl	smc_call_q_ro_2
smc_call_q_ro_2:
	jsr	0x12345678
	bra.w	.evf_done

.evf_cap:
	tst.l	%d3
	bmi.w	.evf_c_ro

	| 3. Capture write-back
	move.w	ACC_WXOR_OFF(%a0), ACC_WXOR_OFF(%a4)
	clr.w	ACC_DW_OFF(%a4)
	moveq	#0, %d1
	move.b	ACC_WXOR_OFF(%a4), %d1
	move.w	ACC_MVPC_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	move.w	ACC_MVPR_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a6
	move.w	ACC_CAPPC_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a5
	.globl	smc_call_c_wr_1
smc_call_c_wr_1:
	jsr	0x12345678
	move.l	4(%sp), %a2
	tst.b	436(%a2)
	beq.s	.evf_cw_b
	suba.l	#(NNUE_H*512), %a1
.evf_cw_b:
	lea	edge_direct, %a5
	move.w	#0x0800, %d1
	move.b	(ACC_BXOR_OFF-ACC_B0)(%a4), %d1
	move.w	(ACC_MVPC_OFF-ACC_B0)(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	move.w	(ACC_MVPR_OFF-ACC_B0)(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a6
	move.w	(ACC_CAPPC_OFF-ACC_B0)(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a5
	.globl	smc_call_c_wr_2
smc_call_c_wr_2:
	jsr	0x12345678
	bra.w	.evf_done

.evf_c_ro:
	| 4. Capture read-only leaf eval (a4 = w_cap!)
	moveq	#0, %d1
	move.b	ACC_WXOR_OFF(%a0), %d1
	move.w	ACC_MVPC_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	move.w	ACC_MVPR_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a6
	move.w	ACC_CAPPC_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a4
	.globl	smc_call_c_ro_1
smc_call_c_ro_1:
	jsr	0x12345678
	move.l	4(%sp), %a2
	tst.b	436(%a2)
	beq.s	.evf_cr_b
	suba.l	#(NNUE_H*512), %a1
.evf_cr_b:
	move.l	(%sp), %a4			| reload cur from sp+0
	move.w	#0x0800, %d1
	move.b	(ACC_BXOR_OFF-ACC_B0)(%a0), %d1
	move.w	ACC_MVPC_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	move.w	ACC_MVPR_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a6
	move.w	ACC_CAPPC_OFF(%a4), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a4
	.globl	smc_call_c_ro_2
smc_call_c_ro_2:
	jsr	0x12345678

.evf_done:
	move.l	%a3, %d0
	addq.l	#4, %sp				| pop cur
	move.l	(%sp)+, %a2			| restore b
	move.l	(%sp)+, %a4			| restore ee
	movem.l	(%sp)+, %d2-%d7/%a5-%a6
	asr.l	#4, %d0
	tst.b	436(%a2)
	beq.s	.ev_mat_plus
	sub.w	448(%a2), %d0
	bra.s	.ev_chk_eg
.ev_mat_plus:
	add.w	448(%a2), %d0
	bra.s	.ev_chk_eg

.ev_sync_slow:
	move.l	%a2, -(%sp)
	jsr	nnue_sync_slow
	addq.l	#4, %sp
	move.l	%d0, %a3

.ev_synced:
	moveq	#0, %d0
	move.b	446(%a2), %d0
	bge.s	.ev_p0
	moveq	#0, %d0
.ev_p0:
	cmp.w	#24, %d0
	ble.s	.ev_pok
	moveq	#24, %d0
.ev_pok:
	lea	NNUE_PHASE_BKT, %a0
	move.b	(%a0, %d0.w), %d0
	add.w	%d0, %d0
	lea	g_nnue_b1, %a0
	move.w	(%a0, %d0.w), %d1
	ext.l	%d1
	move.l	%d1, -(%sp)
	add.w	%d0, %d0
	lea	g_nnue_lut_bkt, %a0
	move.l	(%a0, %d0.w), -(%sp)
	lea	ACC_B0(%a3), %a1
	tst.b	436(%a2)
	bne.s	.ev_blk_side
	move.l	%a1, -(%sp)
	move.l	%a3, -(%sp)
	bsr.w	nnue_eval_m68k
	lea	16(%sp), %sp
	asr.l	#4, %d0
	add.w	448(%a2), %d0
	bra.s	.ev_chk_eg
.ev_blk_side:
	move.l	%a3, -(%sp)
	move.l	%a1, -(%sp)
	bsr.w	nnue_eval_m68k
	lea	16(%sp), %sp
	asr.l	#4, %d0
	sub.w	448(%a2), %d0

.ev_chk_eg:
	cmp.b	#6, 446(%a2)
	bgt.s	.ev_store
	ext.l	%d0
	move.l	%d0, -(%sp)
	move.l	%a2, -(%sp)
	jsr	eval_scale_eg_m68k
	addq.l	#8, %sp
.ev_store:
	move.w	%d3, (%a4)
	move.w	%d0, 2(%a4)
	ext.l	%d0
	movem.l	(%sp)+, %d3/%a2-%a4
	rts
	.size	eval_position, .-eval_position
"""

ASM_APPLY_BOTH = r"""	.globl	nnue_apply_both_m68k
	.type	nnue_apply_both_m68k, @function
nnue_apply_both_m68k:
	movem.l	%d2-%d7/%a2-%a5, -(%sp)
	move.l	44(%sp), %a0		| prev
	move.l	48(%sp), %a3		| cur
	lea	edge_direct, %a5
	move.w	ACC_WXOR_OFF(%a0), ACC_WXOR_OFF(%a3)
	clr.w	ACC_DW_OFF(%a3)
	tst.b	ACC_CAPPC_OFF(%a3)
	bne.s	.ab_cap
	| Quiet W
	moveq	#0, %d1
	move.b	ACC_WXOR_OFF(%a3), %d1
	move.w	ACC_MVPC_OFF(%a3), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a1
	move.w	ACC_MVPR_OFF(%a3), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	.globl	smc_call_upd_q_2
smc_call_upd_q_2:
	jsr	0x12345678
	| Quiet B
	lea	224(%a3), %a3
	move.w	#0x0800, %d1
	move.b	(ACC_BXOR_OFF-224)(%a3), %d1
	move.w	(ACC_MVPC_OFF-224)(%a3), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a1
	move.w	(ACC_MVPR_OFF-224)(%a3), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	.globl	smc_call_upd_q_3
smc_call_upd_q_3:
	jsr	0x12345678
	movem.l	(%sp)+, %d2-%d7/%a2-%a5
	rts
.ab_cap:
	| Capture W
	moveq	#0, %d1
	move.b	ACC_WXOR_OFF(%a3), %d1
	move.w	ACC_MVPC_OFF(%a3), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a1
	move.w	ACC_MVPR_OFF(%a3), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	move.w	ACC_CAPPC_OFF(%a3), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a4
	.globl	smc_call_upd_c_2
smc_call_upd_c_2:
	jsr	0x12345678
	| Capture B
	lea	224(%a3), %a3
	move.w	#0x0800, %d1
	move.b	(ACC_BXOR_OFF-224)(%a3), %d1
	move.w	(ACC_MVPC_OFF-224)(%a3), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a1
	move.w	(ACC_MVPR_OFF-224)(%a3), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a2
	move.w	(ACC_CAPPC_OFF-224)(%a3), %d0
	eor.w	%d1, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	move.l	(%a5, %d0.w), %a4
	.globl	smc_call_upd_c_3
smc_call_upd_c_3:
	jsr	0x12345678
	movem.l	(%sp)+, %d2-%d7/%a2-%a5
	rts
	.size	nnue_apply_both_m68k, .-nnue_apply_both_m68k

| PC-relative linker: patches all 16 jsr abs.l sites in CODE 2 (0 RELA entries!)
| void smc_link_all(void *const *targets)  [4(%sp) = targets[0..6]]
	.globl	smc_link_all
	.type	smc_link_all, @function
smc_link_all:
	move.l	%a2, -(%sp)
	move.l	8(%sp), %a1			| a1 = targets
	lea	.Llink_base(%pc), %a0
	lea	.Llink_tab(%pc), %a2
	moveq	#15, %d1
.Llink_lp:
	move.w	(%a2)+, %d0			| signed offset from .Llink_base to jsr site
	move.l	%a0, -( %sp )			| temp
	adda.w	%d0, %a0			| a0 = &site (4EB9 xxxx xxxx)
	move.w	(%a2)+, %d0			| target byte offset (0,4,8,12,16,20,24)
	move.l	(%a1, %d0.w), 2(%a0)		| patch 32-bit target address into jsr!
	move.l	(%sp)+, %a0			| restore .Llink_base
	dbra	%d1, .Llink_lp
	move.l	(%sp)+, %a2
	rts
.Llink_base:
.Llink_tab:
	.word	smc_call_eval_1  - .Llink_base,  0
	.word	smc_call_eval_2  - .Llink_base,  0
	.word	smc_call_q_wr_1  - .Llink_base,  4
	.word	smc_call_q_wr_2  - .Llink_base,  4
	.word	smc_call_q_ro_1  - .Llink_base,  8
	.word	smc_call_q_ro_2  - .Llink_base,  8
	.word	smc_call_c_wr_1  - .Llink_base, 12
	.word	smc_call_c_wr_2  - .Llink_base, 12
	.word	smc_call_c_ro_1  - .Llink_base, 16
	.word	smc_call_c_ro_2  - .Llink_base, 16
	.word	smc_call_upd_q_1 - .Llink_base, 20
	.word	smc_call_upd_q_2 - .Llink_base, 20
	.word	smc_call_upd_q_3 - .Llink_base, 20
	.word	smc_call_upd_c_1 - .Llink_base, 24
	.word	smc_call_upd_c_2 - .Llink_base, 24
	.word	smc_call_upd_c_3 - .Llink_base, 24
	.size	smc_link_all, .-smc_link_all
"""

ASM_REFRESH_LOOP = r"""	.globl	nnue_refresh_m68k
	.type	nnue_refresh_m68k, @function
nnue_refresh_m68k:
	movem.l	%d2-%d7/%a2-%a6, -(%sp)
	move.l	48(%sp), %a3
	move.l	52(%sp), %a2
	move.l	56(%sp), %a4
	move.w	62(%sp), %d0
	lsl.w	#2, %d0
	lea	0(%a4, %d0.w), %a5
	lea	224(%a3), %a6
.Lnr_chunk:
	movem.l	(%a2)+, %d0-%d7
	move.l	%a4, %a0
	cmpa.l	%a5, %a0
	beq.s	.Lnr_dn
.Lnr_lp:
	move.l	(%a0), %a1
	add.l	(%a1)+, %d0
	add.l	(%a1)+, %d1
	add.l	(%a1)+, %d2
	add.l	(%a1)+, %d3
	add.l	(%a1)+, %d4
	add.l	(%a1)+, %d5
	add.l	(%a1)+, %d6
	add.l	(%a1)+, %d7
	move.l	%a1, (%a0)+
	cmpa.l	%a5, %a0
	bne.s	.Lnr_lp
.Lnr_dn:
	movem.l	%d0-%d7, (%a3)
	lea	32(%a3), %a3
	cmpa.l	%a6, %a3
	bne.s	.Lnr_chunk
	movem.l	(%sp)+, %d2-%d7/%a2-%a6
	rts
	.size	nnue_refresh_m68k, .-nnue_refresh_m68k
"""

ASM_TT_PROBE_AND_IMPRINT_HEAD = r"""| Boot-SMC patched tt_probe (0 callee-saved regs, baked #g_mask & #g_tt!)
	.text
	.even
	.globl	tt_probe
	.type	tt_probe, @function
tt_probe:
	.globl	smc_ttp_entry
smc_ttp_entry:
	bra.w	.ttp_miss		| Boot-patched to `move.l 4(%sp), %d0` (202F 0004) when g_tt != 0!
	move.w	8(%sp), %d1		| hash_hi (2-byte uint16_t arg!)
	.globl	smc_ttp_mask
smc_ttp_mask:
	and.l	#0x0001FFFF, %d0	| Boot-patched to #g_mask!
	lsl.l	#4, %d0
	.globl	smc_ttp_base
smc_ttp_base:
	add.l	#0x12345678, %d0	| Boot-patched to #g_tt!
	movea.l	%d0, %a0
	cmp.w	(%a0), %d1
	beq.s	.ttp_hit0
.ttp_chk1:
	cmp.w	8(%a0), %d1
	bne.s	.ttp_miss
	tst.b	15(%a0)
	beq.s	.ttp_miss
	move.l	%a0, %d0
	addq.l	#8, %d0
	rts
.ttp_hit0:
	tst.b	7(%a0)
	beq.s	.ttp_chk1
	move.l	%a0, %d0
	rts
.ttp_miss:
	moveq	#0, %d0
	rts
	.size	tt_probe, .-tt_probe

	.globl	imprint
	.type	imprint,@function
imprint:
	.globl	smc_imp_entry
smc_imp_entry:
	bra.w	.Lim_return		| Boot-patched to `move.l 4(%sp), %a1` (226F 0004) when g_tt != 0!
	.globl	smc_imp_base
smc_imp_base:
	move.l	#0x12345678, %d1	| Boot-patched to #g_tt!
	move.l	440(%a1), %d2
	.globl	smc_imp_mask
smc_imp_mask:
	and.l	#0x0001FFFF, %d2	| Boot-patched to #g_mask!
	lsl.l	#4, %d2
	add.l	%d1, %d2
	move.l	%d2, %a0
	move.w	444(%a1), %d0
	move.w	12(%sp), %d1
	.globl	smc_imp_age
smc_imp_age:
	ori.b	#0, %d1			| Root-patched on tt_new_age()!"""


def apply_pilot(src: Path):
    """Apply Pilot 1 (Boot-Codegen + SMC) cleanly to restored 3.4 source tree `src`."""
    shutil.copy(HERE / "jit68k.c", src / "mac/jit68k.c")

    # 1. CMakeLists.txt (compile jit68k.c with -Os so emitter stays compact!)
    edit(src / "mac/CMakeLists.txt",
         "    m68k_hot.S\n    heracles.r\n)",
         "    jit68k.c\n    m68k_hot.S\n    heracles.r\n)\nset_source_files_properties(jit68k.c PROPERTIES COMPILE_FLAGS \"-Os\")")

    # 2. main_mac.c: call jit68k_init() right after init_edges()
    edit(src / "mac/main_mac.c",
         "    extern void init_edges(void);\n    init_edges();",
         "    extern void init_edges(void);\n    extern void jit68k_init(void);\n    init_edges();\n    jit68k_init();")

    # 3. eval.h & eval.c: eval_position_q + eval_scale_eg_m68k
    edit(src / "engine/eval.h",
         "Score eval_position(const Board *b);",
         "Score eval_position(const Board *b);\n#ifdef __m68k__\nScore eval_position_q(const Board *b);\n#else\n#define eval_position_q(b) eval_position(b)\n#endif")
    edit(src / "engine/eval.c",
         "#ifdef __m68k__\nScore eval_position_eg_c(const Board *b)",
         """#ifdef __m68k__
Score eval_scale_eg_m68k(const Board *b, int sc)
{
    int32_t sc_w = (b->side == WHITE) ? (int32_t)sc : -(int32_t)sc;
    sc_w = apply_endgame_scaling(b, sc_w, (int)b->phase);
    return (b->side == WHITE) ? (Score)sc_w : (Score)(-sc_w);
}

Score eval_position_eg_c(const Board *b)""")

    # 4. quiet.h: route Q-search stand-pat misses to read-only eval_position_q(b)
    edit(src / "engine/quiet.h",
         "    return eval_position(b);",
         "    return eval_position_q(b);")

    # 5. tt.c: wrap tt_probe in #ifndef __m68k__, hook smc_patch_age in tt_new_age
    edit(src / "engine/tt.c",
         "    g_age += 4;  /* modulo 64, already shifted into bits 7..2 */",
         "    g_age += 4;  /* modulo 64, already shifted into bits 7..2 */\n    { extern void smc_patch_age(uint8_t); smc_patch_age(g_age); }")
    edit(src / "engine/tt.c",
         "TTEntry *tt_probe(uint32_t hash, uint16_t hash_hi)\n{\n    TTBucket *b;\n    if (!g_tt) return NULL;\n    b = &g_tt[hash & g_mask];\n    if (b->e[0].key16 == hash_hi && TT_FLAG(&b->e[0]) != TT_NONE) return &b->e[0];\n    if (b->e[1].key16 == hash_hi && TT_FLAG(&b->e[1]) != TT_NONE) return &b->e[1];\n    return NULL;\n}",
         "#ifndef __m68k__\nTTEntry *tt_probe(uint32_t hash, uint16_t hash_hi)\n{\n    TTBucket *b;\n    if (!g_tt) return NULL;\n    b = &g_tt[hash & g_mask];\n    if (b->e[0].key16 == hash_hi && TT_FLAG(&b->e[0]) != TT_NONE) return &b->e[0];\n    if (b->e[1].key16 == hash_hi && TT_FLAG(&b->e[1]) != TT_NONE) return &b->e[1];\n    return NULL;\n}\n#endif")

    # 6. search.c: root-time SMC toggle around ID loop (gated by -DSMC_ROOT!)
    edit(src / "engine/search.c",
         "    for (d = 1; d <= max_d; d++) {",
         "#if defined(__m68k__) && defined(SMC_ROOT)\n    { extern void smc_set_nocastle(int); smc_set_nocastle(b->castle == 0); }\n#endif\n    for (d = 1; d <= max_d; d++) {")
    edit(src / "engine/search.c",
         "    b->acc = NULL;",
         "#if defined(__m68k__) && defined(SMC_ROOT)\n    { extern void smc_set_nocastle(int); smc_set_nocastle(0); }\n#endif\n    b->acc = NULL;")

    # 7. m68k_hot.S replacements + SMC labels
    hot = src / "mac/m68k_hot.S"
    edit_span(hot,
              "\t.globl\tnnue_upd_quiet_m68k",
              "\t.size\tnnue_upd_cap_m68k, .-nnue_upd_cap_m68k",
              ASM_UPD_WRAPPERS)
    edit_span(hot,
              "\t.globl\tnnue_eval_m68k",
              "\t.size n1_sync,.-n1_sync",
              ASM_EVAL_AND_SYNC)
    edit_span(hot,
              "\t.globl\tnnue_apply_both_m68k",
              "\t.size\tnnue_apply_both_m68k, .-nnue_apply_both_m68k",
              ASM_APPLY_BOTH)
    # Remove 100%-dead score_quiets_part_m68k (unused when SW_CONTH / partition_ch is active!)
    edit_span(hot,
              "\t.globl\tscore_quiets_part_m68k",
              "\t.size\tscore_quiets_part_m68k, .-score_quiets_part_m68k",
              "| score_quiets_part_m68k omitted (dead under C3/CONTH)")
    # Compact cold nnue_refresh_m68k (-240 B on floppy!)
    edit_span(hot,
              "\t.globl\tnnue_refresh_m68k",
              "\t.size\tnnue_refresh_m68k, .-nnue_refresh_m68k",
              ASM_REFRESH_LOOP)
    # Add SMC labels in unmake_move
    edit(hot,
         "\tbtst\t#3, %d3\n\tbne.w\t.um_castle\n\n.um_cap_chk:\n\tmove.b\t2(%a1), %d4\t\t| u->captured\n\tbeq.s\t.um_done\n\n\tmoveq\t#0, %d0",
         "\t.globl\tsmc_um_castle\nsmc_um_castle:\n\tbtst\t#3, %d3\n\tbne.w\t.um_castle\n\n.um_cap_chk:\n\tmove.b\t2(%a1), %d4\t\t| u->captured\n\tbeq.s\t.um_done\n\t.globl\tsmc_um_cap_body_lbl\nsmc_um_cap_body_lbl:\n\tmoveq\t#0, %d0")
    edit(hot,
         ".um_done:\n\tmovem.l\t(%sp)+, %d2-%d4/%a2/%a4",
         "\t.globl\tsmc_um_done_lbl\nsmc_um_done_lbl:\n.um_done:\n\tmovem.l\t(%sp)+, %d2-%d4/%a2/%a4")
    # Add SMC labels in make_move_fast
    edit(hot,
         "\tbtst\t#11, %d4\n\tbne.w\t.mm_castle",
         "\t.globl\tsmc_mm_castle1\nsmc_mm_castle1:\n\tbtst\t#11, %d4\n\tbne.w\t.mm_castle")
    edit(hot,
         ".mm_post_place:\n\t| Update castling rights if b->castle != 0\n\tmoveq\t#0, %d0",
         ".mm_post_place:\n\t| Update castling rights if b->castle != 0\n\t.globl\tsmc_mm_castle2\nsmc_mm_castle2:\n\tmoveq\t#0, %d0")
    edit(hot,
         ".mm_nocastle_upd:\n\n\tmove.l\t%d6, 440(%a5)",
         "\t.globl\tsmc_mm_nocastle_lbl\nsmc_mm_nocastle_lbl:\n.mm_nocastle_upd:\n\n\tmove.l\t%d6, 440(%a5)")
    # Replace imprint head + prepend tt_probe
    edit(hot,
         "\t.globl\timprint\n\t.type\timprint,@function\nimprint:\n\tmove.l\tg_tt,%d1\n\tbeq.w\t.Lim_return\n\tmove.l\t4(%sp),%a1\n\tmove.l\t440(%a1),%d2\n\tand.l\tg_mask,%d2\n\tlsl.l\t#4,%d2\n\tadd.l\t%d1,%d2\n\tmove.l\t%d2,%a0\n\tmove.w\t444(%a1),%d0\n\tmove.w\t12(%sp),%d1\n\tor.b\tg_age,%d1",
         ASM_TT_PROBE_AND_IMPRINT_HEAD)


def check_smc_offsets(folder: Path):
    """Statically verify every SMC branch offset and opcode in the linked Mac ELF."""
    elf = folder / "heracles/build/cmake/Heracles.code.bin.gdb"
    syms = {}
    for line in sp.check_output(["nm", "-n", str(elf)], text=True).splitlines():
        f = line.split()
        if len(f) == 3:
            syms[f[2]] = int(f[0], 16)
    d1 = syms["smc_mm_nocastle_lbl"] - (syms["smc_mm_castle1"] + 2)
    d2 = syms["smc_mm_nocastle_lbl"] - (syms["smc_mm_castle2"] + 2)
    du_done = syms["smc_um_done_lbl"] - (syms["smc_um_castle"] + 6)
    du_body = syms["smc_um_cap_body_lbl"] - (syms["smc_um_castle"] + 8)
    dev = syms["smc_ev_after_rk_lbl"] - (syms["smc_ev_castle"] + 2)
    print(f"  SMC displacements verified: d1={d1} (w), d2={d2} (s), du_done={du_done} (s), du_body={du_body} (s), dev={dev} (s)")
    assert -32768 <= d1 <= 32767
    assert -128 <= d2 <= 127 and d2 != 0
    assert -128 <= du_done <= 127 and du_done != 0
    assert -128 <= du_body <= 127 and du_body != 0
    assert -128 <= dev <= 127 and dev != 0


SYS6_BASE = Path("/home/corban/chessmaster/eval/runs/anchor_rr_chess/cm2000macii_gate_01dec/sys6/sys6_800k.img")
TRIALS_PROBE = LAB / "trials/probe.c"


def compile_arm(src_heracles: Path, destination: Path, host_flags, mac_flags):
    """Build Heracles Mac 800 KiB boot disk (1-core offline Retro68) + host probe."""
    work_root = destination
    work_root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src_heracles, work_root / "heracles")
    cflags = " ".join(mac_flags)
    cmd = [
        "podman", "run", "--rm", "--pull=never", "--network=none", "--cpus=1",
        "-e", f"HERACLES_CFLAGS={cflags}",
        "-v", f"{work_root}:/work:Z",
        "-v", f"{SYS6_BASE.parent}:/sys6:ro,Z",
        "ghcr.io/autc04/retro68", "bash", "-c",
        f"""set -euo pipefail
mkdir -p /work/heracles/build/cmake
cd /work/heracles/build/cmake
cmake /work/heracles/mac -DCMAKE_TOOLCHAIN_FILE=/Retro68-build/toolchain/m68k-apple-macos/cmake/retro68.toolchain.cmake
make -j1
cp Heracles.bin /work/heracles/build/Heracles.bin
cp /sys6/{SYS6_BASE.name} /work/heracles/build/heracles_boot_800k.dsk
hmount /work/heracles/build/heracles_boot_800k.dsk
hcd 'System Folder'
hcopy -m /work/heracles/build/Heracles.bin :Heracles
hls -la
humount
"""
    ]
    res = sp.run(cmd, text=True, capture_output=True)
    (work_root / "build.log").write_text(res.stdout + "\n" + res.stderr)
    if res.returncode != 0:
        print(res.stdout[-2500:])
        print(res.stderr[-2500:])
        raise RuntimeError(f"Retro68 build failed for {destination.name}")

    # Patch HFS boot block bbHelloName -> 'Heracles' (same as build_mac.sh)
    dsk = work_root / "heracles/build/heracles_boot_800k.dsk"
    bb = bytearray(dsk.read_bytes())
    assert bb[0:2] == b"LK"
    name = b"Heracles"
    bb[0x5A:0x6A] = bytes([len(name)]) + name + b" " * (15 - len(name))
    (work_root / "mac.dsk").write_bytes(bb)
    dsk.write_bytes(bb)

    # Build host probe (exact parity reference!)
    sp.run(["nice", "-n", "19", "gcc", "-std=c99", "-O3", "-DRELEASE_PROBE",
            *host_flags, "-I", str(work_root / "heracles/engine"),
            str(TRIALS_PROBE), "-o", str(work_root / "probe")], check=True)


def hfs_free_bytes(dsk: Path) -> int:
    # Read HFS MDB at offset 1024: drNmFls/drFreeBks at +0x22 (uint16), drAlBlkSiz at +0x14 (uint32)
    b = dsk.read_bytes()
    assert b[1024:1026] == b"BD"
    al_blk_sz = int.from_bytes(b[1024 + 0x14 : 1024 + 0x18], "big")
    free_blks = int.from_bytes(b[1024 + 0x22 : 1024 + 0x24], "big")
    return free_blks * al_blk_sz


def build_arm(arm: str, force: bool = False):
    OUT.mkdir(parents=True, exist_ok=True)
    folder = OUT / arm
    if force and folder.exists():
        shutil.rmtree(folder)

    mac_flags = list(BASE_FLAGS)
    host_flags = list(BASE_FLAGS)
    if arm.startswith("smc_full"):
        mac_flags.append("-DSMC_ROOT")
    if arm.endswith("-mem"):
        mac_flags.append("-DMEMDIAG")

    if not folder.exists():
        with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
            src = engine34.extract(Path(td))
            apply_pilot(src)
            compile_arm(src, folder, host_flags, mac_flags)

    # MacBinary header: resource fork length at bytes 87..90 (big-endian uint32)
    mb = (folder / "heracles/build/Heracles.bin").read_bytes()
    rsrc_bytes = int.from_bytes(mb[87:91], "big")
    free_b = hfs_free_bytes(folder / "mac.dsk")
    print(f"\n=== Built {arm} ===")
    print(f"  Resource fork : {rsrc_bytes:,} B (locked 3.4 = 156,507 B -> delta {rsrc_bytes - 156507:+d} B!)")
    print(f"  Free HFS space: {free_b:,} B ({free_b//512} blocks, locked 3.4 = 512 B / 1 block)")
    check_smc_offsets(folder)
    return folder


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("arms", nargs="*", default=["smc_boot", "smc_full", "smc_full-mem"])
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    for arm in args.arms:
        build_arm(arm, force=args.force)


if __name__ == "__main__":
    main()
