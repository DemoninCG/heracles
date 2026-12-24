"""One guarded P9 run. Make predictions before seeing any stock prices."""
import sys
import time

import factor
import price_callers as price
from weave import DIAGONAL, OUT, PLAYER, WIDE, digest, fixed, folder, load


def stage(name, operation):
    path = OUT/(name+"-time.json")
    start = time.monotonic()
    operation()
    if not path.exists():
        fixed(path, dict(wall=time.monotonic()-start, protocol=digest(OUT/"protocol.json")))
    print(name, load(path), flush=True)


def run():
    stage("observer", factor.run)
    keys = [*DIAGONAL, *factor.lock()["tests"]]
    assert set(keys) == set(load(OUT/"held-out.json"))
    for key in keys:
        stage("panel-"+key, lambda: price.screen(PLAYER, key))
    decision = price.select()
    print(decision["regret"], decision["advance"], flush=True)
    for p in (PLAYER, WIDE):
        for key in decision["advance"]:
            if p == WIDE and not load(folder(PLAYER, key)/"decision.json")["passed"]:
                continue
            stage(p+"-"+key, lambda: price.qualify(p, key))


if __name__ == "__main__":
    assert not sys.argv[1:]
    run()
