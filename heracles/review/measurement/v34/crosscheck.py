"""Replay complete games through the fixed and runtime harnesses side by side."""
from contextlib import ExitStack, closing
import hashlib
import json
from pathlib import Path
import tempfile

from lab import OUT, book, digest, guarded
from games import match
from search import FACTORS, settings
import factorial


class Paired:
    def __init__(self, stack, name, switches, files, sums):
        self.name = name
        self.config = settings(dict(parent=0x24 if name == "full" else 4, nodes=98304),
                               [1 if k in switches else -1 for k in FACTORS])
        self.fixed = stack.enter_context(closing(match.Engine(OUT/name/"uci")))
        self.live = stack.enter_context(closing(factorial.Seat(OUT/"switch/uci", files, sums)))
        self.moves = []

    def newgame(self):
        self.fixed.newgame()
        self.live.prepare(self.config)

    def go(self, fen, moves, n):
        a, b = self.fixed.go(fen, moves, n), self.live.go(fen, moves, n)
        assert a == b, (self.name, fen, moves, a, b)
        self.moves.append(a)
        return a


def check(line, a, b, expected=None):
    with ExitStack() as stack:
        root = stack.enter_context(tempfile.TemporaryDirectory(dir="/tmp/opencode"))
        files, sums = factorial.prepare_heads(OUT/"switch/uci", Path(root))
        white, black = [Paired(stack, name, keys, files, sums) for name, keys in (a, b)]
        fen, = book(line, line+1)
        result = match.play(white, black, fen, 98304)
        if expected:
            assert list(result) == expected
        trace = json.dumps([white.moves, black.moves]).encode()
        assert len(white.moves)+len(black.moves) == result[1]
        rec = dict(line=line, players=[a, b], result=result, trace=hashlib.sha256(trace).hexdigest())
        print(rec, flush=True)
        return rec


def run():
    guarded()
    ledger = OUT/"C1/pairs.jsonl"
    assert digest(ledger) == json.loads((OUT/"C1/result.json").read_text())["ledger"]
    rows = [json.loads(s) for s in ledger.read_text().splitlines()]
    first = rows[0]
    capped = next(r for r in rows if r[1][2] == "cap")
    base = ("base", [])
    games = [check(r[0], ("full", []), base, r[1]) for r in (first, capped)]
    both = ("solo-CONTH+SE", ["CONTH", "SE"])
    for a, b in ((both, base), (base, both)):
        games.append(check(18000, a, b))
    names = {p[0] for r in games for p in r["players"]}
    pins = {k: digest(OUT/k/"uci") for k in sorted(names | {"switch"})}
    (OUT/"crosscheck.json").write_text(json.dumps(dict(engines=pins, games=games), indent=2)+"\n")


if __name__ == "__main__":
    run()
