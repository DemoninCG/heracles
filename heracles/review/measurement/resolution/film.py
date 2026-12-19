"""Compress the archived games into linear probes of the NNUE readout.

For a step in parameters, use the directional derivative of a score
forecast on existing play. Treat the material skip and hidden layer as
fixed. Neither the path nor the activations depend on the new head.
"""
import gzip
import json
from pathlib import Path
import sys
from time import monotonic

import chess
import numpy as np

from searches import HERE, OLD, PANEL, SOURCE, inputs, load, save
from panel import ARCHIVE
from integer import arrays, decode, encode, lut
from meters import prob

LABELS = ("result", "drift", "recent", "smooth", "change", "quiet", "later")


def trace(rows, net, w, table):
    with gzip.open(ARCHIVE) as stream:
        wanted = {r[0] for r in rows}
        records = {i: json.loads(line) for i, line in enumerate(stream) if i in wanted}
    # The implicit derivative has one row per opening and per proxy.
    coef = np.zeros((len(rows)//2, len(LABELS), 8, 97))
    counts = [0, 0]
    for j, (idx, leg, *_) in enumerate(rows):
        record = records[idx]
        g = record["games"][leg]
        b = chess.Board()
        for m in record["prefix"]:
            b.push_uci(m)
        white = g["score"] if not g["white"] else 1-g["score"]
        turns = g["turns"]
        signed = prob([(-1)**i*t[1] for i, t in enumerate(turns)])
        # Use all close early/middle game moments on this trajectory.
        last = [None, None]
        for i, (m, cp, *_) in enumerate(turns[:80]):
            if abs(cp) <= 240 and i+1 < len(turns) and not b.is_check():
                bucket, mat, q = encode(b.fen(), w, net["NNUE_B0"])
                if bucket >= 3:
                    sign = (-1)**i
                    z = sign*np.r_[1., (q/128)**2]/16
                    raw = mat+((table[bucket, np.arange(96), q].sum()+net["NNUE_B1"][bucket]) >> 4)
                    # Both players' forecasts enter with the same color.
                    p = signed[i:i+2].mean()
                    later = signed[i+10:i+14]
                    future = later.mean() if len(later) else 100*white
                    static = prob(raw*sign)
                    drift = np.clip(future-p, -12, 12)
                    block = coef[j//2]
                    block[0, bucket] += z*(100*white-p)
                    block[1, bucket] += z*drift
                    block[2, bucket] += z*np.clip(p-static, -12, 12)
                    counts[0] += 1
                    if abs(p-static) <= 8:
                        block[5, bucket] += z*(p-static)
                    block[6, bucket] += z*np.clip(future-static, -12, 12)
                    prior = last[i % 2]
                    if prior and i-prior[0] == 2:
                        _, head, prev, level = prior
                        residual = np.clip(level-static, -12, 12)
                        # Encourage temporal stability or increase the
                        # value of changes followed by pleasant surprises.
                        for k, weight in ((3, residual), (4, drift)):
                            block[k, bucket] += z*weight
                            block[k, head] -= prev*weight
                        counts[1] += 1
                    last[i % 2] = i, bucket, z, static
            b.push_uci(m)
    return coef, counts


def build():
    locks, menu = inputs(Path(__file__), HERE/"meters.py")
    menu.update(load(OLD/"menu.json.gz")["arms"])
    net = arrays((SOURCE/"nnue_data.h").read_text())
    tic = monotonic()
    matrix, counts = trace(load(PANEL)["forecast"], net, decode(net), lut(net))
    seconds = monotonic()-tic
    base = np.array(menu["X"]["head"])
    steps = np.array([np.array(k["head"])-base for k in menu.values()]).reshape(len(menu), -1)
    responses = matrix.reshape(len(matrix), len(LABELS), -1)@steps.T
    fast = matrix.mean(0).reshape(len(LABELS), -1)
    # Benchmark independent head vectors, not a large BLAS batch.
    tic = monotonic()
    for _ in range(200):
        for p in steps:
            fast@p
    elapsed = (monotonic()-tic)/(200*len(steps))
    np.testing.assert_allclose(responses.mean(0), fast@steps.T, atol=1e-8)
    grades = {"film."+label: {k: v.tolist() for k, v in zip(menu, responses[:, j, :].T)}
              for j, label in enumerate(LABELS)}
    return dict(pins=locks, counts=counts, seconds=seconds, elapsed=elapsed, grades=grades,
                weights=fast.tolist())


if __name__ == "__main__":
    save(Path(sys.argv[1]), build())
