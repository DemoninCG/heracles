"""Depth-limited teacher and referee scores for the same matched endpoints."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import time

import chess
import chess.engine

from sample import HERE,OUT,histories,write
from grade import board_after,engine

DEPTHS={"S":(4,8),"P":(4,8),"R":(12,),"V":(12,)}


def evaluate(e,line,depths):
    board=board_after(line)
    result=board.outcome()
    if result:
        cp=0 if result.winner is None else 30000 if result.winner else -30000
        return {str(k):[cp,0,0,None]for k in depths}
    records={}
    def one(target):
        seen={}
        with e.analysis(board,chess.engine.Limit(depth=target),game=object())as stream:
            for msg in stream:
                if ("score" not in msg or "depth" not in msg or "nodes" not in msg or not msg.get("pv")
                    or msg.get("lowerbound") or msg.get("upperbound")):
                    continue
                d=msg["depth"]
                seen[d]=[msg["score"].white().score(mate_score=30000),d,msg["nodes"],msg["pv"][0].uci()]
        return seen
    series=one(max(depths))
    for k in depths:
        active=series if k in series else one(k)
        if k not in active:
            if not active:
                raise RuntimeError("No completed score for "+board.fen())
            actual=max(active)
            if abs(active[actual][0])<29000 and board.legal_moves.count()!=1:
                raise RuntimeError(f"Missing depth {k} at {board.fen()}: {active}")
        else:
            actual=k
        records[str(k)]=active[actual]
    return records


def run_one(name,lines):
    path=HERE/f"{name}.jsonl.gz"
    if path.exists():
        raise FileExistsError(path)
    checkpoint=OUT/f"{name}-judgments.jsonl"
    checkpoint.parent.mkdir(parents=True,exist_ok=True)
    rows=list(map(json.loads,checkpoint.read_text().splitlines())) if checkpoint.exists()else []
    assert [v["key"]for v in rows]==list(lines)[:len(rows)]
    todo=list(lines.items())
    failed=set()
    t=time.monotonic()
    with checkpoint.open("a",encoding="ascii")as f:
        while len(rows)<len(todo):
            with engine(name)as e:
                print(name,e.id,"from",len(rows),"of",len(todo),flush=True)
                while len(rows)<len(todo):
                    k,line=todo[len(rows)]
                    try:
                        z=evaluate(e,line,DEPTHS[name])
                    except (chess.engine.EngineError,TimeoutError,RuntimeError)as exc:
                        if k in failed:
                            raise
                        failed.add(k)
                        print(name,"retry",k,exc,flush=True)
                        break
                    row=dict(key=k,scores=z)
                    print(json.dumps(row,separators=(",",":")),file=f,flush=True)
                    rows.append(row)
    write(path,rows)
    print(name,"seconds",round(time.monotonic()-t,1),"retries",len(failed),
          "short or terminal",sum(v[1]!=int(j) for r in rows for j,v in r["scores"].items()),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+",choices=tuple(DEPTHS))
    p.add_argument("-j",type=int,default=1)
    a=p.parse_args()
    assert len(a.names)==len(set(a.names))
    records=histories()
    with ThreadPoolExecutor(a.j)as pool:
        jobs=[pool.submit(run_one,k,records)for k in a.names]
        for job in jobs:
            job.result()
