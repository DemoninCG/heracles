"""Incremental pawn key == full rescan, everywhere CORR reads it (builds with -DSB_CHECK_PKEY abort otherwise).

Runs gates.py's 200 searches and 20 full games (16,384 nodes, book lines
24110-24119 both colours, 300-ply cap) with each check build. A mismatch
kills the engine process, which raises here.

Use: python -B ../../../../recursive/caller/guard.py check_pkey.py V33_CHECK SWITCH_CHECK OUT.json
"""
import json
from pathlib import Path
import sys

import chess

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import UCI, book, digest, guarded  # noqa: E402
from gates import positions, sequence  # noqa: E402

ALL = ("SPC", "LMRDS", "ALPHARED1", "DRAW", "QSMC", "CORR", "CONTH", "SE", "R50", "HIND", "THREAT")


def games(exe, setup):
    plies = special = 0
    for fen in book(24110, 24120):
        for flip in (0, 1):
            pair = [UCI(exe), UCI(exe)]
            for e in pair:
                for c in setup:
                    e.send(c)
                e.send("ucinewgame")
                e.ready()
            b, moves = chess.Board(fen), []
            while not b.is_game_over(claim_draw=True) and len(moves) < 300:
                eng = pair[(b.turn == chess.WHITE) ^ flip]
                _, mv = eng.search(f"position fen {fen}"+(" moves "+" ".join(moves) if moves else ""), 16384)
                m = chess.Move.from_uci(mv)
                special += b.is_en_passant(m) or m.promotion is not None
                b.push(m)
                moves.append(mv)
            for e in pair:
                e.close()
            plies += len(moves)
    return plies, special


def main(v33_check, switch_check, dest):
    dest = Path(dest)
    assert not dest.exists()
    guard = guarded()
    out = {}
    for name, exe, setup in (("v33", v33_check, []),
                             ("switchboard", switch_check, [f"setoption name SW_{s} value 1" for s in ALL])):
        seq = sequence(exe, setup+["ucinewgame"], positions())
        plies, special = games(exe, setup)
        out[name] = dict(sha256=digest(exe), searches=len(seq[1]), game_plies=plies,
                         en_passant_or_promotion_moves=special)
        print(name, out[name], flush=True)
    out["passed"] = True     # reaching here means no engine aborted
    out["guard"] = guard
    dest.write_text(json.dumps(out, indent=1)+"\n")
    print("PAWN KEY CHECK PASSED", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
