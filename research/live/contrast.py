"""Compare fixed-work matches using the same opening and opponent per pair."""

import argparse
import hashlib

import numpy as np

from match import MATCH, read, elo
from results import ci, fmt


def load(names):
    records={}
    reference=None
    for name in names:
        header,*games=read(MATCH/(name+".games.gz"))
        spec=(header["book_sha"],header["first"],header["n"],header["players"][1])
        if reference is None:
            reference=spec
            book=MATCH/header["book"]
            assert hashlib.sha256(book.read_bytes()).hexdigest()==spec[0]
            rows=read(book)[spec[1]:spec[1]+spec[2]]
        assert reference==spec and len(rows)==len(games)
        assert all(a["id"]==b["id"]for a,b in zip(games,rows,strict=True))
        records[name]=games
    return np.array([r["cluster"]for r in rows]),records


def score(games):
    return np.array([sum(g[0]for g in r["games"])*25 for r in games],dtype=float)


def compare(names,against=()):
    cluster,records=load(names)
    print(len(cluster),"pairs,",len(set(cluster)),"clusters")
    y={k:score(v)for k,v in records.items()}
    print("Candidate  W / D / L   score (%) [clustered 95%]    Elo    depth / counts / teacher calls")
    for k,games in records.items():
        result=[g[0]for r in games for g in r["games"]]
        moves=[t for r in games for j,g in enumerate(r["games"])for t in g[2][j::2]]
        means=np.mean([m[2:5]for m in moves],axis=0)
        print(f"{k:12}",*(f"{result.count(j):3}"for j in (2,1,0)),fmt(y[k],cluster),
              f"{elo(y[k].mean()/100):+7.1f}",*(f"{a:.2f}"for a in means))
    print("Direct paired contrasts in percentage points against the common opponent")
    for k in names:
        for j in against:
            if k!=j:
                print(k,"minus",j,fmt(y[k]-y[j],cluster),"different pairs",sum(y[k]!=y[j]))
    return y


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+")
    p.add_argument("--against",nargs="+",default=[])
    a=p.parse_args()
    if not set(a.against)<=set(a.names):
        p.error("Name the comparators in the main list too")
    compare(a.names,a.against)
