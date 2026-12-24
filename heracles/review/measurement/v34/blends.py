"""N3: independently check each blend on historic quiet and warm positions."""
import json
import re
import subprocess as sp

import chess
import numpy as np

from lab import LAB, HERE, OUT, digest, guarded, make
from collect import DATA
from integer import ROW


def endpoint(board, v, pst):
    phase = sum([0, 0, 1, 1, 2, 4, 0][p.piece_type] for p in board.piece_map().values())
    phase = min(24, phase)
    sums = np.zeros((2, 2), dtype=int)
    for sq, pc in board.piece_map().items():
        p = pc.piece_type-1
        i = chess.square_mirror(sq) if pc.color == chess.WHITE else sq
        sign = 1 if pc.color == board.turn else -1
        sums[0] += sign*pst[:, p, i]
        sums[1] += sign*(pst[:, p, i] + v[:, p])
    return np.trunc(sums @ [phase, 24-phase] / 24).astype(int)


def outputs(name, data):
    d = OUT/name
    if not d.exists():
        make(name, mac=False)
    manifest = json.loads((d/"manifest.json").read_text())
    assert digest(d/"uci") == manifest["uci"]
    exe = d/"blends"
    sp.run(["gcc", "-O3", "-std=c99", *manifest["flags"], "-I", d/"heracles/engine",
            LAB/"trials/features.c", "-o", exe], check=True)
    return np.frombuffer(sp.check_output([exe], input=data), ROW)


def check():
    guarded()
    tables = (HERE/"pesto.h").read_text().split("= {")
    v, pst = (np.array(list(map(int, re.findall(r"-?\d+", t.split("};")[0])))) for t in tables[1:])
    v, pst = v.reshape(2, 6), pst.reshape(2, 6, 64)
    assert pst.min() >= -167 and pst.max() <= 187
    fens = [s.split("|")[1] for s in (DATA/"check.txt").read_text().splitlines()]
    fens += [s.split(" | ")[0] for s in (DATA/"prior.epd").read_text().splitlines()]
    assert len(fens) == 8192
    data = ("\n".join(fens)+"\n").encode()
    positional, full = np.array([endpoint(chess.Board(f), v, pst) for f in fens]).T
    ref = outputs("base", data)
    raw, mat = (ref[k].astype(int) for k in ("raw", "mat"))
    result = {}
    for name, expected in [("scale", (7*raw+mat)/8), ("blend", (7*raw+full)/8),
                           ("pst", raw+np.trunc(positional/8))]:
        y = outputs(name, data)
        np.testing.assert_array_equal(y["q"], ref["q"])
        np.testing.assert_array_equal(y["raw"], np.trunc(expected))
        result[name] = dict(n=len(y), changes=int(np.sum(raw != y["raw"])), uci=digest(OUT/name/"uci"))
    print(result)
    (OUT/"blends.json").write_text(json.dumps(result, indent=2)+"\n")


if __name__ == "__main__":
    check()
