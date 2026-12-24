"""Reconstruct 40/2 play from the two recorded streams, without the emulator."""
from collections import Counter

import chess


def review(rows):
    totals = [Counter(), Counter()]
    period = 2*60*60*60
    for row in rows:
        for g in row["games"]:
            b = chess.Board(row["fen"])
            assert b.turn == chess.WHITE and b.fullmove_number == 9
            balance = [period, period]
            counts = [0, 0]
            plies = 0
            turns = g["turns"]
            for j, (who, rem, done, move, depth, nodes, ticks, debit, value, stopped) in enumerate(turns):
                assert who == int(b.turn != g["a_white"]) and done == 8+j//2
                assert j < 400 and rem == balance[who] > 0 and nodes > 0 and 0 <= ticks <= debit
                assert -32768 <= value <= 32767 and stopped in (0, 1)
                # Independently reconstruct the 40/2 hard limit. Completed
                # iterations can also land on a 64-count polling boundary.
                usable = rem - min(120, rem//16)
                soft = usable // (42 - done % 40)
                hard = min(max(1, rem-120), max(12, min(2*soft, 3*usable//5)))
                assert not stopped or (nodes % 64 == 0 and ticks >= hard)
                assert nodes != 1 or (depth == 1 and not stopped)
                assert b.outcome(claim_draw=True) is None
                counts[who] += nodes
                totals[who].update(turns=1, nodes=nodes, depth=depth, ticks=ticks, debit=debit,
                                   hard=stopped, forced=int(nodes == 1))
                balance[who] -= debit
                if balance[who] <= 0:
                    end, score = "FLAG", float(who)
                    break
                if not (done+1) % 40:
                    balance[who] += period
                    totals[who].update(refills=1)
                m = chess.Move.from_uci(move)
                if m not in b.legal_moves:
                    end, score = "ILLEGAL", float(who)
                    break
                b.push(m)
                plies += 1
            else:
                outcome = b.outcome(claim_draw=True)
                if outcome is None:
                    assert plies == 400
                    end, score = "CAP", .5
                else:
                    end = outcome.termination.name
                    score = .5 if outcome.winner is None else float(outcome.winner == g["a_white"])
            assert len(turns) == plies + int(end in ("FLAG", "ILLEGAL"))
            assert (end, score, plies) == (g["end"], g["a_score"], g["plies"])
            assert counts == [g["a_nodes"], g["b_nodes"]]
    return totals
