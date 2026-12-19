"""D1 fresh development families: continue R05's public sampler past its rows.

Same TWIC 1635-1666 archives, shuffle seed, filters and exclusion chain as
recursive/control/starts05.py. The first 3,328 usable rows must reproduce
R05's frozen panel exactly; the next rows are new. Every six-, eight- and
ten-ply key is disjoint from all 32,997 earlier public keys and from the
other new rows.

Use: python -B ../../../recursive/caller/guard.py starts.py OUT.json.gz COUNT
"""
import multiprocessing as mp
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
CONTROL = HERE.parents[2]/"recursive/control"
sys.path.insert(0, str(CONTROL))
import starts05  # noqa: E402  R05 sampler; pins its own inputs
from common import digest, load, save  # noqa: E402


def main(dest, count):
    assert not dest.exists()
    used, locks = starts05.prior()
    old = load(starts05.PANEL)
    assert old["seed"] == starts05.SEED and len(old["rows"]) == starts05.N
    for n in starts05.ISSUES:
        assert old["inputs"][starts05.path(n).name] == digest(starts05.path(n))
    with mp.Pool(2) as pool:
        docs = pool.map(starts05.game_list, starts05.ISSUES, chunksize=1)
    assert list(map(len, docs)) == old["counts"]
    records = [r for group in docs for r in group]
    random.Random(starts05.SEED).shuffle(records)
    rows = []
    for n, i, moves in records:
        b, keys = starts05.panel.prefix(moves)
        if len(set(keys)) != 3 or used.intersection(keys) or b.is_game_over(claim_draw=True):
            continue
        rows.append(dict(issue=n, game=i, moves=moves, keys=keys))
        used.update(keys)
        if len(rows) == starts05.N + count:
            break
    assert rows[:starts05.N] == old["rows"], "R05 sequence not reproduced"
    new = rows[starts05.N:]
    assert len(new) == count and len(used) == 23013 + 3*(starts05.N + count)
    save(dest, dict(source="R05 continuation", seed=starts05.SEED,
                    r05=digest(starts05.PANEL), excluded=locks,
                    inputs=old["inputs"], script=digest(Path(__file__)),
                    sampler=digest(CONTROL/"starts05.py"), rows=new))
    print("new families", len(new), "first", new[0]["moves"], flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), int(sys.argv[2]))
