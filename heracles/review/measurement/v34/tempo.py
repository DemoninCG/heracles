"""N1e: score change when the same pieces are seen from the opposite turn."""
import gzip
import json
import subprocess as sp

import chess
import numpy as np

from lab import OUT, book, digest, guarded
from collect import DATA
from integer import ROW
from v34.bench import trace

PLAYERS = ("base", "older", "refresh", "taper", "big10")


def boards(group):
    fens = []
    for s in (DATA/f"{group}.epd").read_text().splitlines():
        fen = s.split(" | ")[0]
        b = chess.Board(fen)
        if b.is_check() or b.ep_square is not None:
            continue
        for side in ("w", "b"):
            fields = fen.split()
            fields[1] = side
            fens.append(" ".join(fields))
    data = ("\n".join(fens)+"\n").encode()
    results = {}
    for name in PLAYERS:
        raw = sp.check_output([OUT/name/"features"], input=data)
        pairs = np.frombuffer(raw, ROW).reshape(-1, 2)
        assert len(pairs)*2 == len(fens)
        assert np.all(pairs["side"] == [0, 1])
        np.testing.assert_array_equal(pairs["q"][:, 0], np.roll(pairs["q"][:, 1], 48, axis=1))
        w, b = pairs["raw"].astype(float).T
        tempo, position = (w+b)/2, (w-b)/2
        if name == "base":
            base_tempo, base_pos = tempo, position
        high = pairs["bucket"][:, 0] >= 3
        rec = {}
        for key, mask in (("high", high), ("low", ~high)):
            if mask.any():
                rec[key] = dict(n=int(mask.sum()), mean_tempo=round(float(tempo[mask].mean()), 2),
                                median_tempo=float(np.median(tempo[mask])),
                                tempo_rms_delta=round(float(np.sqrt(np.mean((tempo[mask]-base_tempo[mask])**2))), 2),
                                pos_rms_delta=round(float(np.sqrt(np.mean((position[mask]-base_pos[mask])**2))), 2))
        results[name] = rec
    return results


def swings():
    games = json.loads(gzip.decompress((OUT/"warm.json.gz").read_bytes()))
    data = []
    for rec, fen in zip(games, book(18000, 18064)):
        for side in (0, 1):
            data.append("!"+fen)
            for j, mv in enumerate(rec["moves"]):
                if j % 2 == side:
                    data.append("?")
                data.append("+"+mv)
    out = {}
    for name in ("base", "older-mac", "refresh-mac"):
        result = trace(OUT/name/"probe", 16384, data)
        assert len(result) == 768
        rows = []
        for line in result:
            t = line.split()
            it = [s.split(":") for s in t[:-4]]
            assert int(t[-2]) == len(it) and len(it) >= 2
            a, b = it[-2:]
            rows.append([len(it), abs(int(a[1])-int(b[1])), int(a[3] != b[3])])
        depth, swings, flips = np.array(rows).T
        out[name] = dict(searches=len(result), mean_depth=round(float(depth.mean()), 3),
                         median_swing=float(np.median(swings)), p90_swing=float(np.percentile(swings, 90)),
                         changed_best=int(flips.sum()))
    return out


def run():
    guarded()
    result = {k: boards(k) for k in ("check", "prior")}
    result.update(iterations=swings(), warm=digest(OUT/"warm.json.gz"),
                  engines={k: digest(OUT/k/"uci") for k in PLAYERS})
    (OUT/"tempo.json").write_text(json.dumps(result, indent=2)+"\n")
    print(result)


if __name__ == "__main__":
    run()
