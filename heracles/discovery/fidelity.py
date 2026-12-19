#!/usr/bin/env python3
"""D05. Necessary numerical checks against the FE checkpoint, independent of ports."""
from collections import Counter
import heapq
import json
from pathlib import Path
import sys

import numpy as np

from history import FE, FE_SHA, digest, source
from integer import arrays, decode, encode, positions

ACTIVE = [i for i in range(768) if (i//64)%6 or 8 <= i%64 < 56]


def net(path):
    assert digest(path) == FE_SHA
    f = np.fromfile(path, "<f4", offset=20).astype(float)
    return f[:-824].reshape(768,48), f[-824:-776], f[-776:-8].reshape(8,96), f[-8:]


def away(x):
    return (np.sign(x)*np.floor(abs(x)+0.5)).astype(np.int64)


def compress(words):
    """Canonical MSB-first code over signed word symbols. No length repair for FE."""
    heap = [(n,[x]) for x,n in Counter(map(int, words)).items()]
    heapq.heapify(heap)
    lengths = Counter()
    while len(heap)>1:
        n,a = heapq.heappop(heap)
        m,b = heapq.heappop(heap)
        heapq.heappush(heap,(n+m,a+b))
        lengths.update(a+b)
    symbols = sorted(lengths, key=lambda x: (lengths[x],x))
    counts = Counter(lengths.values())
    assert max(counts) <= 15 and max(counts.values()) <= 255
    code = width = 0
    codes = {}
    for x in symbols:
        code <<= lengths[x]-width
        width = lengths[x]
        codes[x] = f"{code:0{width}b}"
        code += 1
    assert code == 1 << width
    stream = "".join(codes[x] for x in words)
    stream += "0"*(-len(stream)%8)
    return [counts[i] for i in range(16)], symbols, int(stream,2).to_bytes(len(stream)//8,"big")


def layouts(levels):
    """Positive fixed scale, no holes, no aliases, common biased base. First row at 0."""
    limit = 4*levels
    solutions = []
    for step in range(2, limit//(levels-1)+1, 2):
        for origin in range(2, 256, 2):
            ends = {step*q+d for q in range(levels) for d in (0,origin)}
            if len(ends) == 2*levels and max(ends) < limit:
                bias = 128 if origin>127 else 0
                solutions.append((step,-bias,origin-bias))
    return solutions


def scores(checkpoint):
    w,b,w1,b1 = net(checkpoint)
    fens = positions()
    # Reuse only orientation and bucket logic. Half units keep a full
    # 128 endpoint inside encode()'s [0,127] clamp, then restore exactly.
    def accum(w0,b0,cap):
        rows = [encode(f,w0/2,b0/2) for f in fens]
        return np.minimum(cap, 2*np.array([r[2] for r in rows]))
    tags = [encode(f,w,b)[:2] for f in fens]
    k, mat = np.array(tags).T
    y = mat+628*(b1[k]+(w1[k]*accum(w,b,1)**2).sum(1))
    p,i = [arrays(source(c,"engine/nnue_data.h").decode()) for c in "AB"]
    # Decode both shipped headers and compare with the original floats.
    p["NNUE_CODEBOOK"] = np.arange(256).astype("i1").astype(int)
    p0 = decode(p)
    i0 = decode(i)
    np.testing.assert_array_equal(p0[ACTIVE], np.rint(64*w[ACTIVE]).clip(-127,127))
    codes = i["NNUE_CODEBOOK"]
    np.testing.assert_array_equal(i0[ACTIVE],
        codes[np.searchsorted(codes[1:]+codes[:-1], w[ACTIVE]*256, side="right")])
    for head, qa in [(p,64),(i,128)]:
        np.testing.assert_array_equal(head["NNUE_B0"], np.rint(b*qa))
        np.testing.assert_array_equal(head["NNUE_W1"], np.rint(w1.ravel()*10048))
        np.testing.assert_array_equal(head["NNUE_B1"], np.rint(b1*10048))
    wq = p["NNUE_W1"].reshape(8,96)
    bq = p["NNUE_B1"]
    w128 = np.rint(w*128).astype(int)
    b128 = np.rint(b*128).astype(int)
    np.testing.assert_array_equal(w128,away(w*128))
    np.testing.assert_array_equal(b128,away(b*128))
    np.testing.assert_array_equal(wq,away(w1*10048))
    np.testing.assert_array_equal(bq,away(b1*10048))

    def evaluate(w0, b0, scale, cap, finish, weight=wq, bias=bq, denominator=1, shift=4):
        q = accum(w0,b0,cap).astype(int)
        table = away(weight[:,:,None]*np.arange(cap+1)**2/(denominator*scale**2))
        assert abs(table).max() <= 32767
        assert max(abs(table).max(2).sum(1)+abs(bias)+finish) < 2**31
        sums = bias[k]+table[k[:,None],np.arange(96),q].sum(1)
        return mat+((sums+finish)>>shift)

    pred = dict(P=evaluate(p0,p["NNUE_B0"],64,63,0),
                round_only=evaluate(p0,p["NNUE_B0"],64,63,8),
                endpoint_only=evaluate(p0,p["NNUE_B0"],64,64,0),
                endpoint_round=evaluate(p0,p["NNUE_B0"],64,64,8),
                I=evaluate(i0,b128,128,127,0),
                full_floor=evaluate(w128,b128,128,128,0),
                full_round=evaluate(w128,b128,128,128,8))
    # The two cards selecting F scale different source coefficients.
    factors = [f for f in (16,8,4,2) if f*abs(wq).max() < 32768]
    precision = [f for f in (256,128,64,32,16)
                 if abs(away(4096*f*628*w1)).max() < 2**31 and
                 abs(away(away(4096*f*628*w1)/4096)).max() < 32768]
    if precision:
        f = precision[0]
        pred["head_reexport"] = evaluate(p0,p["NNUE_B0"],64,64,f//2,
                                          away(4096*f*628*w1),away(f*628*b1),4096,f.bit_length()-1)
    peak126 = int(abs(away(away(1024*628*w1)/32)).max())
    words = w128[ACTIVE].ravel()
    cnt, symbols, stream = compress(words)
    assert len(words)==35328 and not (np.array(cnt) > 255).any()
    checks = dict(rows=len(y), residuals=sorted(map(int,np.unique(w128[ACTIVE]-2*p0[ACTIVE]))),
                  signed9=[int(words.min()),int(words.max())], huffman_symbols=len(symbols),
                  huffman_bytes=len(stream), compressed_total=len(stream)+16+2*len(symbols)+1648,
                  **{"A-near-S0_factors": factors, "A-near-S1_precision": precision,
                     "A-uses-S0_max_abs_word": peak126},
                  bound36_x2=int(2*max(abs(b128)+36*abs(w128[ACTIVE]).max(0))),
                  bound33_x4=int(4*max(abs(b128)+np.sort(abs(w128[ACTIVE]),axis=0)[-33:].sum(0))),
                  geometry={q: layouts(q) for q in (64,65,127,128,129)})
    assert checks["bound36_x2"] <= 32766 and checks["bound33_x4"] <= 32764
    stats = {}
    for name, raw in pred.items():
        err = raw-y
        stats[name] = dict(rmse=float(np.sqrt(np.mean(err**2))), mae=float(np.mean(abs(err))),
                           bias=float(err.mean()), p99=float(np.percentile(abs(err),99)))
    return pred, dict(checks=checks, cp=stats)


if __name__ == "__main__":
    _, result = scores(Path(sys.argv[2]) if len(sys.argv)>2 else FE)
    print(json.dumps(result,indent=2))
    with Path(sys.argv[1]).open("x") as f:
        json.dump(result,f,indent=2)
        f.write("\n")
