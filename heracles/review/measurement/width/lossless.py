"""How far could the input-layer weights shrink losslessly? (W1 follow-up, no games)

For each built engine, decode the stored codebook indices (736 rows x H) and compare
the shipped Huffman payload with empirical entropies under simple contexts a boot-time
decoder could use. Entropies are lower bounds for adaptive coding of that context and
exclude model/table overhead, so treat them as ceilings on the saving.
"""
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import w1build  # noqa: E402

ENG = Path("/home/corban/heracles-tune-data/width/engines")


def H(x):
    _, c = np.unique(x, return_counts=True)
    p = c/c.sum()
    return float(-(c*np.log2(p)).sum())          # total bits


def Hcond(x, ctx):
    bits = 0.0
    for k in np.unique(ctx):
        bits += H(x[ctx == k])
    return bits


def analyse(name):
    d = ENG/name
    a = w1build.arrays((d/"nnue_data.h").read_text())
    Hn = json.loads((d/"manifest.json").read_text())["g1"]["H"]
    idx = w1build.huff_decode(a, 736*Hn).reshape(736, Hn)
    vals = np.asarray(a["NNUE_CODEBOOK"])[idx]
    rows = np.array(w1build.ROWS)
    piece, sq = rows//64, rows % 64
    neuron = np.broadcast_to(np.arange(Hn), idx.shape)
    pc = np.broadcast_to(piece[:, None], idx.shape)
    # previous square (same piece, same neuron), in the stored row order
    prev = np.full_like(vals, 10**6)
    same = np.r_[False, piece[1:] == piece[:-1]]
    prev[same] = vals[np.where(same)[0]-1]
    bucket = np.digitize(prev, [-48, -16, -4, 4, 16, 48]) + 7*(prev == 10**6)
    n = idx.size
    out = dict(weights=n, shipped_bytes=len(a["NNUE_L0_COMP"]),
               order0=H(idx)/8, by_piece=Hcond(idx.ravel(), pc.ravel())/8,
               by_neuron=Hcond(idx.ravel(), neuron.ravel())/8,
               by_piece_neuron=Hcond(idx.ravel(), (pc*1000+neuron).ravel())/8,
               by_prev_square=Hcond(idx.ravel(), bucket.ravel())/8)
    # A table-free code a boot decoder could use: the index residual from the same neuron's
    # index on the previous stored square (128 at each piece's first square), zigzag-mapped,
    # Rice-coded with the best parameter in each of six contexts of predicted magnitude.
    ix = idx.astype(np.int64)
    first = np.r_[True, piece[1:] != piece[:-1]]
    pred = np.vstack([np.full((1, Hn), 128), ix[:-1]])
    pred[first] = 128
    r = ix-pred
    zz = np.where(r >= 0, 2*r, -2*r-1)
    ctx = np.digitize(np.abs(pred-128), [2, 6, 14, 30, 62])
    rice = sum(min(int(((z >> k)+1+k).sum()) for k in range(9)) for c in range(6) if (z := zz[ctx == c]).size)
    out["rice_residual"] = rice/8
    out = {k: (round(v) if isinstance(v, float) else v) for k, v in out.items()}
    out["bits_per_weight"] = {k: round(8*out[k]/n, 2) for k in
                              ("shipped_bytes", "order0", "by_piece", "by_neuron", "by_piece_neuron", "by_prev_square",
                               "rice_residual")}
    return out


if __name__ == "__main__":
    res = {n: analyse(n) for n in ("C48_s1", "W64_s1", "W64_s2")}
    print(json.dumps(res, indent=1))
    Path(sys.argv[1] if len(sys.argv) > 1 else "lossless.json").write_text(json.dumps(res, indent=1)+"\n")
