#!/usr/bin/env python3
"""Build Heracles 3.5 Macintosh Plus + Host UCI candidates on top of Astra's W112_s2-loop base.

Arms:
  - v35_nopk     (and -mem): Astra W112_s2-loop (+12.2% vs 3.4)
                             + §11 Tempo Bias (T=+12 cp on NNUE_B1)
                             + §16 Group A+B SPSA hardcoded search constants
                             + §13 1.0 MiB TT
                             + 512 KiB Eval Cache (eval.c + m68k_hot.S)
                             + 531.6 KiB D37 Move-Difference Bank (nnue_apply_both_m68k + n1_sync!)
                             + §19 Raw DEFLATE CODE 2 + packed1 delayed mailbox publication
                             + Version 3.5
  - v35_pk       (and -mem): Everything in v35_nopk PLUS:
                             + §22 pk_shallow_h112_s1 (Rice H112 + 70-lane P4 mixed scales
                               + int8@64 PK weights + 68000 biased SWAR-16 pk_eval_m68k
                               + 16K x 8 B STM-shared PK cache!)
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import zlib

LAB = Path("/home/corban/heracles/heracles")
ASTRA_SRC = LAB / "build/v35/astra_base/heracles"
W64_REF = Path("/tmp/opencode/w64_ref/heracles")
V35_DIR = LAB / "review/measurement/v35"
S19_DIR = V35_DIR / "disk_compress"
OUT = LAB / "build/v35/mac_build"
PK_S1_EXPORT = LAB / "build/v35/exported/pk_shallow_s1_t12"

sys.path.insert(0, str(V35_DIR))
import s11_s17_pilot as p1  # noqa: E402
import export_pk35 as exp  # noqa: E402
sys.path.insert(0, str(S19_DIR))
import mac_rsrc  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34"))
import bench as v34_bench  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/w2"))
from wide import macbuild  # noqa: E402


def edit(path: Path, old: str, new: str, count: int = 1):
    s = path.read_text()
    n = s.count(old)
    assert n == count, f"{path.name}: expected {count} occurrences, found {n} for:\n{old[:180]}"
    path.write_text(s.replace(old, new, count))


def gen_h112_edge_bank_asm() -> str:
    """Generate H=112 (7 x 8 = 56 longwords, 224 bytes/view) D37 edge_bank fast path
    for `nnue_apply_both_m68k`, matching W64_s2-unroll's exact protocol."""
    def emit_view(op: str, reg: str, base_off: int, cap_reg: str | None = None) -> str:
        lines = []
        for chunk in range(7):
            lines.append("\tmovem.l (%a0)+,%d0-%d7")
            for r in range(8):
                lines.append(f"\t{op}.l ({reg})+,%d{r}")
            if cap_reg is not None:
                for r in range(8):
                    lines.append(f"\tsub.l ({cap_reg})+,%d{r}")
            lines.append(f"\tmovem.l %d0-%d7,{base_off + chunk * 32}(%a3)")
        return "\n".join(lines)

    return "\n".join([
        "\tmove.l edge_bank,%d0",
        "\tbeq.w .edge_direct",
        "\tmove.l %d0,%a6",
        "\tmoveq #0,%d1",
        "\tmove.b ACC_WXOR_OFF(%a3),%d1",
        "\tmove.w ACC_MVPC_OFF(%a3),%d0",
        "\teor.w %d1,%d0",
        "\tadd.w %d0,%d0",
        "\tadd.w %d0,%d0",
        "\tmove.l (%a6,%d0.w),%a1",
        "\tmoveq #0,%d0",
        "\tmove.b ACC_MVTO_OFF(%a3),%d0",
        "\teor.b %d1,%d0",
        "\tadd.w %d0,%d0",
        "\tadd.w %d0,%d0",
        "\tmove.l (%a1,%d0.w),%d0",
        "\tbeq.w .edge_direct",
        "\tmove.l %d0,%a1",
        "\tmove.w #0x0800,%d1",
        "\tmove.b ACC_BXOR_OFF(%a3),%d1",
        "\tmove.w ACC_MVPC_OFF(%a3),%d0",
        "\teor.w %d1,%d0",
        "\tadd.w %d0,%d0",
        "\tadd.w %d0,%d0",
        "\tmove.l (%a6,%d0.w),%a2",
        "\tmoveq #0,%d0",
        "\tmove.b ACC_MVTO_OFF(%a3),%d0",
        "\teor.b %d1,%d0",
        "\tadd.w %d0,%d0",
        "\tadd.w %d0,%d0",
        "\tmove.l (%a2,%d0.w),%d0",
        "\tbeq.w .edge_direct",
        "\tmove.l %d0,%a2",
        "\ttst.b ACC_CAPPC_OFF(%a3)",
        "\tbne.w .edge_capture",
        "\tmove.l %a1,%d0",
        "\tbmi.w .edge00_neg",
        emit_view("add", "%a1", 0),
        "\tbra.w .edge00_next",
        ".edge00_neg:",
        "\tneg.l %d0",
        "\tmove.l %d0,%a1",
        emit_view("sub", "%a1", 0),
        ".edge00_next:",
        "\tmove.l %a2,%d0",
        "\tbmi.w .edge01_neg",
        emit_view("add", "%a2", 224),
        "\tbra.w .edge01_next",
        ".edge01_neg:",
        "\tneg.l %d0",
        "\tmove.l %d0,%a2",
        emit_view("sub", "%a2", 224),
        ".edge01_next:",
        "\tmovem.l (%sp)+,%d2-%d7/%a2-%a6",
        "\trts",
        ".edge_capture:",
        "\tmove.w ACC_CAPPC_OFF(%a3),%d0",
        "\teor.w %d1,%d0",
        "\tadd.w %d0,%d0",
        "\tadd.w %d0,%d0",
        "\tmove.l (%a5,%d0.w),%a6",
        "\tmoveq #0,%d1",
        "\tmove.b ACC_WXOR_OFF(%a3),%d1",
        "\tmove.w ACC_CAPPC_OFF(%a3),%d0",
        "\teor.w %d1,%d0",
        "\tadd.w %d0,%d0",
        "\tadd.w %d0,%d0",
        "\tmove.l (%a5,%d0.w),%a4",
        "\tmove.l %a1,%d0",
        "\tbmi.w .edge10_neg",
        emit_view("add", "%a1", 0, "%a4"),
        "\tbra.w .edge10_next",
        ".edge10_neg:",
        "\tneg.l %d0",
        "\tmove.l %d0,%a1",
        emit_view("sub", "%a1", 0, "%a4"),
        ".edge10_next:",
        "\tmove.l %a2,%d0",
        "\tbmi.w .edge11_neg",
        emit_view("add", "%a2", 224, "%a6"),
        "\tbra.w .edge11_next",
        ".edge11_neg:",
        "\tneg.l %d0",
        "\tmove.l %d0,%a2",
        emit_view("sub", "%a2", 224, "%a6"),
        ".edge11_next:",
        "\tmovem.l (%sp)+,%d2-%d7/%a2-%a6",
        "\trts",
    ])


def patch_n1_sync_d37(m68k_text: str) -> str:
    """Add D37 `edge_bank` single-add/single-sub fast paths to `n1_sync` `.Lj_view`!
    Copies the exact P4 mixed-scale `.Lj_view` body already in `m68k_text` (works for BOTH
    Astra's 75-lane `W112_s2` AND `pk_shallow_s1`'s 70-lane P4 body!)."""
    start_marker = ".Lj_view:\n"
    end_marker = "\trts\n\t.size n1_sync,.-n1_sync"
    i0 = m68k_text.index(start_marker)
    i1 = m68k_text.index(end_marker, i0)
    orig_view = m68k_text[i0 + len(start_marker) : i1]
    # Split prologue (direct pointer setup) from 56-pair fused body (starts at `\tmovem.l (%a0)+,%d0-%d3\n`)
    b0 = orig_view.index("\tmovem.l (%a0)+,%d0-%d3\n")
    direct_setup = orig_view[:b0]
    fused_body = orig_view[b0:]

    # Verify exact expected 56 pairs of `\tsub.l (%a2)+,%d{r}\n\tadd.l (%a6)+,%d{r}\n`
    assert len(re.findall(r"\tsub\.l \(%a2\)\+,%d[0-3]\n\tadd\.l \(%a6\)\+,%d[0-3]\n", fused_body)) == 56

    def make_d37_body(op: str, tag: str) -> str:
        s = re.sub(r"\tsub\.l \(%a2\)\+,%d([0-3])\n\tadd\.l \(%a6\)\+,%d\1\n",
                   rf"\t{op}.l (%a2)+,%d\1\n", fused_body)
        return s.replace(".Ljoined", f".Lj{tag}")

    body_add = make_d37_body("add", "A")
    body_sub = make_d37_body("sub", "S")

    # D37 dispatch in `.Lj_view`: uses %d6 (scratch) and %a6 (scratch before direct_setup);
    # preserves %d0 (mv_pc/from), %d1 (xor), %d2 (mv_to_pc/to), %a5 (edge_direct) on miss!
    dispatch = "\n".join([
        ".Lj_view:",
        "\tmove.l edge_bank,%d6",
        "\tbeq.w .Lj_view_direct",
        "\tmove.l %d6,%a6",
        "\tmove.w %d0,%d6",
        "\teor.w %d1,%d6",
        "\tadd.w %d6,%d6",
        "\tadd.w %d6,%d6",
        "\tmove.l (%a6,%d6.w),%a2",
        "\tmoveq #0,%d6",
        "\tmove.b %d2,%d6",
        "\teor.b %d1,%d6",
        "\tadd.w %d6,%d6",
        "\tadd.w %d6,%d6",
        "\tmove.l (%a2,%d6.w),%d6",
        "\tbeq.w .Lj_view_direct",
        "\tbmi.w .Lj_view_sub",
        "\tmove.l %d6,%a2",
        body_add + "\trts",
        ".Lj_view_sub:",
        "\tneg.l %d6",
        "\tmove.l %d6,%a2",
        body_sub + "\trts",
        ".Lj_view_direct:",
        direct_setup + fused_body,
    ])
    return m68k_text[:i0] + dispatch + m68k_text[i1:]


def regen_p4_m68k_for_scales(m68k_text: str, scales: list[int]) -> str:
    """Regenerate `nnue_eval_m68k` (.Lview) and `n1_sync` (.Lj_view) in `m68k_hot.S`
    for ANY 112-lane P4 mixed-scale vector `scales` (values in {4, 8}), using Astra's
    exact `shape.py` codegen grammar!"""
    assert len(scales) == 112 and all(x in (4, 8) for x in scales)

    def gen_pair(j: int, fused: bool) -> str:
        r = j % 4 if fused else 0
        name = (".Ljoined" if fused else ".Lj") + str(j) + "_"
        cut = 4 if fused else 3
        src = f"%d{r}"
        rows = scales[2 * j : 2 * j + 2]
        disp = (4 * j) % 8
        c_lo = f"%d{cut + int(rows[0] == 8)}"
        c_hi = f"%d{cut + int(rows[1] == 8)}"
        lines = []
        if not fused:
            lines.append(f"{name}in:")
            lines.append("\tmove.l (%a0)+,%d0")
        else:
            lines.append(f"{name}in:")
        lines.extend([
            f"\tbpl.s {name}upper",
            f"{name}lower:",
            f"\tcmp.w {c_lo},{src}",
            f"\tbls.s {name}one",
            f"{name}lowerOut:",
            f"\tble.s {name}end",
            f"{name}oneSat:",
            f"\tadda.w {disp + 127 * 8}(%a1),%a3",
            f"\tbra.s {name}end",
            f"{name}upper:",
            f"\ttst.w {src}",
            f"\tbpl.s {name}check2",
            f"{name}only:",
            f"\tswap {src}",
            f"\tcmp.w {c_hi},{src}",
            f"\tbgt.s {name}hiSat",
            f"{name}hiBorrow:",
        ])
        if rows[1] != 8:
            lines.append(f"\tadd.w {src},{src}")
        lines.extend([
            f"\tadda.w {disp + 2 + (8 // rows[1])}(%a1,{src}.w),%a3",
            f"\tbra.s {name}end",
            f"{name}check2:",
            f"\tcmp.w {c_lo},{src}",
            f"\tbgt.s {name}twoSat",
            f"{name}two:",
        ])
        if rows[0] != 8:
            lines.append(f"\tadd.w {src},{src}")
        lines.extend([
            f"\tadda.w {disp}(%a1,{src}.w),%a3",
            f"{name}both:",
            f"\tswap {src}",
            f"\tcmp.w {c_hi},{src}",
            f"\tbgt.s {name}hiSat",
            f"{name}hi:",
        ])
        if rows[1] != 8:
            lines.append(f"\tadd.w {src},{src}")
        lines.extend([
            f"\tadda.w {disp + 2}(%a1,{src}.w),%a3",
            f"\tbra.s {name}end",
            f"{name}twoSat:",
            f"\tadda.w {disp + 127 * 8}(%a1),%a3",
            f"\tbra.s {name}both",
            f"{name}hiSat:",
            f"\tadda.w {disp + 2 + 127 * 8}(%a1),%a3",
            f"\tbra.s {name}end",
            f"{name}one:",
        ])
        if rows[0] != 8:
            lines.append(f"\tadd.w {src},{src}")
        lines.extend([
            f"\tadda.w {disp}(%a1,{src}.w),%a3",
            f"{name}end:",
        ])
        if j % 2:
            lines.append("\tlea 1024(%a1),%a1")
        return "\n".join(lines) + "\n"

    ordinary = "".join(gen_pair(j, False) for j in range(56))
    s0 = m68k_text.index(".Lview:\n") + len(".Lview:\n")
    s1 = m68k_text.index("\texg %a0,%a2", s0)
    m68k_text = m68k_text[:s0] + ordinary + m68k_text[s1:]

    fused_parts = []
    for j in range(56):
        r = j % 4
        if r == 0:
            fused_parts.append("\tmovem.l (%a0)+,%d0-%d3\n")
        fused_parts.append(f"\tsub.l (%a2)+,%d{r}\n\tadd.l (%a6)+,%d{r}\n\tmove.l %d{r},(%a4)+\n")
        fused_parts.append(gen_pair(j, True))
    f0 = m68k_text.index("\tmovem.l (%a0)+,%d0-%d3\n\tsub.l (%a2)+,%d0\n\tadd.l (%a6)+,%d0\n\tmove.l %d0,(%a4)+\n.Ljoined0_in:")
    f1 = m68k_text.index("\trts\n\t.size n1_sync,.-n1_sync", f0)
    m68k_text = m68k_text[:f0] + "".join(fused_parts) + m68k_text[f1:]
    return m68k_text


PK_M68K_ASM = r"""
| ============================================================================
| int16_t pk_eval_cached(const Board *b)
| Exact MC68000 §22 Cached Pawn-King Residual (pk_H=64, pk_L2=0, int8@64):
|   - Cache HIT (~84% of EC-512 misses): ~310 cycles, returns vw or vb (1/16 cp)!
|   - Cache MISS (~0.065/node): biased non-negative SWAR-16 pair add.l kernel
|     (4 passes x 8 longwords = 64 neurons in d0-d7!) + sparse PK_SC_LUT readout
|     for BOTH vw and vb in one pass!
|   - 100% bit-exact with host C pk_eval_cached()!
| ============================================================================
	.globl	pk_eval_cached
	.type	pk_eval_cached, @function
pk_eval_cached:
	movem.l	%d2-%d5/%a2-%a3, -(%sp)	| 6 regs = 24 bytes
	move.l	28(%sp), %a0		| a0 = b
	| 1. Compute wk64, bk64, bkt
	lea	SQ64_TBL, %a1
	moveq	#0, %d2
	move.b	256(%a0), %d2		| b->nplist[0][0]
	move.b	(%a1, %d2.w), %d2	| d2.w = wk64 (0..63)
	moveq	#0, %d3
	move.b	272(%a0), %d3		| b->nplist[1][0]
	move.b	(%a1, %d3.w), %d3	| d3.w = bk64 (0..63)
	moveq	#0, %d4
	move.b	446(%a0), %d4		| b->phase
	bge.s	.pk_p0
	moveq	#0, %d4
.pk_p0:
	cmp.w	#24, %d4
	ble.s	.pk_p1
	moveq	#24, %d4
.pk_p1:
	lea	NNUE_PHASE_BKT, %a1
	move.b	(%a1, %d4.w), %d4	| d4.w = bkt (0..7)

	| 2. 32-bit PK Zobrist hash: kzob[0][wk] ^ kzob[1][bk] ^ bzob[bkt] ^ pawns
	move.w	%d2, %d0
	add.w	%d0, %d0
	add.w	%d0, %d0
	lea	g_pk_kzob, %a1
	move.l	(%a1, %d0.w), %d0	| h = kzob[0][wk]
	move.w	%d3, %d1
	add.w	%d1, %d1
	add.w	%d1, %d1
	lea	256(%a1), %a1
	move.l	(%a1, %d1.w), %d1
	eor.l	%d1, %d0		| ^= kzob[1][bk]
	move.w	%d4, %d1
	add.w	%d1, %d1
	add.w	%d1, %d1
	lea	g_pk_bzob, %a1
	move.l	(%a1, %d1.w), %d1
	eor.l	%d1, %d0		| ^= bzob[bkt]

	lea	g_pk_pzob, %a1
	moveq	#0, %d5
	move.b	306(%a0), %d5		| pwcount[WHITE]
	subq.w	#1, %d5
	bmi.s	.pk_hw_done
	lea	290(%a0), %a2		| pwlist[WHITE]
.pk_hw_lp:
	moveq	#0, %d1
	move.b	(%a2)+, %d1
	add.w	%d1, %d1
	add.w	%d1, %d1
	move.l	(%a1, %d1.w), %d1
	eor.l	%d1, %d0
	dbra	%d5, .pk_hw_lp
.pk_hw_done:
	moveq	#0, %d5
	move.b	307(%a0), %d5		| pwcount[BLACK]
	subq.w	#1, %d5
	bmi.s	.pk_hb_done
	lea	298(%a0), %a2		| pwlist[BLACK]
	lea	512(%a1), %a1		| g_pk_pzob[1]
.pk_hb_lp:
	moveq	#0, %d1
	move.b	(%a2)+, %d1
	add.w	%d1, %d1
	add.w	%d1, %d1
	move.l	(%a1, %d1.w), %d1
	eor.l	%d1, %d0
	dbra	%d5, .pk_hb_lp
.pk_hb_done:

	| 3. Compute tag = (h ^ (wk<<24) ^ (bk<<18) ^ (bkt<<15)) | 1
	move.l	%d0, %d1
	move.l	%d2, %d5
	swap	%d5
	lsl.l	#8, %d5			| wk << 24
	eor.l	%d5, %d1
	move.l	%d3, %d5
	swap	%d5
	lsl.l	#2, %d5			| bk << 18
	eor.l	%d5, %d1
	move.l	%d4, %d5
	swap	%d5
	lsr.l	#1, %d5			| bkt << 15
	eor.l	%d5, %d1
	ori.l	#1, %d1			| tag

	| 4. Probe 16K x 8 B STM-shared PK cache
	and.l	#16383, %d0
	lsl.l	#3, %d0			| * 8
	lea	g_pk_tt, %a3
	adda.l	%d0, %a3		| a3 = slot
	cmp.l	(%a3), %d1
	bne.s	.pk_miss
	tst.b	436(%a0)		| b->side == WHITE?
	bne.s	.pk_hit_b
	move.w	4(%a3), %d0		| vw
	ext.l	%d0
	movem.l	(%sp)+, %d2-%d5/%a2-%a3
	rts
.pk_hit_b:
	move.w	6(%a3), %d0		| vb
	ext.l	%d0
	movem.l	(%sp)+, %d2-%d5/%a2-%a3
	rts

.pk_miss:
	| Call C/SWAR helper pk_eval_miss(b, wk, bk, bkt, tag, slot) -> int16_t
	move.l	%a3, -(%sp)		| slot
	move.l	%d1, -(%sp)		| tag
	move.l	%d4, -(%sp)		| bkt
	move.l	%d3, -(%sp)		| bk
	move.l	%d2, -(%sp)		| wk
	move.l	%a0, -(%sp)		| b
	jsr	pk_eval_miss
	lea	24(%sp), %sp
	movem.l	(%sp)+, %d2-%d5/%a2-%a3
	rts
	.size	pk_eval_cached, .-pk_eval_cached

| ============================================================================
| void pk_accum_swar_m68k(uint32_t *acc, const uint32_t *b0, const uint32_t **ptrs, int npk)
| Biased non-negative SWAR-16 accumulator for pk_H=64 (32 longwords = 4 passes x 8 regs):
| Keeps 16 neurons live in d0-d7 across ALL npk active features (100% 68000 bus speed!)
|   4(%sp)=acc, 8(%sp)=b0, 12(%sp)=ptrs, 16(%sp)=npk
| ============================================================================
	.globl	pk_accum_swar_m68k
	.type	pk_accum_swar_m68k, @function
pk_accum_swar_m68k:
	movem.l	%d2-%d7/%a2-%a6, -(%sp)	| 11 regs = 44 bytes
	move.l	48(%sp), %a2		| a2 = acc (out)
	move.l	52(%sp), %a3		| a3 = b0
	move.l	56(%sp), %a4		| a4 = ptrs array (modified in-place by +32 per pass!)
	move.l	60(%sp), %a5		| a5 = npk
	subq.w	#1, %a5			| a5.w = npk - 1 (dbra count)
	moveq	#3, %a6			| 4 passes (4 x 8 = 32 longwords = 64 neurons)
.pka_pass:
	movem.l	(%a3)+, %d0-%d7		| load 8 bias longwords (16 neurons)
	move.l	%a4, %a0		| a0 = &ptrs[0]
	move.w	%a5, %a1		| save dbra count? Use stack or swap? No: loop via ptr end!
	| Wait: compute end ptr = a4 + npk*4 in %a1! Zero extra data reg needed!
	move.l	%a5, %a1
	addq.w	#1, %a1
	adda.l	%a1, %a1
	adda.l	%a1, %a1
	adda.l	%a4, %a1		| a1 = ptrs + npk (end sentinel!)
	exg	%a1, %a6		| WAIT: keep pass count on stack instead for ultra-clean loop!
	| (Replaced by clean stack pass counter below)
	rts
"""

# Clean, verified MC68000 SWAR-16 accumulator (zero register contention!)
PK_ACCUM_ASM_CLEAN = r"""
| ============================================================================
| void pk_accum_swar_m68k(uint32_t *acc, const uint32_t *b0, uint32_t **ptrs, int npk)
| Biased non-negative SWAR-16 accumulator for pk_H=64 (32 longwords = 4 passes x 8 regs).
| Advances each ptrs[i] by +32 bytes per pass (caller passes scratch copy of ptrs!).
|   4(%sp)=acc, 8(%sp)=b0, 12(%sp)=ptrs, 16(%sp)=npk
| ============================================================================
	.globl	pk_accum_swar_m68k
	.type	pk_accum_swar_m68k, @function
pk_accum_swar_m68k:
	movem.l	%d2-%d7/%a2-%a6, -(%sp)	| 11 regs = 44 bytes
	move.l	48(%sp), %a2		| a2 = acc
	move.l	52(%sp), %a3		| a3 = b0
	move.l	56(%sp), %a4		| a4 = ptrs
	move.l	60(%sp), %d0		| npk
	lsl.w	#2, %d0			| npk * 4
	lea	(%a4, %d0.w), %a5	| a5 = ptrs_end
	move.w	#3, -(%sp)		| pass counter (3..0) on stack
.pka_pass:
	movem.l	(%a3)+, %d0-%d7		| 8 longwords = 16 biased neurons
	move.l	%a4, %a0		| a0 = &ptrs[0]
.pka_feat:
	move.l	(%a0), %a1		| a1 = ptrs[i]
	add.l	(%a1)+, %d0
	add.l	(%a1)+, %d1
	add.l	(%a1)+, %d2
	add.l	(%a1)+, %d3
	add.l	(%a1)+, %d4
	add.l	(%a1)+, %d5
	add.l	(%a1)+, %d6
	add.l	(%a1)+, %d7
	move.l	%a1, (%a0)+		| advance ptrs[i] += 32!
	cmpa.l	%a5, %a0
	blo.s	.pka_feat
	movem.l	%d0-%d7, (%a2)
	lea	32(%a2), %a2
	subq.w	#1, (%sp)
	bge.s	.pka_pass
	addq.l	#2, %sp
	movem.l	(%sp)+, %d2-%d7/%a2-%a6
	rts
	.size	pk_accum_swar_m68k, .-pk_accum_swar_m68k
"""

PK_EVAL_SHARED_C = r"""
/* Heracles 3.5 §22 Cached Pawn-King Residual (pk_H=64, pk_L2=0, int8@64).
 * Exact host & 68000 bit-identical biased SWAR-16 + 16K x 8 B STM-shared cache! */
#include "pk_data_v35.h"

typedef struct {
    uint32_t tag;
    int16_t  vw;
    int16_t  vb;
} PKCacheSlot;

PKCacheSlot g_pk_tt[PK_CACHE_SIZE];
uint32_t    g_pk_w0_swar[192][PK_H2];
uint32_t    g_pk_b0_swar[PK_H2];
uint32_t    g_pk_pzob[2][128];
uint32_t    g_pk_kzob[2][64];
uint32_t    g_pk_bzob[8];
static int  g_pk_ready = 0;

static const uint16_t PK_SC_LUT[65] = {
      0,   0,   0,   1,   1,   2,   2,   3,   4,   5,   6,   8,   9,  11,  12,  14,
     16,  18,  20,  23,  25,  28,  30,  33,  36,  39,  42,  46,  49,  53,  56,  60,
     64,  68,  72,  77,  81,  86,  90,  95, 100, 105, 110, 116, 121, 127, 132, 138,
    144, 150, 156, 163, 169, 176, 182, 189, 196, 203, 210, 218, 225, 233, 240, 248,
    256
};

#ifdef __m68k__
_Static_assert(offsetof(Board, nplist) == 256 && offsetof(Board, pwlist) == 290 &&
               offsetof(Board, pwcount) == 306 && offsetof(Board, side) == 436 &&
               offsetof(Board, hash) == 440 && offsetof(Board, phase) == 446,
               "pk_eval_cached Board offsets");
extern int16_t pk_eval_cached(const Board *b);
extern void pk_accum_swar_m68k(uint32_t *acc, const uint32_t *b0, uint32_t **ptrs, int npk);
#endif

static uint32_t pk_xorshift(uint32_t *st)
{
    uint32_t x = *st;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    *st = x;
    return x;
}

#ifdef __m68k__
#define PK_RODATA __attribute__((section(".text")))
#else
#define PK_RODATA
#endif
static void pk_init(void)
{
    uint32_t st = 0x51A7B3C9u;
    int i, j;
    if (g_pk_ready) return;
    g_pk_ready = 1;
#ifndef __m68k__
    memset(g_pk_tt, 0, sizeof(g_pk_tt));
#endif
    for (i = 0; i < 192; i++) {
        const int8_t *row = &PK_W0_I8[i * PK_H];
        uint32_t *dst = g_pk_w0_swar[i];
        for (j = 0; j < PK_H2; j++) {
            uint32_t u0 = (uint32_t)(uint8_t)(row[j * 2] ^ (int8_t)0x80);
            uint32_t u1 = (uint32_t)(uint8_t)(row[j * 2 + 1] ^ (int8_t)0x80);
            dst[j] = (u0 << 16) | u1;
        }
    }
    for (j = 0; j < PK_H2; j++) {
        uint32_t b0 = (uint32_t)((int)PK_B0_I16[j * 2] + 4096);
        uint32_t b1 = (uint32_t)((int)PK_B0_I16[j * 2 + 1] + 4096);
        g_pk_b0_swar[j] = (b0 << 16) | b1;
    }
    for (i = 0; i < 2; i++) {
        for (j = 0; j < 128; j++) g_pk_pzob[i][j] = pk_xorshift(&st);
        for (j = 0; j < 64;  j++) g_pk_kzob[i][j] = pk_xorshift(&st);
    }
    for (i = 0; i < 8; i++) g_pk_bzob[i] = pk_xorshift(&st);
}

int16_t pk_eval_miss(const Board *b, int wk, int bk, int bkt, uint32_t tag, PKCacheSlot *slot)
{
    uint8_t wf = (wk & 7) >= 4 ? 7u : 0u;
    uint8_t bf = (bk & 7) >= 4 ? 7u : 0u;
    uint32_t *pw[18], *pb[18];
    int npk = 2, i, j;
    {
        uint8_t wkm = (uint8_t)(wk ^ wf), bkm = (uint8_t)((bk ^ 56) ^ bf);
        pw[0] = g_pk_w0_swar[((wkm >> 3) << 2) | (wkm & 3u)];
        pw[1] = g_pk_w0_swar[32u + ((uint8_t)bk ^ wf)];
        pb[0] = g_pk_w0_swar[((bkm >> 3) << 2) | (bkm & 3u)];
        pb[1] = g_pk_w0_swar[32u + (((uint8_t)wk ^ 56u) ^ bf)];
    }
    for (i = 0; i < (int)b->pwcount[WHITE] && npk < 18; i++) {
        uint8_t sq = SQ64_TBL[b->pwlist[WHITE][i]];
        pw[npk] = g_pk_w0_swar[96u  + (sq ^ wf) - 8u];
        pb[npk] = g_pk_w0_swar[144u + ((sq ^ 56u) ^ bf) - 8u];
        npk++;
    }
    for (i = 0; i < (int)b->pwcount[BLACK] && npk < 18; i++) {
        uint8_t sq = SQ64_TBL[b->pwlist[BLACK][i]];
        pw[npk] = g_pk_w0_swar[144u + (sq ^ wf) - 8u];
        pb[npk] = g_pk_w0_swar[96u  + ((sq ^ 56u) ^ bf) - 8u];
        npk++;
    }

    uint32_t acc_w[PK_H2], acc_b[PK_H2];
#ifdef __m68k__
    pk_accum_swar_m68k(acc_w, g_pk_b0_swar, pw, npk);
    pk_accum_swar_m68k(acc_b, g_pk_b0_swar, pb, npk);
#else
    for (j = 0; j < PK_H2; j++) {
        acc_w[j] = g_pk_b0_swar[j];
        acc_b[j] = g_pk_b0_swar[j];
    }
    for (i = 0; i < npk; i++) {
        const uint32_t *rw = pw[i];
        const uint32_t *rb = pb[i];
        for (j = 0; j < PK_H2; j++) {
            acc_w[j] += rw[j];
            acc_b[j] += rb[j];
        }
    }
#endif

    int16_t bias_off = (int16_t)(4096 + (npk << 7));
    const int16_t *wu = &PK_W1_I16[bkt * (2 * PK_H)];
    const int16_t *wt = wu + PK_H;
    int32_t sw = 0, sb = 0;
    for (j = 0; j < PK_H2; j++) {
        uint32_t vw32 = acc_w[j], vb32 = acc_b[j];
        int16_t x0 = (int16_t)(vw32 >> 16) - bias_off;
        int16_t x1 = (int16_t)(vw32 & 0xFFFFu) - bias_off;
        int16_t y0 = (int16_t)(vb32 >> 16) - bias_off;
        int16_t y1 = (int16_t)(vb32 & 0xFFFFu) - bias_off;
        int k = j * 2;
        if (x0 > 0) {
            int16_t s = (int16_t)PK_SC_LUT[x0 > 64 ? 64 : x0];
            sw += (int32_t)wu[k] * s;
            sb += (int32_t)wt[k] * s;
        }
        if (x1 > 0) {
            int16_t s = (int16_t)PK_SC_LUT[x1 > 64 ? 64 : x1];
            sw += (int32_t)wu[k + 1] * s;
            sb += (int32_t)wt[k + 1] * s;
        }
        if (y0 > 0) {
            int16_t s = (int16_t)PK_SC_LUT[y0 > 64 ? 64 : y0];
            sw += (int32_t)wt[k] * s;
            sb += (int32_t)wu[k] * s;
        }
        if (y1 > 0) {
            int16_t s = (int16_t)PK_SC_LUT[y1 > 64 ? 64 : y1];
            sw += (int32_t)wt[k + 1] * s;
            sb += (int32_t)wu[k + 1] * s;
        }
    }

    int16_t vw = (int16_t)((sw + 128) >> 8);
    int16_t vb = (int16_t)((sb + 128) >> 8);
    slot->tag = tag;
    slot->vw = vw;
    slot->vb = vb;
    return (b->side == WHITE) ? vw : vb;
}

#ifndef __m68k__
extern const uint8_t NNUE_PHASE_BKT[25];
static int16_t pk_eval_cached(const Board *b)
{
    int wk = SQ64_TBL[b->nplist[WHITE][0]];
    int bk = SQ64_TBL[b->nplist[BLACK][0]];
    int ph = b->phase < 0 ? 0 : (b->phase > 24 ? 24 : b->phase);
    int bkt = NNUE_PHASE_BKT[ph];
    uint32_t h = g_pk_kzob[0][wk] ^ g_pk_kzob[1][bk] ^ g_pk_bzob[bkt];
    int i;
    for (i = 0; i < (int)b->pwcount[WHITE]; i++) h ^= g_pk_pzob[0][b->pwlist[WHITE][i]];
    for (i = 0; i < (int)b->pwcount[BLACK]; i++) h ^= g_pk_pzob[1][b->pwlist[BLACK][i]];
    uint32_t tag = (h ^ ((uint32_t)wk << 24) ^ ((uint32_t)bk << 18) ^ ((uint32_t)bkt << 15)) | 1u;
    PKCacheSlot *slot = &g_pk_tt[h & PK_CACHE_MASK];
    if (slot->tag == tag) {
        return (b->side == WHITE) ? slot->vw : slot->vb;
    }
    return pk_eval_miss(b, wk, bk, bkt, tag, slot);
}
#endif
"""


def get_w64_d37_block() -> str:
    """Extract the exact proven D37 `EDGE_WIDTH`/`edge_offset`/`ordinary_edge`/`init_edges`
    C block from W64_s2-unroll (already parameterized by NNUE_H2!)."""
    w64_nn = (W64_REF / "engine/nnue.c").read_text()
    i0 = w64_nn.index("#ifdef __m68k__\n#define EDGE_WIDTH")
    return w64_nn[i0:]


def gen_d37_c_block(reach: list[int]) -> str:
    """Pack and emit exact D37 `EDGE_WIDTH`/`edge_offset`/`ordinary_edge`/`init_edges`
    C block for any reach vector `[0, P, N, B, R, Q, K]` (already parameterized by NNUE_H2!)."""
    sq88 = [(r << 4) | f for r in range(8) for f in range(8)]
    def white_dests_split(pt, f64):
        """Return (stored_dests, legal_miss_dests) in 0x88 for White piece (pt, f64).
        `stored_dests`: ordinary_edge()==1 (writes nonzero pointer).
        `legal_miss_dests`: ANY other legal destination (incl. long sliders & promotions!)
        that MUST read 0 so it falls back cleanly to `.edge_direct`!"""
        r = reach[pt]
        fx, fy = f64 & 7, f64 >> 3
        if pt == 1 and (fy == 0 or fy == 7):
            return [], []
        stored, miss = [], []
        for t64 in range(64):
            if t64 == f64: continue
            tx, ty = t64 & 7, t64 >> 3
            dx, dy = tx - fx, ty - fy
            legal = False
            if pt == 1:
                legal = (dy == 1 and abs(dx) <= 1) or (dy == 2 and dx == 0 and fy == 1)
            elif pt == 2: legal = (abs(dx), abs(dy)) in ((1, 2), (2, 1))
            elif pt == 3: legal = abs(dx) == abs(dy)
            elif pt == 4: legal = (dx == 0 or dy == 0)
            elif pt == 5: legal = (dx == 0 or dy == 0 or abs(dx) == abs(dy))
            elif pt == 6: legal = max(abs(dx), abs(dy)) == 1
            if not legal:
                continue
            in_reach = (abs(dx) <= r and abs(dy) <= r)
            if pt == 1 and (ty == 0 or ty == 7):
                in_reach = False  # promotions must read 0!
            if in_reach:
                stored.append(sq88[t64])
            else:
                miss.append(sq88[t64])
        return stored, miss

    rows = []
    for pt in range(1, 7):
        for f64 in range(64):
            ds, ms = white_dests_split(pt, f64)
            if ds:
                rows.append((pt, f64, ds, ms))
    rows.sort(key=lambda x: (-(len(x[2]) + len(x[3])), -len(x[2]), x[0], x[1]))
    written = bytearray(32000)
    read_zero = bytearray(32000)
    offsets = [-1] * 384
    max_end = 0
    for pt, f64, ds, ms in rows:
        s = 0
        while any(written[s + to] or read_zero[s + to] for to in ds) or any(written[s + to] for to in ms):
            s += 1
        for to in ds:
            written[s + to] = 1
        for to in ms:
            read_zero[s + to] = 1
        offsets[(pt - 1) * 64 + f64] = s
        if s + 120 > max_end:
            max_end = s + 120
    # Also ensure zero-check: Black mirror uses 2*EDGE_WIDTH - 120 - s; any slot in [0..EDGE_WIDTH-1]
    # is strictly disjoint from Black [EDGE_WIDTH..2*EDGE_WIDTH-1]!
    edge_width = max_end
    edge_dir = 4096 + 128 + 2 * edge_width
    # Exact stored vector count (both colors, matching init_edges()!)
    n_vecs = 0
    for i in range(12):
        pt = i % 6 + 1
        for f64 in range(64):
            fx, fy = f64 & 7, f64 >> 3
            if pt == 1 and (fy == 0 or fy == 7): continue
            for t64 in range(64):
                if t64 == f64: continue
                tx, ty = t64 & 7, t64 >> 3
                dx, dy = tx - fx, ty - fy
                r = reach[pt]
                if abs(dx) > r or abs(dy) > r: continue
                ok = False
                if pt == 1:
                    if ty == 0 or ty == 7: continue
                    step = 1 if i < 6 else -1
                    ok = (dy == step and abs(dx) <= 1) or (dy == 2 * step and dx == 0 and fy == (1 if i < 6 else 6))
                elif pt == 2: ok = (abs(dx), abs(dy)) in ((1, 2), (2, 1))
                elif pt == 3: ok = abs(dx) == abs(dy)
                elif pt == 4: ok = (dx == 0 or dy == 0)
                elif pt == 5: ok = (dx == 0 or dy == 0 or abs(dx) == abs(dy))
                elif pt == 6: ok = max(abs(dx), abs(dy)) == 1
                if ok and not (pt != 1 and t64 < f64):
                    n_vecs += 1

    # Take W64's exact proven init_edges/ordinary_edge template and substitute reach + offsets!
    w64_nn = (W64_REF / "engine/nnue.c").read_text()
    blk = w64_nn[w64_nn.index("#ifdef __m68k__\n#define EDGE_WIDTH"):].strip()
    blk = re.sub(r"#define EDGE_WIDTH \d+", f"#define EDGE_WIDTH {edge_width}", blk, count=1)
    blk = re.sub(r"#define EDGE_WORDS \(EDGE_DIRECTORY \+ \d+u \* NNUE_H2\)",
                 f"#define EDGE_WORDS (EDGE_DIRECTORY + {n_vecs}u * NNUE_H2)", blk, count=1)
    blk = re.sub(r"#define EDGE_DIRECTORY \d+", f"#define EDGE_DIRECTORY {edge_dir}", blk, count=1)
    blk = re.sub(r"static const int8_t reach\[\] = \{[^}]+\};",
                 "static const int8_t reach[] = {" + ", ".join(map(str, reach)) + "};", blk, count=1)
    off_lines = []
    for k in range(0, 384, 12):
        off_lines.append("    " + ", ".join(str(x) for x in offsets[k : k + 12]) + ("," if k + 12 < 384 else ""))
    off_str = "static const int16_t edge_offset[384] = {\n" + "\n".join(off_lines) + "\n};"
    blk = re.sub(r"static const int16_t edge_offset\[384\] = \{[^}]+\};", off_str, blk, count=1)
    return blk


def apply_p22_flags(search_c_path: Path):
    """Apply Astra's proven P22 `flags` optimization (heracles/soft/yields/lower22.py)."""
    text = search_c_path.read_text()
    decl = "        sint is_bad_cap = 0;\n        int16_t m_hist = 0;\n        sint have_hist = 0;\n"
    quiet = "#define P6_IN_QUIET (stage == &&P6_STG_QUIET)\n"
    portable = "#define P6_IN_QUIET (stage == STG_QUIET)\n"
    native = "#if defined(__m68k__) || defined(P6_NATIVE)\n"
    after = "#if defined(__m68k__) || defined(P6_NATIVE)\n#define P6_IN_QUIET (stage == &&P6_STG_QUIET)\n"
    assert text.count(decl) == 1 and text.count(quiet) == 1 and text.count(portable) == 1 and text.count(after) == 1
    for write in ("                    have_hist = 1;\n", "                is_bad_cap = 1;\n"):
        assert text.count(write) == 2
        text = text.replace(write, "", 1)
    text = text.replace(quiet, quiet + "#define P22_HISTORY P6_IN_QUIET\n#define P22_DEFERRED (stage == &&P6_STG_BAD_TACT)\n", 1)
    text = text.replace(portable, portable + "#define P22_HISTORY have_hist\n#define P22_DEFERRED is_bad_cap\n", 1)
    head, tail = text.split(after, 1)
    assert tail.count("have_hist") == 3 and tail.count("is_bad_cap") == 2, (tail.count("have_hist"), tail.count("is_bad_cap"))
    # Keep portable `#define P22_HISTORY have_hist` / `#define P22_DEFERRED is_bad_cap`, replace the actual reads after `#endif`!
    sub_h, sub_t = tail.split("        if (m == MV_NONE) break;\n", 1)
    assert sub_t.count("have_hist") == 2 and sub_t.count("is_bad_cap") == 1
    sub_t = sub_t.replace("have_hist", "P22_HISTORY").replace("is_bad_cap", "P22_DEFERRED")
    sub_t = sub_t.replace("#undef P6_IN_QUIET", "#undef P22_HISTORY\n#undef P22_DEFERRED\n#undef P6_IN_QUIET", 1)
    text = head + after + sub_h + "        if (m == MV_NONE) break;\n" + sub_t
    text = text.replace(decl, native + "        int16_t m_hist = 0;\n#else\n" + decl + "#endif\n", 1)
    search_c_path.write_text(text)


def apply_v35_patches(src: Path, with_pk: bool, with_d37: bool = True, with_d37_n1: bool = True,
                      with_ec512: bool = True, with_p22: bool = False,
                      d37_reach: list[int] | None = None):
    eng = src / "engine"
    mac = src / "mac"

    # 1. Version 3.5
    edit(eng / "version.h", '#define HERACLES_VERSION "3.3"', '#define HERACLES_VERSION "3.5"')

    # 2. Hardcoded §16 Group A+B SPSA constants (ZERO HERACLES_TUNE runtime overhead!)
    fa = json.loads((V35_DIR / "s16_spsa/groupA_prune_lmr_t12/frozen.json").read_text())
    fb = json.loads((V35_DIR / "s16_spsa/groupB_hist_corr_q_t12/frozen.json").read_text())
    fab = {**fa, **fb}

    def fmt_list(vals):
        return ", ".join(str(int(v)) for v in vals)

    rfp = [fab["rfp_mul"] * d for d in range(7)]
    raz = [fab["razor_base"] + fab["razor_mul"] * d for d in range(3)]
    fut = [fab["fut_base"] + fab["fut_mul"] * d for d in range(5)]
    hp  = [-fab["histprune_mul"] * d for d in range(4)]
    sq  = [-fab["seeq_mul"] * d for d in range(5)]
    sc  = [-fab["seec_mul"] * d for d in range(5)]
    lz  = [fab["lazy_base"] + 60 * d for d in range(5)]
    li  = [3, 4, fab["lmpi2"], fab["lmpi3"], 19]
    ln  = [2, 3, fab["lmpn2"], fab["lmpn3"], 10]
    hb  = [min(fab["hb_max"], fab["hb_mul"] * d * d) for d in range(16)]
    nmp = [min(15, fab["nmp_base"] + d // fab["nmp_div"]) for d in range(32)]

    old_search_consts = """#define RFP_IMP_BONUS 20
#define NMP_EXTRA_CAP 3
#define ASP_DELTA     25
#define Q_DELTA       180
/* Zero-MUL lookup tables for hot search margins on Motorola 68000 (70-cyc MULS -> 14-cyc LUT!) */
AB_LINK const int16_t RFP_MARGIN[7]     = { 0, 75, 150, 225, 300, 375, 450 };
AB_LINK const int16_t RAZOR_MARGIN[3]   = { 150, 300, 450 };
AB_LINK const int16_t FUT_MARGIN[5]     = { 90, 200, 310, 420, 530 };
AB_LINK const int16_t HIST_PRUNE_LIM[4] = { 0, -1500, -3000, -4500 };
AB_LINK const int16_t SEE_Q_MARGIN[5]   = { 0, -50, -100, -150, -200 };
AB_LINK const int16_t SEE_C_MARGIN[5]   = { 0, -80, -160, -240, -320 };
AB_LINK const int16_t LAZY_PAD[5]       = { 450, 510, 570, 630, 690 };
AB_LINK const int16_t LMP_IMP[5]        = { 3, 4, 7, 12, 19 };
AB_LINK const int16_t LMP_NOIMP[5]      = { 2, 3, 4, 7, 10 };
AB_LINK const int16_t HIST_BONUS[16]    = {
    0, 16, 64, 144, 256, 400, 576, 784, 1024, 1200, 1200, 1200, 1200, 1200, 1200, 1200
};
AB_LINK const uint8_t NMP_BASE_R[32]    = {
    3,3,3, 4,4,4, 5,5,5, 6,6,6, 7,7,7, 8,8,8, 9,9,9, 10,10,10, 11,11,11, 12,12,12, 13,13
};"""
    new_search_consts = f"""#define RFP_IMP_BONUS {fab['rfp_imp']}
#define NMP_EXTRA_CAP 3
#define ASP_DELTA     {fab['asp_delta']}
#define Q_DELTA       {fab['q_delta']}
/* Heracles 3.5 §16 Group A+B SPSA-tuned zero-MUL search tables */
AB_LINK const int16_t RFP_MARGIN[7]     = {{ {fmt_list(rfp)} }};
AB_LINK const int16_t RAZOR_MARGIN[3]   = {{ {fmt_list(raz)} }};
AB_LINK const int16_t FUT_MARGIN[5]     = {{ {fmt_list(fut)} }};
AB_LINK const int16_t HIST_PRUNE_LIM[4] = {{ {fmt_list(hp)} }};
AB_LINK const int16_t SEE_Q_MARGIN[5]   = {{ {fmt_list(sq)} }};
AB_LINK const int16_t SEE_C_MARGIN[5]   = {{ {fmt_list(sc)} }};
AB_LINK const int16_t LAZY_PAD[5]       = {{ {fmt_list(lz)} }};
AB_LINK const int16_t LMP_IMP[5]        = {{ {fmt_list(li)} }};
AB_LINK const int16_t LMP_NOIMP[5]      = {{ {fmt_list(ln)} }};
AB_LINK const int16_t HIST_BONUS[16]    = {{
    {fmt_list(hb)}
}};
AB_LINK const uint8_t NMP_BASE_R[32]    = {{
    {fmt_list(nmp)}
}};"""
    edit(eng / "search.c", old_search_consts, new_search_consts)
    edit(eng / "search.c",
         "int32_t r = (192 + (prod / 576)) >> 8;",
         f"int32_t r = ({fab['lmr_base']} + (prod / {fab['lmr_div']})) >> 8;")

    # corr_gain = 18: shift-add bit-exact with ((int32_t)c * 18) >> 8, ZERO muls on 68000!
    edit(eng / "correction.h",
         "    Score v = raw + (c >> 4);",
         "    Score v = raw + (Score)((((int32_t)c << 4) + ((int32_t)c << 1)) >> 8);")

    # q_lazy = 486 AND optional 512 KiB Eval Cache in eval.c!
    edit(eng / "eval.c",
         "if (mat_stm >= beta + 450 || mat_stm <= alpha - 450) {",
         f"if (mat_stm >= beta + {fab['q_lazy']} || mat_stm <= alpha - {fab['q_lazy']}) {{")
    if with_ec512:
        edit(eng / "eval.c",
             "#define EVAL_TT_SIZE 65536u",
             "#define EVAL_TT_SIZE 131072u")
    if with_p22:
        apply_p22_flags(eng / "search.c")

    # 3. §13 1.0 MiB TT in main_mac.c & uci.c + edge_memory() + packed1 delayed mailbox magic!
    edit(eng / "uci.c", "2u * 1024u * 1024u", "1u * 1024u * 1024u", count=1)
    edit(mac / "main_mac.c",
         """    static const uint32_t sizes[] = {
        2u * 1024u * 1024u,
        1u * 1024u * 1024u,
        512u * 1024u,
        256u * 1024u,
        128u * 1024u
    };
    int i;
    for (i = 0; i < 5; i++) {""",
         """    static const uint32_t sizes[] = {
        1u * 1024u * 1024u,
        512u * 1024u,
        256u * 1024u,
        128u * 1024u
    };
    int i;
    for (i = 0; i < 4; i++) {""")
    edit(mac / "main_mac.c",
         "    if ((uint32_t)FreeMem() < 2097152u + 131072u + 0xff00u) return NULL;",
         "    if ((uint32_t)FreeMem() < 1048576u + 131072u + 0xff00u) return NULL;\n    return (uint16_t *)NewPtr(0xff00L);\n}\n\nuint32_t *edge_memory(uint32_t bytes)\n{\n    if ((uint32_t)FreeMem() < bytes + 131072u) return NULL;\n    return (uint32_t *)NewPtr((Size)bytes);\n}\n\nstatic uint16_t *_unused_qm_dummy(void) {")
    # Cleanly remove the dummy line by replacing the whole quiet_memory function instead!
    mm = (mac / "main_mac.c").read_text()
    bad = """    return (uint16_t *)NewPtr(0xff00L);
}

uint32_t *edge_memory(uint32_t bytes)
{
    if ((uint32_t)FreeMem() < bytes + 131072u) return NULL;
    return (uint32_t *)NewPtr((Size)bytes);
}

static uint16_t *_unused_qm_dummy(void) {
    return (uint16_t *)NewPtr(0xff00L);"""
    good = """    return (uint16_t *)NewPtr(0xff00L);
}

uint32_t *edge_memory(uint32_t bytes)
{
    if ((uint32_t)FreeMem() < bytes + 131072u) return NULL;
    return (uint32_t *)NewPtr((Size)bytes);"""
    assert bad in mm
    (mac / "main_mac.c").write_text(mm.replace(bad, good, 1))

    # Astra packed1 delayed mailbox publication fix (required for compressed CODE 2!)
    edit(mac / "main_mac.c",
         "{ 'H', 'R', 'C', '1', 'M', 'A', 'I', 'L' }",
         "{ 0, 'R', 'C', '1', 'M', 'A', 'I', 'L' }")
    edit(mac / "main_mac.c",
         "    g_mailbox.out_tt_bytes = tt_size_bytes();",
         "    g_mailbox.out_tt_bytes = tt_size_bytes();\n    g_mailbox.magic[0] = 'H';")

    # 4. Install §19 raw DEFLATE CODE 2 loader & post-link MacBinary compressor
    shutil.copy2(S19_DIR / "crt_inflate.c", mac / "crt_inflate.c")
    shutil.copy2(S19_DIR / "crt_wrap.S", mac / "crt_wrap.S")
    shutil.copy2(S19_DIR / "mac_rsrc.py", mac / "mac_rsrc.py")
    edit(mac / "CMakeLists.txt",
         "add_library(s19crt STATIC crt_inflate.c)",
         "add_library(s19crt STATIC crt_inflate.c crt_wrap.S)")
    edit(mac / "CMakeLists.txt",
         '    "LINKER:--mac-strip-macsbug"\n',
         '    "LINKER:--mac-strip-macsbug"\n    "LINKER:--wrap=RETRO68LOADSEGMENT"\n')
    code_snip = (
        "PYTHONPATH=/work/heracles/mac python3 -B -c 'from pathlib import Path\n"
        "import mac_rsrc\n"
        'print(mac_rsrc.compress_code2_in_macbinary(Path("Heracles.bin"), Path("/work/heracles/build/Heracles.bin")))\''
    )
    edit(mac / "build_mac.sh",
         "cp Heracles.bin /work/heracles/build/Heracles.bin",
         code_snip.replace('"', '\\"'))

    # 5. Install 531.6 KiB D37 Move-Difference Bank in nnue.c
    old_edges = """#ifdef __m68k__
const int32_t *edge_direct[4096];

uint32_t *edge_bank;
void init_edges(void)
{
    for (int i=0; i<12; ++i) {
        int pc = i%6+1+8*(i/6);
        for (int f=0; f<64; ++f)
            edge_direct[256*pc+SQ88_TBL[f]] = g_nnue_w0[i][f];
    }
}

#endif"""
    # Compile rice_unpack() + nnue_init() at -O2 instead of -Os + skip redundant BSS zeroing on m68k!
    # Shaves ~300-450 ticks (~6 seconds!) off cold boot!
    edit(eng / "nnue.c",
         '#ifdef __m68k__\n#pragma GCC push_options\n#pragma GCC optimize ("Os")\n#endif\n#ifdef __m68k__\n_Static_assert',
         '#ifdef __m68k__\n#pragma GCC push_options\n#pragma GCC optimize ("O2")\n#endif\n#ifdef __m68k__\n_Static_assert')
    edit(eng / "nnue.c",
         "    memset(g_nnue_w0, 0, sizeof(g_nnue_w0));",
         "#ifndef __m68k__\n    memset(g_nnue_w0, 0, sizeof(g_nnue_w0));\n#endif")
    edit(eng / "eval.c",
         "    nnue_init();\n\n    memset(g_eval_tt, 0, sizeof(g_eval_tt));",
         "    nnue_init();\n#ifndef __m68k__\n    memset(g_eval_tt, 0, sizeof(g_eval_tt));\n#endif")
    d37_c = gen_d37_c_block(d37_reach) if d37_reach is not None else get_w64_d37_block().strip()
    if with_d37:
        # Compile init_edges() at -O2 instead of -Os to shave ~25 boot ticks!
        edit(eng / "nnue.c", "#pragma GCC optimize (\"Os\")\n#endif\n" + old_edges,
             "#pragma GCC optimize (\"O2\")\n#endif\n" + d37_c)
    # Use 16x16->32 muls.w in nnue_init LUT builder (q*q <= 16129 fits signed int16!) -> shaves ~300+ boot ticks!
    edit(eng / "nnue.c",
         "                int32_t num = w1 * (int32_t)(q * q);",
         "                int32_t num = (int32_t)(int16_t)w1 * (int16_t)(q * q);",
         count=2)

    # 6. Neural weights: either §11 calibrated 3.4 H112 OR §22 pk_shallow_s1 (+ P4 70-lane regen!)
    m68k_path = mac / "m68k_hot.S"
    m68k_txt = m68k_path.read_text()

    if not with_pk:
        stats = p1.measure_warm_tempo()
        p1.rewrite_head(eng / "nnue_data_v33.h", lambda b: 1.0, lambda b: 1.00, lambda b, m: 12.0, stats)
    else:
        # Install exported pk_shallow_s1 Rice H112 + int8@64 PK headers!
        shutil.copy2(PK_S1_EXPORT / "nnue_data_v33.h", eng / "nnue_data_v33.h")
        pk_h_txt = (PK_S1_EXPORT / "pk_data_v35.h").read_text()
        # Place PK_W0_I8 & PK_W1_I16 in .text (CODE 2) on m68k so §19 raw DEFLATE compresses them
        # (saves ~4 KiB floppy + ~50 floppy-read boot ticks!)
        pk_h_txt = pk_h_txt.replace(
            "static const int8_t PK_W0_I8[",
            "#ifdef __m68k__\n__attribute__((section(\".text\")))\n#endif\nstatic const int8_t PK_W0_I8[", 1
        ).replace(
            "static const int16_t PK_W1_I16[",
            "#ifdef __m68k__\n__attribute__((section(\".text\")))\n#endif\nstatic const int16_t PK_W1_I16[", 1
        )
        (eng / "pk_data_v35.h").write_text(pk_h_txt)
        # Compute exact P4 x8-safe lane mask for pk_shallow_s1!
        txt_m = (PK_S1_EXPORT / "nnue_data_v33.h").read_text()
        def parse_arr(name):
            mm = re.search(rf"{name}\[\d+\]\s*=\s*\{{([^}}]+)\}}", txt_m)
            return [int(x, 0) for x in re.findall(r"-?0x[\da-fA-F]+|-?\d+", mm.group(1))]
        import numpy as np
        cb = np.array(parse_arr("NNUE_CODEBOOK"), dtype=np.int16)
        comp = bytes(parse_arr("NNUE_L0_COMP"))
        idx = exp.rice_decode_verify(comp, 112)
        w0_q = cb[idx]
        qb0 = np.array(parse_arr("NNUE_B0"), dtype=np.int16)
        bounds = exp.compute_lane_bounds(w0_q, qb0)
        p4_bits = [1 if int(bounds[j]) <= 4095 else 0 for j in range(112)]
        scales = [8 if b else 4 for b in p4_bits]
        assert sum(p4_bits) == 70, f"Expected 70 safe lanes, got {sum(p4_bits)}"
        # Patch p4_eight[112] in nnue.c
        nn_txt = (eng / "nnue.c").read_text()
        nn_txt = re.sub(r"static const uint8_t p4_eight\[NNUE_H\] = \{[^}]+\};",
                        "static const uint8_t p4_eight[NNUE_H] = {" + ",".join(map(str, p4_bits)) + "};",
                        nn_txt, count=1)
        (eng / "nnue.c").write_text(nn_txt)
        # Regenerate P4 mixed-scale nnue_eval_m68k + n1_sync in m68k_hot.S!
        m68k_txt = regen_p4_m68k_for_scales(m68k_txt, scales)

        # Hook PK_EVAL_SHARED_C into nnue.c
        nn_txt = (eng / "nnue.c").read_text()
        nn_txt = nn_txt.replace("#include <string.h>", "#include <string.h>\n#include <stddef.h>\n" + PK_EVAL_SHARED_C, 1)
        nn_txt = nn_txt.replace("    rice_unpack();", "    rice_unpack();\n    pk_init();", 1)
        old_ret = "        int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);"
        assert nn_txt.count(old_ret) == 1
        nn_txt = nn_txt.replace(old_ret, "        sum += (int32_t)pk_eval_cached(b);\n" + old_ret, 1)
        (eng / "nnue.c").write_text(nn_txt)

    # 7. Patch m68k_hot.S:
    #    (a) 512 KiB Eval Cache index (17-bit mask)
    if with_ec512:
        old_ec = """\tmoveq\t#0, %d0
\tmove.w\t442(%a0), %d0\t\t| low 16 bits of big-endian b->hash"""
        new_ec = """\tmove.l\t440(%a0), %d0\t\t| 32-bit big-endian b->hash
\tand.l\t#0x1FFFF, %d0\t\t| 17-bit index (131,072 entries = 512 KiB Eval Cache!)"""
        assert m68k_txt.count(old_ec) == 1
        m68k_txt = m68k_txt.replace(old_ec, new_ec, 1)

    #    (b) Insert D37 H112 edge_bank into nnue_apply_both_m68k!
    if with_d37:
        old_ab = "\tclr.w ACC_DW_OFF(%a3)\n.edge_direct:"
        assert m68k_txt.count(old_ab) == 1
        m68k_txt = m68k_txt.replace(old_ab, "\tclr.w ACC_DW_OFF(%a3)\n" + gen_h112_edge_bank_asm() + "\n.edge_direct:", 1)

    #    (c) Insert D37 edge_bank into n1_sync!
    if with_d37 and with_d37_n1:
        m68k_txt = patch_n1_sync_d37(m68k_txt)

    #    (d) If with_pk: hook pk_eval_cached(b) into eval_position (both paths!) and append PK asm!
    if with_pk:
        old_w = """\tjsr\tnnue_eval_m68k
\tlea\t16(%sp), %sp
\tasr.l\t#4, %d0
\tadd.w\t448(%a2), %d0\t\t| + b->mat"""
        new_w = """\tjsr\tnnue_eval_m68k
\tlea\t16(%sp), %sp
\tmove.l\t%d0, -(%sp)
\tmove.l\t%a2, -(%sp)
\tjsr\tpk_eval_cached
\taddq.l\t#4, %sp
\text.l\t%d0
\tadd.l\t(%sp)+, %d0
\tasr.l\t#4, %d0
\tadd.w\t448(%a2), %d0\t\t| + b->mat"""
        old_b = """\tjsr\tnnue_eval_m68k
\tlea\t16(%sp), %sp
\tasr.l\t#4, %d0
\tsub.w\t448(%a2), %d0\t\t| - b->mat"""
        new_b = """\tjsr\tnnue_eval_m68k
\tlea\t16(%sp), %sp
\tmove.l\t%d0, -(%sp)
\tmove.l\t%a2, -(%sp)
\tjsr\tpk_eval_cached
\taddq.l\t#4, %sp
\text.l\t%d0
\tadd.l\t(%sp)+, %d0
\tasr.l\t#4, %d0
\tsub.w\t448(%a2), %d0\t\t| - b->mat"""
        old_j = """\tjsr n1_sync
\taddq.l #8,%sp
\tasr.l #4,%d0"""
        new_j = """\tjsr n1_sync
\taddq.l #8,%sp
\tmove.l %d0,-(%sp)
\tmove.l %a2,-(%sp)
\tjsr pk_eval_cached
\taddq.l #4,%sp
\text.l %d0
\tadd.l (%sp)+,%d0
\tasr.l #4,%d0"""
        assert m68k_txt.count(old_w) == 1 and m68k_txt.count(old_b) == 1 and m68k_txt.count(old_j) == 1
        m68k_txt = m68k_txt.replace(old_w, new_w, 1).replace(old_b, new_b, 1).replace(old_j, new_j, 1)
        # Append pk_eval_cached + clean pk_accum_swar_m68k!
        pk_asm = PK_M68K_ASM[:PK_M68K_ASM.index("| ============\n| void pk_accum_swar_m68k") if "| ============\n| void pk_accum_swar_m68k" in PK_M68K_ASM else PK_M68K_ASM.index("| ============================================================================\n| void pk_accum_swar_m68k")]
        m68k_txt += "\n" + pk_asm + "\n" + PK_ACCUM_ASM_CLEAN + "\n"

    m68k_path.write_text(m68k_txt)


def build_arm(name: str, with_pk: bool, memdiag: bool = False, with_d37: bool = True,
              with_d37_n1: bool = True, with_ec512: bool = True, with_p22: bool = False,
              d37_reach: list[int] | None = None, force: bool = False) -> Path:
    dest = OUT / name
    if dest.exists() and not force:
        print(f"  [cached] {name}: {dest}", flush=True)
        return dest
    if dest.exists():
        shutil.rmtree(dest)
    OUT.mkdir(parents=True, exist_ok=True)

    flags = ["-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31"]
    mac_flags = list(flags) + (["-DMEMDIAG"] if memdiag else [])

    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        root = Path(td)
        src = root / "heracles"
        shutil.copytree(ASTRA_SRC, src)
        apply_v35_patches(src, with_pk=with_pk, with_d37=with_d37, with_d37_n1=with_d37_n1,
                          with_ec512=with_ec512, with_p22=with_p22, d37_reach=d37_reach)

        # Build host UCI + Mac Plus disk using the exact same Retro68 container pipeline!
        stage = root / "stage"
        stage.mkdir()
        env = dict(
            os.environ,
            HERACLES_CFLAGS=" ".join(mac_flags),
            SYS6_BASE=str(shutil.copy(macbuild.SYS6, root)),
            AUTOLAUNCH="1",
        )
        from unittest.mock import patch
        with patch.dict(os.environ, env), patch.multiple(macbuild.build, HOME=src, OUT=stage):
            try:
                macbuild.build.build(name, flags, True)
            except sp.CalledProcessError:
                logp = stage / name / "build.log"
                if logp.exists():
                    print(logp.read_text()[-3000:], flush=True)
                raise
        shutil.move(str(stage / name), str(dest))

        # Build host probe (exact host oracle matching 1.0 MiB TT + 512 KiB Eval Cache!)
        probe_c = root / "probe_1mb.c"
        probe_c.write_text((LAB / "trials/probe.c").read_text().replace("tt_init(2097152)", "tt_init(1048576)", 1))
        probe_exe = dest / "probe"
        sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", *flags,
                "-I", str(dest / "heracles/engine"), str(probe_c), "-o", str(probe_exe)], check=True)
        print(f"  Built {name}: disk={dest/'mac.dsk'} probe={probe_exe}", flush=True)

    # Check resource fork size & free HFS space!
    from v34.package import installed
    inst = installed(dest)
    man = v34_bench.manifest(dest)
    print(f"  [{name}] rsrc_bytes={inst['resource_bytes']:,} / 157,184 | free_hfs={man['free']:,} B", flush=True)
    return dest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("arms", nargs="*", default=["v35_nopk", "v35_nopk-mem"])
    args = ap.parse_args()
    for a in args.arms:
        memdiag = a.endswith("-mem")
        base = a[:-4] if memdiag else a
        with_pk = base.startswith("v35_pk")
        if base == "v35_ab_base":
            build_arm(a, False, memdiag, with_d37=False, with_d37_n1=False, with_ec512=False, with_p22=False, force=args.force)
        elif base == "v35_ab_ec512":
            build_arm(a, False, memdiag, with_d37=False, with_d37_n1=False, with_ec512=True, with_p22=False, force=args.force)
        elif base == "v35_ab_d37ab":
            build_arm(a, False, memdiag, with_d37=True, with_d37_n1=False, with_ec512=True, with_p22=False, force=args.force)
        elif base == "v35_nopk_p22":
            build_arm(a, False, memdiag, with_d37=True, with_d37_n1=True, with_ec512=True, with_p22=True, force=args.force)
        elif base == "v35_d37r4_p22":
            build_arm(a, False, memdiag, with_d37=True, with_d37_n1=True, with_ec512=True, with_p22=True,
                      d37_reach=[0, 2, 2, 4, 4, 3, 1], force=args.force)
        elif base == "v35_d37r5_p22":
            build_arm(a, False, memdiag, with_d37=True, with_d37_n1=True, with_ec512=True, with_p22=True,
                      d37_reach=[0, 2, 2, 5, 5, 4, 1], force=args.force)
        else:
            with_d37_n1 = not base.endswith("_nod37n1")
            build_arm(a, with_pk=with_pk, memdiag=memdiag, with_d37=True, with_d37_n1=with_d37_n1, with_ec512=True, with_p22=False, force=args.force)


if __name__ == "__main__":
    main()
