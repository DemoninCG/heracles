"""Fresh development families. The six-, eight- and ten-ply keys are exclusive."""
from concurrent.futures import ThreadPoolExecutor
import multiprocessing as mp
import random
import subprocess as sp
import sys
import zipfile

from common import OUT, ROOT, TMP, digest, lab, load, pins, save
import panel

SEED=321905
N=3328
ISSUES=range(1635,1667)
PANEL=OUT/"openings.json.gz"


def path(n):
    return TMP/f"twic{n}g.zip"


def fetch(n):
    p=path(n)
    if not p.exists():
        tmp=p.with_suffix(".partial")
        sp.run(["curl","-fsSL","--retry","2","-o",str(tmp),
                "https://theweekinchess.com/zips/"+p.name],check=True)
        assert zipfile.is_zipfile(tmp)
        tmp.rename(p)
    return digest(p)


def prior():
    used,locks=panel.prior()
    assert digest(panel.PANEL)=="874ae86ef78b481e5a366643af5ee32c4c4639eff0974786a0fb2e9678f4728d"
    locks["R02"]=digest(panel.PANEL)
    for r in load(panel.PANEL)["rows"]:
        used.update(r["keys"])
    assert len(used)==23013
    return used,locks


def game_list(n):
    return [(n,i,[m.uci() for m in g[:10]]) for i,g in enumerate(panel.games([path(n)])) if len(g)>=26]


def sample(workers):
    used,locks=prior()
    with mp.Pool(workers) as pool:
        docs=pool.map(game_list,ISSUES,chunksize=1)
    records=[r for group in docs for r in group]
    random.Random(SEED).shuffle(records)
    rows=[]
    for n,i,moves in records:
        b,keys=panel.prefix(moves)
        if len(set(keys))!=3 or used.intersection(keys) or b.is_game_over(claim_draw=True):
            continue
        rows.append(dict(issue=n,game=i,moves=moves,keys=keys))
        used.update(keys)
        if len(rows)==N:
            break
    print("usable",len(rows),"of",len(records),flush=True)
    assert len(rows)==N
    save(PANEL,dict(seed=SEED,inputs={path(n).name:digest(path(n)) for n in ISSUES},
         excluded=locks,script=digest(ROOT/"starts05.py"),counts=list(map(len,docs)),rows=rows))


def verify():
    used,locks=prior()
    d=load(PANEL)
    assert d["seed"]==SEED and d["excluded"]==locks and len(d["rows"])==N
    assert d["script"]==digest(ROOT/"starts05.py")
    for r in d["rows"]:
        b,k=panel.prefix(r["moves"])
        assert len(r["moves"])==10 and k==r["keys"] and not b.is_game_over(claim_draw=True)
        assert not used.intersection(k)
        used.update(k)
    assert len(used)==23013+3*N
    return d["rows"]


if __name__=="__main__":
    pins()
    for arg in sys.argv[1:]:
        if arg=="fetch":
            with ThreadPoolExecutor(2) as pool:
                print(len(list(pool.map(fetch,ISSUES))),"archives")
        else:
            sample(int(arg))
            verify()
