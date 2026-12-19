"""R04 follow-up frozen after SF d8→d10 fit +.414 pp at ±48.

Change teacher AND split. Use Patricia d9 from reset leaf FEN to choose
the sign of a fixed 48 cp nudge (not the size), SF d10 with history at
the root to grade. Public tune and check, separately and together.
Primary: toward vs away on all traceable decisions, equal from either
side if tied. Also versus no edit and toward zero (scale control).
Report agreement with deeper X01. Prior R02 readout selection is closed.
"""
import sys
import time
import chess
import chess.engine
import numpy as np

from common import OUT, ROOT, digest, lab, load, pins, save
from diagnose import difference, interval
from price import ENGINES, read

LEDGER=OUT/"direction.json.gz"
SRC=ROOT/"direction.py"


def collect():
    locks=pins()
    locks.update(script=digest(SRC),pat=digest(ENGINES["pat"]))
    tic=time.monotonic()
    boards=sorted({r[8] for split in ("tune","check") for r in read(split) if len(r)>7})
    scores={}
    with chess.engine.SimpleEngine.popen_uci(str(ENGINES["pat"])) as engine:
        engine.configure(dict(Threads=1,Hash=8))
        for fen in boards:
            b=chess.Board(fen)
            assert b.is_valid()
            end=b.outcome(claim_draw=True)
            if end:
                v=0 if end.winner is None else 10000 if end.winner==b.turn else -10000
                scores[fen]=[v,0,0]
                continue
            last=None
            with engine.analysis(b,chess.engine.Limit(depth=9),game=object(),
                                 info=chess.engine.INFO_SCORE|chess.engine.INFO_BASIC) as stream:
                for item in stream:
                    if "score" in item:
                        last=item
            assert last and not last.get("lowerbound") and not last.get("upperbound")
            scores[fen]=[last["score"].relative.score(mate_score=10000),last["depth"],last["nodes"]]
    save(LEDGER,dict(inputs=locks,values=scores,seconds=round(time.monotonic()-tic,3)))


def analyze():
    ledger=load(LEDGER)
    assert ledger["inputs"]["script"]==digest(SRC)
    result={}
    combined=[]
    for split in ("tune","check","both"):
        rows=[]
        if split=="both":
            rows=combined
        else:
            prices=load(lab.DATA/(split+"-price.json.gz"))["values"]
            for r in read(split):
                if len(r)==7:
                    continue
                u=r[7][7]
                sign=int(np.sign(ledger["values"][r[8]][0]-u))
                b,d=r[4][0],r[5][0]
                def move(s):
                    return r[12][3+3*s][0]
                def val(s):
                    return difference(r[3],b,move(s),prices)
                rows.append([r[0],sign,val(sign),val(-sign),val(-int(np.sign(u))),
                             int(move(sign)==d)-int(move(-sign)==d)])
            combined.extend(rows)
        i,s,a,b,c,z=map(np.array,zip(*rows))
        result[split]=dict(toward=interval(a,i.astype(int)),away=interval(b,i.astype(int)),
                           shrink=interval(c,i.astype(int)),ties=int(sum(s==0)),
                           contrast=interval(a-b,i.astype(int)),vs_shrink=interval(a-c,i.astype(int)),
                           agreement_contrast=interval(z,i.astype(int)))
    f=OUT/"direction-stats.json"
    if f.exists():
        assert load(f)==result
    else:
        save(f,result)
    print(result["both"])


if __name__=="__main__":
    if "collect" in sys.argv:
        collect()
    analyze()
