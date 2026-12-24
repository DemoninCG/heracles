#!/usr/bin/env python3
"""Stack §19 (CODE 2 raw DEFLATE + stdio pruning) + Pilot 1 smc_v2 (14-site Zero-NOP
Root SMC + 7 boot-generated RAM kernels) + L1 + L2 (W112_s2-loop-joint-compact.patch)!

Builds `s19_v2_l1l2` and `s19_v2_l1l2-mem`, then runs:
  1. MEMDIAG (cold boot ticks, FreeMem, MaxBlock, quiet_mid, 2 MiB TT)
  2. Kiwipete perft(1..3) + eval + post-pawnless safety check
  3. Strict Tier-1 --core interp: 51/51 special-* searches
  4. Full 299-submission 3-suite JIT benchmark (20,465,055 nodes) vs locked 3.4!
"""
import json, os, shutil, struct, subprocess as sp, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/s19"
L1L2_PATCH = LAB / "soft/lasso/evidence/W112_s2-loop-joint-compact.patch"
V34_PROBE = LAB / "build/v34/final/probe"

sys.path.insert(0, str(LAB / "review/measurement/v35/smc_pilot"))
import build_pilot as bp  # noqa: E402
import build_v2 as bv2  # noqa: E402
import test_pilot as tp  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(HERE))
import build_s19 as bs19  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34"))
import bench  # noqa: E402
import guest  # noqa: E402


SMC_V2_L1L2_TAIL_ASM = r"""
| ============================================================================
| 14-site PC-relative Zero-NOP Root-Time SMC engine (incl. L1 + L2 sites!)
| ============================================================================
	.bss
	.align	2
smc_orig_buf:
	.space	56			| 14 sites * 4 bytes
smc_cur_mask:
	.space	2

	.text
	.align	2
	.globl	smc_apply_mask
	.type	smc_apply_mask, @function
smc_apply_mask:
	movem.l	%d2-%d4/%a2-%a4, -(%sp)
	move.w	30(%sp), %d2
	lea	smc_cur_mask, %a4
	tst.b	(%a4)
	bne.s	.Lsm_inited
	lea	.Lsm_base(%pc), %a0
	lea	.Lsm_tab(%pc), %a2
	lea	smc_orig_buf, %a3
	moveq	#13, %d3
.Lsm_snap:
	move.w	(%a2), %d0
	move.l	0(%a0, %d0.w), (%a3)+
	addq.l	#6, %a2
	dbra	%d3, .Lsm_snap
	move.b	#1, (%a4)
	move.b	#0xFF, 1(%a4)
.Lsm_inited:
	cmp.b	1(%a4), %d2
	beq.s	.Lsm_ret
	move.b	%d2, 1(%a4)
	lea	.Lsm_base(%pc), %a0
	lea	.Lsm_tab(%pc), %a2
	lea	smc_orig_buf, %a3
	moveq	#13, %d3
.Lsm_lp:
	move.w	(%a2)+, %d0
	move.w	(%a2)+, %d1
	move.b	(%a2)+, %d4
	btst	%d4, %d2
	sne	%d4
	and.b	#1, %d4
	cmp.b	(%a2)+, %d4
	beq.s	.Lsm_patch
	move.l	(%a3)+, 0(%a0, %d0.w)
	dbra	%d3, .Lsm_lp
	bra.s	.Lsm_ret
.Lsm_patch:
	addq.l	#4, %a3
	lea	0(%a0, %d0.w), %a1
	sub.w	%d0, %d1
	subq.w	#2, %d1
	move.w	#0x6000, (%a1)+
	move.w	%d1, (%a1)
	dbra	%d3, .Lsm_lp
.Lsm_ret:
	movem.l	(%sp)+, %d2-%d4/%a2-%a4
	rts

.Lsm_base:
.Lsm_tab:
	.word	smc_um_acc     - .Lsm_base, .um_acc_slow     - .Lsm_base
	.byte	0, 0
	.word	smc_mm_acc     - .Lsm_base, .mm_acc_slow     - .Lsm_base
	.byte	0, 0
	.word	smc_mm_pkey    - .Lsm_base, .mm_pkey_slow    - .Lsm_base
	.byte	0, 0
	.word	smc_ev_acc     - .Lsm_base, .ev_acc_slow     - .Lsm_base
	.byte	0, 0
	.word	smc_ur_acc     - .Lsm_base, .ur_acc_slow     - .Lsm_base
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
	.word	smc_l1_w       - .Lsm_base, .l1_w_np         - .Lsm_base
	.byte	3, 1
	.word	smc_l1_b       - .Lsm_base, .l1_b_np         - .Lsm_base
	.byte	4, 1
	.size	smc_apply_mask, .-smc_apply_mask
"""


def apply_v2_l1l2_s19(src: Path):
    """Apply L1+L2 (joint-compact), then smc_v2 (14-site Zero-NOP SMC), then §19."""
    # 1. Apply locked L1+L2 patch cleanly to heracles/mac/m68k_hot.S!
    sp.run(["git", "apply", "--no-index", str(L1L2_PATCH)], cwd=src.parent,
           env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(src.parent.parent)), check=True)

    hot = src / "mac/m68k_hot.S"
    # Temporarily restore the two unmake_move marker strings that apply_pilot matches,
    # OR better: apply Pilot 1 non-unmake edits directly + adapt unmake_move cleanly!
    # Actually: apply_v2 calls apply_pilot -> let's just match L1+L2's exact unmake_move text!
    # Easiest zero-duplication way: temporarily give apply_pilot the exact marker it expects
    # ONLY for the 2 lines in unmake_move, then restore L2's `btst #11,%d3` & `jmp (%a0)`!
    bp.edit(hot,
            "\tbtst #11,%d3\n\tbne.w\t.um_castle\n\n.um_cap_chk:\n\tmove.b\t2(%a1), %d4\t\t| u->captured\n\tbeq.s\t.um_done\n\n\tmoveq\t#0, %d0",
            "\tbtst\t#3, %d3\n\tbne.w\t.um_castle\n\n.um_cap_chk:\n\tmove.b\t2(%a1), %d4\t\t| u->captured\n\tbeq.s\t.um_done\n\n\tmoveq\t#0, %d0")
    bp.edit(hot,
            ".um_done:\n\tjmp (%a0)\n.l2_public:\n\tmovem.l\t(%sp)+, %d2-%d4/%a2/%a4",
            ".um_done:\n\tmovem.l\t(%sp)+, %d2-%d4/%a2/%a4")

    # 2. Apply full smc_v2 (7 boot-generated RAM kernels + 11 Zero-NOP SMC sites)!
    bv2.apply_v2(src)

    # 3. Restore L2's `jmp (%a0)` + `.l2_public:` AND `btst #11, %d3` in `.um_castle_slow`!
    bp.edit(hot,
            ".um_done:\n\tmovem.l\t(%sp)+, %d2-%d4/%a2/%a4",
            ".um_done:\n\tjmp (%a0)\n.l2_public:\n\tmovem.l\t(%sp)+, %d2-%d4/%a2/%a4")
    bp.edit(hot,
            ".um_castle_slow:\n\tmove.b\t%d0, 0(%a4, %d4.w)\n\tbtst\t#3, %d3",
            ".um_castle_slow:\n\tmove.b\t%d0, 0(%a4, %d4.w)\n\tbtst\t#11, %d3")

    # 4. Upgrade L2 `.ur_entry` and L1 `.l1_scan` with 3 extra Zero-NOP SMC sites!
    bp.edit(hot,
            ".ur_entry:\n"
            "\tsubq.w #1,454(%a5)\n"
            "\tmove.l 450(%a5),%d0\n"
            "\tbeq.s .ur_noacc\n"
            "\tmove.l %d0,%a2\n"
            "\tlea -ACC_SIZE(%a2),%a2\n"
            "\tmove.l %a2,450(%a5)\n"
            ".ur_noacc:",
            ".ur_entry:\n"
            "\tsubq.w #1,454(%a5)\n"
            "smc_ur_acc:\n"
            "\tsubi.l #ACC_SIZE,450(%a5)\t| ZERO-NOP SMC bit 0!\n"
            ".ur_noacc:")
    bp.edit(hot,
            ".l1_scan:\n"
            "\ttst.b %d1\n"
            "\tbne.s .l1_white\n"
            "\tmoveq #9,%d0\n"
            "\tcmp.b 17(%a3,%d6.w),%d0\n"
            "\tbeq.s .l1_pawn\n"
            "\tcmp.b 15(%a3,%d6.w),%d0\n"
            "\tbeq.s .l1_pawn\n"
            "\tmoveq #0,%d7\n"
            "\tmove.b 33(%a2),%d7\n"
            "\tlea 16(%a2),%a2\n"
            "\tbra.s .l1_np\n"
            ".l1_pawn:\n"
            "\tmoveq #1,%d0\n"
            "\trts\n"
            ".l1_white:\n"
            "\tmoveq #1,%d0\n"
            "\tcmp.b -17(%a3,%d6.w),%d0\n"
            "\tbeq.s .l1_pawn\n"
            "\tcmp.b -15(%a3,%d6.w),%d0\n"
            "\tbeq.s .l1_pawn\n"
            "\tmoveq #0,%d7\n"
            "\tmove.b 32(%a2),%d7",
            ".l1_scan:\n"
            "\ttst.b %d1\n"
            "\tbne.s .l1_white\n"
            "smc_l1_b:\n"
            "\tmoveq #9,%d0\n"
            "\tcmp.b 17(%a3,%d6.w),%d0\n"
            "\tbeq.s .l1_pawn\n"
            "\tcmp.b 15(%a3,%d6.w),%d0\n"
            "\tbeq.s .l1_pawn\n"
            ".l1_b_np:\n"
            "\tmoveq #0,%d7\n"
            "\tmove.b 33(%a2),%d7\n"
            "\tlea 16(%a2),%a2\n"
            "\tbra.s .l1_np\n"
            ".l1_pawn:\n"
            "\tmoveq #1,%d0\n"
            "\trts\n"
            ".l1_white:\n"
            "smc_l1_w:\n"
            "\tmoveq #1,%d0\n"
            "\tcmp.b -17(%a3,%d6.w),%d0\n"
            "\tbeq.s .l1_pawn\n"
            "\tcmp.b -15(%a3,%d6.w),%d0\n"
            "\tbeq.s .l1_pawn\n"
            ".l1_w_np:\n"
            "\tmoveq #0,%d7\n"
            "\tmove.b 32(%a2),%d7")
    bp.edit(hot,
            ".mm_ply_slow:\n"
            "\tmove.w\t%d0, 454(%a5)\n"
            "\tcmp.w\t#512, %d0\n"
            "\tbhs.w\t.mm_nohist\n"
            "\tbra.w\t.mm_ply_go\n"
            "\t.size\tmake_move_fast, .-make_move_fast",
            ".mm_ply_slow:\n"
            "\tmove.w\t%d0, 454(%a5)\n"
            "\tcmp.w\t#512, %d0\n"
            "\tbhs.w\t.mm_nohist\n"
            "\tbra.w\t.mm_ply_go\n"
            ".ur_acc_slow:\n"
            "\ttst.l\t450(%a5)\n"
            "\tbeq.w\t.ur_noacc\n"
            "\tsubi.l\t#ACC_SIZE, 450(%a5)\n"
            "\tbra.w\t.ur_noacc\n"
            "\t.size\tmake_move_fast, .-make_move_fast")

    # Replace 11-site smc_apply_mask table with 14-site table!
    bp.edit_span(hot,
                 "| ============================================================================\n| 11-site PC-relative Zero-NOP Root-Time SMC engine",
                 "\t.size\tsmc_apply_mask, .-smc_apply_mask\n",
                 SMC_V2_L1L2_TAIL_ASM)

    # 5. Compile jit68k.c at -O2 (fast boot inside compressed CODE 2!) + apply §19!
    bp.edit(src / "mac/CMakeLists.txt",
            'set_source_files_properties(jit68k.c PROPERTIES COMPILE_FLAGS "-Os")',
            'set_source_files_properties(jit68k.c PROPERTIES COMPILE_FLAGS "-O2")')
    bs19.apply_s19(src)


def build_arm(arm: str):
    OUT.mkdir(parents=True, exist_ok=True)
    folder = OUT / arm
    if folder.exists():
        shutil.rmtree(folder)
    mac_flags = list(bp.BASE_FLAGS) + ["-DSMC_ROOT"]
    if arm.endswith("-mem"):
        mac_flags.append("-DMEMDIAG")
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        apply_v2_l1l2_s19(src)
        old_rlen, new_rlen, stats, _ = bs19.compile_arm_s19(src, folder, list(bp.BASE_FLAGS), mac_flags)
    free_b = bp.hfs_free_bytes(folder / "mac.dsk")
    print(f"\n=== Built {arm} ===")
    print(f"  Uncompressed rsrc : {old_rlen:,} B")
    print(f"  Compressed rsrc   : {new_rlen:,} B (vs locked 3.4: {new_rlen - 156507:+d} B!!)")
    for rid, (raw_sz, comp_sz) in stats.items():
        print(f"  CODE {rid} DEFLATE   : {raw_sz:,} B -> {comp_sz:,} B (saved {raw_sz - comp_sz:,} B)")
    print(f"  Free HFS space    : {free_b:,} B ({free_b // 512} blocks = {free_b / 1024:.2f} KiB FREE!!)")
    return folder


def main():
    skip_build = "--skip-build" in sys.argv
    f_main = OUT / "s19_v2_l1l2"
    f_mem  = OUT / "s19_v2_l1l2-mem"
    if not skip_build or not f_main.exists():
        f_main = build_arm("s19_v2_l1l2")
    if not skip_build or not f_mem.exists():
        f_mem  = build_arm("s19_v2_l1l2-mem")

    # 1. MEMDIAG + cold boot + post-pawnless safety check
    w = guest.HeraclesMacWorker(str(f_mem / "mac.dsk"), core="jit")
    try:
        w._cmd("RUN 60")  # ensure NewWindow + draw_board() wrote diag[9..10]
        bt = struct.unpack(">I", w._peek_bytes(0x016A, 4))[0]
        d = struct.unpack(">11I", w._peek_bytes(w.mb_addr + 0xC4, 44))
        print(f"\n=== MEMDIAG s19_v2_l1l2-mem ===")
        print(f"  boot_plus_60={bt} ticks (cold_boot ~{bt-60}, bar <= 2400) | tt={w.tt_bytes:,} | flags={d[8]}")
        print(f"  after_edges : FreeMem={d[6]:,} B | MaxBlock={d[7]:,} B")
        print(f"  post-window : FreeMem={d[9]:,} B | MaxBlock={d[10]:,} B (bar > 122,880 B!)")
        assert (bt - 60) <= 2400 and w.tt_bytes == 2097152 and d[9] > 122880 and d[10] > 122880 and d[8] == 1
    finally:
        w.close()

    # 2. Strict Tier-1 --core interp: 51/51 special-* searches + post-pawnless Kiwipete perft!
    tp.run_interp_specials("s19_v2_l1l2", f_main / "mac.dsk")
    w = guest.HeraclesMacWorker(str(f_main / "mac.dsk"), core="jit")
    try:
        w.set_fen("4k3/8/8/8/8/8/8/4K2R w - - 0 1")  # mask = 0x1F (pawnless, no-castle!)
        w.search(max_nodes=200)
        w.set_fen("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
        p1, p2, p3 = w.perft(1)[0], w.perft(2)[0], w.perft(3)[0]
        ev = w.eval_pos()
        assert (p1, p2, p3) == (48, 2039, 97862) and ev == 3, f"Safety fail: {(p1,p2,p3,ev)}"
        print(f"  Post-0x1F safety check: Kiwipete perft=(48,2039,97862) eval={ev} PASS!")
    finally:
        w.close()

    # 3. FULL 299-submission 3-suite JIT benchmark (20,465,055 nodes)!
    print("\n=== Full 299-Submission 3-Suite Benchmark (s19_v2_l1l2 vs locked 3.4) ===", flush=True)
    t0 = time.time()
    w = guest.HeraclesMacWorker(str(f_main / "mac.dsk"), core="jit")
    res = {}
    tot_subs = 0
    try:
        for suite, nodes, lines, _ in guest.check.suites():
            if suite.startswith("special-"):
                continue
            ref = bench.trace(V34_PROBE, nodes, lines)
            guest.REF[suite] = ref
            tks = guest.drive(w, suite, nodes, lines)
            res[suite] = tks
            tot_subs += len(ref)
            print(f"  {suite:10s}: {len(ref):3d} subs, {tks:9,d} ticks  [100% BIT-EXACT!]", flush=True)
    finally:
        w.close()
    tot = sum(res.values())
    ref34 = {"ordinary": 819419, "late": 1094795, "second": 884216}
    tot34 = sum(ref34.values())
    print("\n" + "=" * 74)
    print(f"SEALED FULL 299-SUBMISSION RESULT (20,465,055 nodes, {time.time()-t0:.1f}s)")
    print("=" * 74)
    for k in ("ordinary", "late", "second"):
        print(f"  {k:10s}: {res[k]:9,d} vs 3.4 {ref34[k]:9,d} ({res[k]-ref34[k]:+8,d} ticks, {100*(ref34[k]/res[k]-1):+.3f}%)")
    print(f"  {'TOTAL':10s}: {tot:9,d} vs 3.4 {tot34:9,d} ({tot-tot34:+8,d} ticks, {100*(tot34/tot-1):+.4f}%!!)")
    (OUT / "s19_v2_l1l2_full299.json").write_text(json.dumps({
        "arm": "s19_v2_l1l2",
        "submissions": tot_subs,
        "ticks": res,
        "total_ticks": tot,
        "locked34_ticks": ref34,
        "locked34_total": tot34,
        "gain_pct": round(100.0 * (tot34 / tot - 1.0), 4),
    }, indent=2))


if __name__ == "__main__":
    main()
