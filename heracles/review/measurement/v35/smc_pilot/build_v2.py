#!/usr/bin/env python3
"""Heracles 3.5 Pilot 1 V2: Boot-Time RAM 68000 Codegen + 11-Site Zero-NOP Root-Time SMC.

Zero-NOP Inverted SMC pattern:
  Put the check-free fast instruction inline (0 extra cycles, 0 NOPs, 0 BRAs) and
  patch its first 4 bytes to `bra.w .slow_handler` ONLY when the monotonic root
  invariant does not hold (or outside search_go).

Monotonic root invariants (bitmask passed to smc_apply_mask):
  bit 0 (0x01): in_search (b->acc != NULL)   -> unmake_move, make_move_fast, pawn_key, eval_position
  bit 1 (0x02): root->ply < 440              -> make_move_fast hist_hash bounds check
  bit 2 (0x04): root->castle == 0 (93.8%)    -> make_move_fast (x2), unmake_move, eval_position
  bit 3 (0x08): root->pwcount[W] == 0 (11.8%)-> is_square_attacked White pawn check
  bit 4 (0x10): root->pwcount[B] == 0 (13.0%)-> is_square_attacked Black pawn check
"""
import argparse
import shutil
import subprocess as sp
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/smc_pilot"

sys.path.insert(0, str(HERE))
import build_pilot as bp  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402


SMC_V2_TAIL_ASM = r"""
| ============================================================================
| 11-site PC-relative Zero-NOP Root-Time SMC engine (~160 B, 0 RELA entries!)
|   void smc_apply_mask(int mask)   [low byte 7(%sp) = 5-bit invariant mask]
|   Each table entry: { int16 site_off, int16 tgt_off, uint8 bit, uint8 inv }
|   When ((mask >> bit) & 1) == inv: patch site[0..3] with `bra.w target`!
|   Otherwise: restore saved original 4 bytes of site[0..3]!
| ============================================================================
	.bss
	.align	2
smc_orig_buf:
	.space	44			| 11 sites * 4 bytes
smc_cur_mask:
	.space	2			| -1 before init, else active 5-bit mask

	.text
	.align	2
	.globl	smc_apply_mask
	.type	smc_apply_mask, @function
smc_apply_mask:
	movem.l	%d2-%d4/%a2-%a4, -(%sp)	| 6 regs = 24 bytes
	move.w	30(%sp), %d2		| d2.w = desired mask
	lea	smc_cur_mask, %a4
	tst.b	(%a4)			| initialized? (0 = uninit, 1 = init)
	bne.s	.Lsm_inited
	| First call: snapshot original 4 bytes of all 11 inline sites!
	lea	.Lsm_base(%pc), %a0
	lea	.Lsm_tab(%pc), %a2
	lea	smc_orig_buf, %a3
	moveq	#10, %d3
.Lsm_snap:
	move.w	(%a2), %d0		| site_off (signed)
	move.l	0(%a0, %d0.w), (%a3)+	| save original 4 bytes
	addq.l	#6, %a2
	dbra	%d3, .Lsm_snap
	move.b	#1, (%a4)
	move.b	#0xFF, 1(%a4)		| force full apply on first call
.Lsm_inited:
	cmp.b	1(%a4), %d2
	beq.s	.Lsm_ret
	move.b	%d2, 1(%a4)
	lea	.Lsm_base(%pc), %a0
	lea	.Lsm_tab(%pc), %a2
	lea	smc_orig_buf, %a3
	moveq	#10, %d3
.Lsm_lp:
	move.w	(%a2)+, %d0		| d0.w = site_off
	move.w	(%a2)+, %d1		| d1.w = tgt_off
	move.b	(%a2)+, %d4		| d4.b = bit index (0..4)
	btst	%d4, %d2
	sne	%d4			| d4.b = 0xFF if bit set else 0x00
	and.b	#1, %d4			| d4.b = 1 if bit set else 0
	cmp.b	(%a2)+, %d4		| equals `patch_when`? (0=patch when bit==0, 1=patch when bit==1)
	beq.s	.Lsm_patch
	| Restore original 4 bytes (fast inline code!)
	move.l	(%a3)+, 0(%a0, %d0.w)
	dbra	%d3, .Lsm_lp
	bra.s	.Lsm_ret
.Lsm_patch:
	addq.l	#4, %a3			| advance orig ptr
	lea	0(%a0, %d0.w), %a1	| a1 = site addr
	sub.w	%d0, %d1		| d1.w = target - site
	subq.w	#2, %d1			| d1.w = target - (site + 2) for bra.w!
	move.w	#0x6000, (%a1)+		| bra.w opcode
	move.w	%d1, (%a1)		| disp16
	dbra	%d3, .Lsm_lp
.Lsm_ret:
	movem.l	(%sp)+, %d2-%d4/%a2-%a4
	rts

.Lsm_base:
.Lsm_tab:
	| site_off, tgt_off, bit, patch_when (0 => bra.w when bit==0; 1 => bra.w when bit==1)
	.word	smc_um_acc     - .Lsm_base, .um_acc_slow     - .Lsm_base
	.byte	0, 0
	.word	smc_mm_acc     - .Lsm_base, .mm_acc_slow     - .Lsm_base
	.byte	0, 0
	.word	smc_mm_pkey    - .Lsm_base, .mm_pkey_slow    - .Lsm_base
	.byte	0, 0
	.word	smc_ev_acc     - .Lsm_base, .ev_acc_slow     - .Lsm_base
	.byte	0, 0
	.word	smc_mm_ply     - .Lsm_base, .mm_ply_slow     - .Lsm_base
	.byte	1, 0
	.word	smc_mm_castle1 - .Lsm_base, .mm_castle1_slow - .Lsm_base
	.byte	2, 0
	.word	smc_mm_castle2 - .Lsm_base, .mm_castle2_slow - .Lsm_base
	.byte	2, 0
	.word	smc_um_castle  - .Lsm_base, .um_castle_slow  - .Lsm_base
	.byte	2, 0
	.word	smc_ev_castle  - .Lsm_base, .ev_castle_slow  - .Lsm_base
	.byte	2, 0
	.word	smc_isa_w      - .Lsm_base, .isa_np          - .Lsm_base
	.byte	3, 1
	.word	smc_isa_b      - .Lsm_base, .isa_np          - .Lsm_base
	.byte	4, 1
	.size	smc_apply_mask, .-smc_apply_mask
"""


def apply_v2(src: Path):
    """Apply Pilot 1 V2 (Boot-Codegen + 11-Site Zero-NOP Root-Time SMC)."""
    bp.apply_pilot(src)

    # 1. Simplify jit68k.c: remove old smc_set_nocastle / s_orig_*, call smc_apply_mask(0) in smc_patch_boot!
    jit = src / "mac/jit68k.c"
    bp.edit(jit,
            "extern uint16_t smc_mm_castle1[], smc_mm_castle2[], smc_mm_nocastle_lbl[];\n"
            "extern uint16_t smc_um_castle[], smc_um_done_lbl[], smc_um_cap_body_lbl[];\n"
            "extern uint16_t smc_ev_castle[], smc_ev_after_rk_lbl[];\n"
            "extern void smc_link_all(void *const *targets);",
            "extern void smc_link_all(void *const *targets);\n"
            "extern void smc_apply_mask(int mask);")
    bp.edit_span(jit,
                 "#ifdef SMC_ROOT\nstatic uint16_t s_orig_mm1",
                 "static uint8_t  s_smc_saved, s_smc_castle_off;\n#endif",
                 "/* Zero-NOP SMC state lives in m68k_hot.S */")
    bp.edit_span(jit,
                 "#ifdef SMC_ROOT\n    if (!s_smc_saved)",
                 "    s_smc_castle_off = nc;\n}\n#endif",
                 "    smc_apply_mask(0);\n}")

    # 2. Update search.c to pass full 5-bit monotonic root invariant mask to smc_apply_mask!
    bp.edit(src / "engine/search.c",
            "#if defined(__m68k__) && defined(SMC_ROOT)\n"
            "    { extern void smc_set_nocastle(int); smc_set_nocastle(b->castle == 0); }\n"
            "#endif",
            "#if defined(__m68k__) && defined(SMC_ROOT)\n"
            "    { extern void smc_apply_mask(int);\n"
            "      int _m = 1 | ((b->ply < 440) << 1) | ((b->castle == 0) << 2)\n"
            "                 | ((b->pwcount[0] == 0) << 3) | ((b->pwcount[1] == 0) << 4);\n"
            "      smc_apply_mask(_m); }\n"
            "#endif")
    bp.edit(src / "engine/search.c",
            "#if defined(__m68k__) && defined(SMC_ROOT)\n"
            "    { extern void smc_set_nocastle(int); smc_set_nocastle(0); }\n"
            "#endif",
            "#if defined(__m68k__) && defined(SMC_ROOT)\n"
            "    { extern void smc_apply_mask(int); smc_apply_mask(0); }\n"
            "#endif")

    # 3. Upgrade m68k_hot.S to Zero-NOP Inverted SMC on all 11 sites!
    hot = src / "mac/m68k_hot.S"

    # (a) is_square_attacked: smc_isa_w, smc_isa_b
    bp.edit(hot,
            "\tcmp.b\t#1, -17(%a0, %d0.w)\t| sq_arr[sq - 17] == WP?",
            "smc_isa_w:\n\tcmp.b\t#1, -17(%a0, %d0.w)\t| sq_arr[sq - 17] == WP?")
    bp.edit(hot,
            ".isa_bpawn:\n\tcmp.b\t#9, 17(%a0, %d0.w)\t| sq_arr[sq + 17] == BP?",
            ".isa_bpawn:\nsmc_isa_b:\n\tcmp.b\t#9, 17(%a0, %d0.w)\t| sq_arr[sq + 17] == BP?")

    # (b) eval_position: smc_ev_acc, smc_ev_castle (Zero-NOP!)
    bp.edit(hot,
            "\tmove.l\t450(%a2), %d0\t\t| cur = b->acc\n"
            "\tbeq.s\t.ev_slow_t\n"
            "\tmove.l\t%d0, %a3\n"
            "\ttst.w\tACC_DW_OFF(%a3)\t\t| (dirty_w | dirty_b) == 0?\n"
            "\tbeq.s\t.ev_sync_t\n"
            "\tcmp.w\t#0x0101, ACC_DW_OFF(%a3)\n"
            "\tbne.s\t.ev_slow_t\n"
            "\tlea\tg_nnue_acc, %a0\n"
            "\tcmpa.l\t%a0, %a3\t\t| cur > g_nnue_acc?\n"
            "\tbls.s\t.ev_slow_t\n"
            "\ttst.w\t-14(%a3)\t\t| prev dirty_w | dirty_b == 0?\n"
            "\tbne.s\t.ev_slow_t\n"
            "\t.globl\tsmc_ev_castle\n"
            "smc_ev_castle:\n"
            "\ttst.b\tACC_RKPC_OFF(%a3)\t| SMC-patched to bra.s when root->castle == 0!\n"
            "\tbne.s\t.ev_slow_t\n"
            "\t.globl\tsmc_ev_after_rk_lbl\n"
            "smc_ev_after_rk_lbl:",
            "smc_ev_acc:\n"
            "\tmovea.l\t450(%a2), %a3\t\t| ZERO-NOP SMC: b->acc != NULL inside search!\n"
            ".ev_acc_go:\n"
            "\ttst.w\tACC_DW_OFF(%a3)\n"
            "\tbeq.s\t.ev_sync_t\n"
            "\tcmp.w\t#0x0101, ACC_DW_OFF(%a3)\n"
            "\tbne.s\t.ev_slow_t\n"
            "\tlea\tg_nnue_acc, %a0\n"
            "\tcmpa.l\t%a0, %a3\n"
            "\tbls.s\t.ev_slow_t\n"
            "smc_ev_castle:\n"
            "\ttst.w\t-14(%a3)\t\t| ZERO-NOP SMC: rk_pc == 0 when castle == 0!\n"
            "\tbne.s\t.ev_slow_t\n"
            ".ev_castle_go:")
    bp.edit(hot,
            "\tmovem.l\t(%sp)+, %d3/%a2-%a4\n\trts\n\t.size\teval_position, .-eval_position",
            "\tmovem.l\t(%sp)+, %d3/%a2-%a4\n\trts\n"
            ".ev_acc_slow:\n"
            "\tmove.l\t450(%a2), %d0\n"
            "\tbeq.w\t.ev_sync_slow\n"
            "\tmovea.l\t%d0, %a3\n"
            "\tbra.w\t.ev_acc_go\n"
            ".ev_castle_slow:\n"
            "\ttst.w\t-14(%a3)\n"
            "\tbne.w\t.ev_sync_slow\n"
            "\ttst.b\tACC_RKPC_OFF(%a3)\n"
            "\tbne.w\t.ev_sync_slow\n"
            "\tbra.w\t.ev_castle_go\n"
            "\t.size\teval_position, .-eval_position")

    # (c) unmake_move: smc_um_acc, smc_um_castle (Zero-NOP!)
    bp.edit(hot,
            "\tmove.l\t450(%a0), %d0\n"
            "\tbeq.s\t.um_noacc\n"
            "\tmove.l\t%d0, %a2\n"
            "\tlea\t-ACC_SIZE(%a2), %a2\n"
            "\tmove.l\t%a2, 450(%a0)\n"
            ".um_noacc:",
            "smc_um_acc:\n"
            "\tsubi.l\t#ACC_SIZE, 450(%a0)\t| ZERO-NOP SMC: 32 cyc vs 52 cyc (-20 cyc/unmake!)\n"
            ".um_acc_ret:")
    bp.edit(hot,
            "\tmove.b\t%d0, 0(%a4, %d4.w)\t| nplist[us][idx] = from\n\n"
            "\t.globl\tsmc_um_castle\n"
            "smc_um_castle:\n"
            "\tbtst\t#3, %d3\n"
            "\tbne.w\t.um_castle\n\n"
            ".um_cap_chk:\n"
            "\tmove.b\t2(%a1), %d4\t\t| u->captured\n"
            "\tbeq.s\t.um_done\n"
            "\t.globl\tsmc_um_cap_body_lbl\n"
            "smc_um_cap_body_lbl:",
            "smc_um_castle:\n"
            "\tmove.b\t%d0, 0(%a4, %d4.w)\t| ZERO-NOP SMC: falls straight to .um_cap_chk!\n\n"
            ".um_cap_chk:\n"
            "\tmove.b\t2(%a1), %d4\t\t| u->captured\n"
            "\tbeq.s\t.um_done")
    bp.edit(hot,
            "\t.globl\tsmc_um_done_lbl\nsmc_um_done_lbl:\n.um_done:",
            ".um_done:")
    bp.edit(hot,
            "\tbra.w\t.um_cap_chk\n\t.size\tunmake_move, .-unmake_move",
            "\tbra.w\t.um_cap_chk\n"
            ".um_acc_slow:\n"
            "\ttst.l\t450(%a0)\n"
            "\tbeq.w\t.um_acc_ret\n"
            "\tsubi.l\t#ACC_SIZE, 450(%a0)\n"
            "\tbra.w\t.um_acc_ret\n"
            ".um_castle_slow:\n"
            "\tmove.b\t%d0, 0(%a4, %d4.w)\n"
            "\tbtst\t#3, %d3\n"
            "\tbne.w\t.um_castle\n"
            "\tbra.w\t.um_cap_chk\n"
            "\t.size\tunmake_move, .-unmake_move")

    # (d) make_move_fast: smc_mm_acc, smc_mm_castle1, smc_mm_pkey, smc_mm_castle2, smc_mm_ply (Zero-NOP!)
    bp.edit(hot,
            "\t| Lazy NNUE delta push (lea ACC_SIZE(%a0), ZERO MULU!)\n"
            "\tmove.l\t450(%a5), %d0\n"
            "\tbeq.s\t.mm_noacc\n"
            "\tmove.l\t%d0, %a0\n"
            "\tlea\tACC_SIZE(%a0), %a0",
            "\t| Lazy NNUE delta push (ZERO-NOP SMC: b->acc != NULL in search!)\n"
            "smc_mm_acc:\n"
            "\tmovea.l\t450(%a5), %a0\n"
            ".mm_acc_go:\n"
            "\tlea\tACC_SIZE(%a0), %a0")
    bp.edit(hot,
            "\t.globl\tsmc_mm_castle1\n"
            "smc_mm_castle1:\n"
            "\tbtst\t#11, %d4\n"
            "\tbne.w\t.mm_castle\n"
            "#ifdef C3\n"
            "\tbra.w\t.mm_post_place\n"
            "#else\n"
            "\tbra.s\t.mm_post_place\n"
            "#endif",
            "smc_mm_castle1:\n"
            "\tbra.w\t.mm_post_place\t\t| ZERO-NOP SMC: skips btst+bne+castle_upd (-48 cyc!)")
    bp.edit(hot,
            "\tmove.l\t450(%a5), %d0\n"
            "\tbeq.s\t.Lno_push_key\n"
            "\tmove.w\t64(%a0), %d1\n"
            "\tmove.l\t%d0, %a0",
            "smc_mm_pkey:\n"
            "\tmove.w\t64(%a0), %d1\t\t| ZERO-NOP SMC: b->acc != NULL (-12 cyc/pawn!)\n"
            "\tmovea.l\t450(%a5), %a0\n"
            ".mm_pkey_go:")
    bp.edit_span(hot,
                 ".mm_post_place:\n\t| Update castling rights if b->castle != 0",
                 "\tmove.l\t%d6, 440(%a5)",
                 ".mm_post_place:\nsmc_mm_castle2:\n\tmove.l\t%d6, 440(%a5)\t\t| ZERO-NOP SMC: skips castle upd (-26 cyc!)\n.mm_nocastle_upd:")
    bp.edit(hot,
            "\tmove.w\t%d0, 454(%a5)\n"
            "\tcmp.w\t#512, %d0\n"
            "\tbhs.s\t.mm_nohist\n"
            "\tadd.w\t%d0, %d0\t\t| ply * 2",
            "smc_mm_ply:\n"
            "\tmove.w\t%d0, 454(%a5)\t\t| ZERO-NOP SMC: ply < 440 (-16 cyc/move!)\n"
            ".mm_ply_go:\n"
            "\tadd.w\t%d0, %d0\t\t| ply * 2")
    # Place make_move_fast's 4 cold SMC handlers right before `.size make_move_fast`!
    bp.edit(hot,
            "\t.size\tmake_move_fast, .-make_move_fast",
            ".mm_acc_slow:\n"
            "\tmove.l\t450(%a5), %d0\n"
            "\tbeq.w\t.mm_noacc\n"
            "\tmovea.l\t%d0, %a0\n"
            "\tbra.w\t.mm_acc_go\n"
            ".mm_pkey_slow:\n"
            "\ttst.l\t450(%a5)\n"
            "\tbeq.w\t.Lno_push_key\n"
            "\tmove.w\t64(%a0), %d1\n"
            "\tmovea.l\t450(%a5), %a0\n"
            "\tbra.w\t.mm_pkey_go\n"
            ".mm_castle1_slow:\n"
            "\tbtst\t#11, %d4\n"
            "\tbne.w\t.mm_castle\n"
            "\tbra.w\t.mm_post_place\n"
            ".mm_castle2_slow:\n"
            "\tmoveq\t#0, %d0\n"
            "\tmove.b\t437(%a5), %d0\n"
            "\tbeq.s\t.mm_c2_dn\n"
            "\tlea\tCASTLE_MASK, %a0\n"
            "\tmove.w\t%d0, %d1\n"
            "\tand.b\t(%a0, %d2.w), %d1\n"
            "\tand.b\t(%a0, %d3.w), %d1\n"
            "\tcmp.b\t%d0, %d1\n"
            "\tbeq.s\t.mm_c2_dn\n"
            "\tmove.b\t%d1, 437(%a5)\n"
            "\tmove.l\t%d5, -(%sp)\n"
            "\tadd.w\t%d0, %d0\n"
            "\tadd.w\t%d1, %d1\n"
            "\tlea\tZOB_CASTLE_HI, %a0\n"
            "\tmove.w\t(%a0, %d0.w), %d5\n"
            "\teor.w\t%d5, %d7\n"
            "\tmove.w\t(%a0, %d1.w), %d5\n"
            "\teor.w\t%d5, %d7\n"
            "\tadd.w\t%d0, %d0\n"
            "\tadd.w\t%d1, %d1\n"
            "\tlea\tZOB_CASTLE, %a0\n"
            "\tmove.l\t(%a0, %d0.w), %d5\n"
            "\teor.l\t%d5, %d6\n"
            "\tmove.l\t(%a0, %d1.w), %d5\n"
            "\teor.l\t%d5, %d6\n"
            "\tmove.l\t(%sp)+, %d5\n"
            ".mm_c2_dn:\n"
            "\tmove.l\t%d6, 440(%a5)\n"
            "\tbra.w\t.mm_nocastle_upd\n"
            ".mm_ply_slow:\n"
            "\tmove.w\t%d0, 454(%a5)\n"
            "\tcmp.w\t#512, %d0\n"
            "\tbhs.w\t.mm_nohist\n"
            "\tbra.w\t.mm_ply_go\n"
            "\t.size\tmake_move_fast, .-make_move_fast")

    # (e) Append smc_apply_mask table & routine at end of m68k_hot.S!
    hot.write_text(hot.read_text() + SMC_V2_TAIL_ASM)


def build_v2(arm: str = "smc_v2", force: bool = True):
    OUT.mkdir(parents=True, exist_ok=True)
    folder = OUT / arm
    if force and folder.exists():
        shutil.rmtree(folder)
    mac_flags = list(bp.BASE_FLAGS) + ["-DSMC_ROOT"]
    if arm.endswith("-mem"):
        mac_flags.append("-DMEMDIAG")
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        apply_v2(src)
        bp.compile_arm(src, folder, list(bp.BASE_FLAGS), mac_flags)
    mb = (folder / "heracles/build/Heracles.bin").read_bytes()
    rsrc_bytes = int.from_bytes(mb[87:91], "big")
    free_b = bp.hfs_free_bytes(folder / "mac.dsk")
    print(f"\n=== Built {arm} ===")
    print(f"  Resource fork : {rsrc_bytes:,} B (locked 3.4 = 156,507 B -> delta {rsrc_bytes - 156507:+d} B)")
    print(f"  Free HFS space: {free_b:,} B ({free_b//512} blocks)")
    return folder


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("arms", nargs="*", default=["smc_v2", "smc_v2-mem"])
    args = ap.parse_args()
    for a in args.arms:
        build_v2(a, force=True)
