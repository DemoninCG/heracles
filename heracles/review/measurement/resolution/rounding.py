"""M10: compare two compressed projections with actual integer re-evaluation."""
import gzip
import json
from pathlib import Path
import sys

import chess
import numpy as np

from panel import ARCHIVE
from searches import HERE, PANEL, SOURCE, inputs, load, save
from integer import arrays, decode, encode, lut
from meters import prob


def positions(net):
    w = decode(net)
    panel = load(PANEL)["forecast"][:320]
    ids = {row[0] for row in panel}
    with gzip.open(ARCHIVE) as stream:
        for i, line in enumerate(stream):
            if i not in ids:
                continue
            game = json.loads(line)
            for g in game["games"]:
                b = chess.Board()
                for m in game["prefix"]:
                    b.push_uci(m)
                for j, (t, following) in enumerate(zip(g["turns"][:80], g["turns"][1:])):
                    if abs(t[1]) <= 240 and not b.is_check():
                        h, mat, q = encode(b.fen(), w, net["NNUE_B0"])
                        if h >= 3:
                            # Work in mover coordinates on both sides of
                            # the product, instead of White coordinates.
                            yield h, mat, q, t[1], -following[1]
                    b.push_uci(t[0])


def table(p):
    return lut(dict(NNUE_W1=p[:, 1:].ravel(), NNUE_B1=p[:, 0]))


def run():
    locks, menu = inputs(HERE/"M10.md", HERE/"film.json.gz", Path(__file__))
    net = arrays((SOURCE/"nnue_data.h").read_text())
    h, mat, q, a, b = map(np.array, zip(*positions(net)))
    base = np.array(menu["X"]["head"])
    old = table(base)
    ix = (h[:, None], np.arange(96), q)
    raw = ((old[ix].sum(1)+base[h, 0]) >> 4)+mat
    residual = np.clip(.5*(prob(a)+prob(b))-prob(raw), -12, 12)/160
    weights = np.zeros(old.shape)
    np.add.at(weights, ix, residual[:, None]/16)
    bias = np.bincount(h, weights=residual/16, minlength=8)
    linear = np.column_stack((bias, weights@((np.arange(128)/128)**2)))
    f = load(HERE/"film.json.gz")["grades"]["film.recent"]
    names = sorted(k[:-1] for k in menu if k.endswith("+"))
    rows = {}
    for divisor in (1, 4, 16, 64):
        scores, active = [], []
        for k in names:
            answers = []
            for sign in "+-":
                delta = np.rint((np.array(menu[k+sign]["head"])-base)/divisor).astype(int)
                step = base+delta
                t = table(step)
                change = ((t[ix].sum(1)+step[h, 0]) >> 4)+mat-raw
                active.append(np.mean(change**2))
                soft = (linear*delta).sum()
                if divisor == 1:
                    np.testing.assert_allclose(soft, np.mean(f[k+sign][:160]), atol=1e-8)
                answers.append([soft, (weights*(t-old)).sum()+bias@delta[:, 0],
                                residual@change])
            scores.append(np.subtract(*answers))
        x, y, actual = np.array(scores).T
        def quality(signal):
            return dict(relative=float(np.linalg.norm(signal-actual)/np.linalg.norm(actual)),
                        disagree=[k for k, z in zip(names, signal*actual) if z <= 0])
        rows[str(divisor)] = dict(cp=float(np.sqrt(np.mean(active))), linear=quality(x),
                                  table=quality(y), gaps=np.array(scores).round(6).tolist())
    return dict(pins=locks, visits=len(raw), names=names, results=rows)


if __name__ == "__main__":
    save(Path(sys.argv[1]), run())
