"""One-worker, fixed-size game screen of the frozen Q choice."""
import json
from pathlib import Path
import sys
import tempfile

from player import OUT, V34, compile_host, control, digest, guarded, load, restore, save
import policy

LO, HI, NODES = 24500, 24548, 98304


def run():
    guarded()
    from common import BOOK, book
    q = load(OUT/"policy.json")
    assert q == json.loads(json.dumps(policy.fit(OUT)))
    p = q["rules"]["full"]["rule"]
    assert p != list(policy.BASE)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        src = restore(Path(tmp))
        base, test = OUT/"base", OUT/"test"
        compile_host(src, base)
        assert digest(base) == control()["gate"]["uci"]
        policy.install(src, p)
        compile_host(src, test)
    sys.path.insert(0, str(V34))
    import games
    prior = load(V34/"evidence/Q2.json")
    assert digest(BOOK) == prior["book"] and games.match.SYZYGY.is_dir()
    assert digest(Path(games.match.__file__)) == prior["match"]
    pins = dict(rule=p, opponent=digest(base), candidate=digest(test), match=prior["match"],
                book=prior["book"], lines=[LO, HI], nodes=NODES, policy=digest(OUT/"policy.json"))
    lock, ledger = OUT/"pins.json", OUT/"pairs.jsonl"
    if not lock.exists():
        assert not ledger.exists()
        save(lock, pins)
    assert load(lock) == pins
    done = [json.loads(s) for s in ledger.read_text().splitlines()] if ledger.exists() else []
    assert [r[0] for r in done] == list(range(LO, LO+len(done))) and len(done) <= HI-LO
    print(pins, flush=True)
    with ledger.open("a", buffering=1) as f:
        for i, fen in enumerate(book(LO, HI), LO):
            if i < LO+len(done):
                continue
            task = i, fen, test, base, NODES
            row = games.pair(task)
            if i == LO:
                assert row == games.pair(task)
            print(json.dumps(row), file=f)
    result = games.analyze(ledger, ("Q", "H64", NODES, LO, HI))
    result.update(pins=pins, ledger=digest(ledger))
    save(OUT/"games.json", result)
    print(result)


if __name__ == "__main__":
    run()
