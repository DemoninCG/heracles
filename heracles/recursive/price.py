"""Symmetric sibling prices. Each unique (full prefix, move) gets a cleared search."""
from collections import Counter
import multiprocessing as mp
import sys
import time

from lab import DATA, HERE, WORK, digest, load, save
from judge import ENGINES, rate
import chess


def read(split):
    path = DATA/(split+".json.gz")
    meta = load(DATA/(split+"-trace.json"))
    assert meta["archive"]==digest(path)
    rows = load(path)
    assert len(rows)==meta["forks"]
    return rows


def options(row):
    if len(row)==7:
        return []
    assert len(row) in (13,16) and row[12][3]==row[4]
    return [v[0] for v in row[12]+row[14:]]


def tasks(rows):
    for row in rows:
        moves = set(options(row))
        if len(moves)>1:
            for m in moves:
                yield "moves "+row[3]+" "+m


def label(name, positions, depth=10, who="sf"):
    folder = WORK/name
    folder.mkdir(exist_ok=True)
    jobs = sorted(set(positions))
    engine = ENGINES[who]
    config = dict(name=name,count=len(jobs),who=who,depth=depth,chess=chess.__version__,
                  engine=digest(engine),judge=digest(HERE.parent/"trials/judge.py"),
                  script=digest(HERE/"price.py"))
    plan = folder/"jobs.json.gz"
    if not plan.exists():
        save(plan,[config,jobs])
    assert load(plan)==[config,jobs]
    print(name,len(jobs),"unique calls",flush=True)
    tic = time.monotonic()
    data = {}
    with mp.Pool(7) as pool:
        for i in range(0,len(jobs),2048):
            path = folder/f"{i}.json.gz"
            chunk = jobs[i:i+2048]
            if not path.exists():
                out = pool.map(rate,[(who,depth,k) for k in chunk],chunksize=8)
                save(path,[r[3:] for r in out])
            data.update(zip(chunk,load(path),strict=True))
    assert digest(engine)==config["engine"]
    config.update(seconds=round(time.monotonic()-tic,3),plan=digest(plan),
                  kinds=Counter(v[-1] for v in data.values()),nodes=sum(v[3] for v in data.values()))
    print(config,flush=True)
    save(DATA/(name+".json.gz"),dict(config=config,values=data))


def utility(prices, history, move):
    v = prices["moves "+history+" "+move]
    return 0.5 if v[-1]=="bound" else 1-v[1]


if __name__=="__main__":
    for split in sys.argv[1:]:
        label(split+"-price",tasks(read(split)))
