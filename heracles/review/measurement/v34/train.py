"""N1/N2: matched H48 continuation and validation of the deployed integer nets."""
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile
from pathlib import Path

import chess
import numpy as np

from lab import LAB, OUT, apply, digest, guarded, make
from collect import DATA
from common import k90t8
import integer

FE = integer.QQ/"net_FE_5.57M_matskip.bin"
ARMS = ("older", "refresh", "taper")


def export(name, model):
    path = DATA/name
    path.mkdir(exist_ok=True)
    header = path/"nnue_data_v33.h"
    sp.run([sys.executable, "-B", LAB/"tuner/export_nnue_kpk.py", "--model", model,
            "--nnue-out", header, "--skip-kpk", "--scale", "1.57", "--qa128"], check=True)
    raw = header.read_text()
    a = integer.arrays(raw)
    w = integer.decode(a)
    bound = int((abs(a["NNUE_B0"]) + np.sort(abs(w), axis=0)[-33:].sum(0)).max())
    assert bound <= 8191
    head = k90t8(np.column_stack((a["NNUE_B1"], a["NNUE_W1"].reshape(8, 96))))
    header.write_text(integer.export(raw, head[:, 1:].ravel(), head[:, 0]))
    result = dict(model=digest(model), header=digest(header), acc_bound=bound)
    if name == "fe":
        # The Mac head and input lanes may be permuted as a unit.
        def neurons(weights):
            matrix = np.vstack([integer.decode(weights), weights["NNUE_B0"],
                                weights["NNUE_W1"].reshape(16, 48)])
            return sorted(col.tobytes() for col in matrix.T)

        ref = integer.arrays((OUT/"base/heracles/engine/nnue_data_v33.h").read_text())
        check = integer.arrays(header.read_text())
        assert neurons(ref) == neurons(check)
        np.testing.assert_array_equal(ref["NNUE_B1"], check["NNUE_B1"])
    if name == "taper":
        floats = np.fromfile(DATA/"table.bin", "<f4").astype(float).reshape(12, 64)
        assert np.abs(floats.sum(axis=1)).max() < 1e-5
        table = np.rint(floats * 10048).astype(int)
        assert abs(table).max()*32 < 32768
        values = ",\n".join("    "+", ".join(map(str, row)) for row in table.reshape(-1, 8))
        out = path/"table.h"
        out.write_text("static const int16_t endpoint[768] = {\n"+values+"\n};\n")
        result.update(table=digest(out), max_abs_cp=float(abs(table).max()/16))
    return result


def delta(fen, table, bucket):
    b = chess.Board(fen)
    phase, sums = 0, np.zeros(2, dtype=int)
    for sq, pc in b.piece_map().items():
        phase += [0, 0, 1, 1, 2, 4, 0][pc.piece_type]
        idx = (pc.piece_type-1)*64 + (sq if pc.color else sq ^ 56)
        sums += (1 if pc.color == b.turn else -1)*table[:, idx]
    value = int(np.dot(sums, [min(24, phase), max(0, 24-phase)])/24)
    return int(value*.9) if bucket >= 3 else value


def validate(name):
    folder = OUT/name
    src = folder/"heracles/engine"
    exe = folder/"features"
    flags = json.loads((folder/"manifest.json").read_text())["flags"]
    sp.run(["gcc", "-O3", "-std=c99", *flags, "-I", src, LAB/"trials/features.c", "-o", exe], check=True)
    a = integer.arrays((src/"nnue_data_v33.h").read_text())
    w, lut = integer.decode(a), integer.lut(a)
    np.testing.assert_array_equal(lut.reshape(8, 48, 2, 128).swapaxes(2, 3).ravel(),
                                  np.frombuffer(sp.check_output([exe, "lut"]), "<i2"))
    table = None
    if name == "taper":
        table = np.rint(np.fromfile(DATA/"table.bin", "<f4").astype(float)*10048).astype(int).reshape(2, 384)
    result = {}
    for group in ("check", "prior"):
        data = (DATA/f"{group}.epd").read_bytes()
        rows = np.frombuffer(sp.check_output([exe], input=data), integer.ROW)
        assert len(rows) == 4096
        for row, line in zip(rows, data.decode().splitlines()):
            fen = line.split(" | ")[0]
            bucket, mat, q = integer.encode(fen, w, a["NNUE_B0"])
            assert mat == row["mat"] and bucket == row["bucket"] and np.array_equal(q, row["q"])
            v = int(lut[bucket, np.arange(96), q].sum() + a["NNUE_B1"][bucket])
            if table is not None:
                v += delta(fen, table, bucket)
            assert (v >> 4) + mat == row["raw"]
        raw = rows["raw"].astype(float)
        label = rows["label"].astype(float) * (1-2*rows["side"].astype(float))
        sig = lambda x: 1/(1+10**(-x/400))
        mat = rows["mat"].astype(float)
        big = abs(mat) >= 300
        # Material is added after the readout, but it already includes
        # the same gain: 60,215,225,330,625 -> 94,338,353,518,981.
        np.testing.assert_array_equal(integer.MATERIAL[:5], np.rint(np.array([60,215,225,330,625])*1.57))
        prediction = raw/1.57
        result[group] = dict(n=len(rows), mse_x1e4=round(float(np.mean((sig(prediction)-sig(label))**2)*1e4), 4),
                             imbalanced=int(big.sum()),
                             material_slope=round(float(mat[big] @ raw[big] / (mat[big] @ mat[big])), 4))
    return result


def train():
    guarded()
    assert digest(FE) == "bf014a5b31897b0f6a197c1f699c9d4763840d5cd7d11f87df0d8bb9292e2fdd"
    trainer = DATA/"train_nnue.c"
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        path = Path(tmp)/"train_nnue.c"
        shutil.copy(LAB/"tuner/train_nnue.c", path)
        assert digest(path) == "bc224a8c767831c927b5bffea938c1083a22d26521d58ae3ec9c14336255a300"
        apply(Path(tmp), "train.patch")
        shutil.copy(path, trainer)
    sp.run(["gcc", "-O3", "-march=native", "-fopenmp", trainer, "-lm", "-o", DATA/"train"], check=True)
    rec = dict(fe=export("fe", FE), trainer=digest(trainer), base=validate("base"))
    for name in ARMS:
        group = "warm" if name == "refresh" else "old"
        model = DATA/f"{name}.bin"
        cmd = [DATA/"train", "--data", DATA/"common.epd", "--extra-w", DATA/f"{group}.epd", "1",
               "--H", "48", "--matskip", "--epochs", "8", "--batch", "4096",
               "--lr", "0.0002", "--wd", "5e-5", "--save", model]
        if name == "taper":
            cmd.append("--psqt")
        with (DATA/f"{name}.log").open("w") as log:
            sp.run(cmd, check=True, stdout=log, env=dict(os.environ, OMP_NUM_THREADS="4",
                   OMP_DYNAMIC="FALSE", FE_MODEL=str(FE), PST_OUT=str(DATA/"table.bin")))
        rec[name] = export(name, model)
        if not (OUT/name).exists():
            make(name, mac=False)
        assert digest(OUT/name/"heracles/engine/nnue_data_v33.h") == rec[name]["header"]
        rec[name].update(validate(name))
        print(name, rec[name], flush=True)
    (DATA/"training.json").write_text(json.dumps(rec, indent=2)+"\n")


def rescore():
    guarded()
    path = DATA/"training.json"
    rec = json.loads(path.read_text())
    for name in ("base", *ARMS):
        if name in ARMS:
            assert rec[name]["header"] == digest(OUT/name/"heracles/engine/nnue_data_v33.h")
        rec[name].update(validate(name))
    path.write_text(json.dumps(rec, indent=2)+"\n")


if __name__ == "__main__":
    rescore() if sys.argv[1:] == ["rescore"] else train()
