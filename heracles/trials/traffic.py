#!/usr/bin/env python3
"""QA128 access mix on the fixed-work timing lines, and optional guest cold boot."""
import argparse
import json
import subprocess

from build import HOME, OUT
from reference import GOLDEN, HeraclesMacWorker


def boot(src):
    # Resolve the address with a normal boot, then time a new process
    # without the driver's 120-tick sampling and post-boot grace period.
    disk = str(src/"mac.dsk")
    first = HeraclesMacWorker(disk)
    addr, size = first.mb_addr, first.tt_bytes
    first.close()

    class Cold(HeraclesMacWorker):
        def _boot_and_find(self):
            self.mb_addr = addr
            answer = self._cmd(f"WAIT32 {addr+0x38:X} {size:X} 2400")
            assert answer.startswith("@@ OK") and self._peek_bytes(addr, 8) == b"HRC1MAIL"

    w = Cold(disk)
    try:
        def ticks():
            return int(w._cmd("TIME").split()[2])
        allocated = ticks()
        w.new_game()
        ready = ticks()
        # Cold dispatch can include a pending System 6 update event. Restore
        # the uninitialized book and measure again after two idle seconds.
        assert w._cmd("SAVE 0").startswith("@@ OK")
        data = dict(tt=size, allocated=allocated, ready=ready)
        for key in ("immediate", "settled"):
            if key == "settled":
                w.reset_snapshot()
                w._cmd("RUN 120")
            data[key] = []
            for _ in range(2):
                before = ticks()
                reply = w.search(60, 60, max_nodes=0xffffffff)
                assert not reply["nodes"] and reply["move"] == data.setdefault("best", reply["move"])
                data[key].append(ticks()-before)
        return data
    finally:
        w.close()


def measure(name, ref, mac):
    src = OUT/name
    flags = json.loads((src/"manifest.json").read_text())["flags"]
    if name == "S":
        flags.append("-DRELEASE_PROBE")
    path = GOLDEN/f"{ref or name}.json"
    if not path.exists():
        path = OUT/(ref or name)/"reference.json"
    timing = json.loads(path.read_text())["suites"][0]
    exe = src/"traffic"
    subprocess.run(["gcc", "-O3", "-std=c99", "-DTRAFFIC_AUDIT", *flags,
                    "-I", src/"heracles/engine", HOME/"trials/probe.c", "-o", exe], check=True)
    result = subprocess.run([exe, str(timing["nodes"])], text=True, capture_output=True,
                            input="\n".join(timing["lines"])+"\n", check=True)
    assert result.stdout.splitlines() == timing["host"]
    data = json.loads(result.stderr)
    assert sum(data["reads"]) == 48*data["evals"]
    if mac:
        data["boot"] = boot(src)
    print(name, data, flush=True)
    (src/"traffic.json").write_text(json.dumps(data, indent=2)+"\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("builds", nargs="+")
    ap.add_argument("--against")
    ap.add_argument("--mac", action="store_true")
    args = ap.parse_args()
    for name in args.builds:
        measure(name, args.against, args.mac)
