#!/usr/bin/env python3
"""Verify a Heracles 3.6 build (heracles/build/v36/NAME).

  host  NAME [REF]  every probe trace (all 248 timed + 51 special searches,
                    each iteration's depth:score:count:move) equals REF's
                    probe (default: frozen 3.5). Exact builds only.
  mac   NAME        MEMDIAG, boot and guest perfts on JIT and interp, 51
                    special searches on interp and the full 248-search JIT
                    suite against NAME's own probe, with ticks.
Writes review/measurement/v36/evidence/verify-NAME.json.
"""
from contextlib import closing
import json
from pathlib import Path
import struct
import sys
import time

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v36"
EVID = Path(__file__).resolve().parent / "evidence"
V35_PROBE = LAB / "build/v35/final/probe"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import bench as v34_bench  # noqa: E402
guest = v34_bench.guest
sys.path.insert(0, str(LAB / "review/measurement/w2"))
import plus  # noqa: E402

PERFT_GUEST = [
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 3, 8902),
    ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862),
    ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 3, 2812),
]
MAIN = ("ordinary", "late", "second")


def suites():
    return [(k, n, lines) for k, n, lines, _ in guest.check.suites()]


def save(name, key, rec):
    EVID.mkdir(parents=True, exist_ok=True)
    p = EVID / f"verify-{name}.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    d[key] = rec
    p.write_text(json.dumps(d, indent=1) + "\n")


def host(name, ref=V35_PROBE):
    probe = OUT / name / "probe"
    rec = {}
    for k, n, lines in suites():
        a = v34_bench.trace(str(probe), n, lines)
        b = v34_bench.trace(str(ref), n, lines)
        diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        rec[k] = dict(searches=len(a), differing=len(diff), first=diff[:3])
        print(f"  host {k:14s} {len(a):3d} searches, {len(diff)} differ", flush=True)
    rec["exact"] = all(v["differing"] == 0 for v in rec.values())
    save(name, "host_vs_" + Path(ref).parent.name, rec)
    return rec


def memdiag(name):
    disk = OUT / name / "mem/mac.dsk"
    with closing(plus.DrawnWindow(str(disk))) as w:
        boot = struct.unpack(">I", w._peek_bytes(0x016A, 4))[0]
        a = list(struct.unpack(">11I", w._peek_bytes(w.mb_addr + 0xC4, 44)))
        res = dict(boot_ticks=boot, tt_bytes=w.tt_bytes, accel_mask=a[8],
                   post_window_free=a[9], post_window_maxblock=a[10])
    print("  memdiag", res, flush=True)
    assert res["tt_bytes"] == 1048576 and res["accel_mask"] == 3
    assert res["post_window_free"] > 122880 and res["post_window_maxblock"] > 122880
    return res


def trace_mac(disk, core, suite_list, probe):
    out, tot_n, tot_t = {}, 0, 0
    for key, n, lines in suite_list:
        want = v34_bench.trace(str(probe), n, lines)
        rows, t0 = [], time.time()
        with closing(guest.HeraclesMacWorker(str(disk), core=core)) as w:
            assert w.tt_bytes == 1048576
            for line in lines:
                if line.startswith("+"):
                    w.play_move(line[1:])
                    continue
                if line != "?":
                    w.reset_snapshot()
                    w.new_game()
                    if line.startswith("!"):
                        assert line[1:] == guest.START
                        continue
                    w.set_fen(line)
                r = w.search(0, 0, max_nodes=n)
                row = [r[k] for k in ("move", "score", "depth", "nodes", "ticks")]
                exp = want[len(rows)].split()[-4:]
                assert list(map(str, row[:4])) == exp, f"MISMATCH {key}[{len(rows)}] {core}: {row[:4]} != {exp}"
                rows.append(row)
        assert len(rows) == len(want)
        nodes, ticks = sum(r[3] for r in rows), sum(r[4] for r in rows)
        tot_n, tot_t = tot_n + nodes, tot_t + ticks
        out[key] = dict(count=len(rows), nodes=nodes, ticks=ticks, cps=round(nodes * 60 / ticks, 2))
        print(f"  [{core}] {key:14s} {len(rows):3d} exact, nodes {nodes:,} ticks {ticks:,} ({time.time()-t0:.0f}s)", flush=True)
    return dict(suites=out, total_nodes=tot_n, total_ticks=tot_t, total_cps=round(tot_n * 60 / tot_t, 2))


def mac(name):
    d = OUT / name
    disk, probe = d / "mac.dsk", d / "probe"
    rec = dict(memdiag=memdiag(name), boot={})
    for core in ("jit", "interp"):
        with closing(guest.HeraclesMacWorker(str(disk), core=core)) as w:
            bt = struct.unpack(">I", w._peek_bytes(0x016A, 4))[0]
            assert w.tt_bytes == 1048576 and bt <= 2400, (core, bt)
            for fen, dep, n in PERFT_GUEST:
                w.set_fen(fen)
                assert w.perft(dep)[0] == n
        rec["boot"][core] = bt
        print(f"  {core}: boot {bt} ticks, 3/3 guest perfts", flush=True)
    all_s = suites()
    rec["interp_specials"] = trace_mac(disk, "interp", [s for s in all_s if s[0] not in MAIN], probe)
    rec["jit_full"] = trace_mac(disk, "jit", [s for s in all_s if s[0] in MAIN], probe)
    print(f"==> {name}: full JIT {rec['jit_full']['total_ticks']:,} ticks, {rec['jit_full']['total_cps']} counts/s", flush=True)
    save(name, "mac", rec)
    return rec


if __name__ == "__main__":
    cmd, name, *rest = sys.argv[1:]
    if cmd == "host":
        host(name, Path(rest[0]) if rest else V35_PROBE)
    else:
        mac(name)
