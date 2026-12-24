"""Guarded cyclic 40/2 with explicit disk pins and an exact sample-size check."""
from collections import Counter
from functools import lru_cache
import json
import math
import struct
import subprocess as sp
from unittest.mock import patch

from lab import BOOK, OUT, RELEASE, digest, guarded
import rt_match
import mac_driver
import pairs
from v34.clock_audit import review

original_pair = rt_match.pair


@lru_cache
def context_offset(disk):
    """SearchCtx and the mailbox are in the same relocated data segment."""
    elf = disk.parent/"heracles/build/cmake/Heracles.code.bin.gdb"
    symbols = {}
    for line in sp.check_output(["nm", elf], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[-1] in ("g_ctx", "g_mailbox"):
            symbols[fields[-1]] = int(fields[0], 16)
    return symbols["g_ctx"]-symbols["g_mailbox"]


def recorded_pair(task):
    """Keep the 3.3 referee; log its calls *outside* the guest clock interval."""
    _, fen, disks = task
    turns = []

    class Observer(rt_match.Guest):
        def search(self, rem, done):
            r = super().search(rem, done)
            # PEEK advances no guest time. Read the actual interrupt bit:
            # a completed iteration can also end on a multiple of 64.
            addr = self.mac.mb_addr
            value = int.from_bytes(self.mac._peek_bytes(addr+0x28, 4), "big", signed=True)
            ctx = self.mac._peek_bytes(addr+context_offset(self.disk), 44)
            depth, soft, hard, limit, book, _, _, _, _, nodes, stopped = struct.unpack(">11I", ctx)
            assert (soft, hard) == pairs.limits(rem, done) and depth == limit == book == 0
            assert nodes == (r["nodes"] & ~63) and stopped in (0, 1)
            assert not stopped or (nodes == r["nodes"] and r["ticks"] >= hard)
            turns.append([disks.index(self.disk), rem, done, r["move"], r["depth"],
                          r["nodes"], r["ticks"], r["debit"], value, stopped])
            return r

    with patch.object(rt_match, "Guest", Observer):
        row = original_pair(task)
    row["fen"] = fen
    for g in row["games"]:
        n = g["plies"] + int(g["end"] in ("ILLEGAL", "FLAG"))
        g["turns"], turns = turns[:n], turns[n:]
    assert not turns
    return row


def price(name):
    s = json.loads((OUT/name/"jit.json").read_text())["suites"]
    totals = [sum(s[k][field] for k in ("ordinary", "late", "second")) for field in ("ticks", "nodes")]
    return totals[0]/totals[1]


def clock(stage="R2"):
    guarded()
    test, lo, hi = {"R2": ("C1", 27600, 27760), "R3": ("I1", 28000, 28256)}[stage]
    host = json.loads((OUT/test/"result.json").read_text())
    name = "fast" if test == "C1" else host["test"]
    folder = OUT/name
    assert host["nodes"] == 98304 and host["base"] == "base" and digest(BOOK) == host["book"]
    assert digest(OUT/test/"pairs.jsonl") == host["ledger"]
    if test == "I1":
        assert host["pairs"] == 768 and host["lines"] == [18500, 19268]
        assert host["engines"][name] == digest(folder/"uci")
    cost = 141*math.log2(price(name)/price("base"))
    assert host["ci95"][0] > 0 and host["elo"] > cost
    disk, ref = folder/"mac.dsk", RELEASE/"mac.dsk"
    assert digest(ref) == "1177d087c6a21ac1c3c4bd6ae21aacea798bf28c066339ebd17f3b87886f32fe"
    assert digest(RELEASE/"uci") == host["engines"]["base"]
    memory = json.loads((folder/"verify.json").read_text())
    timing = json.loads((folder/"jit.json").read_text())
    assert digest(disk) == memory["disk"] == timing["disk"]
    assert memory["tt"] == 2097152 and memory["accelerator_mask"] == 3
    assert sum(s["searches"] for s in timing["suites"].values()) == 299
    check = json.loads((folder/"interp.json").read_text())
    assert check["disk"] == digest(disk) and sum(s["searches"] for s in check["suites"].values()) == 51
    assert all(timing["suites"][k]["trace"] == v["trace"] for k, v in check["suites"].items())
    path = OUT/(stage+".jsonl")
    pins = dict(rom=digest(mac_driver.ROM_DEFAULT), maxplus=digest(mac_driver.MAXPLUS_DEFAULT),
                harness=digest(rt_match.__file__), driver=digest(mac_driver.__file__),
                clock=digest(__file__), period_rules=digest(pairs.__file__),
                context_offsets=[context_offset(d) for d in (disk, ref)])
    assert all(pins[k] == timing[k] for k in ("maxplus", "rom"))
    pin = path.with_suffix(".pins.json")
    if not pin.exists():
        pin.write_text(json.dumps(pins, indent=2)+"\n")
    assert pins == json.loads(pin.read_text())
    if path.exists():
        cfg = json.loads(path.read_text().splitlines()[0])
        assert cfg["sha256"] == [digest(disk), digest(ref)] and cfg["lines"] == [lo, hi]
        assert cfg["period"] == 432000 and cfg["sprt"] is None
    with patch.object(rt_match, "pair", recorded_pair):
        rt_match.run(stage, disk, ref, lo, hi, path)
    rows = rt_match.rows_of(path)
    assert sorted(rows) == list(range(lo, hi)) and len(path.read_text().splitlines()) == 1+hi-lo
    assert [rows[i]["fen"] for i in range(lo, hi)] == rt_match.book(lo, hi)
    games = [g for r in rows.values() for g in r["games"]]
    assert all([g["a_white"] for g in r["games"]] == [True, False] for r in rows.values())
    counts = Counter(g["a_score"] for g in games)
    result = rt_match.score(path)
    result.update(wdl=[counts[x] for x in (1, .5, 0)], ledger=digest(path),
                  book=digest(BOOK), disks=[digest(disk), digest(ref)], lines=[lo, hi],
                  test=name, host_ledger=host["ledger"], **pins, audit=review(rows.values()))
    result["passed"] = result["ci95"][0] > 0 and not result["ends"].get("ILLEGAL")
    (OUT/(stage+".json")).write_text(json.dumps(result, indent=2)+"\n")
    print(result, flush=True)


if __name__ == "__main__":
    clock()
