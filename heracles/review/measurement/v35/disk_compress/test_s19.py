#!/usr/bin/env python3
"""Verify §19 compressed Mac Plus disks: cold boot ticks, MEMDIAG, perft, strict interp, 16-pos panel."""
import struct, sys, time
from pathlib import Path

LAB = Path("/home/corban/heracles/heracles")
S19 = LAB / "build/v35/s19"
V34_PROBE = LAB / "build/v34/final/probe"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import bench  # noqa: E402
import guest  # noqa: E402
sys.path.insert(0, str(LAB / "soft/next"))
import lab_next  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35/smc_pilot"))
import test_pilot as tp  # noqa: E402

KIWIPETE = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"


def check_memdiag(name: str, disk: Path):
    print(f"\n=== MEMDIAG + Cold Boot: {name} ===", flush=True)
    t0 = time.time()
    w = guest.HeraclesMacWorker(str(disk), core="jit")
    try:
        # Read 128 bytes at g_mailbox: ticks at boot + MEMDIAG fields (status/free/maxblock/flags)
        hdr = w._peek_bytes(w.mb_addr, 64)
        # Also read Mac low-memory Ticks (0x016A, uint32 big-endian)
        boot_ticks = struct.unpack(">I", w._peek_bytes(0x016A, 4))[0]
        # Read g_mailbox text buffer (offset 64..192) where MEMDIAG writes FreeMem/MaxBlock!
        mb_txt = w._peek_bytes(w.mb_addr + 64, 192)
        s_end = mb_txt.find(b"\x00")
        txt = mb_txt[: s_end if s_end >= 0 else 192].decode("latin1", "replace")
        # Also check struct words at offset 16..64
        vals = struct.unpack(">12I", hdr[16:64])
        print(f"  Boot OK! cold_boot={boot_ticks} ticks (bar <= 2400) | tt_bytes={w.tt_bytes:,} ({time.time()-t0:.1f}s)", flush=True)
        print(f"  Mailbox words[4..15]: {vals}", flush=True)
        print(f"  Mailbox text: {txt!r}", flush=True)
        # Also check Mac FreeMem/MaxBlock via guest eval/perft!
        assert w.tt_bytes == 2097152, f"TT shrunk: {w.tt_bytes}"
        assert boot_ticks <= 2400, f"Boot too slow: {boot_ticks}"
    finally:
        w.close()


def check_arm(name: str, ref_traces, run_interp=True, run_panel=True):
    disk = S19 / name / "mac.dsk"
    if name.endswith("-mem"):
        check_memdiag(name, disk)
        return

    print(f"\n=== Verifying {name} ({disk.name}) ===", flush=True)
    t0 = time.time()
    w = guest.HeraclesMacWorker(str(disk), core="jit")
    try:
        boot_ticks = struct.unpack(">I", w._peek_bytes(0x016A, 4))[0]
        assert w.tt_bytes == 2097152
        assert boot_ticks <= 2400, f"Cold boot {boot_ticks} > 2400!"
        w.set_fen(KIWIPETE)
        p1, p2, p3 = w.perft(1)[0], w.perft(2)[0], w.perft(3)[0]
        ev = w.eval_pos()
        assert (p1, p2, p3) == (48, 2039, 97862), f"perft mismatch {(p1,p2,p3)}"
        print(f"  Cold boot={boot_ticks} ticks (bar <= 2400) | tt=2,097,152 | Kiwipete perft=(48,2039,97862) eval={ev} ({time.time()-t0:.1f}s)", flush=True)
    finally:
        w.close()

    if run_interp:
        tp.run_interp_specials(name, disk)

    if run_panel:
        tp.run_panel(name, disk, core="jit", ref_traces=ref_traces)


def main():
    ref_traces = {key: bench.trace(V34_PROBE, n, lines) for key, n, lines in lab_next.panel()}
    arms = sys.argv[1:] or ["s19_v2-mem", "s19_base", "s19_v2"]
    for a in arms:
        check_arm(a, ref_traces)


if __name__ == "__main__":
    main()
