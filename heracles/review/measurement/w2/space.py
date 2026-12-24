"""Capacity fixtures (zero padding) and first-seed pilots (real weights).

Measure disk and heap and exercise wide Mac paths against a known search
oracle. Timings and tournament qualification use the seed 2 disks in plus.py.
"""
from contextlib import closing
import os
from pathlib import Path
import struct
import sys
import tempfile

import numpy as np

from wide import H64, HERE, I1, OUT, digest, guarded, kernels, load, macbuild, pack, prepare, save, source, w1
from plus import DrawnWindow, bank, installed
from v34 import bench


def pad(engine, width):
    ex = w1.exporter()
    path = w1.ROOT/"nets/W64_s2.bin"
    assert digest(path) == H64["W64_s2"]
    h, w, b, head, bias = w1.read_model(path)
    extend = lambda a: np.pad(a, ((0, 0), (0, width-h)))
    f = np.concatenate([extend(a).ravel() for a in (w, b[None, :], head.reshape(16, h))]+[bias])
    model = engine.parent/"test.bin"
    model.write_bytes(struct.pack("<5i", 0x484e4e33, 1, width, 0, 1)+f.astype("<f4").tobytes())
    header = engine/"nnue_data_v33.h"
    ex.export_nnue(str(model), str(header), scale=w1.SCALE, qa128=True)
    r = w1.verify(model, header, ex.make_qa128_codebook())
    k = np.loadtxt(w1.ENGINES/"W64_s2/head_k90t8.txt", dtype=int)
    out = extend(k[:, 1:].reshape(16, h)).ravel()
    text = f"static const int16_t NNUE_W1[{16*width}] = {{\n"+ex.fmt_i16_array(out.tolist())+"\n};\n\n"
    text += "static const int16_t NNUE_B1[8] = {\n"+ex.fmt_i16_array(k[:, 0].tolist())+"\n};\n\n"
    header.write_text(kernels.replace(header.read_text(), "static const int16_t NNUE_W1", "#endif", text))
    pack(engine, r)
    return r


def fixture(width):
    guarded()
    assert width in (80, 96)
    name = f"capacity-{width}"
    flags = I1["flags"]+["-DMEMDIAG"]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        src = source(Path(tmp))
        net = pad(src/"engine", width)
        bank = kernels.bank(src/"engine", width)
        kernels.assembly(src, width, False)
        kernels.compact(src)
        os.environ["HERACLES_CFLAGS"] = " ".join(flags)
        macbuild.WT, macbuild.OUT = src, OUT
        folder = macbuild.make(name, flags)
    man = load(folder/"manifest.json")
    binary = (folder/"heracles/build/Heracles.bin").read_bytes()
    total = int.from_bytes(binary[87:91], "big")
    case = dict(width=width, active=64, disk=man["disk"], free=man["free"], bank=bank,
                resource=total, network=net["packed_bytes"], payload=net["rice_bytes"],
                payload_allowance=net["rice_bytes"]+man["free"])
    with closing(DrawnWindow(str(folder/"mac.dsk"))) as w:
        values = struct.unpack(">11I", w._peek_bytes(w.mb_addr+0xc4, 44))
        case.update(tt=w.tt_bytes, heap=values[9], accelerators=values[8])
        print(case, flush=True)
        assert values[8] == 3 and w.tt_bytes == 2097152 and values[9] > 120*1024
        exe = bench.probe(OUT/"W64_s2-ref", I1["flags"], name="oracle")
        for suite, nodes, lines, _ in bench.guest.check.suites():
            if suite == "special-16384":
                rows = bench.trace(exe, nodes, lines)
                bench.guest.REF[suite] = rows
                bench.guest.drive(w, suite, nodes, lines)
                case["special"] = len(rows)
    assert case["special"] == 17
    save(folder/"capacity.json", case)
    path = HERE/"evidence/capacity.json"
    report = load(path) if path.exists() else {}
    report[str(width)] = case
    path.parent.mkdir(exist_ok=True)
    save(path, report)


def pilot(net):
    """Use seed 1 to test the layout against the original Huffman export."""
    assert net in ("W80_s1", "W96_s1")
    host = prepare(net, "host")
    name = prepare(net, "loop")
    folder = OUT/name
    check = installed(name)
    assert check["gate"]["uci"] == digest(OUT/host/"uci")
    bank.inspect(name)
    ref = bench.probe(OUT/(net+"-ref"), I1["flags"], name="oracle")
    with closing(DrawnWindow(str(OUT/(name+"-mem")/"mac.dsk"))) as w:
        values = struct.unpack(">11I", w._peek_bytes(w.mb_addr+0xc4, 44))
        assert values[8] == 3 and values[9] > 120*1024 and w.tt_bytes == 2097152
    suite, nodes, lines, _ = next(row for row in bench.guest.check.suites() if row[0] == "special-16384")
    with closing(DrawnWindow(str(folder/"mac.dsk"))) as w:
        rows = bench.trace(ref, nodes, lines)
        assert len(rows) == 17
        bench.guest.REF[suite] = rows
        bench.guest.drive(w, suite, nodes, lines)
        result = dict(arm=name, guest_tables=check["guest_tables"], screen=check["screen"],
                      special=len(rows), free=load(folder/"manifest.json")["free"],
                      heap=values[9], tt=w.tt_bytes, bank=load(folder/"bank.json"),
                      net=check["net"], gate=check["gate"])
    assert result["bank"]["disk"] == digest(folder/"mac.dsk")
    save(folder/"pilot.json", result)
    (HERE/"evidence").mkdir(exist_ok=True)
    save(HERE/"evidence"/(net+"-pilot.json"), result)
    print(name, "free disk", result["free"], "heap", result["heap"], "matched", len(rows), flush=True)


if __name__ == "__main__":
    for h in sys.argv[1:]:
        if h.startswith("W"):
            pilot(h)
        else:
            fixture(int(h))
