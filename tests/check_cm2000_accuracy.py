#!/usr/bin/env python3
"""Chessmaster 2000 (Mac Plus 4 MB) Move Agreement & Timing Accuracy Harness.

Plays diverse non-book positions at Chessmaster 2000 Level 1 (~4-5s/move) and/or
Level 2 (~15-20s/move), reading the exact 64-square board table directly from
Mac Plus RAM (0x3F34E1), and compares:
  - Move agreement rate vs. a reference (Heracles Tier 1, Mini vMac, or MAME macplus)
  - Emulated think-time ratio (to measure timing calibration / drift)
  - Wall-clock speedup
"""
import argparse
import json
import os
import subprocess
import sys
import time

ROM = "/home/corban/minivmac-work/bin/vMac.ROM"
DISK = "/home/corban/chessmaster/eval/runs/anchor_rr_chess/cm2000macii_gate_01dec/sys6/game.dc42"
TICK_HZ = 60.14742
BOARD_ADDR = 0x3F34E1

KC = {
    "a": 0, "b": 11, "c": 8, "d": 2, "e": 14, "f": 3, "g": 5, "h": 4,
    "1": 18, "2": 19, "3": 20, "4": 21, "5": 23, "6": 22, "7": 26, "8": 28,
    "\n": 36,
}

# 4 distinct non-book opening lines (each line produces 3-4 timed non-book Black replies = 14 timed moves total)
# Using unusual first/second moves forces Chessmaster out of its tiny opening book immediately!
LINES = [
    ("line_h4_a4", ["h2h4", "a2a4", "b2b3", "c2c3", "d2d3"]),
    ("line_g3_f4", ["g2g3", "f2f4", "b1c3", "d2d3", "g1f3"]),
    ("line_a3_h3", ["a2a3", "h2h3", "b2b4", "g2g3", "f1g2"]),
    ("line_b4_c4", ["b2b4", "a2a3", "c2c4", "e2e3", "g1f3"]),
]


def board_to_move(b_before, b_after):
    """Extract a readable move description from two 128-hex-char board snapshots."""
    removed = []
    added = []
    for i in range(64):
        p1 = b_before[2 * i:2 * i + 2]
        p2 = b_after[2 * i:2 * i + 2]
        if p1 != p2:
            sq = "abcdefgh"[i % 8] + str(8 - i // 8)
            if p2 == "00":
                removed.append((sq, p1))
            elif p1 == "00":
                added.append((sq, p2))
            else:
                # capture on sq: old p1 replaced by p2
                added.append((sq, p2))
    # Handle castling (2 removed, 2 added)
    if len(removed) == 2 and len(added) == 2:
        for sq, pc in added:
            if pc in ("10", "20"):
                return f"O-O({sq})"
    if len(removed) == 1 and len(added) == 1:
        return f"{removed[0][0]}{added[0][0]}"
    return f"diff(r={removed},a={added})"


class HeraclesRunner:
    def __init__(self, extra_args=None, core="jit"):
        cmd = ["./heracles", "--rom", ROM, "--disk", DISK, "--core", core, "--ctl"]
        if extra_args:
            cmd += list(extra_args)
        self.p = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )

    def cmd(self, s):
        self.p.stdin.write(s + "\n")
        self.p.stdin.flush()
        return self.p.stdout.readline().strip()

    def run(self, ticks):
        return self.cmd(f"RUN {ticks}")

    def board(self):
        h = self.cmd(f"PEEK {BOARD_ADDR:x} 128")[3:]
        return "".join(h[r * 32:r * 32 + 16] for r in range(8))

    def click(self, x, y, hold=6, settle=20):
        self.cmd(f"MOUSE {x} {y}")
        self.run(4)
        self.cmd("BUTTON 1")
        self.run(hold)
        self.cmd("BUTTON 0")
        self.run(settle)

    def type_move(self, m, hold=12, gap=30):
        for ch in m + "\n":
            self.cmd(f"KEY {KC[ch]} 1")
            self.run(hold)
            self.cmd(f"KEY {KC[ch]} 0")
            self.run(gap)

    def close(self):
        self.cmd("QUIT")
        self.p.wait()
        return self.p.stderr.read()


def wait_board_settle(r, start_board, max_ticks=6000, step=10, settle_ticks=30):
    """Run until board differs from start_board and then stays unchanged for settle_ticks."""
    ticks = 0
    changed_at = -1
    last = start_board
    stable = 0
    while ticks < max_ticks:
        r.run(step)
        ticks += step
        cur = r.board()
        if cur != start_board:
            if changed_at < 0:
                changed_at = ticks
            if cur == last:
                stable += step
                if stable >= settle_ticks:
                    return cur, changed_at
            else:
                stable = 0
        last = cur
    return last, max_ticks


def count_pieces(b, color_prefix):
    return sum(1 for i in range(64) if b[2 * i:2 * i + 2].startswith(color_prefix))


def run_heracles_suite(label, extra_args=None, core="jit", level_idx=0):
    t_wall0 = time.monotonic()
    r = HeraclesRunner(extra_args=extra_args, core=core)
    r.run(1800)
    r.cmd("SAVE 0")

    results = []
    total_emu_ticks = 0
    t_search_wall = 0.0

    for line_name, moves in LINES:
        r.cmd("LOAD 0")
        # Cmd+L -> select level -> OK
        r.cmd("KEY 55 1"); r.run(6); r.cmd("KEY 37 1"); r.run(6)
        r.cmd("KEY 37 0"); r.run(6); r.cmd("KEY 55 0"); r.run(30)
        r.click(157, 77 + 20 * level_idx)
        r.click(295, 325)

        for ply, wmove in enumerate(moves):
            b_pre = r.board()
            r.type_move(wmove)
            # Wait for White's move animation to complete (White piece moved to dst, 20 ticks settle)
            # Note: for book replies, Black may immediately start moving right after White lands!
            b_after_w, _ = wait_board_settle(r, b_pre, max_ticks=180, step=6, settle_ticks=18)
            # Check if Black already moved (e.g. instant book reply settled into b_after_w)
            black_diff = [
                i for i in range(64)
                if (b_pre[2 * i:2 * i + 2].startswith("2") or b_after_w[2 * i:2 * i + 2].startswith("2"))
                and b_pre[2 * i:2 * i + 2] != b_after_w[2 * i:2 * i + 2]
            ]
            t0 = time.monotonic()
            if black_diff:
                # Black replied instantly (opening book)
                ticks = 0
                b_after_b = b_after_w
                # Extract only Black's part of the diff
                b_only_w = list(b_pre)
                for i in range(64):
                    p1, p2 = b_pre[2 * i:2 * i + 2], b_after_w[2 * i:2 * i + 2]
                    if p1.startswith("1") or p2.startswith("1"):
                        b_only_w[2 * i:2 * i + 2] = list(p2)
                mv = board_to_move("".join(b_only_w), b_after_b)
            else:
                b_after_b, ticks = wait_board_settle(r, b_after_w, max_ticks=6000, step=10, settle_ticks=30)
                mv = board_to_move(b_after_w, b_after_b)
            t_search_wall += time.monotonic() - t0
            total_emu_ticks += ticks
            results.append({
                "pos": f"{line_name}#{ply + 1}({wmove})",
                "move": mv,
                "ticks": ticks,
                "emu_s": round(ticks / TICK_HZ, 2),
                "timed": ticks >= 90,  # >= 1.5s emulated = real search, not instant book
            })
            r.run(20)

    r.close()
    dt_total = time.monotonic() - t_wall0
    emu_search_s = total_emu_ticks / TICK_HZ
    speed_x = emu_search_s / t_search_wall if t_search_wall > 0 else 0.0
    return {
        "label": label,
        "results": results,
        "emu_search_s": round(emu_search_s, 2),
        "wall_search_s": round(t_search_wall, 4),
        "wall_total_s": round(dt_total, 4),
        "search_speed_x": round(speed_x, 1),
    }


def compare(ref, cand):
    timed_total = 0
    timed_agree = 0
    all_total = 0
    all_agree = 0
    ref_ticks = 0
    cand_ticks = 0
    diffs = []
    for a, b in zip(ref["results"], cand["results"]):
        all_total += 1
        if a["move"] == b["move"]:
            all_agree += 1
        if a["timed"]:
            timed_total += 1
            ref_ticks += a["ticks"]
            cand_ticks += b["ticks"]
            if a["move"] == b["move"]:
                timed_agree += 1
            else:
                diffs.append(f"{a['pos']}: ref={a['move']}({a['emu_s']}s) vs {cand['label']}={b['move']}({b['emu_s']}s)")
    t_ratio = cand_ticks / ref_ticks if ref_ticks else 1.0
    print(f"[{cand['label']:22s}] timed_agree={timed_agree:2d}/{timed_total} ({100.0*timed_agree/max(1,timed_total):5.1f}%) "
          f"| all={all_agree:2d}/{all_total} | think_time_ratio={t_ratio:.3f} "
          f"| search_speed={cand['search_speed_x']:7.1f}x ({cand['wall_search_s']:.4f}s wall for {cand['emu_search_s']:.1f}s emu)")
    for d in diffs:
        print(f"    DIFF {d}")


def run_external_ref(label, mame_bin=None, boot_frames=1800, level_idx=0):
    import types
    sys.path.insert(0, "/home/corban/chessmaster/eval/scripts")
    if "chess" not in sys.modules:
        ch = types.ModuleType("chess")
        ch.KING, ch.QUEEN, ch.ROOK, ch.BISHOP, ch.KNIGHT, ch.PAWN = 6, 5, 4, 3, 2, 1
        ch.WHITE, ch.BLACK = True, False
        sys.modules["chess"] = ch
    if "numpy" not in sys.modules:
        sys.modules["numpy"] = types.ModuleType("numpy")
    from cm2000mac_machine import MacMachine

    def wait_settle(m, b0, max_f=3600, step=10, settle=30):
        f = 0
        chg = -1
        last = b0
        st = 0
        while f < max_f:
            m.run(step)
            f += step
            cur = m.table_hex()
            if cur != b0:
                if chg < 0:
                    chg = f
                if cur == last:
                    st += step
                    if st >= settle:
                        return cur, chg
                else:
                    st = 0
            last = cur
        return last, max_f

    t_all = time.monotonic()
    results = []
    tot_f = 0
    t_search = 0.0
    for line_name, moves in LINES:
        m = MacMachine(f"heracles_{label}_{line_name}", image=DISK, mame_bin=mame_bin)
        try:
            m.run(boot_frames)
            for _ in range(40):
                if m.table_hex().startswith("2224232120232422"):
                    break
                m.run(60)
            m.set_level(level_idx + 1)
            for ply, wmove in enumerate(moves):
                b_pre = m.table_hex()
                m.type_text(wmove + "\r")
                b_after_w, _ = wait_settle(m, b_pre, max_f=180, step=6, settle=18)
                black_diff = [
                    i for i in range(64)
                    if (b_pre[2 * i:2 * i + 2].startswith("2") or b_after_w[2 * i:2 * i + 2].startswith("2"))
                    and b_pre[2 * i:2 * i + 2] != b_after_w[2 * i:2 * i + 2]
                ]
                t0 = time.monotonic()
                if black_diff:
                    f = 0
                    b_after_b = b_after_w
                    b_only_w = list(b_pre)
                    for i in range(64):
                        p1, p2 = b_pre[2 * i:2 * i + 2], b_after_w[2 * i:2 * i + 2]
                        if p1.startswith("1") or p2.startswith("1"):
                            b_only_w[2 * i:2 * i + 2] = list(p2)
                    mv = board_to_move("".join(b_only_w), b_after_b)
                else:
                    b_after_b, f = wait_settle(m, b_after_w, max_f=3600, step=10, settle=30)
                    mv = board_to_move(b_after_w, b_after_b)
                t_search += time.monotonic() - t0
                tot_f += f
                results.append({
                    "pos": f"{line_name}#{ply + 1}({wmove})",
                    "move": mv,
                    "ticks": f,
                    "emu_s": round(f / 60.0, 2),
                    "timed": f >= 90,
                })
                m.run(20)
        finally:
            m.close()
    emu_s = tot_f / 60.0
    return {
        "label": label,
        "results": results,
        "emu_search_s": round(emu_s, 2),
        "wall_search_s": round(t_search, 4),
        "wall_total_s": round(time.monotonic() - t_all, 4),
        "search_speed_x": round(emu_s / t_search if t_search else 0.0, 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, default=0, help="0=Level 1 (~4-5s), 1=Level 2 (~15-20s)")
    ap.add_argument("--extra", action="append", default=[], help="Extra config as 'label:arg1 arg2 ...'")
    ap.add_argument("--save-ref", default="", help="Save reference JSON")
    ap.add_argument("--load-ref", default="", help="Load reference JSON")
    ap.add_argument("--ref-minivmac", action="store_true", help="Use Mini vMac as reference")
    ap.add_argument("--ref-mame", action="store_true", help="Use MAME macplus as reference")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    if args.load_ref and os.path.exists(args.load_ref):
        with open(args.load_ref) as f:
            ref = json.load(f)
    elif args.ref_minivmac:
        ref = run_external_ref("minivmac", mame_bin="/home/corban/minivmac-work/bin/mame-minivmac", level_idx=args.level)
        if args.save_ref:
            with open(args.save_ref, "w") as f:
                json.dump(ref, f, indent=2)
    elif args.ref_mame:
        ref = run_external_ref("mame_macplus", mame_bin=None, level_idx=args.level)
        if args.save_ref:
            with open(args.save_ref, "w") as f:
                json.dump(ref, f, indent=2)
    else:
        ref = run_heracles_suite("tier1_ref", extra_args=[], core="jit", level_idx=args.level)
        if args.save_ref:
            with open(args.save_ref, "w") as f:
                json.dump(ref, f, indent=2)

    timed_n = sum(1 for x in ref["results"] if x["timed"])
    print(f"Reference [{ref['label']}]: {len(ref['results'])} plies ({timed_n} timed searches, "
          f"{ref['emu_search_s']:.1f}s emu in {ref['wall_search_s']:.4f}s wall = {ref['search_speed_x']:.1f}x)")
    if args.verbose:
        for x in ref["results"]:
            print(f"  {x['pos']:24s} -> {x['move']:8s} ({x['emu_s']:5.2f}s){' [TIMED]' if x['timed'] else ''}")

    for spec in args.extra:
        if ":" in spec:
            lbl, argstr = spec.split(":", 1)
            eargs = argstr.split() if argstr.strip() else []
        else:
            lbl, eargs = spec, spec.split()
        cand = run_heracles_suite(lbl, extra_args=eargs, core="jit", level_idx=args.level)
        compare(ref, cand)


if __name__ == "__main__":
    main()
