"""T1: deterministic mini-batch SPSA with a shared perturbation and opening deck."""
from functools import lru_cache
import json
import multiprocessing as mp
import os
from pathlib import Path
import tempfile

import numpy as np

from lab import BOOK, OUT, book, digest, guarded, heads, write_head
from games import analyze
from common import check
from search import settings
import factorial

DIR = OUT/"T1"
ENGINE = OUT/"switch/uci"
NODES = 98304
SEED = 20261222
BATCHES = 24
ARMS = ("A", "B", "J")
# initial value, one normalized unit, low, high. Gain is percent of X01;
# tempo is the cp subtracted AFTER scaling; corr_gain is in sixteenths.
SPACE = {
    "gain": (90, 6, 72, 104),
    "tempo": (8, 6, -8, 24),
    "rfp_mul": (75, 12, 40, 110),
    "rfp_imp": (20, 12, 0, 56),
    "razor_base": (150, 40, 30, 270),
    "nmp_base": (3, 1, 2, 5),
    "fut_mul": (110, 20, 50, 170),
    "lazy_base": (450, 72, 240, 660),
    "q_lazy": (450, 72, 240, 660),
    "corr_gain": (16, 5, 4, 30),
}
INITIAL, UNIT, LOW, HIGH = np.array(list(SPACE.values()), float).T
ACTIVE = {"A": np.arange(len(SPACE)) < 2, "B": np.arange(len(SPACE)) >= 2,
          "J": np.ones(len(SPACE), bool)}


@lru_cache
def original():
    return heads()["X"]


def head(gain, tempo):
    h = original().copy()
    h[3:] = np.rint(h[3:]*(gain/100))
    h[3:, 0] -= 16*tempo
    return h


def checksum(h):
    # Independently reproduce head_checksum's actual, quantized QA128
    # stream. C traverses logical neurons first, then all 128 bins.
    lut = check(h)
    words = np.r_[h[:, 0], lut.ravel()].astype("<u2").astype("<u4")
    powers = np.full(len(words), 31, dtype="<u4")
    powers[0] = 1
    factors = np.cumprod(powers, dtype="<u4")[::-1]
    return f"{int(words @ factors):08x}"


def values(x):
    return dict(zip(SPACE, np.rint(np.clip(x, LOW, HIGH)).astype(int).tolist()))


def prepare(config, folder, files, sums):
    spec = settings({"parent": 0x24, "nodes": NODES}, [-1]*6)
    gain, tempo = config["gain"], config["tempo"]
    name = f"K{gain}T{tempo}"
    if name not in files:
        h = head(gain, tempo)
        path = folder/(name+".txt")
        write_head(h, path)
        files[name] = str(path)
        sums[name] = checksum(h)
    spec["head"] = name
    spec["tp"].update({k: v for k, v in config.items() if k not in ("gain", "tempo")})
    return spec


def init(root):
    global seats, folder, files, sums
    files, sums = {}, {}
    folder = Path(root)/str(os.getpid())
    folder.mkdir()
    seats = [factorial.Seat(ENGINE, files, sums) for _ in range(2)]


def pair(task):
    line, fen, plus, minus = task
    p, m = [prepare(cfg, folder, files, sums) for cfg in (plus, minus)]
    legs = []
    for reverse, configs in enumerate(((p, m), (m, p))):
        for e, cfg in zip(seats, configs):
            e.prepare(cfg)
        score, plies, why = factorial.play(*seats, fen, NODES, NODES)
        legs.append([1-score if reverse else score, plies, why])
    return [line, *legs]


def directions():
    plan = {"factors": list(SPACE), "seed": SEED, "lines": [9000, 9000+BATCHES*16]}
    x = np.array(list(factorial.rows(plan).values())).reshape(BATCHES, 16, -1)
    assert all(np.array_equal(z.T @ z, 16*np.eye(len(SPACE))) for z in x)
    return x


def pin(path, data):
    encoded = json.dumps(data, indent=2)+"\n"
    if not path.exists():
        path.write_text(encoded)
    assert path.read_text() == encoded, path


def fit(pool):
    theta = {arm: INITIAL.copy() for arm in ARMS}
    tail = {arm: [] for arm in ARMS}
    path = DIR/"training.jsonl"
    saved = [json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []
    assert len(saved) <= BATCHES
    monitor = os.getppid()
    for k, z in enumerate(directions()):
        lo = 9000+16*k
        fens = book(lo, lo+16)
        c, a = (1+k/4)**-.101, .075*(1+k/4)**-.602
        tasks = []
        for arm in ARMS:
            d = c*z*UNIT*ACTIVE[arm]
            tasks.extend((lo+i, fen, values(theta[arm]+d[i]), values(theta[arm]-d[i]))
                         for i, fen in enumerate(fens))
        if k < len(saved):
            results = saved[k]["games"]
        else:
            if k == 0:
                r, s = pool.map(pair, [tasks[0]]*2)
                assert r == s
            results = pool.map(pair, tasks, chunksize=1)
        assert len(results) == 48 and os.getppid() == monitor
        assert [r[0] for r in results] == [t[0] for t in tasks]
        for i, arm in enumerate(ARMS):
            y = np.array([2*(w[0]+b[0])-2 for _, w, b in results[16*i:16*(i+1)]])
            change = a/c*(y @ z)*UNIT*ACTIVE[arm]
            theta[arm] = np.clip(theta[arm]+change, LOW, HIGH)
            if k >= BATCHES//2:
                tail[arm].append(theta[arm])
        row = dict(k=k, games=results, settings=[[t[2], t[3]] for t in tasks],
                   theta={arm: t.tolist() for arm, t in theta.items()})
        if k < len(saved):
            assert saved[k] == row
        else:
            with path.open("a") as ledger:
                print(json.dumps(row, separators=(",", ":")), file=ledger)
            print("T1 batch", k+1, "/", BATCHES, flush=True)
    final = {arm: values(np.mean(tail[arm], axis=0)) for arm in ARMS}
    final["U"] = values(INITIAL)
    pin(DIR/"frozen.json", final)
    return final


def test(pool, configs, test, ref, lo, hi):
    if configs[test] == configs[ref]:
        return dict(test=test, base=ref, pairs=0, elo=0, ci95=[0, 0], score=.5, identical=True)
    path = DIR/f"{test}-{ref}.jsonl"
    rows = path.read_text().splitlines() if path.exists() else []
    assert [json.loads(s)[0] for s in rows] == list(range(lo, lo+len(rows)))
    start = lo+len(rows)
    todo = [(i, fen, configs[test], configs[ref]) for i, fen in enumerate(book(start, hi), start)]
    with path.open("a", buffering=1) as ledger:
        for row in pool.imap(pair, todo):
            print(json.dumps(row), file=ledger)
    result = analyze(path, (test, ref, NODES, lo, hi))
    result.update(ledger=digest(path))
    print("T1", result, flush=True)
    return result


def run():
    guarded()
    DIR.mkdir(exist_ok=True)
    gate = json.loads((OUT/"switch/gate.json").read_text())
    assert checksum(head(90, 8)) == gate["sums"]["K90T8"]
    assert gate["uci"] == digest(ENGINE) and gate["checks"][1]["identical"]
    assert digest(BOOK) == json.loads((OUT/"gate.json").read_text())["book"]
    plan = dict(seed=SEED, nodes=NODES, space=SPACE, batches=BATCHES,
                engine=digest(ENGINE), book=digest(BOOK), driver=digest(Path(__file__)))
    pin(DIR/"plan.json", plan)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp, mp.Pool(12, init, (tmp,)) as pool:
        configs = fit(pool)
        results = {k: test(pool, configs, k, "U", 9400, 9656) for k in ARMS}
        best = max(("A", "B"), key=lambda k: results[k]["score"])
        results["direct"] = test(pool, configs, "J", best, 9700, 10084)
    choice = "J" if results["direct"]["ci95"][0] > 0 else best
    result = dict(plan=plan, frozen=configs, results=results, choice=choice,
                  eligible=results[choice]["score"] > .5, training=digest(DIR/"training.jsonl"))
    pin(DIR/"result.json", result)
    print("T1 choice", choice, configs[choice], result["eligible"], flush=True)


if __name__ == "__main__":
    run()
