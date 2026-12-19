"""R02 correction: use bounds on the final score message only.

Before regrading: 3,681/4,828 Patricia calls were tagged bound. First
flagged record: lowerbound at depth 8, then exact at 8 and 9, final +82.
python-chess merges info dictionaries; a flag can outlive its score.
Replay *all* calls and require matching score, nodes and depth. No edits
to the original ledger, its summary or selection. If a final result is
really a bound, exclude that whole comparison and report the count.
"""
import multiprocessing as mp
from multiprocessing.util import Finalize

import chess
import chess.engine
import numpy as np

from lab import DATA, HERE, digest, load, save
from price import ENGINES, read
from analyze import cluster, delta

SRC=DATA/"review.json.gz"


def init():
    global engine
    engine=chess.engine.SimpleEngine.popen_uci(str(ENGINES["pat"]))
    engine.configure(dict(Threads=1,Hash=8))
    Finalize(engine,engine.quit,exitpriority=1)


def one(item):
    name,archived=item
    board=chess.Board()
    for m in name.split()[1:]:
        board.push_uci(m)
    flags=[]
    with engine.analysis(board,chess.engine.Limit(depth=9),game=object(),
                         info=chess.engine.INFO_SCORE|chess.engine.INFO_BASIC) as result:
        for info in result:
            if "score" in info:
                last=info
                flags.append(int(info.get("upperbound",False))-int(info.get("lowerbound",False)))
    score=last["score"].relative
    cp=score.score(mate_score=10000)
    assert (cp,last["depth"],last["nodes"])==(archived[0],archived[2],archived[3])
    assert bool(any(flags))==(archived[-1]=="bound")
    expected=int(cp>0) if score.is_mate() else 1/(1+10**(-cp/400))
    assert archived[1]==expected
    return flags


def summary():
    assert digest(SRC)=="dd246d9fb97212f473b98ffe140723342039269b8d801eff73fc5a2e6acb155f"
    prev=load(SRC)
    assert prev["config"]["engine"]==digest(ENGINES["pat"])
    prices=prev["values"]
    with mp.Pool(6,initializer=init) as pool:
        flags=pool.map(one,prices.items(),chunksize=8)
    bound=set()
    for (k,v),stream in zip(prices.items(),flags,strict=True):
        if stream[-1]:
            bound.add(k)
        elif v[-1]=="bound":
            v[-1]="final"
    a=load(DATA/"check-all.json.gz")
    sf=load(DATA/"check-price.json.gz")["values"]|load(DATA/"check-more.json.gz")["values"]
    changes,keys,excluded,opposed=[],[],[],0
    for r,v in zip(read("check"),a["rows"],strict=True):
        m=v[1+a["arms"].index("raw")][0]
        if m!=r[4][0] and any("moves "+r[3]+" "+u in bound for u in (m,r[4][0])):
            excluded.append(r[:3])
            continue
        z=delta(r,m,prices)
        changes.append(z)
        keys.append(r[0])
        opposed+=int(z*delta(r,m,sf)<0)
    rec=dict(script=digest(HERE/"review.py"),original=digest(SRC),verified=len(flags),
             ever=sum(bool(any(f)) for f in flags),final_bounds=len(bound),excluded=excluded,
             revised=cluster(np.array(changes),keys,"check"),opposed=opposed)
    print(rec)
    save(DATA/"final-flags.json.gz",dict(**rec,flags=flags))


if __name__=="__main__":
    summary()
