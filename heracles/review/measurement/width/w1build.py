"""W1 builds (plan.md): export a trained model, check it (G1), write its head
files, build its host switchboard binary and check that (G2).

Use:
  python -B w1build.py g0                         rebuild the snapshot's F2/C binary
  python -B w1build.py build NAME MODEL [CB]      export + G1 + heads + binary + G2
  python -B w1build.py check NAME                 re-run G1 and G2 on an existing build

Everything lives outside the git worktrees, in /home/corban/heracles-tune-data/width:
  src/f2      tune/x01 5eca709 + method/switchboard-f2.patch (G0: rebuilds d2a93a8a...)
  engines/N   one engine directory per net: sources, nnue_data.h, heads, binary, manifest
"""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess as sp
import sys
from pathlib import Path

import numpy as np

ROOT = Path("/home/corban/heracles-tune-data/width")
SNAP = ROOT/"src/f2/heracles"
ENGINES = ROOT/"engines"
EXPORTER = Path("/home/corban/heracles-tune/heracles/tuner/export_nnue_kpk.py")
EXPORTER_SHA = "4c443861c3b3"           # prefix; same file in the main, tune and method trees
F2_SHA = "d2a93a8a1e60ab7c44d1cd923f6a331a542e69095aaef6ff2c17bd7f954497a3"
SCALE = 1.57
SW = {"ALPHARED1": 0x4, "CORR": 0x20, "CONTH": 0x40, "SE": 0x80}
ROWS = [i for i in range(768) if (i//64) % 6 or 8 <= i % 64 < 56]   # 736 stored rows


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def exporter():
    assert sha(EXPORTER).startswith(EXPORTER_SHA), "exporter changed"
    spec = importlib.util.spec_from_file_location("export_nnue_kpk", EXPORTER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def arrays(text):
    return {k: np.array([int(t, 0) for t in re.findall(r"-?0x[\da-fA-F]+|-?\d+", v)])
            for k, v in re.findall(r"(NNUE_\w+)\[\d*\]\s*=\s*\{([^}]+)\}", text)}


def read_model(path):
    raw = Path(path).read_bytes()
    hdr = np.frombuffer(raw[:20], "<i4")
    assert hdr[0] == 0x484E4E33 and hdr[1] == 1 and hdr[3] == 0 and hdr[4] == 1, hdr
    H = int(hdr[2])
    f = np.frombuffer(raw[20:], "<f4")
    sizes = [768*H, H, 16*H, 8]
    assert len(f) == sum(sizes), (len(f), sizes)
    w0, b0, w1, b1 = np.split(f, np.cumsum(sizes)[:-1])
    return H, w0.reshape(768, H), b0, w1, b1


def nearest(values, cb):
    """Nearest codebook index of values*128, ties to the upper level (exporter's rule)."""
    t = values.astype(np.float64)*128.0
    cb = np.asarray(cb, np.float64)
    i = np.clip(np.searchsorted(cb, t, side="left"), 0, len(cb)-1)
    lower = np.clip(i-1, 0, None)
    take = (i > 0) & (np.abs(t-cb[lower]) < np.abs(t-cb[i]))
    return np.where(take, lower, i)


def huff_decode(a, n):
    syms, table, code = iter(a["NNUE_HUFF_SYMS"]), {}, 0
    for depth, length in enumerate(a["NNUE_HUFF_BLCNT"]):
        code <<= 1
        for _ in range(length):
            table[(depth, code)] = next(syms)
            code += 1
    out, bits, code = [], 0, 0
    for bit in np.unpackbits(a["NNUE_L0_COMP"].astype("u1")):
        bits += 1
        code = code*2+int(bit)
        if (bits, code) in table:
            out.append(table[bits, code])
            bits = code = 0
            if len(out) == n:
                break
    assert len(out) == n
    return np.array(out)


SCORE_LIMIT = 28872          # SCORE_MATE_IN_MAX; 11247 = largest material imbalance (trials/integer.py)
# plan.md incident 1: W64_s1's worst-case score bound (all lanes at their table extremes plus
# nine queens) exceeds SCORE_MATE_IN_MAX; accepted because its largest |NN| over 240,000 real
# positions (1,655 cp, g1_audit.json) is under half the 17,625 cp headroom.
SCORE_EXCEPTIONS = {"W64_s1": 1655}


def lut_check(w1, b1, H):
    """trials/integer.py lut() table bounds for any width; returns the worst-case score bound."""
    q = np.arange(128)
    numer = np.asarray(w1, np.int64)[:, None]*q**2
    assert abs(numer).max()+8192 < 2**31
    t = (np.sign(numer)*((abs(numer)+8192)//16384)).reshape(8, 2*H, 128)
    assert abs(t).max() < 32768 and not np.any(t[:, :, 0])
    b1 = np.asarray(b1, np.int64)
    bound = max(abs(t.min(2).sum(1)+b1).max(), abs(t.max(2).sum(1)+b1).max())
    assert bound < 2**31, bound
    return int((bound+15)//16+11247)


def score_ok(score, name):
    if score < SCORE_LIMIT:
        return True
    assert name in SCORE_EXCEPTIONS and SCORE_EXCEPTIONS[name] < (SCORE_LIMIT-11247)//2, (name, score)
    return False


def verify(model, header, cb, name=""):
    """G1: independent decode against a direct quantization of the float model."""
    H, w0, b0, w1, b1 = read_model(model)
    a = arrays(Path(header).read_text())
    assert list(a["NNUE_CODEBOOK"]) == list(cb), "codebook in header differs"
    idx = huff_decode(a, 736*H).reshape(736, H)
    assert np.array_equal(idx, nearest(w0[ROWS], cb)), "L0 indices differ from direct quantization"
    w = np.asarray(cb)[idx]
    qb0 = [max(-30000, min(30000, int(round(float(v)*128)))) for v in b0]
    qw1 = [max(-30000, min(30000, int(round(float(v)*400*SCALE*16.0)))) for v in w1]
    qb1 = [max(-30000, min(30000, int(round(float(v)*400*SCALE*16.0)))) for v in b1]
    assert list(a["NNUE_B0"]) == qb0 and list(a["NNUE_W1"]) == qw1 and list(a["NNUE_B1"]) == qb1
    # Lane bound (plan.md incident 1): each square holds at most one piece and a position
    # has at most 32, so |lane| <= |B0| + the 32 largest per-square maxima over the piece rows.
    # The looser "33 largest weights in any rows" of trials/integer.py is kept as a record.
    full = np.zeros((768, H), np.int64)
    full[ROWS] = w
    per_sq = abs(full).reshape(12, 64, H).max(0)
    lane = int((abs(a["NNUE_B0"])+np.sort(per_sq, axis=0)[-32:].sum(0)).max())
    lane33 = int((abs(a["NNUE_B0"])+np.sort(abs(w), axis=0)[-33:].sum(0)).max())
    assert lane <= 8191, f"per-square lane bound {lane} > 8191"
    score = lut_check(a["NNUE_W1"], a["NNUE_B1"], H)
    ok = score_ok(score, name)
    comp = len(a["NNUE_L0_COMP"])
    total = comp+16+len(a["NNUE_HUFF_SYMS"])+2*len(cb)+2*H+2*len(a["NNUE_W1"])+16
    return dict(H=H, levels=len(cb), l0_bytes=comp, l0_bits_per_weight=round(8*comp/(736*H), 3),
                net_bytes=total, lane_bound=lane, lane_bound_33=lane33, score_bound=score,
                score_within_limit=ok)


def heads(header, H, folder, name=""):
    """Raw head (the export's B1/W1) and k90t8 (method/common.py k90t8)."""
    a = arrays(Path(header).read_text())
    raw = np.c_[a["NNUE_B1"], a["NNUE_W1"].reshape(8, 2*H)].astype(np.int64)
    k = raw.copy()
    k[3:] = np.rint(k[3:]*0.9).astype(np.int64)
    k[3:, 0] -= 128
    out = {}
    for cal, h in (("raw", raw), ("k90t8", k)):
        assert abs(h).max() <= 30000
        score_ok(lut_check(h[:, 1:].ravel(), h[:, 0], H), name)
        path = folder/f"head_{cal}.txt"
        path.write_text("".join(" ".join(map(str, row))+"\n" for row in h))
        out[cal] = str(path)
    return out


def uci(exe, commands):
    p = sp.run([str(exe)], input="uci\n"+"".join(c+"\n" for c in commands)+"quit\n",
               capture_output=True, text=True, timeout=120)
    return p.stdout.splitlines()


def g2(d, H):
    """G2: raw head file reproduces the compiled head; k90t8 differs; switch bits."""
    exe = d/"heracles_switch"
    sw = [f"setoption name SW_{k} value 1" for k in SW]
    base = [s for s in uci(exe, ["swinfo", "isready"]) if s.startswith("info string sw")]
    compiled = re.search(r"head ([0-9a-f]{8})", base[-1])[1]
    sums = {}
    for name in ("raw", "k90t8"):
        out = uci(exe, sw+[f"setoption name HeadFile value {d}/head_{name}.txt", "ucinewgame", "swinfo", "isready"])
        assert not [s for s in out if "error" in s or "unknown" in s], out
        got = re.search(r"sw ([0-9a-f]{8}) head ([0-9a-f]{8})", [s for s in out if s.startswith("info string sw")][-1])
        assert int(got[1], 16) == sum(SW.values()), got[1]
        sums[name] = got[2]
    assert sums["raw"] == compiled, ("raw head does not reproduce the compiled head", sums, compiled)
    assert sums["k90t8"] != compiled
    return sums


def build(name, model, cbfile=None):
    model = Path(model).resolve()
    d = ENGINES/name
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(SNAP/"engine", d, ignore=shutil.ignore_patterns("heracles_*", "*.o"))
    ex = exporter()
    cb = ex.make_qa128_codebook()
    if cbfile:
        cb = [int(s) for s in Path(cbfile).read_text().split()]
        assert cb == sorted(set(cb)) and 2 <= len(cb) <= 256, "codebook must be sorted and distinct"
        ex.make_qa128_codebook = lambda: list(cb)
    header = d/"nnue_data.h"
    ex.export_nnue(str(model), str(header), scale=SCALE, qa128=True)
    if len(cb) != 256:
        text = header.read_text()
        assert text.count("NNUE_CODEBOOK[256]") == 1
        header.write_text(text.replace("NNUE_CODEBOOK[256]", f"NNUE_CODEBOOK[{len(cb)}]"))
    g1 = verify(model, header, cb, name)
    hd = heads(header, g1["H"], d, name)
    sp.run(["make", "-s", "-C", str(d), "heracles_switch"], check=True)
    sums = g2(d, g1["H"])
    man = dict(name=name, model=str(model), model_sha256=sha(model),
               codebook=str(cbfile) if cbfile else "qa128-256", codebook_levels=len(cb),
               nnue_data_sha256=sha(header), exe=str(d/"heracles_switch"), exe_sha256=sha(d/"heracles_switch"),
               heads=hd, head_sha256={k: sha(v) for k, v in hd.items()}, head_sums=sums, g1=g1,
               snapshot=str(SNAP))
    (d/"manifest.json").write_text(json.dumps(man, indent=1)+"\n")
    print(json.dumps(dict(name=name, **g1, head_sums=sums, exe_sha256=man["exe_sha256"][:12])))
    return man


def check(name):
    d = ENGINES/name
    man = json.loads((d/"manifest.json").read_text())
    assert sha(man["model"]) == man["model_sha256"] and sha(d/"heracles_switch") == man["exe_sha256"]
    cb = (exporter().make_qa128_codebook() if man["codebook"] == "qa128-256"
          else [int(s) for s in Path(man["codebook"]).read_text().split()])
    g1 = verify(man["model"], d/"nnue_data.h", cb, name)
    assert g1 == man["g1"]
    assert g2(d, g1["H"]) == man["head_sums"]
    print(name, "G1 and G2 pass")


def g0():
    d = ROOT/"g0-rebuild"
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(SNAP/"engine", d, ignore=shutil.ignore_patterns("heracles_*", "*.o"))
    sp.run(["make", "-s", "-C", str(d), "heracles_switch"], check=True)
    got = sha(d/"heracles_switch")
    shutil.rmtree(d)
    assert got == F2_SHA, got
    print("G0 pass: snapshot rebuilds the F2/C binary", got[:12])


if __name__ == "__main__":
    if sys.argv[1:2] == ["g0"]:
        g0()
    elif sys.argv[1:2] == ["build"] and len(sys.argv) in (4, 5):
        build(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) == 5 else None)
    elif sys.argv[1:2] == ["check"] and len(sys.argv) == 3:
        check(sys.argv[2])
    else:
        raise SystemExit(__doc__)
