"""Check the producer contract for roots that bypass the recursive search."""
import chess


def forced(suite):
    seen = {}
    i = 0
    for line in suite["lines"]:
        if line.startswith("+"):
            board.push_uci(line[1:])
            continue
        if not line.startswith("?"):
            board = chess.Board(line.removeprefix("!"))
            if line.startswith("!"):
                continue
        answer = suite["host"][i].split()
        if int(answer[-1])<=1:
            assert board.is_valid() and len(answer)==4 and answer[-2:]==["1","1"]
            assert [m.uci() for m in board.legal_moves]==answer[:1]
            seen[i] = (board.fen()," ".join(answer))
        i += 1
    assert i==len(suite["host"])
    return seen


def check(suites):
    result = {k:forced(s) for k,s in suites.items()}
    assert result==dict(ordinary={},late={79:("5k2/8/4N1Q1/8/7P/6K1/5P2/q7 b - - 6 68",
                                           "f8e7 -423 1 1")},transfer={})
    return result


if __name__=="__main__":
    from owner import fixtures
    print(check(fixtures()))
