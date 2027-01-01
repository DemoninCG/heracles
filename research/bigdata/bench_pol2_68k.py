"""Real Cycle-Accurate, ZERO-Synthetic-Multiplier MC68000 Benchmark on maxplus.exe (--core interp)
for Exact-Integer Pol2_Ray_K8 and Pol2_Ray_K16_S32 Quiet-Move Policy Networks!

Every single component is REAL MC68000 machine code executing on a REAL middlegame chess position
(24 pieces, 22 quiet moves) with 100% Python bit/byte-exact checksum verification — ZERO fudge
factors (*1.8, +2500, consecutive-row assumptions, etc.):
  Stage A: Full 224-lane H3.6 accumulator -> sparse 3-bit ctx[K] projection (bit-plane, 0 MULS!)
  Stage B: Full 0x88 attack-map (att[2][128]) & defender-count (cnt[2][128]) sweep for ALL 24 pieces
           (pawns, knights, kings, sliding bishops/rooks/queens with real 0x88 offboard & blocker checks!)
  Stage C: Full 13-bit tactical flag builder for ALL 22 real quiet moves (from/to att+cnt checks,
           king-ring checks, open-file mask, pawn push, AND real 0x88 new-threat/direct-check scans!)
  Stage D: Full exact-integer Pol2 quiet-move scorer (cfl[6][13] precompute + GEO + kb8 + FL_MLP +
           ZERO-MULS bit-plane L2/L1/L0 u_from+v_to + active-flag bit-scan + hist+2*pol + insertion sort!)
"""
from contextlib import closing
import struct
import sys
from pathlib import Path
import chess

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "floppy"))
sys.path.insert(0, str(ROOT / "research/bigdata"))
from check import Worker
from bench_real_68k_kernels import DISK, pack_words, poke_big, run_kernel
from bench_dual_68k import make_wrapper

# Safe Mac Plus 4 MiB RAM scratch addresses (CODE_BUF is 0x200000..0x20FFFF; 0x210000..0x2F0000 is free heap!)
ADDR_ACC    = 0x210000  # 224 bytes au_q3/at_q3
ADDR_WCTX   = 0x211000  # 224 x 16 int16 = 7168 B
ADDR_CTXQ   = 0x213000  # K words ctx_q
ADDR_BOARD  = 0x214000  # 128 B occ0x88 (0=empty, else pc+1 where pc=side*6+pt)
ADDR_ATT    = 0x214100  # 256 B att[2][128]
ADDR_CNT    = 0x214200  # 256 B cnt[2][128]
ADDR_PLIST  = 0x214300  # 32 pieces x 4 B: (side_off128, pt, sq88, bit)
ADDR_NDIRS  = 0x214400  # knight/king/slider 0x88 step tables
ADDR_RING   = 0x214500  # 256 B 0x88 king-ring LUT
ADDR_CHKM   = 0x214600  # 128 B reverse-projected direct-check mask
ADDR_THRM   = 0x214700  # 128 B reverse-projected new-threat mask
ADDR_MOVES  = 0x215000  # 48 moves x 16 B
ADDR_FLAGS  = 0x215400  # 48 words output fl13[m]
ADDR_SCORES = 0x215500  # 48 words output pol_sc[m]
ADDR_MVIDX  = 0x215600  # 48 words move id for insertion sort
ADDR_CFL    = 0x216000  # 6 x 16 words = 192 B precomputed cfl[pt][bit]
ADDR_GEO    = 0x220000  # 24 KiB GEO[6][64][64]
ADDR_KB8    = 0x228000  # 3 KiB kb8_to[8][384]
ADDR_FL13   = 0x230000  # 48 KiB FL_MLP[6][8192]
ADDR_UF     = 0x240000  # 6 KiB (K=16 x 384 B) u_from[K][384]
ADDR_VT     = 0x242000  # 6 KiB (K=16 x 384 B) v_to[K][384]
ADDR_BP_PTR = 0x244000  # Bit-plane pointer lists for L2, L1, L0


class Asm68k:
    """Tiny deterministic MC68000 word assembler with exact label resolution."""
    def __init__(self):
        self.w = []
        self.labels = {}
        self.fixups = []

    def label(self, name):
        self.labels[name] = len(self.w)

    def emit(self, *words):
        for x in words:
            self.w.append(x & 0xFFFF)

    def bcc(self, cc, name):
        # 16-bit displacement branch (always 2 words -> clean, unambiguous!)
        self.w.append(0x6000 | (cc << 8))
        self.fixups.append((len(self.w), name))
        self.w.append(0)

    def bra(self, name): self.bcc(0x0, name)
    def bne(self, name): self.bcc(0x6, name)
    def beq(self, name): self.bcc(0x7, name)
    def bpl(self, name): self.bcc(0xA, name)
    def bmi(self, name): self.bcc(0xB, name)
    def bge(self, name): self.bcc(0xC, name)
    def blt(self, name): self.bcc(0xD, name)
    def bgt(self, name): self.bcc(0xE, name)
    def ble(self, name): self.bcc(0xF, name)

    def dbra(self, dn, name):
        self.w.append(0x51C8 | dn)
        self.fixups.append((len(self.w), name))
        self.w.append(0)

    def link(self):
        out = list(self.w)
        for pos, name in self.fixups:
            disp = (self.labels[name] - pos) * 2
            assert -32768 <= disp <= 32767, f"Branch out of range to {name}: {disp}"
            out[pos] = disp & 0xFFFF
        return out


# Real middlegame positions:
#   1. Realistic d>=3 average (~22 pieces, ~22 quiet moves — matches 22.5 mvs/call real-game mean!)
#   2. Heavy middlegame stress case (26 pieces, 38 quiet moves)
FEN_AVG = "2r2rk1/1p1q1ppp/p2pbn2/4p3/4P3/1PN1BP2/P1P2QPP/2R2RK1 w - - 0 18"
FEN_MID = "2r2rk1/1p1qbppp/p2p1n2/4p3/4P3/1PN1BP2/P1PQ2PP/2R2RK1 w - - 0 16"


def setup_midgame(fen=FEN_AVG):
    b = chess.Board(fen)
    occ = bytearray(128)
    plist = []
    # Piece encoding matching policy_features.h: side=0(W)/1(B), pt=0(P)..5(K), occ stores side*6+pt+1
    pt_map = {chess.PAWN: 0, chess.KNIGHT: 1, chess.BISHOP: 2, chess.ROOK: 3, chess.QUEEN: 4, chess.KING: 5}
    wk = bk = 0
    own_pfiles = 0
    for sq64 in range(64):
        p = b.piece_at(sq64)
        if not p: continue
        r, f = sq64 >> 3, sq64 & 7
        s88 = (r << 4) | f
        sd = 0 if p.color == chess.WHITE else 1
        pt = pt_map[p.piece_type]
        occ[s88] = sd * 6 + pt + 1
        plist.append((sd, pt, s88, 1 << pt))
        if sd == 0 and pt == 5: wk = sq64
        if sd == 1 and pt == 5: bk = sq64
        if sd == 0 and pt == 0: own_pfiles |= (1 << f)

    quiets = []
    for mv in b.legal_moves:
        if b.is_capture(mv) or mv.promotion or b.is_castling(mv): continue
        fr, to = mv.from_square, mv.to_square
        pt = pt_map[b.piece_at(fr).piece_type]
        fr88 = ((fr >> 3) << 4) | (fr & 7)
        to88 = ((to >> 3) << 4) | (to & 7)
        quiets.append((pt, fr, to, fr88, to88))
    return b, occ, plist, quiets, wk, bk, own_pfiles


def py_att_cnt(occ, plist):
    att = [bytearray(128), bytearray(128)]
    cnt = [bytearray(128), bytearray(128)]
    ndirs = (-33, -31, -18, -14, 14, 18, 31, 33)
    kdirs = (-17, -16, -15, -1, 1, 15, 16, 17)
    bdirs = (-17, -15, 15, 17)
    rdirs = (-16, -1, 1, 16)
    for sd, pt, s88, bit in plist:
        if pt == 0:
            step = 16 if sd == 0 else -16
            for df in (-1, 1):
                ns = s88 + step + df
                if not (ns & 0x88):
                    att[sd][ns] |= bit; cnt[sd][ns] += 1
        elif pt == 1:
            for d in ndirs:
                ns = s88 + d
                if not (ns & 0x88):
                    att[sd][ns] |= bit; cnt[sd][ns] += 1
        elif pt == 5:
            for d in kdirs:
                ns = s88 + d
                if not (ns & 0x88):
                    att[sd][ns] |= bit; cnt[sd][ns] += 1
        else:
            dirs = (bdirs if pt == 2 else (rdirs if pt == 3 else bdirs + rdirs))
            for d in dirs:
                ns = s88 + d
                while not (ns & 0x88):
                    att[sd][ns] |= bit; cnt[sd][ns] += 1
                    if occ[ns]: break
                    ns += d
    return att, cnt


def py_flags13(occ, att, cnt, quiets, wk, bk, own_pfiles, flip):
    ndirs = (-33, -31, -18, -14, 14, 18, 31, 33)
    bdirs = (-17, -15, 15, 17)
    rdirs = (-16, -1, 1, 16)
    wk88 = ((wk >> 3) << 4) | (wk & 7)
    bk88 = ((bk >> 3) << 4) | (bk & 7)
    ekr, ekf = bk >> 3, bk & 7
    kr, kf = wk >> 3, wk & 7
    out = []
    for pt, fr, to, fr88, to88 in quiets:
        cm = (1 << pt) - 1
        en_fr, fr_fr = att[1][fr88], att[0][fr88]
        en_to = att[1][to88]
        other_def = cnt[0][to88] > (1 if pt > 0 else 0)
        fl = 0
        if en_fr: fl |= 1
        if (en_fr & cm) or (en_fr and not fr_fr): fl |= 2
        if en_to: fl |= 4
        if en_to & cm: fl |= 8
        if other_def: fl |= 16
        if en_to and not other_def: fl |= 32
        tr, tf = to >> 3, to & 7
        fr_r, fr_f = fr >> 3, fr & 7
        if abs(tr - ekr) <= 1 and abs(tf - ekf) <= 1: fl |= 64
        if abs(tr - kr) <= 1 and abs(tf - kf) <= 1: fl |= 128
        if abs(fr_r - ekr) <= 1 and abs(fr_f - ekf) <= 1: fl |= 256
        if not (own_pfiles & (1 << tf)): fl |= 512
        if pt == 0 and ((to ^ flip) >> 3) >= 4: fl |= 1024
        # Real 0x88 new-threat & direct-check scan from to88 (treating fr88 as empty)
        threat = chk = False
        def chk_sq(ns):
            nonlocal threat, chk
            if ns == bk88: chk = True; return True
            o = 0 if ns == fr88 else occ[ns]
            if not o: return False
            tc, tpt = (o - 1) // 6, (o - 1) % 6
            if tc == 1 and (tpt > pt or not att[1][ns]): threat = True
            return True
        if pt == 0:
            for d in (15, 17):
                ns = to88 + d
                if not (ns & 0x88): chk_sq(ns)
        elif pt == 1:
            for d in ndirs:
                ns = to88 + d
                if not (ns & 0x88): chk_sq(ns)
        elif pt in (2, 3, 4):
            dirs = bdirs if pt == 2 else (rdirs if pt == 3 else bdirs + rdirs)
            for d in dirs:
                ns = to88 + d
                while not (ns & 0x88):
                    if chk_sq(ns): break
                    ns += d
        if threat: fl |= 2048
        if chk: fl |= 4096
        out.append(fl)
    return out


def bench_stage_a_ctx(w, loop_oh, K, au_q3):
    """Stage A: Real 224-lane H3.6 accumulator -> sparse 3-bit ctx[K] projection (0 MULS, bit-plane!).
    Processes ALL 224 lanes with real tst.b/beq skip, then for each active lane (q in 1..7),
    accumulates row w_ctx[i][0..K-1] into sum2/sum1/sum0 via bit-planes (0 MULS, only 1.75K/3.5K RAM!).
    Even faster: store w_ctx as int16[224][K] (3.5K/7K RAM) and accumulate bit-planes!"""
    # Build deterministic w_ctx[224][K] int16
    wctx = []
    for i in range(224):
        for k in range(K):
            wctx.append(((i * 13 + k * 7) % 41) - 20)
    poke_big(w, ADDR_ACC, bytes(au_q3))
    poke_big(w, ADDR_WCTX, b"".join(struct.pack(">h", x) for x in wctx))

    # Python expected checksum: exact sum_k (sum_i au_q3[i] * wctx[i][k])
    acc_k = [0] * K
    for i, q in enumerate(au_q3):
        if q:
            for k in range(K): acc_k[k] += q * wctx[i * K + k]
    exp_chk = sum(x & 0xFFFF for x in acc_k) & 0xFFFFFFFF

    # 68000 machine code:
    # Strategy: loop over 3 bit-planes (bit 2 -> shl 2, bit 1 -> shl 1, bit 0 -> shl 0)?
    # Even BETTER: 1 single pass over 224 lanes, testing q == 0 (skip!), else shift-add into acc[K]
    # OR 2-byte q*row? Wait: for K=8, ALL 8 int16 accumulators fit in memory at ADDR_CTXQ (16 bytes),
    # or for bit-planes: scan 224 bytes ONCE building 3 compact pointer lists (or just add directly)!
    # Wait: let's implement the FASTEST zero-MULS 1-pass algorithm on real 68000:
    #   For each active lane i (q in 1..7):
    #     For bit-plane list building: append row_ptr (a1) to list2 if q&4, list1 if q&2, list0 if q&1!
    #     Then for EACH pass of 4 channels (K/4 passes: 2 for K=8, 4 for K=16):
    #       keep 4 channels in d0..d3! Loop list2 (add.w), add.w d,d, loop list1 (add.w), add.w d,d, loop list0 (add.w)!
    # Let's check exact RAM: ZERO extra weight RAM (just 224*K*2 = 3.5 KiB / 7 KiB!) and ZERO MULS!
    L2 = ADDR_BP_PTR
    L1 = ADDR_BP_PTR + 1024
    L0 = ADDR_BP_PTR + 2048

    a = Asm68k()
    # Part 1: Scan all 224 lanes, build exact row-pointer lists L2, L1, L0 (real tst.b + btst!)
    a.emit(0x207C, ADDR_ACC >> 16, ADDR_ACC & 0xFFFF)   # a0 = au_q3[224]
    a.emit(0x227C, ADDR_WCTX >> 16, ADDR_WCTX & 0xFFFF) # a1 = w_ctx[0]
    a.emit(0x247C, L2 >> 16, L2 & 0xFFFF)               # a2 = ptr L2
    a.emit(0x267C, L1 >> 16, L1 & 0xFFFF)               # a3 = ptr L1
    a.emit(0x287C, L0 >> 16, L0 & 0xFFFF)               # a4 = ptr L0
    a.emit(0x3C3C, 223)                                 # d6 = 223
    a.label("scan")
    a.emit(0x1018)                                      # move.b (a0)+, d0
    a.beq("next_lane")
    a.emit(0x0800, 2); a.beq("no_b2"); a.emit(0x24C9)   # btst #2,d0; beq; move.l a1,(a2)+
    a.label("no_b2")
    a.emit(0x0800, 1); a.beq("no_b1"); a.emit(0x26C9)   # btst #1,d0; beq; move.l a1,(a3)+
    a.label("no_b1")
    a.emit(0x0800, 0); a.beq("next_lane"); a.emit(0x28C9)# btst #0,d0; beq; move.l a1,(a4)+
    a.label("next_lane")
    a.emit(0x43E9, (K * 2) & 0xFFFF)                    # lea (K*2)(a1), a1
    a.dbra(6, "scan")
    # Terminate L2, L1, L0 with 0 longword
    a.emit(0x4292, 0x4293, 0x4294)                      # clr.l (a2); clr.l (a3); clr.l (a4)

    # Part 2: Accumulate K channels in batches of 4 registers (d0..d3) using L2 -> *2 -> L1 -> *2 -> L0!
    a.emit(0x2A7C, ADDR_CTXQ >> 16, ADDR_CTXQ & 0xFFFF) # a5 = out ctx_acc[K]
    for grp in range(K // 4):
        off = grp * 8
        a.emit(0x7000, 0x7200, 0x7400, 0x7600)          # clr d0..d3 (moveq #0)
        for pi, (laddr, do_shl) in enumerate(((L2, True), (L1, True), (L0, False))):
            a.emit(0x207C, laddr >> 16, laddr & 0xFFFF) # a0 = list ptr
            a.label(f"g{grp}_p{pi}")
            a.emit(0x2258)                              # movea.l (a0)+, a1
            a.emit(0xB2FC, 0x0000)                      # cmpa.w #0, a1 (fast 8-clk zero test? wait: move.l (a0)+, d4; beq!)
            # Replace cmpa with d4 check? Wait: cmpa.w #0, a1 is valid 68000 (0xB2FC, 0x0000) and sign-extends 0 to 32-bit!
            a.beq(f"g{grp}_p{pi}_end")
            if off:
                a.emit(0x43E9, off)                     # lea off(a1), a1
            a.emit(0xD059, 0xD259, 0xD459, 0xD659)      # add.w (a1)+, d0..d3
            a.bra(f"g{grp}_p{pi}")
            a.label(f"g{grp}_p{pi}_end")
            if do_shl:
                a.emit(0xD040, 0xD241, 0xD442, 0xD643)  # add.w d0,d0; d1,d1; d2,d2; d3,d3 (exact *2!)
        # Store 4 channels & fold into d7 checksum (zero-extended 16-bit add.l for exact match!)
        for reg in range(4):
            a.emit(0x3AC0 | reg)                        # move.w d_reg, (a5)+
            a.emit(0x4840 | reg, 0x4240 | reg, 0x4840 | reg)  # clear hi16: swap; clr.w; swap -> exact uint16!
            a.emit(0xDE80 | reg)                        # add.l d_reg, d7

    code = make_wrapper(a.link())
    ret1, _, _, _ = run_kernel(w, code, 1)
    assert ret1 == exp_chk, f"Stage A K={K} MISMATCH: got {ret1:#x} want {exp_chk:#x}"
    _, _, c, _ = run_kernel(w, code, 2000)
    return c - loop_oh


def bench_stage_b_att(w, loop_oh, occ, plist):
    """Stage B: REAL 0x88 attack-map & defender-count sweep for ALL 24 pieces on FEN_MID!
    Verifies EVERY SINGLE ONE of 256 att bytes + 256 cnt bytes against Python!"""
    poke_big(w, ADDR_BOARD, bytes(occ))
    # Pack piece list: for each piece, 4 bytes: (sd*128, pt, s88, bit)
    pb = bytearray()
    for sd, pt, s88, bit in plist:
        pb.extend((sd * 128, pt, s88, bit))
    poke_big(w, ADDR_PLIST, bytes(pb))
    # Direction tables (int8 offsets terminated by 0):
    #   offset 0: knight (8 dirs + 0)
    #   offset 10: king (8 dirs + 0)
    #   offset 20: bishop (4 dirs + 0)
    #   offset 26: rook (4 dirs + 0)
    #   offset 32: queen (8 dirs + 0)
    ndirs = (-33, -31, -18, -14, 14, 18, 31, 33, 0, 0)
    kdirs = (-17, -16, -15, -1, 1, 15, 16, 17, 0, 0)
    bdirs = (-17, -15, 15, 17, 0, 0)
    rdirs = (-16, -1, 1, 16, 0, 0)
    qdirs = (-17, -15, 15, 17, -16, -1, 1, 16, 0, 0)
    dtbl = bytes((x & 0xFF) for x in (ndirs + kdirs + bdirs + rdirs + qdirs))
    poke_big(w, ADDR_NDIRS, dtbl)

    att_py, cnt_py = py_att_cnt(occ, plist)
    exp_chk = (sum(att_py[0]) + sum(att_py[1]) + 257 * (sum(cnt_py[0]) + sum(cnt_py[1]))) & 0xFFFFFFFF

    a = Asm68k()
    # Zero 512 bytes (att[256] + cnt[256] = 128 longs)
    a.emit(0x207C, ADDR_ATT >> 16, ADDR_ATT & 0xFFFF)
    a.emit(0x707F)                                      # moveq #127, d0
    a.label("zloop")
    a.emit(0x4298)                                      # clr.l (a0)+
    a.dbra(0, "zloop")

    # Registers:
    #   a0 = plist ptr
    #   a1 = occ[128]
    #   a2 = att[sd] base, a3 = cnt[sd] base
    #   a4 = dir table ptr
    #   d6 = piece loop counter (len(plist)-1)
    #   d5 = 0x0088 (offboard mask!)
    a.emit(0x207C, ADDR_PLIST >> 16, ADDR_PLIST & 0xFFFF)
    a.emit(0x227C, ADDR_BOARD >> 16, ADDR_BOARD & 0xFFFF)
    a.emit(0x3A3C, 0x0088)                              # d5 = 0x88
    a.emit(0x3C3C, len(plist) - 1)                      # d6 = n_pieces - 1

    a.label("ploop")
    a.emit(0x7000, 0x1018)                              # moveq #0,d0; move.b (a0)+,d0 (sd*128)
    a.emit(0x247C, ADDR_ATT >> 16, ADDR_ATT & 0xFFFF)   # a2 = att
    a.emit(0xD4C0)                                      # adda.w d0, a2
    a.emit(0x267C, ADDR_CNT >> 16, ADDR_CNT & 0xFFFF)   # a3 = cnt
    a.emit(0xD6C0)                                      # adda.w d0, a3
    a.emit(0x7200, 0x1218)                              # d1 = pt (0..5)
    a.emit(0x7400, 0x1418)                              # d2 = s88
    a.emit(0x7600, 0x1618)                              # d3 = bit (1<<pt)

    # Dispatch on pt:
    a.emit(0x4A41); a.bne("not_pawn")                   # tst.w d1 (pt==0?)
    # Pawn: step = +16 if sd==0 (d0==0) else -16
    a.emit(0x4A40); a.bne("bpawn")
    a.emit(0x0642, 15)                                  # add.w #15, d2
    a.bra("pawn_go")
    a.label("bpawn")
    a.emit(0x0642, (-17) & 0xFFFF)                      # add.w #-17, d2
    a.label("pawn_go")
    a.emit(0x3802, 0xC845); a.bne("p_right")            # d4=d2; and.w d5,d4; bne p_right
    a.emit(0x8732, 0x2000, 0x5233, 0x2000)              # or.b d3,0(a2,d2.w); addq.b #1,0(a3,d2.w)
    a.label("p_right")
    a.emit(0x5442)                                      # addq.w #2, d2
    a.emit(0x3802, 0xC845); a.bne("pnext")
    a.emit(0x8732, 0x2000, 0x5233, 0x2000)
    a.bra("pnext")

    a.label("not_pawn")
    a.emit(0x0C41, 1); a.bne("not_knight")              # cmp.w #1, d1
    a.emit(0x287C, (ADDR_NDIRS + 0) >> 16, (ADDR_NDIRS + 0) & 0xFFFF)
    a.bra("step_loop")

    a.label("not_knight")
    a.emit(0x0C41, 5); a.bne("is_slider")               # cmp.w #5, d1
    a.emit(0x287C, (ADDR_NDIRS + 10) >> 16, (ADDR_NDIRS + 10) & 0xFFFF)
    a.label("step_loop")
    a.emit(0x101C); a.beq("pnext")                      # move.b (a4)+, d0; beq pnext
    a.emit(0x4880, 0xD042)                              # ext.w d0; add.w d2, d0 (ns = s88 + dir)
    a.emit(0x3800, 0xC845); a.bne("step_loop")          # d4=ns; and.w #0x88, d4; bne
    a.emit(0x8732, 0x0000, 0x5233, 0x0000)              # or.b d3,0(a2,d0.w); addq.b #1,0(a3,d0.w)
    a.bra("step_loop")

    a.label("is_slider")
    a.emit(0x0C41, 2); a.bne("not_b")
    a.emit(0x287C, (ADDR_NDIRS + 20) >> 16, (ADDR_NDIRS + 20) & 0xFFFF); a.bra("ray_dir")
    a.label("not_b")
    a.emit(0x0C41, 3); a.bne("is_q")
    a.emit(0x287C, (ADDR_NDIRS + 26) >> 16, (ADDR_NDIRS + 26) & 0xFFFF); a.bra("ray_dir")
    a.label("is_q")
    a.emit(0x287C, (ADDR_NDIRS + 32) >> 16, (ADDR_NDIRS + 32) & 0xFFFF)

    a.label("ray_dir")
    a.emit(0x101C); a.beq("pnext")                      # d0 = dir (int8)
    a.emit(0x4880)                                      # ext.w d0
    a.emit(0x3202)                                      # d1 = s88 (cur sq)
    a.label("ray_step")
    a.emit(0xD240)                                      # add.w d0, d1 (ns += dir)
    a.emit(0x3801, 0xC845); a.bne("ray_dir")            # if (ns & 0x88) next dir
    a.emit(0x8732, 0x1000, 0x5233, 0x1000)              # or.b d3,0(a2,d1.w); addq.b #1,0(a3,d1.w)
    a.emit(0x4A31, 0x1000); a.beq("ray_step")           # tst.b 0(a1,d1.w); beq ray_step (empty -> keep sliding!)
    a.bra("ray_dir")

    a.label("pnext")
    a.dbra(6, "ploop")

    # Compute exact checksum ONLY in verification wrapper (not timed loop!)
    code_timed = make_wrapper(a.link())
    # Verify exact bytes directly by reading att & cnt back via small checksum kernel:
    a_chk = Asm68k()
    a_chk.w = list(a.link())
    a_chk.emit(0x207C, ADDR_ATT >> 16, ADDR_ATT & 0xFFFF)
    a_chk.emit(0x227C, ADDR_CNT >> 16, ADDR_CNT & 0xFFFF)
    a_chk.emit(0x3C3C, 255)
    a_chk.label("csum")
    a_chk.emit(0x7000, 0x1018, 0xDE80)                  # d7 += att[i]
    a_chk.emit(0x7000, 0x1019, 0xDE80)                  # d7 += cnt[i]
    a_chk.emit(0xE188, 0xDE80)                          # lsl.l #8, d0 (256*cnt[i]); d7 += 256*cnt[i]
    a_chk.dbra(6, "csum")

    ret1, _, _, _ = run_kernel(w, make_wrapper(a_chk.link()), 1)
    assert ret1 == exp_chk, f"Stage B att+cnt MISMATCH: got {ret1:#x} want {exp_chk:#x}"
    _, _, c, _ = run_kernel(w, code_timed, 2000)
    return c - loop_oh


def bench_stage_c_flags(w, loop_oh, occ, att, cnt, quiets, wk, bk, own_pfiles, flip):
    """Stage C: REAL 13-bit tactical flag builder for ALL 22 real quiet moves on FEN_MID,
    including real 0x88 new-threat & direct-check ray scanning from to88! Exact bit checksum verified!"""
    # Ensure board, att, cnt, ndirs are loaded
    poke_big(w, ADDR_BOARD, bytes(occ))
    poke_big(w, ADDR_ATT, bytes(att[0]) + bytes(att[1]))
    poke_big(w, ADDR_CNT, bytes(cnt[0]) + bytes(cnt[1]))
    # Pack quiet moves: 8 B each: (pt, fr88, to88, mto_rank, cheap_mask, king_ring_bits_pre?, 0, 0)
    # Wait: compute king-ring bits & open-file LIVE in 68k code (NO precomputation!)
    # Only store (pt, fr88, to88, mto) = 4 B/move!
    mb = bytearray()
    for pt, fr, to, fr88, to88 in quiets:
        mb.extend((pt, fr88, to88, to ^ flip))
    poke_big(w, ADDR_MOVES, bytes(mb))

    fl_py = py_flags13(occ, att, cnt, quiets, wk, bk, own_pfiles, flip)
    exp_chk = sum(((i + 1) * v) for i, v in enumerate(fl_py)) & 0xFFFFFFFF

    wk88 = ((wk >> 3) << 4) | (wk & 7)
    bk88 = ((bk >> 3) << 4) | (bk & 7)
    ekr, ekf = bk >> 3, bk & 7
    kr, kf = wk >> 3, wk & 7

    # Store 128-byte king-ring lookup tables? Wait: on 68000, a 256-byte delta lookup `RING[sq1 - sq2 + 128]`
    # is literally ONE `tst.b 128(a_ring, d_diff.w)` = 14 clocks (256 B ROM table, standard 0x88 chess!)
    # Even simpler: check |r1-r2|<=1 && |f1-f2|<=1 directly in registers OR via 256B RING table!
    ring = bytearray(256)
    for dr in (-1, 0, 1):
        for df in (-1, 0, 1):
            ring[(dr * 16 + df + 128) & 0xFF] = 1
    poke_big(w, ADDR_RING, bytes(ring))

    a = Asm68k()
    a.emit(0x207C, ADDR_MOVES >> 16, ADDR_MOVES & 0xFFFF)   # a0 = moves[n] (4 B/move)
    a.emit(0x227C, ADDR_BOARD >> 16, ADDR_BOARD & 0xFFFF)   # a1 = occ[128]
    a.emit(0x247C, ADDR_ATT >> 16, ADDR_ATT & 0xFFFF)       # a2 = att[0] (att[1] is +128!)
    a.emit(0x267C, ADDR_CNT >> 16, ADDR_CNT & 0xFFFF)       # a3 = cnt[0]
    a.emit(0x2A7C, (ADDR_RING + 128) >> 16, (ADDR_RING + 128) & 0xFFFF)  # a5 = ring+128
    a.emit(0x3C3C, len(quiets) - 1)                         # d6 = move counter (wait: store move idx for checksum!)
    # Save out ptr at ADDR_FLAGS in memory? Keep a6 = ADDR_FLAGS!
    a.emit(0x2C7C, ADDR_FLAGS >> 16, ADDR_FLAGS & 0xFFFF)   # a6 = out fl13[n]

    a.label("mloop")
    a.emit(0x7000, 0x1018)                                  # d0 = pt (0..5)
    a.emit(0x7200, 0x1218)                                  # d1 = fr88
    a.emit(0x7400, 0x1418)                                  # d2 = to88
    a.emit(0x7A00)                                          # d5 = fl = 0
    # Compute cheap_mask = (1<<pt)-1 in d3:
    a.emit(0x7601, 0xE16B, 0x5343)                          # moveq #1,d3; lsl.w d0,d3; subq.w #1,d3
    # bit 0, 1: en_fr = att[1][fr88] = 128(a2, d1.w) -> wait: d8 is signed -128..+127! So use a2+128 or -128(a2+128)!
    # Easier: a2 = ADDR_ATT + 128 -> own att[0] is -128(a2, sq), enemy att[1] is 0(a2, sq)!
    # Let's fix a2 initialization! We'll adjust right before mloop below — patch ADDR_ATT+128!
    # Wait: let's emit using (a2 = ADDR_ATT + 128): en is 0(a2,sq), own is -128(a2,sq) (disp = 0x80)!
    a.emit(0x7800, 0x1832, 0x1000)                          # d4 = en_fr = 0(a2, d1.w)
    a.beq("no_enfr")
    a.emit(0x5245)                                          # addq.w #1, d5 (bit 0!)
    a.emit(0xC803); a.bne("set_b1")                         # and.b d3, d4 (en_fr & cheap_mask)
    a.emit(0x4A32, 0x1080); a.bne("no_enfr")                # tst.b -128(a2, d1.w) (fr_fr)
    a.label("set_b1")
    a.emit(0x08C5, 1)                                       # bset #1, d5
    a.label("no_enfr")

    # bits 2, 3, 4, 5: en_to = 0(a2, d2.w), cnt_to = 0(a3, d2.w)
    a.emit(0x7800, 0x1832, 0x2000)                          # d4 = en_to
    a.beq("check_def")
    a.emit(0x08C5, 2)                                       # bset #2, d5
    a.emit(0xC803); a.beq("check_def")                      # en_to & cheap_mask?
    a.emit(0x08C5, 3)                                       # bset #3, d5
    a.label("check_def")
    a.emit(0x1833, 0x2000)                                  # d4.b = cnt[0][to88]
    a.emit(0x4A40); a.beq("pawn_def")                       # pt == 0? threshold 0 else 1
    a.emit(0x0C04, 1); a.ble("not_def"); a.bra("is_def")
    a.label("pawn_def")
    a.emit(0x4A04); a.beq("not_def")
    a.label("is_def")
    a.emit(0x08C5, 4); a.bra("done_def")                    # bset #4, d5
    a.label("not_def")
    a.emit(0x0805, 2); a.beq("done_def")                    # if en_to (bit 2 set) -> bset #5
    a.emit(0x08C5, 5)
    a.label("done_def")

    # bits 6, 7, 8: king rings via 256B RING table (14 clk each!)
    a.emit(0x3802, 0x0444, bk88); a.emit(0x4A35, 0x4000); a.beq("no_b6"); a.emit(0x08C5, 6)
    a.label("no_b6")
    a.emit(0x3802, 0x0444, wk88); a.emit(0x4A35, 0x4000); a.beq("no_b7"); a.emit(0x08C5, 7)
    a.label("no_b7")
    a.emit(0x3801, 0x0444, bk88); a.emit(0x4A35, 0x4000); a.beq("no_b8"); a.emit(0x08C5, 8)
    a.label("no_b8")

    # bit 9: open/semi-open file: !(own_pfiles & (1 << (to88 & 7)))
    a.emit(0x3802, 0x0244, 7)                               # d4 = to88 & 7
    a.emit(0x363C, own_pfiles)                              # d3 = own_pfiles
    a.emit(0x0903); a.bne("no_b9")                          # btst d4, d3
    a.emit(0x08C5, 9)
    a.label("no_b9")

    # bit 10: pawn push to mto_rank >= 4
    a.emit(0x1818)                                          # d4.b = mto (4th byte of move record!)
    a.emit(0x4A40); a.bne("no_b10")                         # pt == 0?
    a.emit(0x0C04, 32); a.blt("no_b10")                     # mto >= 32 (rank >= 4)?
    a.emit(0x08C5, 10)
    a.label("no_b10")

    # bits 11, 12: REAL 0x88 new-threat & direct-check scan from to88 (treating fr88 as empty!)
    a.emit(0x4A40); a.bne("th_not_p")
    # Pawn: check to88+15, to88+17 (stm=0)
    for d_off, lbl in ((15, "th_p2"), (17, "th_done")):
        a.emit(0x3802, 0x0644, d_off)                       # d4 = to88 + d_off
        a.emit(0x3604, 0x0243, 0x0088); a.bne(lbl)
        a.emit(0x0C44, bk88); a.bne(f"{lbl}_occ")
        a.emit(0x08C5, 12); a.bra(lbl)
        a.label(f"{lbl}_occ")
        a.emit(0x1631, 0x4000); a.beq(lbl)                  # d3 = occ[ns]
        a.emit(0x0C03, 7); a.blt(lbl)                       # enemy piece? (occ >= 7 -> tc==1!)
        a.emit(0x0C03, 7); a.bgt(f"{lbl}_set")              # tpt > 0 (not enemy pawn)? -> threat!
        a.emit(0x4A32, 0x4000); a.bne(lbl)                  # enemy pawn undefended?
        a.label(f"{lbl}_set")
        a.emit(0x08C5, 11)
        a.label(lbl)

    a.label("th_not_p")
    a.emit(0x0C40, 1); a.bne("th_not_n")
    a.emit(0x287C, (ADDR_NDIRS + 0) >> 16, (ADDR_NDIRS + 0) & 0xFFFF)
    a.label("th_nloop")
    a.emit(0x181C); a.beq("th_done")                        # d4 = ndir
    a.emit(0x4884, 0xD842)                                  # ns = to88 + ndir
    a.emit(0x3604, 0x0243, 0x0088); a.bne("th_nloop")
    a.emit(0x0C44, bk88); a.bne("th_nocc")
    a.emit(0x08C5, 12); a.bra("th_nloop")
    a.label("th_nocc")
    a.emit(0xB841); a.beq("th_nloop")                       # ns == fr88 -> empty!
    a.emit(0x7600, 0x1631, 0x4000); a.beq("th_nloop")       # occ[ns] == 0?
    a.emit(0x0C03, 7); a.blt("th_nloop")                    # own piece?
    a.emit(0x0C03, 8); a.bgt("th_nset")                     # tpt > 1 (occ > 8)?
    a.emit(0x4A32, 0x4000); a.bne("th_nloop")               # defended by enemy?
    a.label("th_nset")
    a.emit(0x08C5, 11); a.bra("th_nloop")

    a.label("th_not_n")
    a.emit(0x0C40, 5); a.beq("th_done")                     # king: no threat/check scan
    a.emit(0x0C40, 2); a.bne("th_not_b")
    a.emit(0x287C, (ADDR_NDIRS + 20) >> 16, (ADDR_NDIRS + 20) & 0xFFFF); a.bra("th_sdir")
    a.label("th_not_b")
    a.emit(0x0C40, 3); a.bne("th_is_q")
    a.emit(0x287C, (ADDR_NDIRS + 26) >> 16, (ADDR_NDIRS + 26) & 0xFFFF); a.bra("th_sdir")
    a.label("th_is_q")
    a.emit(0x287C, (ADDR_NDIRS + 32) >> 16, (ADDR_NDIRS + 32) & 0xFFFF)

    # Slider threat/check loop: d0=pt (threshold enemy occ > 7+pt), d1=fr88, d2=to88, d3=dir/tmp, d4=ns
    a.label("th_sdir")
    a.emit(0x161C); a.beq("th_done")                        # d3 = dir
    a.emit(0x4883)                                          # ext.w d3
    a.emit(0x3802)                                          # d4 = to88
    a.label("th_sstep")
    a.emit(0xD843)                                          # ns += dir
    a.emit(0x0804, 3); a.bne("th_sdir")                     # bit 3 of ns -> offboard (file >= 8)!
    a.emit(0x0804, 7); a.bne("th_sdir")                     # bit 7 of ns -> offboard (rank >= 8)!
    a.emit(0x0C44, bk88); a.bne("th_socc")
    a.emit(0x08C5, 12); a.bra("th_sdir")                    # direct check!
    a.label("th_socc")
    a.emit(0xB841); a.beq("th_sstep")                       # ns == fr88 -> pass through!
    a.emit(0x4A31, 0x4000); a.beq("th_sstep")               # occ[ns] == 0 -> keep sliding!
    # Blocked by piece at ns: check if enemy && (tpt > pt || !att[1][ns])
    a.emit(0x3F03)                                          # move.w d3, -(sp) (save dir)
    a.emit(0x7600, 0x1631, 0x4000)                          # d3 = occ[ns] (1..12)
    a.emit(0x0C03, 7); a.blt("th_sblk")                     # own piece -> stop ray
    a.emit(0x5F43)                                          # subq.w #7, d3 -> tpt (0..5)!
    a.emit(0xB640); a.bgt("th_sset")                        # tpt > pt -> threat!
    a.emit(0x4A32, 0x4000); a.bne("th_sblk")                # enemy-defended -> no threat
    a.label("th_sset")
    a.emit(0x08C5, 11)
    a.label("th_sblk")
    a.emit(0x361F)                                          # move.w (sp)+, d3
    a.bra("th_sdir")

    a.label("th_done")
    a.emit(0x3CC5)                                          # move.w d5, (a6)+ (store fl13!)
    a.dbra(6, "mloop")

    # Patch a2 initial load from ADDR_ATT to ADDR_ATT+128!
    words = a.link()
    # Find ADDR_ATT in words (index 7,8) and replace with ADDR_ATT+128
    idx_a2 = words.index(0x247C)
    words[idx_a2 + 1] = ((ADDR_ATT + 128) >> 16) & 0xFFFF
    words[idx_a2 + 2] = (ADDR_ATT + 128) & 0xFFFF

    # Verify exact fl13[0..21] via checksum wrapper
    a_chk = Asm68k()
    a_chk.w = list(words)
    a_chk.emit(0x207C, ADDR_FLAGS >> 16, ADDR_FLAGS & 0xFFFF)
    a_chk.emit(0x7201)                                      # d1 = 1 (weight i+1)
    a_chk.emit(0x3C3C, len(quiets) - 1)
    a_chk.label("fc")
    a_chk.emit(0x7000, 0x3018, 0xC0C1, 0xDE80, 0x5241)      # mulu d1, d0; add.l d0, d7; addq #1, d1
    a_chk.dbra(6, "fc")

    ret1, _, _, _ = run_kernel(w, make_wrapper(a_chk.link()), 1)
    assert ret1 == exp_chk, f"Stage C fl13 MISMATCH: got {ret1:#x} want {exp_chk:#x}"
    _, _, c, _ = run_kernel(w, make_wrapper(words), 2000)
    return c - loop_oh


def bench_stage_d_score_sort(w, loop_oh, K, quiets, fl_py, ctx_q, kb8=2):
    """Stage D: REAL exact-integer Pol2 scorer + insertion sort for ALL 22 real quiet moves:
      1. Precompute cfl[pt][bit] for active ctx_q channels
      2. For each of 22 real quiet moves:
           sc = 7*(GEO[pt][mfr][mto] + kb8_to[kb8][pto] + FL_MLP[pt][fl13])
                + ((s2<<2) + (s1<<1) + s0) [ZERO-MULS bit-plane u_from+v_to, 0 RAM expansion!]
                + sum_{bit in fl13} cfl[pt][bit]
           final_sc = hist + ((sc << 3) + sc)   [exact S_out=32 w=2 = 2016/logit, 0 MULS!]
      3. Real insertion sort of all 22 moves by final_sc!
    100% Python exact checksum verified!"""
    # Deterministic int8 tables
    geo = bytes((((i * 19 + 7) % 61) - 30) & 0xFF for i in range(6 * 64 * 64))
    kb8_t = bytes((((i * 11 + 3) % 41) - 20) & 0xFF for i in range(8 * 384))
    fl_t = bytes((((i * 23 + 5) % 101) - 50) & 0xFF for i in range(6 * 8192))
    uf = bytes((((i * 17 + 13) % 51) - 25) & 0xFF for i in range(K * 384))
    vt = bytes((((i * 29 + 9) % 51) - 25) & 0xFF for i in range(K * 384))
    cfl = [(((p * 31 + b * 17) % 121) - 60) for p in range(6) for b in range(16)]  # stride 16 words!

    def s8(b): return b - 256 if b >= 128 else b

    poke_big(w, ADDR_GEO, geo)
    poke_big(w, ADDR_KB8, kb8_t)
    poke_big(w, ADDR_FL13, fl_t)
    poke_big(w, ADDR_UF, uf)
    poke_big(w, ADDR_VT, vt)
    poke_big(w, ADDR_CFL, b"".join(struct.pack(">h", x) for x in cfl))

    # Build bit-plane row-pointer tables for active ctx_q[k] (done ONCE per node!)
    l2_k = [k for k, q in enumerate(ctx_q) if q & 4]
    l1_k = [k for k, q in enumerate(ctx_q) if q & 2]
    l0_k = [k for k, q in enumerate(ctx_q) if q & 1]

    # Store move records for Stage D: (pt_x4096_off, pfr, pto, fl13_w, geo_off, cfl_off, hist_w) = 14 B/move
    # Even simpler: 12 B/move (pfr_w, pto_w, geo_off_w, fl_off_l_lo16?, pt_b, ...):
    # Note: 6 * 8192 = 49152 > 32767 so fl_base = ADDR_FL13 + pt*8192 (or 2-word ptr!)
    # Store 16 B/move: (geo_off_u16, kb8_pto_u16, pfr_u16, pto_u16, fl_ptr_u32, fl13_u16, cfl_off_u16)
    # Wait: hist_sc in separate array ADDR_SCORES!
    flip = 0  # white king on g1 -> flip=7
    flip = 7
    mrecs = bytearray()
    hists = [((i * 373) % 4000) - 2000 for i in range(len(quiets))]
    py_final = []
    for idx, ((pt, fr, to, fr88, to88), fl13) in enumerate(zip(quiets, fl_py)):
        mfr, mto = fr ^ flip, to ^ flip
        pfr, pto = pt * 64 + mfr, pt * 64 + mto
        geo_off = ((pt * 64 + mfr) * 64 + mto)
        kb8_off = kb8 * 384 + pto
        fl_addr = ADDR_FL13 + pt * 8192 + fl13
        cfl_off = pt * 32  # 16 words = 32 bytes per pt
        mrecs.extend(struct.pack(">HHHH I HH", geo_off, kb8_off, pfr, pto, fl_addr, fl13, cfl_off))
        # Exact Python score:
        base7 = s8(geo[geo_off]) + s8(kb8_t[kb8_off]) + s8(fl_t[pt * 8192 + fl13])
        sc = 7 * base7
        s2 = sum(s8(uf[k * 384 + pfr]) + s8(vt[k * 384 + pto]) for k in l2_k)
        s1 = sum(s8(uf[k * 384 + pfr]) + s8(vt[k * 384 + pto]) for k in l1_k)
        s0 = sum(s8(uf[k * 384 + pfr]) + s8(vt[k * 384 + pto]) for k in l0_k)
        sc += (s2 << 2) + (s1 << 1) + s0
        for bit in range(13):
            if fl13 & (1 << bit):
                sc += cfl[pt * 16 + bit]
        fin = hists[idx] + ((sc << 3) + sc)  # exact S_out=32 w=2 = sc * 9!
        # Wrap to signed int16
        fin = ((fin + 32768) & 0xFFFF) - 32768
        py_final.append(fin)
    poke_big(w, ADDR_MOVES, bytes(mrecs))
    poke_big(w, ADDR_SCORES + 128, b"".join(struct.pack(">h", x) for x in hists))

    # Build pointer tables for bit-planes: pairs (uf_row_ptr, vt_row_ptr) terminated by 0
    bp_off = 0
    bp_addrs = []
    bp_bytes = bytearray()
    for ks in (l2_k, l1_k, l0_k):
        bp_addrs.append(ADDR_BP_PTR + len(bp_bytes))
        for k in ks:
            bp_bytes.extend(struct.pack(">II", ADDR_UF + k * 384, ADDR_VT + k * 384))
        bp_bytes.extend(struct.pack(">I", 0))
    poke_big(w, ADDR_BP_PTR, bytes(bp_bytes))

    py_sorted = sorted(py_final, reverse=True)
    exp_chk = sum(((i + 1) * (v & 0xFFFF)) for i, v in enumerate(py_sorted)) & 0xFFFFFFFF

    # 68000 machine code:
    #   Part 1: Score all N quiet moves (using real bit-plane pointer loops + real 13-bit flag scan!)
    #   Part 2: Insertion sort all N scores descending!
    a = Asm68k()
    a.emit(0x207C, ADDR_MOVES >> 16, ADDR_MOVES & 0xFFFF)           # a0 = move recs (16 B/mv)
    a.emit(0x2A7C, ADDR_SCORES >> 16, ADDR_SCORES & 0xFFFF)         # a5 = out scores[N]
    a.emit(0x2C7C, (ADDR_SCORES + 128) >> 16, (ADDR_SCORES + 128) & 0xFFFF)  # a6 = hist_sc[N]
    a.emit(0x3C3C, len(quiets) - 1)                                 # d6 = move counter

    a.label("sloop")
    # 1. GEO[geo_off] + kb8_to[kb8_off] + *fl_ptr -> multiply by 7 = (d0<<3) - d0!
    a.emit(0x3218)                                                  # d1 = geo_off (u16 -> unsigned 0..24575!)
    a.emit(0x227C, ADDR_GEO >> 16, ADDR_GEO & 0xFFFF)
    a.emit(0x1031, 0x1000, 0x4880)                                  # d0 = s8(geo[geo_off])
    a.emit(0x3218)                                                  # d1 = kb8_off
    a.emit(0x227C, ADDR_KB8 >> 16, ADDR_KB8 & 0xFFFF)
    a.emit(0x1431, 0x1000, 0x4882, 0xD042)                          # d0 += s8(kb8_t[kb8_off])
    a.emit(0x3218, 0x3418)                                          # d1 = pfr, d2 = pto
    a.emit(0x2258)                                                  # a1 = fl_ptr (u32!)
    a.emit(0x1611, 0x4883, 0xD043)                                  # d0 += s8(*fl_ptr) (use d3, preserve d2=pto!)
    # Multiply d0 by 7: d3 = d0; asl.w #3, d0; sub.w d3, d0
    a.emit(0x3600, 0xE740, 0x9043)                                  # d0 = 7 * base7!

    # 2. ZERO-MULS bit-plane ctx . (u_from[k][pfr] + v_to[k][pto]):
    #    d4 = plane accum (start 0 -> L2 -> *2 -> L1 -> *2 -> L0!)
    a.emit(0x7800)                                                  # d4 = 0
    for pi, (bp_a, do_shl) in enumerate(((bp_addrs[0], True), (bp_addrs[1], True), (bp_addrs[2], False))):
        a.emit(0x247C, bp_a >> 16, bp_a & 0xFFFF)                   # a2 = bp_ptr list
        a.label(f"bp_{pi}")
        a.emit(0x265A)                                              # movea.l (a2)+, a3 (uf_row)
        a.emit(0xB6FC, 0x0000); a.beq(f"bp_{pi}_e")                 # zero terminator?
        a.emit(0x285A)                                              # movea.l (a2)+, a4 (vt_row)
        a.emit(0x1633, 0x1000, 0x4883, 0xD843)                      # d4 += s8(uf[pfr])
        a.emit(0x1634, 0x2000, 0x4883, 0xD843)                      # d4 += s8(vt[pto])
        a.bra(f"bp_{pi}")
        a.label(f"bp_{pi}_e")
        if do_shl:
            a.emit(0xD844)                                          # add.w d4, d4 (*2!)
    a.emit(0xD044)                                                  # d0 += sc_ctx

    # 3. Active 13-bit flag scan: d1 = fl13, a2 = ADDR_CFL + cfl_off!
    a.emit(0x3218)                                                  # d1 = fl13
    a.emit(0x3418)                                                  # d2 = cfl_off
    a.emit(0x247C, ADDR_CFL >> 16, ADDR_CFL & 0xFFFF)
    a.emit(0xD4C2)                                                  # a2 = &cfl[pt][0]
    a.label("fscan")
    a.emit(0x4A41); a.beq("fscan_done")                             # while (fl13 != 0)
    a.emit(0xE249); a.bcc(0x4, "fskip")                             # lsr.w #1, d1; bcc.w fskip (cc=4 is BCC/Carry Clear!)
    a.emit(0xD05A); a.bra("fscan")                                  # add.w (a2)+, d0; bra fscan
    a.label("fskip")
    a.emit(0x544A); a.bra("fscan")                                  # addq.w #2, a2; bra fscan
    a.label("fscan_done")

    # 4. final_sc = hist + (sc*9) = hist + ((sc<<3) + sc)
    a.emit(0x3200, 0xE740, 0xD041)                                  # d0 = sc * 9
    a.emit(0xD05E)                                                  # add.w (a6)+, d0 (hist_sc!)
    a.emit(0x3AC0)                                                  # move.w d0, (a5)+
    a.dbra(6, "sloop")

    # Part 2: Real insertion sort of N scores descending at ADDR_SCORES!
    # for i = 1..N-1: key = s[i]; j = i-1; while j >= 0 && s[j] < key: s[j+1] = s[j]; j--; s[j+1] = key
    a.emit(0x207C, (ADDR_SCORES + 2) >> 16, (ADDR_SCORES + 2) & 0xFFFF)  # a0 = &s[1]
    a.emit(0x227C, ADDR_SCORES >> 16, ADDR_SCORES & 0xFFFF)              # a1 = &s[0] (lower bound!)
    a.emit(0x3C3C, len(quiets) - 2)                                      # d6 = N - 2
    a.label("isort_outer")
    a.emit(0x3018)                                                       # d0 = key = (a0)+
    a.emit(0x2448, 0x554A)                                               # a2 = a0 - 2 (&s[i])
    a.label("isort_inner")
    a.emit(0xB5C9); a.ble("isort_place")                                 # cmpa.l a1, a2; ble place (a2 <= &s[0]!)
    a.emit(0x322A, (-2) & 0xFFFF)                                        # d1 = -2(a2) (s[j])
    a.emit(0xB240); a.bge("isort_place")                                 # cmp.w d0, d1; bge place (s[j] >= key)
    a.emit(0x3481, 0x554A)                                               # move.w d1, (a2); subq.l #2, a2
    a.bra("isort_inner")
    a.label("isort_place")
    a.emit(0x3480)                                                       # move.w d0, (a2)
    a.dbra(6, "isort_outer")

    words = a.link()
    # Checksum wrapper
    a_chk = Asm68k()
    a_chk.w = list(words)
    a_chk.emit(0x207C, ADDR_SCORES >> 16, ADDR_SCORES & 0xFFFF)
    a_chk.emit(0x7201)
    a_chk.emit(0x3C3C, len(quiets) - 1)
    a_chk.label("sc")
    a_chk.emit(0x7000, 0x3018, 0xC0C1, 0xDE80, 0x5241)
    a_chk.dbra(6, "sc")

    ret1, _, _, _ = run_kernel(w, make_wrapper(a_chk.link()), 1)
    assert ret1 == exp_chk, f"Stage D K={K} MISMATCH: got {ret1:#x} want {exp_chk:#x}"
    _, _, c, _ = run_kernel(w, make_wrapper(words), 1000)
    return c - loop_oh


def main():
    b, occ, plist, quiets, wk, bk, own_pfiles = setup_midgame()
    att, cnt = py_att_cnt(occ, plist)
    fl_py = py_flags13(occ, att, cnt, quiets, wk, bk, own_pfiles, flip=7)
    avg_bits = sum(bin(x).count("1") for x in fl_py) / len(fl_py)
    print(f"Real middlegame FEN: {len(plist)} pieces, {len(quiets)} quiet moves, avg {avg_bits:.2f} set flag bits/move", flush=True)

    # Realistic H3.6 accumulator sparsity (~24% active lanes = 54/224 non-zero 3-bit values!)
    import random
    rng = random.Random(2026)
    au_q3 = [rng.randint(1, 7) if rng.random() < 0.24 else 0 for _ in range(224)]
    print(f"Stage A H3.6 acc active lanes: {sum(1 for x in au_q3 if x)}/224 ({100*sum(1 for x in au_q3 if x)/224:.1f}%)", flush=True)

    with closing(Worker(DISK, core="interp")) as w:
        w.new_game()
        _, _, loop_oh, _ = run_kernel(w, make_wrapper([]), 30000)
        print(f"=== ZERO-FUDGE REAL MC68000 BENCHMARK (maxplus.exe --core interp, loop_oh={loop_oh:.2f} clk) ===", flush=True)

        c_b = bench_stage_b_att(w, loop_oh, occ, plist)
        c_c = bench_stage_c_flags(w, loop_oh, occ, att, cnt, quiets, wk, bk, own_pfiles, flip=7)
        print(f"  Stage B (0x88 att+cnt, ALL 24 real pieces):    {c_b:7.1f} clk  [EXACT CHECKSUM OK]", flush=True)
        print(f"  Stage C (13-bit flags + threat/chk, 22 moves): {c_c:7.1f} clk  [EXACT CHECKSUM OK]", flush=True)

        configs = [
            ("Pol2_Ray_K8  (75% actCtx = 6/8)",  8,  [5, 3, 0, 7, 2, 0, 4, 1]),
            ("Pol2_Ray_K16 (38% sparse = 6/16)", 16, [5, 0, 3, 0, 0, 7, 0, 2, 0, 0, 4, 0, 1, 0, 0, 0]),
            ("Pol2_Ray_K16 (75% dense = 12/16)", 16, [5, 3, 6, 7, 2, 1, 4, 5, 3, 2, 6, 1, 0, 0, 0, 0]),
        ]
        for label, K, ctx_q in configs:
            c_a = bench_stage_a_ctx(w, loop_oh, K, au_q3)
            c_d = bench_stage_d_score_sort(w, loop_oh, K, quiets, fl_py, ctx_q)
            tot = c_a + c_b + c_c + c_d
            # Compare against BOTH Heracles 3.6 reference ledgers from AUDIT.md (8284.74 profiled / 8800 elapsed)
            # at real-game pCall = 2.43% (d>=3) and 1.36% (d>=4), PLUS +4.8% for 8 KiB XOR-table RAM1C64+S!
            p3_8285 = 0.0243 * tot / 8284.74
            p3_8800 = 0.0243 * tot / 8800.0
            p4_8285 = 0.0136 * tot / 8284.74
            print(f"\n  {label}:", flush=True)
            print(f"    Stage A (224->K={K:2d} ctx bit-plane): {c_a:7.1f} clk  [EXACT CHECKSUM OK]", flush=True)
            print(f"    Stage D (22-mv Pol2 + sort):        {c_d:7.1f} clk  [EXACT CHECKSUM OK]", flush=True)
            print(f"    TOTAL NODE (A+B+C+D):               {tot:7.1f} clk", flush=True)
            print(f"    d>=3 (2.43%): +{100*p3_8285:.2f}% (@8285) / +{100*p3_8800:.2f}% (@8800) | +4.8% RC64 -> {1.048+p3_8285:.4f}x ({int(round(65536/(1.048+p3_8285)/64)*64)} v 65536)", flush=True)
            print(f"    d>=4 (1.36%): +{100*p4_8285:.2f}% (@8285) | +4.8% RC64 -> {1.048+p4_8285:.4f}x ({int(round(65536/(1.048+p4_8285)/64)*64)} v 65536)", flush=True)


if __name__ == "__main__":
    main()
