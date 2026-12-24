"""Run the full guest gates for the frozen short-panel winner at each width."""
from contextlib import closing
import hashlib
from itertools import product
import subprocess as sp
from unittest.mock import patch

from disks import ARM, PANEL, bench, build, hash_rows, inputs, installed, plus
from history import addresses
from player import OUT, PLAYER, WIDE, TRANSFER, build_name, control, digest, load, save
from v34 import stack, verify


class MarkSearch(stack.Watermark):
    def mark(self):
        # The driver saves slot 0 at TT publication + 30 ticks. On some
        # builds the initial draw is *using* this range then. Only locate
        # the reserved span; do not write to it or replace the saved boot.
        self.limit = int.from_bytes(self._peek_bytes(0x130, 4), "big")
        self.a5 = int.from_bytes(self._peek_bytes(0x908, 4), "big")
        assert 0 < self.limit == int.from_bytes(self._peek_bytes(0x114, 4), "big")
        assert self.a5 < 4194304 and self.a5-self.limit == 56*1024
        self.start = self.limit+16
        self.pattern = hashlib.shake_128(b"Heracles 3.4 stack").digest(48*1024-16)

    def new_game(self):
        super().new_game()
        # The first mailbox command has now completed.
        for i in range(0, len(self.pattern), 512):
            self._poke_bytes(self.start+i, self.pattern[i:i+512])


def table(w, folder, arm):
    """Read back all assigned quiet slots, independently of the allocation search."""
    elf = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    symbols = {f[2]: int(f[0], 16) for line in sp.check_output(["nm", elf], text=True).splitlines()
               if len(f := line.split()) == 3}
    ptr = w.mb_addr+symbols["quiet_mid"]-symbols["g_mailbox"]
    start = int.from_bytes(w._peek_bytes(ptr, 4), "big")-32768
    assert 0 < start < start+0xff00 <= 4194304
    raw = b"".join(w._peek_bytes(start+i, min(1024, 0xff00-i)) for i in range(0, 0xff00, 1024))
    seen = set()

    def check(m, expected):
        # Add a signed word displacement to the center, as partition_ch does.
        i = 32768+int.from_bytes(((2*m) & 65535).to_bytes(2, "big"), "big", signed=True)
        assert 0 <= i <= len(raw)-2 and i not in seen
        assert int.from_bytes(raw[i:i+2], "big") == expected
        seen.add(i)

    transpose = arm in ("quiet-keys", "quiet-joint")
    for f, t in product(range(64), repeat=2):
        for flags in (0, 8, 0x800, 0x808):
            m = (f+8*(f//8)) | ((t+8*(t//8)) << 8) | flags
            expected = 2*(64*t+f if transpose else 64*f+t)
            check(m, expected)
            if t//8 in (0, 7):
                check(m | 128, expected)
    quiet = len(seen)
    if ARM.get(arm, {}).get("table"):
        base = addresses()["base"]
        for pc, t in product(range(1, 16), range(64)):
            check(base+256*pc+t+8*(t//8), pc*64+t)
    result = dict(quiet=quiet, packed=len(seen)-quiet)
    if transpose:
        addr = w.mb_addr+symbols["ch_prefix"]-symbols["g_mailbox"]
        expected = b"".join((((i >> 1) & 255) | ((i & 1) << 13) | ((i & 512) << 5)).to_bytes(2, "big")
                            for i in range(1024))
        assert w._peek_bytes(addr, 1024)+w._peek_bytes(addr+1024, 1024) == expected
        result.update(transpose=True, prefixes=1024)
    return result


def price(folder, ref, build_info):
    """One pass for ticks, submission parity and observed stack, with stock W2 driver."""
    key = folder/"jit.json"
    if key.exists():
        saved = load(key)
        assert saved["disk"] == build_info["disk"] and saved["host"] == digest(folder/"probe")
        return saved
    flags = ref["jit"]["flags"]
    clean = bench.probe(folder, flags)
    audit = bench.probe(folder, flags, "-DSOFT_CHECK", "-DC3_CHECK", name="audit")
    record = dict(**build_info, flags=flags, host=digest(clean), audit=digest(audit),
                  rom=ref["jit"]["rom"], maxplus=ref["jit"]["maxplus"], suites={}, remaining={})
    with closing(MarkSearch(str(folder/"mac.dsk"))) as w:
        assert w.tt_bytes == ref["jit"]["tt_bytes"] == 2097152
        record["tt_bytes"] = w.tt_bytes
        record["decoder"] = table(w, folder, record["arm"])
        w.mark()
        record["marked"] = len(w.pattern)
        for suite, n, lines, _ in bench.guest.check.suites():
            baseline = ref["jit"]["suites"][suite]
            rows = bench.trace(clean, n, lines)
            assert rows == bench.trace(audit, n, lines)
            assert hash_rows(rows) == baseline["trace"]
            assert sum(int(row.split()[-1]) for row in rows) == baseline["nodes"]
            bench.guest.REF[suite] = rows
            w.minimum = len(w.pattern)
            ticks = bench.guest.drive(w, suite, n, lines)
            record["suites"][suite] = dict(baseline, ticks=ticks)
            record["remaining"][suite] = w.minimum
            print(folder.name, suite, baseline["ticks"], "->", ticks, "free stack", w.minimum, flush=True)
    assert sum(r["searches"] for r in record["suites"].values()) == 299
    assert min(record["remaining"].values()) > 0
    save(key, record)
    return record


def qualify(player, arm):
    ref = control(player)
    name = build_name(player, arm)
    folder = OUT/name
    record = build(name, arm, player)
    follow = next((s for s in ("push", "quiet") if arm.startswith(s+"-")), "")
    if player == PLAYER:
        panel = load(OUT/((follow or "screen")+".json"))
        assert record == panel["arms"][arm]["build"]
    diag = build(name+"-mem", arm, player)
    assert diag["patch"] == record["patch"]
    observed, screen = plus.guest_tables(folder, edge_bank=bool(ref["net"]["bank"]["vectors"]))
    assert hashlib.sha256(observed).hexdigest() == ref["guest_tables"]
    assert screen == ref["screen"]
    jit = price(folder, ref, record)
    mask = ref["memory"]["accelerator_mask"]
    if not (folder/"verify.json").exists():
        with patch.object(verify, "HeraclesMacWorker", plus.DrawnWindow), patch.object(verify, "OUT", OUT):
            verify.verify(name, accelerator_mask=mask)
    memory = load(folder/"verify.json")
    interp = load(folder/"interp.json")
    assert memory["disk"] == jit["disk"] == interp["disk"]
    assert memory["diagnostic"] == diag["disk"] and memory["accelerator_mask"] == mask
    assert memory["free_heap"] > 120*1024 and memory["tt"] == 2097152
    edge = ref["net"]["bank"]["bytes"]
    assert memory["allocations"][4]-memory["allocations"][6] == (edge+8 if edge else 0)
    assert sum(s["searches"] for s in interp["suites"].values()) == 51
    assert all(s["trace"] == jit["suites"][k]["trace"] for k, s in interp["suites"].items())
    total = plus.totals(jit)
    assert total["nodes"] == ref["total"]["nodes"]
    result = dict(jit=jit, interp=interp, memory=memory, total=total, screen=screen,
                  guest_tables=ref["guest_tables"], reference=ref["jit"]["disk"],
                  baseline=ref["total"], installed=installed(folder),
                  faster=all(jit["suites"][k]["ticks"] < ref["jit"]["suites"][k]["ticks"] for k in PANEL),
                  speed_pct=round(100*(ref["total"]["ticks"]/total["ticks"]-1), 5))
    if follow and player not in TRANSFER:
        prior = load(OUT/(player+".json"))["jit"]["suites"]
        result["beats_joint"] = all(jit["suites"][k]["ticks"] < prior[k]["ticks"] for k in PANEL)
    if follow == "quiet":
        result["startup"] = {}
        for core in ("jit", "interp"):
            with closing(plus.boot.Publication(str(folder/"mac.dsk"), core=core)) as w:
                assert w.tt_bytes == 2097152 and w.chunks <= 20
                result["startup"][core] = w.chunks*120
    save(OUT/((follow+"-" if follow else "")+player+".json"), result)
    print(player, result["total"], "speed %", result["speed_pct"], flush=True)
    return result


if __name__ == "__main__":
    inputs()
    choice = load(OUT/"screen.json")["choice"]
    assert choice != "ref"
    for player in (PLAYER, WIDE):
        qualify(player, choice)
