"""Exact signed ranges for independently populated squares, not observed extrema."""
from collections import Counter
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"contracts"))
from arena import LAB, PLAYER, WIDE, PARENT, base, digest, extract, lab, load, save
from player import W2
sys.path.insert(0, str(W2))
import table_audit

OUT = LAB/"build/soft/tiles"


def decoded(src, player):
    header = src/"engine/nnue_data_v33.h"
    assert digest(header) == base(player)[0]["sources"]["heracles/engine/nnue_data_v33.h"]
    data = {k: [int(v, 0) for v in re.findall(r"-?0x[\da-fA-F]+|-?\d+", body)]
            for k, body in re.findall(r"NNUE_(\w+)\[\d+\] = \{([^}]+)\}", header.read_text())}
    bias = data["B0"]
    return table_audit.weights(data["L0_COMP"], data["CODEBOOK"], len(bias)), data


def extrema(column, bias, n):
    def top(sign):
        ranked = sorted((max((sign*column[j], j) for j in range(i, 768, 64))
                         for i in range(64)), reverse=True)
        chosen = [j for value, j in ranked[:n] if value > 0]
        return sign*bias+sum(sign*column[j] for j in chosen), chosen
    a, b = (top(s) for s in (-1, 1))
    return [-a[0], b[0]], a[1] if a[0] > b[0] else b[1]


def census(rows, bias):
    data = []
    for n in (32, 48, 64):
        limits = []
        for j, (col, b) in enumerate(zip(zip(*rows), bias, strict=True)):
            (low, high), witness = extrema(col, b, n)
            bound = max(-low, high)
            capacity = 32767//bound
            repeated = max(abs(b+n*x) for x in (min(col), max(col)))
            assert abs(b+sum(col[i] for i in witness)) == bound
            limits.append(dict(j=j, low=low, high=high, repeated=repeated, capacity=capacity,
                               witness=witness if capacity < 8 else None))
        pair = [min(u["capacity"], v["capacity"]) for u, v in zip(limits[::2], limits[1::2])]
        data.append(dict(n=n, lanes=limits, safe=sum(v["capacity"] >= 8 for v in limits),
                         eight_pairs=sum(c >= 8 for c in pair), repeated=sum(v["repeated"] < 4096 for v in limits),
                         tiled=sum(min(a, b) >= 8 for a, b in zip(pair[::2], pair[1::2])),
                         max_abs=max(max(-v["low"], v["high"]) for v in limits),
                         capacity={str(k): v for k, v in Counter(pair).items()}))
    return data


if __name__ == "__main__":
    lab.disks.inputs()
    OUT.mkdir(exist_ok=True)
    results = {}
    for player in (PLAYER, WIDE):
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            src, _ = extract(player, PARENT, Path(tmp)/"src")
            rows, data = decoded(src, player)
        results[player] = census(rows, data["B0"])
        for r in results[player]:
            print(player, {k: v for k, v in r.items() if k != "lanes"})
    save(OUT/"ranges.json", results)
