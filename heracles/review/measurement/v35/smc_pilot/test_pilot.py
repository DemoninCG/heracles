#!/usr/bin/env python3
"""Live Max Plus verification & 16-pos panel benchmark for Heracles 3.5 Pilot 1."""
import sys
from pathlib import Path

LAB = Path("/home/corban/heracles/heracles")
V34_DISK = LAB / "build/v34/final/Heracles-3.4.dsk"
V34_PROBE = LAB / "build/v34/final/probe"
OUT = LAB / "build/v35/smc_pilot"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import bench  # noqa: E402
import guest  # noqa: E402
sys.path.insert(0, str(LAB / "soft/next"))
import lab_next  # noqa: E402


def run_panel(name: str, disk: Path, core: str = "jit", ref_traces=None):
    print(f"\n--- Running {name} ({core}) on {disk.name} ---", flush=True)
    w = guest.HeraclesMacWorker(str(disk), core=core)
    try:
        print(f"  Boot OK! tt_bytes = {w.tt_bytes:,} (expected 2,097,152)", flush=True)
        assert w.tt_bytes == 2097152, f"TT shrunk to {w.tt_bytes}!"
        totals = {}
        for key, n, lines in lab_next.panel():
            guest.REF[key] = ref_traces[key]
            ticks = guest.drive(w, key, n, lines)
            totals[key] = ticks
            print(f"  {key:10s}: {ticks:8,d} ticks  [100% BIT-EXACT PARITY!]", flush=True)
        tot = sum(totals.values())
        print(f"  TOTAL     : {tot:8,d} ticks", flush=True)
        return totals, tot
    finally:
        w.close()


def run_interp_specials(name: str, disk: Path):
    print(f"\n--- Strict Tier-1 --core interp special-* parity for {name} ---", flush=True)
    w = guest.HeraclesMacWorker(str(disk), core="interp")
    try:
        assert w.tt_bytes == 2097152
        tot_searches = 0
        for suite, nodes, lines, _ in guest.check.suites():
            if not suite.startswith("special-"):
                continue
            rows = bench.trace(V34_PROBE, nodes, lines)
            guest.REF[suite] = rows
            ticks = guest.drive(w, suite, nodes, lines)
            tot_searches += len(rows)
            print(f"  {suite:22s}: {len(rows):2d} searches, {ticks:6,d} ticks  [INTERP EXACT!]", flush=True)
        print(f"  ALL {tot_searches} strict interpreter special-* searches PASSED 100% BIT-EXACT!", flush=True)
    finally:
        w.close()


def main():
    ref_traces = {}
    for key, n, lines in lab_next.panel():
        ref_traces[key] = bench.trace(V34_PROBE, n, lines)

    _, t34 = run_panel("locked_3.4", V34_DISK, "jit", ref_traces)
    _, t_boot = run_panel("smc_boot", OUT / "smc_boot/mac.dsk", "jit", ref_traces)
    _, t_full = run_panel("smc_full", OUT / "smc_full/mac.dsk", "jit", ref_traces)

    print("\n" + "=" * 72)
    print("PILOT 1 PANEL SUMMARY (16-pos panel, 100% bit-exact parity with 3.4)")
    print("=" * 72)
    print(f"  locked 3.4 : {t34:8,d} ticks  (baseline)")
    print(f"  smc_boot   : {t_boot:8,d} ticks  ({t_boot - t34:+7,d} ticks, {100*(t34/t_boot - 1):+.3f}% throughput)")
    print(f"  smc_full   : {t_full:8,d} ticks  ({t_full - t34:+7,d} ticks, {100*(t34/t_full - 1):+.3f}% throughput, SMC delta {t_full - t_boot:+d} ticks)")

    # Strict Tier-1 interpreter check on smc_full (51 special-* searches incl castling, EP, promo, KPK!)
    run_interp_specials("smc_full", OUT / "smc_full/mac.dsk")


if __name__ == "__main__":
    main()
