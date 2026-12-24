"""Build a full-precision W2 reference, compressed host and isolated Plus disk."""
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

import numpy as np

import port as kernels
import rice

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/"width"), str(HERE.parent/"v34")]
import w1build as w1
import lab
from lab import REV, digest, guarded, macbuild

OUT = lab.OUT.parent/"w2"
V34 = lab.HERE/"evidence"
I1 = json.loads((V34/"player.json").read_text())
H64 = {"W64_s1": "c2150e1027c704ec3a5d511ffec60230c59641f5d2101433d05873a8838fdc81",
       "W64_s2": "9598fef46906e6cb8db229f551a0e2f1c0648616425bcd84a63e38e7108338a2"}


def load(path):
    return json.loads(path.read_text())


def save(path, record):
    path.write_text(json.dumps(record, indent=2)+"\n")


def source(root):
    delta = V34/"player.patch.gz"
    assert REV == I1["revision"] and digest(delta) == I1["compressed_sha256"]
    src = lab.source(root)
    sp.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=root, check=True,
           input=gzip.decompress(delta.read_bytes()))
    assert all(digest(root/k) == h for k, h in I1["changed"].items())
    return src


def score_bounds(head, pawn=None):
    """Do not combine a pawn-only output bucket with nine queens of material."""
    n = head[:, 1:]*127**2
    extreme = np.sign(n)*((abs(n)+8192) >> 14)
    low = head[:, 0]+np.minimum(extreme, 0).sum(axis=1)
    high = head[:, 0]+np.maximum(extreme, 0).sum(axis=1)
    # PHASE_WT = 0,1,1,2,4,0. Bishop has the highest cp/phase at
    # 353. NNUE_PHASE_BKT's last bucket includes all promoted material.
    material = np.array([8*94+p*353 for p in (0, 3, 6, 9, 12, 15, 19)]+[11247])
    bounds = (np.maximum(abs(low), abs(high))+15)//16+material
    if pawn is not None:
        pawn["uncoupled_pawn"] = int(bounds[0])
        bounds[0] = min(bounds[0], pawn["pawn_bound"])
    assert bounds.max() < w1.SCORE_LIMIT, bounds
    return bounds.tolist()


def export(name, engine):
    model = (w1.ROOT/"nets" if name in H64 else OUT/"nets")/(name+".bin")
    ex = w1.exporter()
    header = engine/"nnue_data_v33.h"
    ex.export_nnue(str(model), str(header), scale=w1.SCALE, qa128=True)
    raw = header.read_text()
    width = w1.read_model(model)[0]
    assert width in (64, 80, 96, 112, 128) and name.startswith(f"W{width}_")
    a = w1.arrays(raw)
    head = np.c_[a["NNUE_B1"], a["NNUE_W1"].reshape(8, 2*width)]
    pawn = None
    if width == 128:
        import table_audit
        rows = np.zeros((768, width), dtype=np.int64)
        rows[w1.ROWS] = a["NNUE_CODEBOOK"][w1.huff_decode(a, 736*width).reshape(-1, width)]
        # Phase zero is identical before and after K90T8.
        pawn = dict(pawn_bound=table_audit.pawn_bound(rows.tolist(), a["NNUE_B0"].tolist(),
                                                      head[0, 1:].tolist(), int(head[0, 0])))
    raw_bounds = score_bounds(head, pawn)
    # Retain W1's direct quantization, lane, LUT and sum checks. Refine
    # only its final scalar score bound, for all widths and both seeds.
    def within_limit(score, arm):
        assert arm == name and score == w1.lut_check(head[:, 1:].ravel(), head[:, 0], width)
        return score < w1.SCORE_LIMIT

    with patch.object(w1, "score_ok", within_limit):
        rec = w1.verify(model, header, ex.make_qa128_codebook(), name)
    head[3:] = np.rint(.9*head[3:]).astype(np.int64)
    head[3:, 0] -= 128
    if name in H64:
        ref = w1.ENGINES/name
        assert digest(model) == H64[name] and digest(header) == digest(ref/"nnue_data.h")
        np.testing.assert_array_equal(head, np.loadtxt(ref/"head_k90t8.txt", dtype=int))
    bound = w1.lut_check(head[:, 1:].ravel(), head[:, 0], width)
    rec.update(model=digest(model), raw=digest(header), k90t8_bound=bound,
               raw_by_phase=raw_bounds, k90t8_by_phase=score_bounds(head, pawn))
    if pawn is not None:
        rec.update(pawn)
    head_text = f"static const int16_t NNUE_W1[{16*width}] = {{\n"
    head_text += ex.fmt_i16_array(head[:, 1:].ravel().tolist())+"\n};\n\n"
    head_text += "static const int16_t NNUE_B1[8] = {\n"
    head_text += ex.fmt_i16_array(head[:, 0].tolist())+"\n};\n\n"
    header.write_text(kernels.replace(raw, "static const int16_t NNUE_W1", "#endif", head_text))
    return rec


def pack(engine, rec):
    path = engine/"nnue_data_v33.h"
    s = path.read_text()
    width = rec["H"]
    idx = w1.huff_decode(w1.arrays(s), 736*width).reshape(736, width)
    data = rice.encode(idx)
    if width >= 112:
        rec["median_rice_bytes"] = len(data)
        data = rice.encode(idx, tune=True)
        assert len(data) <= rec["median_rice_bytes"]
    text = f"static const uint8_t NNUE_L0_COMP[{len(data)}] = {{\n"
    text += w1.exporter().fmt_u8_array(data)+"\n};\n\n"
    path.write_text(kernels.replace(s, "#define NNUE_L0_RAW_LEN", "static const int16_t NNUE_CODEBOOK", text))
    kernels.decoder(engine)
    rec.update(rice_bytes=len(data), packed_bytes=len(data)+2*(rec["levels"]+17*width+8),
               bits_per_weight=round(8*len(data)/idx.size, 4), header=digest(path))


def arrays(folder):
    """Read every installed word, including all 128 activations in all eight buckets."""
    engine = folder/"heracles/engine"
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        exe = Path(tmp)/"dump"
        sp.run(["gcc", "-O2", "-std=c99", *I1["flags"], "-I", engine, "-x", "c", "-", "-o", exe],
               input=b"""#include <stdio.h>
#include "engine_unity.c"
#define DUMP(a) fwrite(a, sizeof(a), 1, stdout)
int main(void) {
    nnue_init();
    DUMP(g_nnue_w0); DUMP(g_nnue_b0); DUMP(g_nnue_lut); DUMP(g_nnue_b1);
    return ferror(stdout);
}
""", check=True)
        return sp.check_output([exe])


def check(name, ref):
    from gates import positions, same, sequence
    a, b = OUT/name, OUT/ref
    values = arrays(a)
    assert values == arrays(b)
    pos = positions()
    r = same(name, *(sequence(d/"uci", ["ucinewgame"], pos) for d in (a, b)))
    assert r["identical"] and r["searches"] == 199
    r.update(reference=digest(b/"uci"), uci=digest(a/"uci"), bytes=len(values),
             tables=hashlib.sha256(values).hexdigest())
    save(a/"gate.json", r)


def build(net, mode):
    assert mode in ("ref", "host", "loop", "unroll", "loop-mem", "unroll-mem")
    name = net+"-"+mode
    folder = OUT/name
    if folder.exists():
        man = load(folder/"manifest.json")
        assert man["uci"] == digest(folder/"uci")
        assert all(digest(folder/p) == h for p, h in man["source"].items())
        return name
    mac = mode not in ("ref", "host")
    flags = I1["flags"]+(["-DMEMDIAG"] if mode.endswith("-mem") else [])
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        src = source(Path(tmp))
        stats = export(net, src/"engine")
        if mode != "ref":
            pack(src/"engine", stats)
        if mac:
            width = stats["H"]
            # H128 diagnostic fork has a 75,848-byte network allowance.
            shared = width == 128 and stats["packed_bytes"] > 75840
            if shared:
                stats["shared_updates"] = True
            stats["bank"] = kernels.mac(src, width, mode.startswith("unroll"), shared=shared)
            os.environ["HERACLES_CFLAGS"] = " ".join(kernels.mac_flags(flags, width))
            macbuild.WT, macbuild.OUT = src, OUT
            macbuild.make(name, flags)
            binary = (folder/"heracles/build/Heracles.bin").read_bytes()
            stats["resource_bytes"] = int.from_bytes(binary[87:91], "big")
        else:
            macbuild.build.HOME, macbuild.build.OUT = src, OUT
            macbuild.build.build(name, flags, False)
    save(folder/"net.json", stats)
    print(name, stats, flush=True)
    return name


def prepare(net, mode):
    guarded()
    # The host match and guest qualification share a seed's reference.
    OUT.mkdir(exist_ok=True, parents=True)
    with (OUT/(net+".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ref = build(net, "ref")
        name = build(net, mode)
        if not (OUT/name/"gate.json").exists():
            check(name, ref)
        if mode != "host":
            build(net, mode+"-mem")
    return name


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        prepare(*arg.split(":"))
