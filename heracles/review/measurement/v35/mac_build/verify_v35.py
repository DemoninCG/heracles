#!/usr/bin/env python3
"""Verify Heracles 3.5 Macintosh Plus candidates (`v35_nopk` & `v35_pk`) on Max Plus:
  1. Host 11/11 perft + UCI banner check
  2. MEMDIAG: FreeMem & MaxBlock > 120 KiB post-window, tt_bytes == 1,048,576,
     accelerator_mask == 3 (both quiet_mid AND 531.6 KiB D37 edge_bank active!)
  3. Cold boot ticks (<= 2400) + 3 guest perfts on BOTH JIT & strict `--core interp`
  4. 51/51 strict `--core interp` bit-exact host/guest search parity
  5. 16-position panel + optional full 299-submission JIT bit-exact parity & exact counts/s!
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import struct
import subprocess as sp
import sys
import time

LAB = Path("/home/corban/heracles/heracles")
BUILD = LAB / "build/v35/mac_build"
EVID = LAB / "review/measurement/v35/mac_build"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import bench as v34_bench  # noqa: E402
v34_guest = v34_bench.guest
sys.path.insert(0, str(LAB / "soft/next"))
import lab_next  # noqa: E402
sys.path.insert(0, str(LAB / "recursive/cost"))
import plus  # noqa: E402

PERFT_GUEST = [
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 3, 8902),
    ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862),
    ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 3, 2812),
]


def check_memdiag(arm: str) -> dict:
    disk = BUILD / f"{arm}-mem/mac.dsk"
    with closing(plus.DrawnWindow(str(disk))) as w:
        boot_ticks = struct.unpack(">I", w._peek_bytes(0x016A, 4))[0]
        a = list(struct.unpack(">11I", w._peek_bytes(w.mb_addr + 0xC4, 44)))
        res = dict(
            boot_ticks=boot_ticks,
            tt_bytes=w.tt_bytes,
            pre_init=a[0:2],
            post_board=a[2:4],
            post_tt=a[4:6],
            post_edges=a[6:8],
            accel_mask=a[8],
            post_window_free=a[9],
            post_window_maxblock=a[10],
        )
    print(f"  [{arm}-mem] boot={res['boot_ticks']} ticks | tt={res['tt_bytes']:,} | accel_mask={res['accel_mask']} (3=quiet+D37!) | "
          f"post-window FreeMem={res['post_window_free']:,} B, MaxBlock={res['post_window_maxblock']:,} B", flush=True)
    assert res["tt_bytes"] == 1048576, f"Expected 1 MiB TT, got {res['tt_bytes']}"
    assert res["accel_mask"] == 3, f"Expected accel_mask=3 (quiet_mid + D37 edge_bank), got {res['accel_mask']}"
    assert res["post_window_free"] > 122880 and res["post_window_maxblock"] > 122880, res
    assert res["boot_ticks"] <= 2400, f"Boot ticks {res['boot_ticks']} > 2400"
    return res


def run_trace_mac(disk: Path, core: str, suites_list, host_probe: Path) -> dict:
    results = {}
    tot_ticks = 0
    tot_nodes = 0
    for key, n, lines in suites_list:
        expected = v34_bench.trace(host_probe, n, lines)
        t0 = time.time()
        rows = []
        with closing(v34_guest.HeraclesMacWorker(str(disk), core=core)) as w:
            assert w.tt_bytes == 1048576
            for line in lines:
                if line.startswith("+"):
                    w.play_move(line[1:])
                    continue
                if line != "?":
                    w.reset_snapshot()
                    w.new_game()
                    if line.startswith("!"):
                        assert line[1:] == v34_guest.START
                        continue
                    w.set_fen(line)
                r = w.search(0, 0, max_nodes=n)
                row = [r[k] for k in ("move", "score", "depth", "nodes", "ticks")]
                want = expected[len(rows)].split()[-4:]
                assert list(map(str, row[:4])) == want, f"BIT-EXACT MISMATCH {key}[{len(rows)}] ({core}): mac={row[:4]} != host={want}"
                rows.append(row)
        assert len(rows) == len(expected)
        ticks = sum(r[4] for r in rows)
        nodes = sum(r[3] for r in rows)
        tot_ticks += ticks
        tot_nodes += nodes
        cps = nodes * 60.0 / max(1, ticks)
        results[key] = dict(count=len(rows), nodes=nodes, ticks=ticks, cps=round(cps, 2), wall_s=round(time.time() - t0, 1))
        print(f"  [{core:6s}] {key:14s}: {len(rows):3d}/{len(rows):3d} BIT-EXACT | nodes={nodes:10,} ticks={ticks:7,} ({cps:6.2f} counts/s, {time.time()-t0:.1f}s)", flush=True)
    tot_cps = tot_nodes * 60.0 / max(1, tot_ticks)
    return dict(suites=results, total_nodes=tot_nodes, total_ticks=tot_ticks, total_cps=round(tot_cps, 2))


def verify_arm(arm: str, full: bool = False) -> dict:
    print(f"\n{'='*86}\nVERIFYING {arm} ON MAX PLUS\n{'='*86}", flush=True)
    d = BUILD / arm
    disk = d / "mac.dsk"
    probe = d / "probe"
    uci = d / "uci"

    # 1. Host 11/11 perft + UCI banner check
    pout = sp.check_output([str(uci), "perft"], text=True, stderr=sp.STDOUT)
    assert "11/11 passed" in pout, pout
    uout = sp.check_output([str(uci)], input="uci\nquit\n", text=True)
    assert "id name Heracles 3.5" in uout, uout
    print(f"  [{arm}] Host UCI: 11/11 perft passed, banner='Heracles 3.5'", flush=True)

    # 2. MEMDIAG
    mem = check_memdiag(arm)

    # 3. Cold boot + 3 guest perfts on BOTH jit and interp
    boot = {}
    for core in ("jit", "interp"):
        with closing(v34_guest.HeraclesMacWorker(str(disk), core=core)) as w:
            bt = struct.unpack(">I", w._peek_bytes(0x016A, 4))[0]
            assert w.tt_bytes == 1048576
            assert bt <= 2400, f"{core} boot {bt} > 2400"
            for fen, dep, exp_n in PERFT_GUEST:
                w.set_fen(fen)
                got_n = w.perft(dep)[0]
                assert got_n == exp_n, f"{core} perft {fen} d={dep}: {got_n} != {exp_n}"
            boot[core] = bt
        print(f"  [{arm}] {core:6s}: boot={bt} ticks (<=2400), 1.0 MiB TT, 3/3 guest perfts PASSED!", flush=True)

    # 4. 51/51 strict --core interp specials parity!
    all_suites = list(v34_guest.check.suites())
    specials = [(k, n, lines) for k, n, lines, _ in all_suites if k not in ("ordinary", "late", "second")]
    interp_res = run_trace_mac(disk, "interp", specials, probe)

    # 5. 16-position panel (JIT)
    panel_res = run_trace_mac(disk, "jit", lab_next.panel(), probe)
    print(f"==> [{arm}] 16-POS PANEL JIT: {panel_res['total_nodes']:,} nodes in {panel_res['total_ticks']:,} ticks = {panel_res['total_cps']:.2f} counts/s (vs 3.4 438.8, Astra P20+21 492.3)", flush=True)

    full_res = None
    if full:
        main_suites = [(k, n, lines) for k, n, lines, _ in all_suites if k in ("ordinary", "late", "second")]
        full_res = run_trace_mac(disk, "jit", main_suites, probe)
        print(f"==> [{arm}] FULL 3-SUITE JIT: {full_res['total_nodes']:,} nodes in {full_res['total_ticks']:,} ticks = {full_res['total_cps']:.2f} counts/s!", flush=True)

    EVID.mkdir(parents=True, exist_ok=True)
    report = dict(arm=arm, memdiag=mem, boot=boot, interp=interp_res, panel=panel_res, full=full_res)
    (EVID / f"{arm}.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    ap.add_argument("arms", nargs="*", default=["v35_nopk", "v35_pk"])
    args = ap.parse_args()
    for a in args.arms:
        verify_arm(a, full=args.full)


if __name__ == "__main__":
    main()
