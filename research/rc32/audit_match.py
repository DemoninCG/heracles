"""Independent score and family-interval recount from the finished game archive."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import random

import chess

HERE=Path(__file__).resolve().parent
OUT=HERE/"build/transfer-match"


def main():
    archive=OUT/"complete.jsonl.gz"
    assert hashlib.sha256(archive.read_bytes()).hexdigest()=="1e67c63ec4dd1ae9bc084ec9e47d5e6dad2954df57822832e23539b556f0b395"
    with gzip.open(HERE.parent/"referee/starts.jsonl.gz","rt") as f:
        book={r["id"]:r for r in map(json.loads,f)}
    banned={book[i]["cluster"] for i in range(52)}
    ids=sorted(i for i in book if book[i]["cluster"] not in banned)
    outcomes,ends=Counter(),Counter()
    pairs=defaultdict(dict)
    counts=[0,0]
    plies=[0,0]
    with gzip.open(archive,"rt") as f:
        h=json.loads(next(f))
        c,a=h["configs"]
        assert c["transfer"]==0 and a==dict(c,transfer=1)
        assert h["ids"]==ids and h["cap"]==65536 and h["seed"]==3721
        for row in map(json.loads,f):
            i,side=row["id"],row["white"]
            assert i in ids and side not in pairs[i] and row["cluster"]==book[i]["cluster"]
            b=chess.Board(book[i]["fen"])
            for move,score,depth,n,misses in row["turns"]:
                who=int(b.turn==side)
                assert 1<=n<=65536 and move!="0000"
                counts[who]+=n
                plies[who]+=1
                b.push_uci(move)
            result=b.outcome(claim_draw=True)
            assert result and result.termination.name==row["reason"]
            points=1 if result.winner is None else int(result.winner==side)*2
            assert points==row["points2"]
            outcomes[points]+=1
            ends[result.termination.name]+=1
            pairs[i][side]=points
    assert sorted(pairs)==ids and len(pairs)==405
    histogram=Counter()
    families=defaultdict(list)
    for i,results in pairs.items():
        assert set(results)=={False,True}
        total=results[True]+results[False]
        histogram[total]+=1
        families[book[i]["cluster"]].append(total)
    assert len(families)==255
    groups=[families[k] for k in sorted(families)]
    p=sum(k*v for k,v in histogram.items())/(4*len(pairs))
    rng=random.Random(3721)
    scores=[]
    for _ in range(10000):
        draw=[v for _ in groups for v in groups[int(rng.random()*len(groups))]]
        scores.append(sum(draw)/(4*len(draw)))
    scores.sort()
    interval=[p,scores[249],scores[9749]]
    result=json.loads((OUT/"result.json").read_text())
    assert interval==result["score"] and dict(ends)==result["endings"]
    assert [outcomes[i] for i in (2,1,0)]==result["wdl"]
    assert [histogram[i] for i in range(5)]==result["pairs"]
    for s,v in zip(interval,result["elo"],strict=True):
        assert abs(400*(math.log10(s)-math.log10(1-s))-v)<1e-9
    print(len(pairs),"pairs",len(groups),"families; plies and counts (control, transfer):",plies,counts)
    print("Recount passed:",result)


if __name__=="__main__": main()
