#!/usr/bin/env python3
"""Verify 68000 Perft correctness and measure real Mac Plus search NPS."""

import argparse
from contextlib import closing
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))
from mac_driver import HeraclesMacWorker, ROM_DEFAULT

DISK = os.path.abspath(os.path.join(os.path.dirname(__file__), "../build/heracles_boot_800k.dsk"))

BENCH_FENS = [
    ("Startpos",  "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"),
    ("Kiwipete",  "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"),
    ("Pos3",      "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1"),
    ("Pos6",      "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10"),
    ("Midgame",   "r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 w - - 0 8"),
    ("Endgame",   "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"),
]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("disk", nargs="?", default=DISK)
    parser.add_argument("--rom", default=ROM_DEFAULT)
    parser.add_argument("--core", choices=("interp", "jit"), default="jit")
    args = parser.parse_args()
    with closing(HeraclesMacWorker(args.disk, rom_path=args.rom, core=args.core)) as worker:
        bench(worker)


def bench(w):
    print(f"Connected to Heracles on Mac Plus (mailbox=0x{w.mb_addr:06X}, TT={w.tt_bytes//1024} KB)")

    # 1. Verify 68000 Perft
    perft_tests = [
        ("Startpos", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 3, 8902),
        ("Startpos", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 4, 197281),
        ("Kiwipete", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862),
    ]
    print("\n--- 68000 Perft Verification ---")
    for name, fen, d, exp in perft_tests:
        w.set_fen(fen)
        nodes, ticks, wall = w.perft(d)
        emu_s = ticks / 60.15
        nps = nodes / emu_s if emu_s > 0 else 0
        ok = "PASS" if nodes == exp else f"FAIL (exp {exp})"
        print(f"  {ok} {name:10s} d={d}: nodes={nodes:7d} 68k={emu_s:5.2f}s ({nps:7.0f} NPS) wall={wall*1000:5.1f}ms")
        assert nodes == exp

    # 2. Real Mac Plus timed search (3 seconds emulated = 180 ticks per position)
    print("\n--- 68000 Timed Search Benchmark (3.0s Mac Plus time / pos) ---")
    tot_nodes = 0
    tot_ticks = 0
    tot_wall = 0.0
    tot_depth = 0
    for name, fen in BENCH_FENS:
        w.new_game()
        w.set_fen(fen)
        res = w.search(soft_ticks=180, hard_ticks=180)
        emu_s = max(res["ticks"], 1) / 60.15
        nps = res["nodes"] / emu_s
        speed = emu_s / max(res["wall_s"], 1e-6)
        tot_nodes += res["nodes"]
        tot_ticks += res["ticks"]
        tot_wall += res["wall_s"]
        tot_depth += res["depth"]
        print(f"  {name:10s} d={res['depth']:2d} best={res['move']:5s} sc={res['score']:+5d} "
              f"nodes={res['nodes']:7d} 68k={emu_s:4.2f}s ({nps:6.0f} NPS) wall={res['wall_s']*1000:5.1f}ms ({speed:6.0f}x)")

    avg_nps = tot_nodes / (tot_ticks / 60.15) if tot_ticks else 0
    avg_spd = (tot_ticks / 60.15) / tot_wall if tot_wall else 0
    print(f"\nTOTAL: {tot_nodes} nodes in {tot_ticks/60.15:.2f}s 68k ({tot_wall*1000:.1f}ms wall, {avg_spd:.0f}x real-time)")
    print(f"REAL 68000 AVERAGE NPS: {avg_nps:,.0f} NPS | AVG DEPTH @ 3s: {tot_depth/len(BENCH_FENS):.2f}")

if __name__ == "__main__":
    main()
