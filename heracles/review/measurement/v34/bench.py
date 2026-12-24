"""Trace, time, or profile an isolated build against its own C reference."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from lab import LAB, OUT, digest, guarded, make
import guest
from handoff import application, manifest
from mac_driver import MAXPLUS_DEFAULT, ROM_DEFAULT


def probe(folder, flags, *extra, name="probe"):
    exe = folder/name
    sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", *flags, *extra,
            "-I", folder/"heracles/engine", LAB/"trials/probe.c", "-o", exe], check=True)
    return exe


def trace(exe, nodes, lines):
    out = sp.check_output([exe, str(nodes)], input="\n".join(lines)+"\n", text=True).splitlines()
    assert len(out) == sum(not s.startswith(("!", "+")) for s in lines)
    return out


def profile(folder, w):
    # Half-open ELF ranges from the linked full 0x24 build's disassembly.
    # Correction update is inlined into ab_entry. The compiler helper
    # __mulsi3 also has other callers, so keep it separate.
    assert application(folder) == "3878edd99ecb17a782f38d7e69c46e52f650da2473bf4e714d4782cf95a43646"
    ranges = dict(pawn_after=[(0x76a0, 0x7800)], apply=[(0x95ec, 0x96ee)],
                  update_index=[(0x1053a, 0x105cc)],
                  bonus_gravity_store=[(0x105cc, 0x1068c), (0x11374, 0x113bc)],
                  mulsi3=[(0x22b8, 0x22da)])
    pcs = {k-w.base: v for k, v in w.pcs.items() if k < 0x400000}
    counts = {key: sum(v for k, v in pcs.items() if any(a <= k < b for a, b in spans))
              for key, spans in ranges.items()}
    return dict(samples=sum(pcs.values()), counts=counts,
                pct={k: round(100*v/sum(pcs.values()), 3) for k, v in counts.items()})


def bench(name, mode="jit"):
    folder = OUT/name
    if not folder.exists():
        make(name)
    data = manifest(folder)
    exe = probe(folder, data["flags"])
    parent = {"fast": "full", "key16": "full", "disabled": "base"}.get(name)
    if parent or name == "np":
        if parent:
            ref = json.loads((OUT/parent/"jit.json").read_text())
        checked = probe(folder, data["flags"], "-DC3_CHECK", "-DSB_CHECK_PKEY", name="checked")
        for suite, nodes, lines, _ in guest.check.suites():
            rows = trace(checked, nodes, lines)
            if parent:
                assert hashlib.sha256("\n".join(rows).encode()).hexdigest() == ref["suites"][suite]["trace"], suite
            else:
                assert rows == trace(exe, nodes, lines)
        print(name, "checked all traces vs", parent or "unobserved", flush=True)
    assert data["disk"] == digest(folder/"mac.dsk")
    assert (folder/"mac.dsk").stat().st_size == 819200
    core = "interp" if mode == "interp" else "jit"
    worker = guest.Sampler if mode == "profile" else guest.HeraclesMacWorker
    result = dict(mode=mode, flags=data["flags"], disk=data["disk"], free=data["free"],
                  application=application(folder), host=digest(exe), maxplus=digest(MAXPLUS_DEFAULT),
                  rom=digest(ROM_DEFAULT), suites={})
    assert result["maxplus"] == "27de9d7ea60c2cdc563c4cc5924803f7bc1302cfee590518334ce83095da23c3"
    assert result["rom"] == "dd908e2b65772a6b1f0c859c24e9a0d3dcde17b1c6a24f4abd8955846d7895e7"
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        w = worker(str(folder/"mac.dsk"), core=core)
        try:
            result["tt_bytes"] = w.tt_bytes
            assert w.tt_bytes == 2097152
            if mode == "profile":
                w.output = Path(tmp)/"pcs"
                w.base = guest.code_base(w, folder/"heracles/build/cmake/Heracles.code.bin.gdb")
            for suite, nodes, lines, _ in guest.check.suites():
                if mode == "profile" and suite not in ("ordinary", "late"):
                    continue
                if mode == "interp" and not suite.startswith("special-"):
                    continue
                w.pcs = Counter()
                rows = trace(exe, nodes, lines)
                guest.REF[suite] = rows
                ticks = guest.drive(w, suite, nodes, lines)
                rec = dict(searches=len(rows), nodes=sum(int(r.split()[-1]) for r in rows),
                           trace=hashlib.sha256("\n".join(rows).encode()).hexdigest())
                if parent:
                    assert ref["suites"][suite]["trace"] == rec["trace"]
                if mode == "profile":
                    rec.update(profile(folder, w))
                else:
                    rec["ticks"] = ticks
                result["suites"][suite] = rec
                print(name, mode, suite, rec, flush=True)
        finally:
            w.close()
    if mode == "jit":
        assert sum(r["searches"] for r in result["suites"].values()) == 299
    (folder/f"{mode}.json").write_text(json.dumps(result, indent=2)+"\n")


if __name__ == "__main__":
    guarded()
    for arg in sys.argv[1:]:
        bench(*arg.split(":"))
