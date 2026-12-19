"""New public development starts, filtered through X01 and A04–A07."""
import multiprocessing as mp
from pathlib import Path
import random
import sys

from lab import DATA, EXACT, HERE, OLD, WORK, digest, load, save
sys.path.insert(0,str(EXACT/"exact32"))
from starts import exclusions, games, prefix

RESERVED = Path("/home/corban/heracles-approx/heracles/approx/wave/families.json.gz")
X01 = OLD/"openings.json"
PANEL = DATA/"openings.json.gz"
SEED = 321812
ZIPS = dict(enumerate([
    "639a0a6e809feed9783d7aa29682bd7073e64ccc0b76071c0801304d587f0ed8",
    "74e51e4851b2aa0cfeda6ee2866a3958f620332746c1fea85e45d09077ac8054",
    "2fc691dd2562c253198fc7d34e94e45a36e0fa33811681665505e99fa9d3934f",
    "ee71bf8c19d59d2dff065f149e94e398cf62264b56f43f41b5555aced69b05b5"
],start=1631))


def prior():
    used, hashes = exclusions()
    assert digest(X01)=="d22d2c1e357ccb904d36e02730d44a3e93dd2817d728ecd6cad57321d9f16895"
    assert digest(RESERVED)=="1b7249d4c2c2c1a154c222bfd431616c7a75781ae083f7c49d688bc331d89cae"
    for path in (X01, RESERVED):
        for r in load(path)["rows"]:
            used.update(r["keys"])
        hashes[path.name]=digest(path)
    assert len(used)==21477
    return used,hashes


def issue(n):
    f = WORK/"inputs"/f"twic{n}g.zip"
    assert digest(f)==ZIPS[n]
    return [(n,i,[m.uci() for m in g[:10]]) for i,g in enumerate(games([f])) if len(g)>=26]


def sample():
    used,hashes=prior()
    with mp.Pool(4) as pool:
        records = [r for part in pool.map(issue,ZIPS) for r in part]
    random.Random(SEED).shuffle(records)
    rows=[]
    for n,i,moves in records:
        b,keys=prefix(moves)
        if len(set(keys))!=3 or used.intersection(keys) or b.is_game_over(claim_draw=True):
            continue
        rows.append(dict(issue=n,game=i,moves=moves,keys=keys))
        used.update(keys)
        if len(rows)==512:
            break
    assert len(rows)==512
    save(PANEL,dict(seed=SEED,excluded=hashes,inputs=ZIPS,script=digest(HERE/"panel.py"),rows=rows))


def verify():
    data=load(PANEL)
    used,hashes=prior()
    assert data["excluded"]==hashes and data["script"]==digest(HERE/"panel.py")
    assert len(data["rows"])==512
    for r in data["rows"]:
        b,keys=prefix(r["moves"])
        assert keys==r["keys"] and not used.intersection(keys) and not b.is_game_over(claim_draw=True)
        used.update(keys)
    assert len(used)==23013
    return data["rows"]


if __name__=="__main__":
    sample()
    verify()
