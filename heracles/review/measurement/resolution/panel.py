"""Public development allocation shared by the forecasts and games."""
import gzip
import json
from pathlib import Path
import random
import sys

import chess

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"validation"
sys.path.insert(0, str(OLD))
from arena import ARCHIVE, OPENINGS, opening_key
from games import digest, load, preflight, save


def pins(*files):
    p = preflight("M4.md")
    ref = load(OLD/"forecasts.json.gz")["pins"]
    for path in (ARCHIVE, OPENINGS, OLD/"arena.py", Path(__file__), HERE/"M7.md", *files):
        p[path.name] = digest(path)
    assert all(p[k] == ref[k] for k in ref if k in p)
    return p


def allocation():
    ids = list(range(3328))
    random.Random(321940).shuffle(ids)
    starts = load(OPENINGS)["rows"]
    seen = set()
    for i in ids:
        b = chess.Board()
        for j, m in enumerate(starts[i]["moves"], 1):
            assert b.push_uci(m)
            if j in (6, 8, 10):
                k = opening_key(b)
                assert k == starts[i]["keys"][j//2-3] and k not in seen
                seen.add(k)
        assert j == 10
    assert len(seen) == 9984
    return ids, starts


def phase(b):
    return sum(v*int(b.pieces_mask(pt, side)).bit_count() for side in chess.COLORS
               for pt, v in ((2, 1), (3, 1), (4, 2), (5, 4)))


def sample():
    ids, starts = allocation()
    with gzip.open(ARCHIVE) as stream:
        wanted = set(ids[1088:2048])
        past = {i: json.loads(line) for i, line in enumerate(stream) if i in wanted}
    rng = random.Random(321947)
    for i in ids[1088:2048]:
        r = past[i]
        assert i == r["idx"] and r["prefix"] == starts[i]["moves"]
        for leg, g in enumerate(r["games"]):
            b = chess.Board()
            for m in r["prefix"]:
                b.push_uci(m)
            turns = g["turns"]
            valid = []
            for j, (m, cp, d, n) in enumerate(turns[:80]):
                if phase(b) > 6 and abs(cp) <= 240:
                    valid.append(j)
                b.push_uci(m)
            j = rng.choice(valid or [0])
            history = r["prefix"]+[t[0] for t in turns[:j]]
            # A free comparison label: average the following two scores
            # about five moves later, expressed for the current mover.
            future = [(-1)**(t-j)*turns[t][1] for t in (j+10, j+11) if t < len(turns)]
            yield [i, leg, " ".join(history), turns[j][1],
                   sum(future)/len(future) if future else None, not valid]


if __name__ == "__main__":
    p = pins()
    rows = list(sample())
    assert len(rows) == 1920
    save(Path(sys.argv[1]), dict(pins=p, fit=rows[:640], forecast=rows[640:]))
