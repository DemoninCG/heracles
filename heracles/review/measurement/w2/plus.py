"""Compare the real Plus RAM image with the stock exporter, then reuse I1's gates."""
from contextlib import closing
import hashlib
import math
from pathlib import Path
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

import numpy as np

import bank
import boot
from wide import I1, OUT, V34, arrays, digest, guarded, load, prepare, save
from v34 import bench, stack, verify


class DrawnWindow(bench.guest.HeraclesMacWorker):
    """TT publication can precede window creation and drawing."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        assert self._cmd("RUN 120").startswith("@@ OK")


def guest_tables(folder, edge_bank=True):
    """Read the installed evaluation tables in the host reference's byte order."""
    elf = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    symbols = {}
    for line in sp.check_output(["nm", "-S", elf], text=True).splitlines():
        fields = line.split()
        if len(fields) == 4:
            symbols[fields[3]] = (int(fields[0], 16), int(fields[1], 16))
    with closing(DrawnWindow(str(folder/"mac.dsk"))) as w:
        with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
            pbm = Path(tmp)/"first.pbm"
            assert w.snap_pbm(pbm).startswith("@@ OK")
            screen = digest(pbm)
            # I1, the same ROM and Max Plus, 120 ticks after its initial snapshot.
            assert screen == "51e3749434d1ce133bcee38899ae2668156075704e47d9f28690644e08fb57e4"

        def read(key):
            addr, n = symbols[key]
            start = w.mb_addr-symbols["g_mailbox"][0]+addr
            data = b"".join(w._peek_bytes(start+i, min(1024, n-i)) for i in range(0, n, 1024))
            assert len(data) == n
            return data

        assert w.tt_bytes == 2097152 and symbols["g_eval_tt"][1] == 262144
        assert int.from_bytes(read("quiet_mid"), "big")
        assert bool(int.from_bytes(read("edge_bank"), "big")) == edge_bank
        observed = bytearray()
        for key, size in [("g_nnue_w0", 4), ("g_nnue_b0", 4), ("g_nnue_lut", 2), ("g_nnue_b1", 2)]:
            observed.extend(np.frombuffer(read(key), dtype=f">i{size}").astype(f"=i{size}").tobytes())
    return observed, screen


def installed(name):
    folder = OUT/name
    stats = load(folder/"net.json")
    expected = arrays(OUT/(name.split("-")[0]+"-ref"))
    observed, screen = guest_tables(folder, edge_bank=bool(stats["bank"]["vectors"]))
    assert observed == expected
    gate = load(folder/"gate.json")
    assert gate["tables"] == hashlib.sha256(observed).hexdigest()
    print(name, len(observed), "guest bytes match reference, accelerator mask verified", flush=True)
    return dict(net=stats, gate=gate, guest_tables=gate["tables"], screen=screen)


def totals(jit):
    return {key: sum(jit["suites"][s][key] for s in ("ordinary", "late", "second"))
            for key in ("ticks", "nodes")}


def measure(name):
    guarded()
    folder = OUT/name
    assert (folder/"manifest.json").exists() and (OUT/(name+"-mem")/"manifest.json").exists()
    bench.OUT = stack.OUT = verify.OUT = OUT
    report = installed(name)
    if not (folder/"jit.json").exists():
        bench.bench(name)
    jit = load(folder/"jit.json")
    assert jit["disk"] == digest(folder/"mac.dsk")
    base = load(V34/"guest.json")["integrated"]["jit"]
    assert base["disk"] == I1["disk"] and all(jit[k] == base[k] for k in ("rom", "maxplus", "tt_bytes"))
    a, b = totals(jit), totals(base)
    ratio = (a["ticks"]*b["nodes"])/(b["ticks"]*a["nodes"])
    print(name, "vs I1", a, b, "ratio", ratio, flush=True)
    edge = report["net"]["bank"]["bytes"]
    mask = 3 if edge else 1
    if not (folder/"verify.json").exists():
        with patch.object(verify, "HeraclesMacWorker", DrawnWindow):
            verify.verify(name, accelerator_mask=mask)
    memory, interp = (load(folder/(k+".json")) for k in ("verify", "interp"))
    assert jit["disk"] == memory["disk"] == interp["disk"]
    assert memory["accelerator_mask"] == mask
    assert memory["allocations"][4]-memory["allocations"][6] == (edge+8 if edge else 0)
    assert sum(v["searches"] for v in interp["suites"].values()) == 51
    assert all(jit["suites"][s]["trace"] == v["trace"] for s, v in interp["suites"].items())
    if not (folder/"stack.json").exists():
        stack.inspect(name)
    watermark = load(folder/"stack.json")
    assert watermark["disk"] == jit["disk"]
    if not (folder/"bank.json").exists():
        bank.inspect(name)
    if not (folder/"boot.json").exists():
        boot.audit(name)
    for check in ("bank", "boot"):
        assert load(folder/(check+".json"))["disk"] == jit["disk"]
    report.update(name=name, jit=jit, interp=interp, memory=memory, stack=watermark, total=a,
                  i1=b, overhead_pct=round(100*(ratio-1), 4), cost=round(141*math.log2(ratio), 2))
    save(folder/"plus.json", report)
    print(name, "overhead %", report["overhead_pct"], "price", report["cost"], flush=True)
    return report


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        measure(prepare(*arg.split(":")))
