"""Write the complete, audited X01/R02 game ledger as annotated PGN."""
import gzip
import json
from pathlib import Path
import sys

import chess.pgn

NAMES=["Heracles 3.2 R02","Heracles 3.2 X01"]
DATA=Path(__file__).resolve().parent/"evidence"


def export(path):
    import hashlib
    from io import StringIO
    ledger=DATA/"timed.jsonl.gz"
    summary=json.loads((DATA/"timed-result.json").read_text())
    assert hashlib.sha256(ledger.read_bytes()).hexdigest()==summary["ledger"]
    turns=count=0
    with gzip.open(ledger,"rt") as stream,path.open("x") as f:
        for row in map(json.loads,stream):
            for leg,g in enumerate(row["games"],1):
                game=chess.pgn.Game()
                w=g["white"]
                result={0:"0-1",.5:"1/2-1/2",1:"1-0"}[1-g["score"] if w else g["score"]]
                game.headers.update(Event="Heracles R02 vs X01",Site="Max Plus",Date="2026.12.18",
                    Round=f"{row['idx']+1}.{leg}",White=NAMES[w],Black=NAMES[1-w],TimeControl="60+1",
                    Result=result,EndReason=g["end"],Termination="adjudication" if g["end"]=="CAP" else "normal")
                assert g["end"] not in ("FLAG","ILLEGAL")
                node=game
                b=chess.Board()
                for m in row["prefix"]:
                    node=node.add_variation(b.push_uci(m))
                node.comment="End free prefix. Mover score, depth, counts, debit/remaining ticks, stop D depth H hard F forced."
                for t in g["turns"]:
                    node=node.add_variation(b.push_uci(t["move"]))
                    node.comment=f"{t['score']:+d} d{t['depth']} n{t['nodes']} {t['debit']}/{t['rem']} {t['mode']}"
                    turns+=1
                text=str(game)
                check=chess.pgn.read_game(StringIO(text))
                assert check.headers==game.headers and not check.errors
                assert list(check.mainline_moves())==b.move_stack
                print(text,file=f,end="\n\n")
                count+=1
    assert turns==summary["replayed"] and count==sum(summary["wdl"])
    print(count,turns,path,hashlib.sha256(path.read_bytes()).hexdigest())


if __name__=="__main__":
    export(Path(sys.argv[1]))
