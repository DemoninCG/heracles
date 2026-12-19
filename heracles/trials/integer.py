#!/usr/bin/env python3
"""Independent QA128 decoder, overflow checks and host/guest comparison."""
import argparse
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from build import HOME, OUT
from reference import HeraclesMacWorker, positions

QQ = Path("/home/corban/heracles_review_work/qq")
ROW = np.dtype([("q", "u1", (96,)), ("bucket", "u1"), ("side", "u1"),
                ("mat", "<i2"), ("raw", "<i2"), ("eval", "<i2"),
                ("label", "<i2"), ("result", "<i2")])
KNOTS = np.array([0, 16, 32, 64, 96, 128])
MATERIAL = np.array([94, 338, 353, 518, 981, 0] * 2)
MATERIAL[6:] *= -1


def arrays(text):
    return {k: np.array([int(t, 0) for t in re.findall(r"-?0x[\da-fA-F]+|-?\d+", v)])
            for k, v in re.findall(r"(NNUE_\w+)\[\d*\]\s*=\s*\{([^}]+)\}", text)}


def decode(a):
    syms = iter(a["NNUE_HUFF_SYMS"])
    table = {}
    code = 0
    for depth, length in enumerate(a["NNUE_HUFF_BLCNT"]):
        code <<= 1
        for _ in range(length):
            table[(depth, code)] = next(syms)
            code += 1
    decoded, bits, code = [], 0, 0
    for bit in np.unpackbits(a["NNUE_L0_COMP"].astype("u1")):
        bits += 1
        code = code * 2 + int(bit)
        if (bits, code) in table:
            decoded.append(table[bits, code])
            bits = code = 0
            if len(decoded) == 736 * 48:
                break
    w = np.zeros((768, 48), dtype=int)
    valid = [i for i in range(768) if (i // 64) % 6 or 8 <= i % 64 < 56]
    w[valid] = a["NNUE_CODEBOOK"][decoded].reshape(-1, 48)
    return w


def archived(w, a):
    path = QQ / "net_FE_5.57M_matskip.bin"
    assert list(np.fromfile(path, "<i4", 5)) == [0x484e4e33, 1, 48, 0, 1]
    f = np.fromfile(path, "<f4", offset=20).astype(float)
    c = a["NNUE_CODEBOOK"]
    q = c[np.searchsorted(c[1:] + c[:-1], f[:768*48] * 256, side="right")].reshape(w.shape)
    q[[0, 6*64], :] = 0
    for i in (0, 6*64):
        q[i:i+8] = q[i+56:i+64] = 0
    np.testing.assert_array_equal(w, q)
    np.testing.assert_array_equal(a["NNUE_B0"], np.rint(f[-824:-776] * 128))
    np.testing.assert_array_equal(np.r_[a["NNUE_W1"], a["NNUE_B1"]],
                                  np.rint(f[-776:] * 10048).clip(-30000, 30000))


def lut(a):
    q = np.arange(128)
    numer = a["NNUE_W1"][:, None] * q**2
    if "NNUE_BENDS" in a:
        bends = np.pad(a["NNUE_BENDS"].reshape(-1, 4), ((0, 0), (1, 1)))
        for lo, hi, x, y in zip(KNOTS, KNOTS[1:], bends.T, bends.T[1:]):
            t = np.arange(hi - lo)
            numer[:, lo:hi] += ((hi - lo - t) * x[:, None] + t * y[:, None]) * (16384 // (hi - lo))
    assert abs(numer).max() + 8192 < 2**31
    t = (np.sign(numer) * ((abs(numer) + 8192) // 16384)).reshape(8, 96, 128)
    assert abs(t).max() < 32768 and not np.any(t[:, :, 0])
    # Maximum material imbalance: 9 queens, 2 rooks, 2 bishops, 2 knights.
    bound = max(abs(t.min(2).sum(1) + a["NNUE_B1"]).max(),
                abs(t.max(2).sum(1) + a["NNUE_B1"]).max())
    assert bound < 2**31 and (bound + 15) // 16 + 11247 < 28872
    return t


def encode(fen, w, bias):
    board, side = fen.split()[:2]
    pcs, sqs = [], []
    sq = 56
    for ch in board:
        if ch == "/":
            sq -= 16
        elif ch.isdigit():
            sq += int(ch)
        else:
            pcs.append("PNBRQKpnbrqk".index(ch))
            sqs.append(sq)
            sq += 1
    phase = min(24, sum([0, 1, 1, 2, 4, 0][i % 6] for i in pcs))
    bucket = [0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 7][phase]
    mat = MATERIAL[pcs].sum() * (1 if side == "w" else -1)
    views = []
    for color in (int(side == "b"), int(side != "b")):
        mask = 56 * color ^ (7 if sqs[pcs.index(5 + 6 * color)] & 4 else 0)
        features = ((np.array(pcs) + color * 6) % 12) * 64 + (np.array(sqs) ^ mask)
        views.append((w[features].sum(0) + bias).clip(0, 127))
    return bucket, mat, np.concatenate(views)


def export(text, w, b, d=None):
    for name, arr in [("NNUE_W1", w), ("NNUE_B1", b)]:
        data = ",\n".join("    " + ", ".join(map(str, row)) for row in np.rint(arr).astype(int).reshape(-1, 8))
        text = re.sub(f"({name}\\[\\d+\\] = )" + r"\{[^}]+\}", r"\1{" + "\n" + data + "\n}", text)
    if d is not None:
        data = ",\n".join("    " + ", ".join(map(str, row)) for row in np.rint(d).astype(int).reshape(-1, 16))
        text = text.replace("#endif /* HERACLES_NNUE_DATA_H */",
                            f"#define NNUE_RESIDUAL NNUE_BENDS\nstatic const int8_t NNUE_BENDS[3072] = {{\n{data}\n}};\n#endif")
    lut(arrays(text))
    return text


def features(name):
    dst = OUT / name
    flags = json.loads((dst / "manifest.json").read_text())["flags"]
    subprocess.run(["gcc", "-O3", "-std=c99", *flags, "-I", dst / "heracles/engine",
                    HOME / "trials/features.c", "-o", dst / "features"], check=True)
    return dst / "features"


def validate(name, guest):
    dst = OUT / name
    exe = features(name)
    text = (dst / "heracles/engine/nnue_data.h").read_text()
    a = arrays(text)
    w = decode(a)
    bound = (abs(a["NNUE_B0"]) + np.sort(abs(w), axis=0)[-33:].sum(0)).max()
    assert bound <= 8191
    table = lut(a)
    if name in ("Bcheck", "S", "zero"):
        archived(w, a)
        zero = export((HOME / "engine/nnue_data.h").read_text(), a["NNUE_W1"], a["NNUE_B1"], np.zeros(3072))
        (OUT / "zero.h").write_text(zero)
        np.testing.assert_array_equal(table, lut(arrays(zero)))
    c_lut = np.frombuffer(subprocess.check_output([exe, "lut"]), "<i2")
    np.testing.assert_array_equal(table.transpose(0, 1, 2).reshape(8, 48, 2, 128).swapaxes(2, 3).ravel(), c_lut)
    fens = positions()
    rows = np.frombuffer(subprocess.check_output([exe], input=("\n".join(fens) + "\n").encode()), ROW)
    mac = HeraclesMacWorker(str(dst / "mac.dsk")) if guest else None
    try:
        for fen, row in zip(fens, rows, strict=True):
            k, mat, q = encode(fen, w, a["NNUE_B0"])
            assert mat == row["mat"] and k == row["bucket"] and np.array_equal(q, row["q"]), fen
            val = mat + ((a["NNUE_B1"][k] + table[k, np.arange(96), q].sum()) >> 4)
            assert val == row["raw"], (fen, val, row)
            if mac:
                mac.set_fen(fen)
                assert mac.eval_pos() == row["eval"], (fen, row)
    finally:
        if mac:
            mac.close()
    print(name, "PASS", table.size, "cells, accumulator bound", bound, len(rows), "rows; guest:", guest)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name")
    ap.add_argument("--mac", action="store_true")
    args = ap.parse_args()
    validate(args.name, args.mac)
