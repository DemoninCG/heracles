"""Child-price cache for paired grading. Initialize engines only on misses."""
from contextlib import ExitStack
from pathlib import Path
import tempfile

from meters import HERE, digest, load, prob


def policy(kind):
    plan = load(HERE/"allocate.json")
    assert all(digest(HERE/k) == v for k, v in plan["pins"].items())
    return plan["batch"]["test"][kind]["policy"]


class Judges(ExitStack):
    def __init__(self, book, external, fresh=False, work=16384):
        super().__init__()
        from collect import ENGINES
        self.judges = [str(work)] + (["sf", "pat"] if external else [])
        self.engines, self.archive, self.cache, self.added = {}, {}, {}, {}
        for k in self.judges:
            filename = ("native" if k.isdigit() else k)+".json.gz"
            assert digest(HERE/filename) == book["pins"][filename]
            label = load(HERE/filename)
            if not k.isdigit():
                assert digest(ENGINES[k]) == label["pins"][k]
            self.archive[k] = label
            prices = label["prices"]
            self.cache[k] = {} if fresh else (prices[k] if k.isdigit() else prices)
            self.added[k] = {}

    def engine(self, k):
        if k not in self.engines:
            if k.isdigit():
                from games import players
                folder = self.enter_context(tempfile.TemporaryDirectory(dir="/tmp/opencode"))
                self.engines[k] = players(Path(folder))[0]
            else:
                import chess.engine
                from collect import ENGINES
                s = chess.engine.SimpleEngine.popen_uci(str(ENGINES[k]), timeout=300)
                self.engines[k] = self.enter_context(s)
                s.configure({"Threads": 1, "Hash": 8, **({"UCI_ShowWDL": True} if k == "sf" else {})})
        return self.engines[k]

    def value(self, k, key):
        if key not in self.cache[k]:
            if k.isdigit():
                from games import choose, start
                seat = self.engine(k)
                b = start([seat], key.split())
                end = b.outcome(claim_draw=True)
                if end:
                    v = .5 if end.winner is None else int(end.winner != b.turn)
                    t = [None, v, 0, 0, "rule"]
                else:
                    move, cp, depth, count = choose(seat, int(k))
                    assert b.parse_uci(move)
                    t = [cp, 1/(1+10**(cp/628)), depth, count, "logistic"]
            else:
                from collect import grade
                t = grade(self.engine(k), key, k, self.archive[k]["depth"])
            self.cache[k][key] = self.added[k][key] = t
        cp, u = self.cache[k][key][:2]
        return 100*u if cp is None or k.isdigit() else float(prob(-cp, 400))
