"""Post-W2 sizing and timing. Duplicate real input lanes, with no extra output contribution."""
from contextlib import closing
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile

import numpy as np

import rice
import table_audit
from wide import HERE, I1, OUT, digest, guarded, kernels, load, macbuild, save, source, w1
from plus import DrawnWindow, guest_tables, totals
from boot import Publication
from v34 import bench

BASE = "W96_s2-loop"
EVIDENCE = HERE/"evidence"


def fixture(engine, width):
    """Extend the exact H96 seed 2 model without needing its training file."""
    archive = EVIDENCE/(BASE+".headers.gz")
    assert digest(archive) == load(EVIDENCE/(BASE+".json"))["headers"]
    data = json.loads(gzip.decompress(archive.read_bytes()))
    header = data["nnue_data_v33.h"]
    a = w1.arrays(header)
    levels = a["NNUE_CODEBOOK"]
    rows = table_audit.weights(a["NNUE_L0_COMP"], levels, 96)
    ix = np.searchsorted(levels, np.array(rows)[w1.ROWS])
    assert rice.encode(ix) == a["NNUE_L0_COMP"].astype("u1").tobytes()
    extra = np.arange(0, 96, 96//(width-96))
    assert len(extra) == width-96
    packed = rice.encode(np.c_[ix, ix[:, extra]])
    biases = np.r_[a["NNUE_B0"], a["NNUE_B0"][extra]]
    head = np.pad(a["NNUE_W1"].reshape(16, 96), ((0, 0), (0, width-96)))
    ex = w1.exporter()
    for key, values, fmt in (("L0_COMP", list(packed), ex.fmt_u8_array),
                             ("B0", biases.tolist(), ex.fmt_i16_array),
                             ("W1", head.ravel().tolist(), ex.fmt_i16_array)):
        header = kernels.replace(header, f"NNUE_{key}[", "};",
                                 f"NNUE_{key}[{len(values)}] = {{\n"+fmt(values)+"\n")
    (engine/"nnue_data_v33.h").write_text(header)
    config = data["nnue_config.h"].replace(" 96\n", f" {width}\n").replace(" 48\n", f" {width//2}\n")
    (engine/"nnue_config.h").write_text(config)
    return dict(H=width, duplicate=extra.tolist(), rice_bytes=len(packed),
                packed_bytes=len(packed)+528+34*width, header=digest(engine/"nnue_data_v33.h"))


def build(width, kind):
    guarded()
    assert (width, kind) in ((104, "pawn"), (112, "cold"), (112, "size"),
                            (120, "blend"), (128, "packed"), (128, "shared"))
    name = f"ceiling-{width}-{kind}"
    flags = [*I1["flags"], "-DMEMDIAG"]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        src = source(Path(tmp))
        net = fixture(src/"engine", width)
        kernels.decoder(src/"engine")
        edge = kernels.mac(src, width, shared=kind == "shared")
        if edge["vectors"]:
            net["bank"] = edge
        os.environ["HERACLES_CFLAGS"] = " ".join(flags+["-Os"] if kind == "size" else kernels.mac_flags(flags, width))
        macbuild.WT, macbuild.OUT = src, OUT
        folder = OUT/name
        try:
            macbuild.make(name, flags)
        except sp.CalledProcessError:
            if "no space" not in (folder/"build.log").read_text().lower():
                raise
    binary = (folder/"heracles/build/Heracles.bin").read_bytes()
    size = int.from_bytes(binary[87:91], "big")
    base = load(EVIDENCE/(BASE+".json"))
    limit = (base["resource_bytes"]+511)//512*512+base["plus"]["jit"]["free"]
    result = dict(name=name, net=net, resource=size, limit=limit, headroom=limit-size)
    print(result, flush=True)
    save(folder/"size.json", result)
    if size > limit:
        return
    man = load(folder/"manifest.json")
    assert man["free"] == (limit-size)//512*512
    result.update(disk=digest(folder/"mac.dsk"), free=man["free"])
    with closing(DrawnWindow(str(folder/"mac.dsk"))) as w:
        diag = struct.unpack(">11I", w._peek_bytes(w.mb_addr+0xc4, 44))
        result.update(tt=w.tt_bytes, heap=diag[9], accelerators=diag[8])
        print("memory", w.tt_bytes, diag, flush=True)
        assert w.tt_bytes == 2097152 and diag[8] == (3 if kind == "pawn" else 1)
        assert diag[9] > 120*1024
        ref = OUT/BASE/"probe"
        assert digest(ref) == base["plus"]["jit"]["host"]
        for suite, nodes, lines, _ in bench.guest.check.suites():
            if suite == "special-16384":
                bench.guest.REF[suite] = bench.trace(ref, nodes, lines)
                bench.guest.drive(w, suite, nodes, lines)
                result["special"] = len(bench.guest.REF[suite])
    assert result["special"] == 17
    save(folder/"size.json", result)
    print(name, "H96 oracle OK", flush=True)


def measure(width, kind):
    """Price the layout against the identical H96 search tree, including its cache changes."""
    guarded()
    name = f"ceiling-{width}-{kind}"
    folder = OUT/name
    result = load(folder/"size.json")
    assert result["special"] == 17 and result["net"]["H"] == width
    base = load(EVIDENCE/(BASE+".json"))["plus"]
    ref = base["jit"]
    bench.OUT = OUT
    if not (folder/"jit.json").exists():
        bench.bench(name)
    jit = load(folder/"jit.json")
    assert jit["disk"] == result["disk"] == digest(folder/"mac.dsk")
    assert jit["application"] == bench.application(folder)
    assert all(jit[k] == ref[k] for k in ("maxplus", "rom", "tt_bytes"))
    assert jit["suites"].keys() == ref["suites"].keys()
    for suite, counts in jit["suites"].items():
        assert all(counts[k] == ref["suites"][suite][k] for k in ("trace", "nodes", "searches"))
    with closing(Publication(str(folder/"mac.dsk"))) as w:
        assert 120*w.chunks <= 2400 and w.tt_bytes == jit["tt_bytes"]
        result["startup_ticks"] = 120*w.chunks
    # The zero head masks incorrect input values in added lanes. Check the
    # installed arrays, including those lanes, against the independent reader.
    tables, screen = guest_tables(folder, edge_bank=(kind == "pawn"))
    assert screen == base["screen"]
    gate = dict(tables=hashlib.sha256(tables).hexdigest(), bytes=len(tables))
    bounds = {k: base["net"][k] for k in ("lane_bound", "k90t8_by_phase")}
    header = (folder/"heracles/engine/nnue_data_v33.h").read_text()
    table_audit.verify(header, {**result["net"], **bounds}, gate)
    result.update(gate=gate, screen=screen)
    a, b = totals(jit), totals(ref)
    assert a["nodes"] == b["nodes"]
    ratio = a["ticks"]/b["ticks"]
    result.update(jit=jit, total=a, overhead_pct=round(100*(ratio-1), 3),
                  price=round(141*math.log2(ratio), 2))
    save(EVIDENCE/(name+".json"), result)
    print(name, a, "vs H96", result["overhead_pct"], "%", result["price"], "Elo", flush=True)


if __name__ == "__main__":
    timing = sys.argv[1:2] == ["--measure"]
    for arg in sys.argv[2 if timing else 1:]:
        h, mode = arg.split(":")
        (measure if timing else build)(int(h), mode)
