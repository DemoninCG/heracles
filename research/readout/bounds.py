"""Bound the final signed score, including the material skip, on legal material.

This is a sufficient test for the 3.6 network and its replacements. The
assembly's intermediate sum and activation bounds are checked separately.
"""

from functools import lru_cache
from itertools import product
from pathlib import Path
import re

import numpy as np

# Strictly below the mate-score interval even after the additional history
# adjustment (bounded by 150 cp in the 3.6 assembly).
LIMIT = 28700
ENGINE = Path(__file__).resolve().parents[2] / "heracles/engine"
MAX_PHASE = np.array([0,3,6,9,12,15,19,96])


@lru_cache(maxsize=1)
def materials():
    defs = (ENGINE / "tune.h").read_text()
    points = np.array([int(re.search(r"#define\s+T_M"+k+r"\s+(\d+)\b",defs)[1]) for k in "PNBRQ"])
    assert points.tolist() == [94,338,353,518,981]
    # A surviving pawn and each extra piece require separate original pawns.
    counts = np.array(list(product(range(9),range(11),range(11),range(11),range(10))))
    counts = counts[np.maximum(0, counts-[0,2,2,2,1]).sum(1) <= 8]
    value = counts @ points
    order = np.argsort(value)
    return counts[order], value[order], (counts @ [0,1,1,2,4])[order]


def best_rows(w):
    """Upper bound on each activation by type and count, in one view."""
    # The same square cannot be used twice by one piece code. Different
    # codes, lanes and views may all choose their own favorable squares.
    top = np.sort(w, axis=1)[:,::-1,:][:,:10].cumsum(axis=1)
    for j in (0,6):
        top[j] = np.sort(w[j,8:56], axis=0)[::-1][:10].cumsum(axis=0)
    return np.pad(top, ((0,0),(1,0),(0,0)))


def peaks(curves, q, r):
    # Curves need not be monotone. The cumulative maximum is.
    lanes = np.arange(q.shape[-1])
    return (curves[0,lanes,q.clip(0,127)]+curves[1,lanes,r.clip(0,127)]).sum(axis=-1)


def pawn_only(net, bias, curves, direction, top):
    # The king of the moving side is on files a..d after normalization.
    # In the opposite view the board flips vertically and, if necessary,
    # horizontally. Both kings are known to both views.
    own, opp = np.meshgrid(np.arange(64)[(np.arange(64)&4)==0],np.arange(64))
    own, opp = own.ravel(), opp.ravel()
    flip = 56 ^ (7*((opp&4)!=0))
    a = net.b0 + net.w0[5,own] + net.w0[11,opp]
    b = net.b0 + net.w0[5,opp^flip] + net.w0[11,own^flip]
    worst = -10**9
    for x in range(9):
        for y in range(9):
            q, r = a+top[0,x]+top[6,y], b+top[0,y]+top[6,x]
            n = peaks(curves,q,r).max()+bias
            worst = max(worst, (n+15*(direction<0))//16 + direction*94*(x-y))
    return worst


def extreme(net, bias, curves, direction, top, bound):
    # For the last bucket, split off only material differences that could
    # reach the mate-score region under the unconstrained readout bound.
    counts, material, _ = materials()
    cutoff = LIMIT - bound
    if cutoff < 7400:
        raise ValueError("Very large readout: need a stronger endgame bound")
    us = sum(top[j,counts[:,j]] for j in range(5))
    them = sum(top[j+6,counts[:,j]] for j in range(5))
    kings = net.b0 + net.w0[[5,11]].max(1).sum(0)
    # For smaller material differences the largest possible score is
    # bound + cutoff - 1. Relax the phase restriction for the other cases.
    worst = bound + cutoff - 1
    for i in np.flatnonzero(material >= cutoff):
        j = slice(0, np.searchsorted(material, material[i]-cutoff, side="right"))
        x, y = (i,j) if direction > 0 else (j,i)
        q = kings + us[x] + them[y]
        r = kings + us[y] + them[x]
        n = peaks(curves,q,r) + bias
        result = (n+15*(direction<0))//16 + material[i]-material[j]
        worst = max(worst, result.max())
    return worst


def score_bounds(net, bias, values):
    """Returns lower and upper score bounds for each of the eight phases."""
    _, material, phase = materials()
    top = best_rows(net.w0)
    rows = []
    for i in range(8):
        skip = material[phase <= MAX_PHASE[i]].max()
        ends = []
        for direction in (-1,1):
            curves = np.maximum.accumulate(direction*values[2*i:2*i+2],axis=2)
            b = direction*bias[i]
            # For a lower bound negate after flooring: -floor(-x) = ceil(x).
            bound = (curves[:,:,-1].sum()+b+15*(direction<0))//16
            peak = bound+skip
            if peak >= LIMIT and i==0:
                peak = pawn_only(net,b,curves,direction,top)
            if peak >= LIMIT and i==7:
                peak = extreme(net,b,curves,direction,top,bound)
            if peak >= LIMIT:
                raise ValueError(f"Cannot certify score in bucket {i}: {direction*peak}")
            ends.append(int(direction*peak))
        rows.append(ends)
    return rows


if __name__ == "__main__":
    import argparse
    import model

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("paths", nargs="*", type=Path)
    net = model.nnue_lanes.Network(ENGINE / "nnue_data_v33.h")
    print("H", score_bounds(net,*model.original()))
    for path in p.parse_args().paths:
        print(path, score_bounds(net,*model.read(path)))
