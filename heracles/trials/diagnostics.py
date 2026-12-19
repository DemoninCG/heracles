#!/usr/bin/env python3
"""Check adjacent-head jumps, mirror crossings and support for exact pocket codes."""
import json
import chess
import numpy as np

from fit import features, prepare
from integer import arrays, lut, OUT


def pocket(board, color):
    """Code 0 means neither b1 nor d1 in that king's canonical view."""
    king = board.king(color)
    xor = (0 if color else 56) ^ (7 if king & 4 else 0)
    a = king ^ xor
    if a not in (1,3):
        return 0
    def digit(square):
        p = board.piece_at(square ^ xor)
        return 0 if not p else 1 if p == chess.Piece(chess.PAWN, color) else 2
    code = (1 + digit(a+7) + 3*digit(a+8) + 9*digit(a+9) +
            27*(board.color_at((a-1)^xor) == color) + 54*(board.color_at((a+1)^xor) == color))
    assert 1 <= code <= 108
    return code + 108*(a == 3)


def predict(arm, rows):
    a = arrays((OUT/arm/"heracles/engine/nnue_data.h").read_text())
    k = rows["bucket"]
    values = lut(a)[k[...,None],np.arange(96),rows["q"]]
    return rows["mat"] + ((a["NNUE_B1"][k]+values.sum(-1)) >> 4)


def main():
    pairs, t, roots, leaves = prepare(save=False)
    saved = np.load(OUT/"contrasts.npz")
    np.testing.assert_array_equal(pairs, saved["pairs"])
    np.testing.assert_array_equal(t, saved["target"])
    codes = np.array([[tuple(pocket(b, c) for c in chess.COLORS) for b in map(chess.Board, fens)]
                      for fens in leaves])
    used = np.unique(codes)
    print("codes hit b1/d1", ((used > 0)&(used <= 108)).sum(), (used > 108).sum())
    different = (codes[:,0,:] != codes[:,1,:]).any(1)
    for label, mask in [("pocket changed", different), ("same", ~different)]:
        print(label, int(mask.sum()), "pairs", len(set(roots[mask])), "roots")
        for arm in ("Bcheck", "Afull", "ADfull"):
            gap = (predict(arm,pairs)*t[:,:2]).sum(1)
            print(arm, "reversed", int((gap[mask] < 0).sum()), "active", int((gap[mask]<t[mask,2]).sum()))

    sample = json.loads((OUT/"sample.json").read_text())["pairs"]
    all_edges = []
    queen, mirror = [], []
    for row in sample:
        b = chess.Board(row[8])
        for uci, child in zip(row[9:11], row[11:13]):
            m = b.parse_uci(uci)
            queen.append(b.piece_type_at(m.to_square) == chess.QUEEN)
            mirror.append(b.piece_type_at(m.from_square) == chess.KING and bool((m.from_square^m.to_square)&4))
            all_edges.extend([row[8],child])
    rows = features(all_edges).reshape(-1,2)
    masks = [np.array(queen), np.array(mirror), rows["bucket"][:,0]!=rows["bucket"][:,1]]
    print("Queen captures / mirror crossings / phase changes:", [int(mask.sum()) for mask in masks])
    for arm in ("Bcheck","Ffull","Afull","Dfull","ADfull"):
        # Evaluate change from the parent's perspective, removing material.
        jump = (predict(arm,rows) - rows["mat"]).sum(1)
        print(arm, "absolute jumps, mean/p95",
              [(round(float(abs(jump[m]).mean()),2), round(float(np.percentile(abs(jump[m]),95)),2))
               for m in masks])


if __name__ == "__main__":
    main()
