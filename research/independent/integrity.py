"""Check the F7 checkpoint, opening overlap and an exact RAM1C indexing shortcut.
No reserved books accessed. Requires the local binary training inputs.
"""
from collections import Counter
import ctypes as ct
import gzip
import json
import numpy as np
from probe import BIG, R, SHARDS, FULL
from pilot import NODE


def indexing():
    # This XOR identity preserves even collisions, regardless of the input
    # distribution. Tables can hold byte offsets rather than word indices.
    x = np.arange(1024, dtype=np.uint32)
    def fold(h):
        return (h ^ (h >> 15)) & 131071
    a, b = x*2654435761, x*40503
    direct = fold(a[:, None] ^ b)
    table = fold(a)[:, None] ^ fold(b)
    assert np.array_equal(table, direct)
    print("RAM1C: identical indices", table.size, "distinct", np.unique(table).size,
          "bytes", a.nbytes+b.nbytes)
    # Give a collision even at fixed color and with plausible knight codes.
    pairs = {}
    for prev in range(10*64, 11*64):
        for cur in range(2*64, 3*64):
            if prev % 64 == cur % 64:
                continue
            key = direct[prev, cur]
            if key in pairs:
                print("collision", pairs[key], (prev, cur), key)
                return
            pairs[key] = (prev, cur)


def checkpoint():
    import torch
    ck = torch.load(BIG / "models/F7_3bit_Rich2D_8lv_H96.pt", map_location="cpu", weights_only=True)
    w = ck["state_dict"]["emb.weight"].numpy()[:6912]
    p = np.fromfile(BIG / "models/F7_fcal.plut", "<f4", count=w.size, offset=32)
    assert np.array_equal(w.ravel(), p)
    print("F7 embedding matched:", w.shape, ck["args"])


def order():
    dll = ct.CDLL(str(BIG / "build/board_threats.dll"))
    fn = dll.extract_board_threats_batch
    fn.argtypes, fn.restype = [ct.c_int]+[ct.c_void_p]*7, None

    def features(r, reverse):
        arrays = [np.ascontiguousarray(r[k]) for k in ("sq", "pc", "nf", "stm", "wk", "bk")]
        if reverse:
            idx = np.arange(32)
            flip = np.where(idx < r["nf"][:, None], r["nf"][:, None]-1-idx, idx)
            arrays[:2] = [np.take_along_axis(a, flip, 1) for a in arrays[:2]]
        out = np.empty((len(r), 128), np.float32)
        fn(len(r), *(a.ctypes.data for a in arrays), out.ctypes.data)
        return out

    diff = np.zeros(128, int)
    hits = 0
    for p in SHARDS:
        r = np.fromfile(p, FULL)
        change = abs(features(r, False)-features(r, True)) > 1e-5
        hits += change.any(1).sum()
        diff += change.sum(0)
    print("piece order changes", hits, "rows; features", np.flatnonzero(diff))


def keys(x):
    # Canonical placement + turn; no hash, file folding, clock or rights.
    n = len(x)
    v = np.zeros((n, 65), dtype=np.uint8)
    i, j = np.nonzero(np.arange(32) < x["nf"][:, None])
    v[i, x["sq"][i, j]] = x["pc"][i, j]+1
    v[:, 64] = x["stm"]
    return v.view("S65").ravel().tolist()


def book(path):
    import chess
    with gzip.open(path, "rt") as f:
        starts = [json.loads(s) for s in f]
    result = set()
    for r in starts:
        b = chess.Board(r["fen"])
        v = bytearray(65)
        for sq, pc in b.piece_map().items():
            v[sq] = pc.piece_type + (0 if pc.color else 6)
        v[64] = int(not b.turn)
        result.add(bytes(v).rstrip(b"\0"))
    return result


def overlap():
    valid = Counter()
    for p in SHARDS:
        valid.update(keys(np.fromfile(p, FULL)))
    starts = book(R / "referee/starts.jsonl.gz")
    screen = book(R / "live/matches/screen.jsonl.gz")
    print("targets: unique validation parents, referee starts, screen starts", len(valid), len(starts), len(screen))
    env = np.dtype([("sq", "u1", 32), ("pc", "u1", 32), ("nf", "u1"), ("stm", "u1"),
                    ("rest", "u1", 5), ("split", "u1"), ("tail", "u1", 12)])
    for paths, layout, field in ((sorted((R / "referee/build").glob("nodes*.bin")), NODE, "held"),
                                 ([R / "envelope/data/env_data.bin"], env, "split")):
        seen = set()
        total = 0
        targets = set(valid) | starts | screen
        for path in paths:
            z = np.memmap(path, layout, mode="r")
            for k in range(0, len(z), 20000):
                sub = z[k:k+20000]
                sub = sub[sub[field] == 0]
                total += len(sub)
                seen.update(targets.intersection(keys(sub)))
        print(paths[0].name, total, "training pool; validation parents unique/rows in pool",
              len(seen.intersection(valid)), sum(valid[k] for k in seen),
              "referee starts", len(starts & seen), "screen starts", len(screen & seen))


if __name__ == "__main__":
    indexing()
    checkpoint()
    order()
    overlap()
