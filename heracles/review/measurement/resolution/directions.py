"""Print a menu of reproducible, gain- and tempo-controlled signed steps."""
import ctypes as ct
from pathlib import Path
import shutil
import sys
import tempfile

import chess
import numpy as np

from panel import HERE, OLD, digest, load, pins, save
from games import SOURCE, choose, lab, players, start
from integer import arrays, decode, encode, lut


def collect(folder, rows):
    shutil.copyfile(SOURCE/"engine_unity.c", folder/"engine_unity.c")
    source = lab.edit((SOURCE/"eval.c").read_text(), "sc = nnue_eval_board(b);",
                      "sc = nnue_eval_board(b); visit(b, sc);")
    (folder/"eval.c").write_text('#include "visits.h"\n'+source)
    s = players(folder, includes=("-I", str(folder), "-I", str(HERE)))[0]
    s.get_visit.restype = ct.c_char_p
    s.get_visit.argtypes = [ct.c_uint, ct.POINTER(ct.c_int)]
    s.reset_visits.restype = None
    for j, (idx, leg, h, *_) in enumerate(rows):
        start([s], h.split())
        s.reset_visits(j+1)
        turn = choose(s, 4096)
        if j % 32 == 0:
            from screen import probe
            assert probe(h, 4096) == turn
        score = ct.c_int()
        for k in range(64):
            f = s.get_visit(k, ct.byref(score))
            if not f:
                break
            yield j//2 % 3, f.decode(), score.value


def concepts(b):
    """Handmade targets. Use the evaluator's side to move for all signs."""
    def side(c):
        pawns = b.pieces(chess.PAWN, c)
        k, enemy = b.king(c), b.king(not c)
        own = b.occupied_co[c]
        officers = own & ~(b.pawns | b.kings)
        minors = own & (b.bishops | b.knights)
        rank = lambda s: chess.square_rank(s) if c else 7-chess.square_rank(s)
        return np.array([
            sum(chess.square_distance(s, k) == 1 for s in pawns),
            sum(len(b.attacks(s) & ~own) for s in chess.scan_forward(officers)),
            len(pawns),
            sum((rank(s)-1)**2 for s in pawns),
            sum(rank(s) > 0 for s in chess.scan_forward(minors)),
            int((b.bishops & own).bit_count() >= 2),
            sum(7-chess.square_distance(enemy, s) for s in chess.scan_forward(officers)),
            sum((b.attacks_mask(s) & b.occupied_co[not c]).bit_count()
                for s in chess.scan_forward(own)),
            rank(k),
            sum(bool(b.attacks_mask(s) & chess.BB_CENTER) for s in pawns),
            (own & b.queens).bit_count(),
            sum(chess.square_distance(s, enemy) < 3 for s in pawns),
            len({chess.square_file(s) for s in pawns}),
            sum(1 for s in pawns if not any(abs(chess.square_file(s)-chess.square_file(t)) <= 1
                and rank(t) > rank(s) for t in b.pieces(chess.PAWN, not c))),
        ])
    us, them = side(b.turn), side(not b.turn)
    return np.r_[us-them, (us+them)[[1, 2, 7, 10]]]


NAMES = ("shelter mobility pawns advance developed pair pressure threats king center queen "
         "storm files passed activity closed contact queens").split()


def rms(x):
    return float(np.sqrt(np.mean(x*x)))


def cosine(a, b):
    return float(a@b/(np.linalg.norm(a)*np.linalg.norm(b)))


def build(folder, panel):
    net = arrays((SOURCE/"nnue_data.h").read_text())
    base = np.column_stack((net["NNUE_B1"], net["NNUE_W1"].reshape(8, 96)))
    assert base.tolist() == load(OLD/"menu.json.gz")["arms"]["X"]["head"]
    w = decode(net)
    rows = list(collect(folder, panel["fit"]))
    split, fen, original = map(np.array, zip(*rows))
    encoded = [encode(f, w, net["NNUE_B0"]) for f in fen]
    b, mat, q = map(np.array, zip(*encoded))
    y = np.array([concepts(chess.Board(f)) for f in fen], float)
    assert y.shape == (len(rows), len(NAMES)) and set(b) == set(range(3, 8))
    z = np.column_stack((np.ones(len(q)), (q/128)**2))

    def readout(p, mask):
        t = lut(dict(NNUE_W1=p[:, 1:].ravel(), NNUE_B1=p[:, 0]))
        return (t[b[mask, None], np.arange(96), q[mask]].sum(1)+p[b[mask], 0]) >> 4

    neural = original-mat
    np.testing.assert_array_equal(neural, readout(base, np.ones(len(b), bool)))
    h = np.eye(8)[b, 3:]
    controls = np.column_stack((h, h*neural[:, None]))
    check = split == 2
    test = controls[check]
    project = np.linalg.pinv(test)
    print("X01 writes by split", np.bincount(split), "heads", np.bincount(b), flush=True)

    def direction(mask):
        c = controls[mask]
        inv = np.linalg.pinv(c)
        def residual(a):
            return a-c@(inv@a)
        x = residual(z[mask, 1:])
        fit = np.linalg.solve(x.T@x + .002*len(x)*np.eye(96), x.T@residual(y[mask]))

        def step(i, sign):
            delta = np.zeros_like(base, float)
            delta[3:, 1:] = fit[:, i]
            # Remove per-head bias and gain, including quantization drift.
            # Coefficients are in sixteenths of a centipawn.
            target = x@fit[:, i]
            scale = sign*16/rms(target)
            delta *= 16*scale
            off = inv@(z[mask, 1:]@fit[:, i])*scale
            for _ in range(3):
                delta[3:] -= base[3:]*off[5:, None]
                delta[3:, 0] -= 16*off[:5]
                p = np.rint(base+delta).astype(int)
                assert abs(p).max() < 30000
                change = readout(p, mask)-neural[mask]
                ratio = 16/rms(change)
                off = (inv@change)*ratio
                delta *= ratio
            actual = readout(p, check)-neural[check]
            continuous = ((p-base)[b[check]]*z[check]).sum(1)/16
            clean = actual-test@(project@actual)
            return p, clean, dict(train=rms(change), check=rms(actual),
                                  leakage=rms(actual-clean), rounding=rms(actual-continuous))
        return step

    a, d, full = [direction(mask) for mask in (split == 0, split == 1, ~check)]
    profiles, report = {}, {}
    arms = {"X": dict(head=base.tolist())}
    for i, name in enumerate(NAMES):
        detail = {}
        heads, vectors, valid = {}, [], True
        for sign, suffix in ((1, "+"), (-1, "-")):
            _, left, s = a(i, sign)
            _, right, t = d(i, sign)
            p, ztest, u = full(i, sign)
            cos = cosine(left, right)
            detail[suffix] = dict(cosine=cos, first=s, second=t, full=u)
            heads[name+suffix] = dict(head=p.tolist())
            vectors.append(ztest)
            valid &= cos >= .5 and all(v["rounding"] <= 1 and abs(v["train"]-16) <= 1
                                      for v in (s, t, u))
        v = vectors[0]-vectors[1]
        detail["previous"] = {k: cosine(v, u) for k, u in profiles.items()}
        if valid and all(abs(x) <= .65 for x in detail["previous"].values()):
            arms.update(heads)
            profiles[name] = v
        detail["accepted"] = name in profiles
        report[name] = detail
        print(name, round(detail["+"]["cosine"], 3), detail["accepted"], flush=True)
        if len(profiles) == 8:
            break
    assert len(profiles) >= 6
    return dict(arms=arms, report=report, split=np.bincount(split).tolist(),
                heads=np.bincount(b).tolist())


if __name__ == "__main__":
    file = HERE/"panel.json.gz"
    locks = pins(file, Path(__file__), HERE/"visits.h", OLD/"menu.json.gz",
                 OLD.parents[2]/"trials/integer.py")
    data = load(file)
    assert data["pins"].items() <= locks.items()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        save(Path(sys.argv[1]), dict(pins=locks, **build(Path(tmp), data)))
