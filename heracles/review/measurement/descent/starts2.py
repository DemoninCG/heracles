"""D1 fresh development families from TWIC archives this project never used.

starts.py failed: after R05's 3,328 rows, TWIC 1635-1666 held fewer than
1,536 further usable families. This sampler uses TWIC 1590-1596 and
1667-1675 with R05's filter (recursive/control/starts05.py): games of at
least 26 plies, ten-ply prefix, three distinct keys at six, eight and ten
plies, none previously reserved, prefix not over. It excludes R05's prior
23,013 keys and R05's own 9,984 (32,997 in all), then the new rows' keys.

Use: python -B ../../../recursive/caller/guard.py -I starts2.py INPUTS OUT.json.gz COUNT
"""
import multiprocessing as mp
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
CONTROL = HERE.parents[2]/"recursive/control"
sys.path.insert(0, str(CONTROL))
import starts05  # noqa: E402
from common import digest, load, save  # noqa: E402

ISSUES = [*range(1590, 1597), *range(1667, 1676)]
SEED = 321219


def game_list(path):
    n = int(path.name[4:8])
    return [(n, i, [m.uci() for m in g[:10]])
            for i, g in enumerate(starts05.panel.games([path])) if len(g) >= 26]


def main(folder, dest, count):
    assert not dest.exists()
    used, locks = starts05.prior()
    for r in load(starts05.PANEL)["rows"]:
        used.update(r["keys"])
    assert len(used) == 32997
    paths = [folder/f"twic{n}g.zip" for n in ISSUES]
    with mp.Pool(2) as pool:
        docs = pool.map(game_list, paths, chunksize=1)
    records = [r for group in docs for r in group]
    random.Random(SEED).shuffle(records)
    rows = []
    for n, i, moves in records:
        b, keys = starts05.panel.prefix(moves)
        if len(set(keys)) != 3 or used.intersection(keys) or b.is_game_over(claim_draw=True):
            continue
        rows.append(dict(issue=n, game=i, moves=moves, keys=keys))
        used.update(keys)
        if len(rows) == count:
            break
    print("usable", len(rows), "of", len(records), flush=True)
    save(dest, dict(source="TWIC 1590-1596, 1667-1675", seed=SEED, excluded=locks,
                    r05=digest(starts05.PANEL), inputs={p.name: digest(p) for p in paths},
                    counts=list(map(len, docs)), script=digest(Path(__file__)), rows=rows))
    assert len(rows) == count, f"only {len(rows)} usable families"


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
