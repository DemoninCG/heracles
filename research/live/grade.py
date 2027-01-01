"""Symmetric UCI regrading of a frozen set of child boards, with warm history."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import chess
import chess.engine

from positions import HERE, read, write

sys.path.append(str(HERE.parent / "continuations"))
from panel import ENGINES, OUT, LOCAL


def key(moves):
    return hashlib.sha256(" ".join(moves).encode("ascii")).hexdigest()


def plays(row):
    return sorted(set(v[0] for k, v in row.items() if k not in
                      ("id", "done", "stops", "meta", "audit") and v[0]))


def board_after(line):
    b = chess.Board()
    for m in line:
        b.push_uci(m)
    return b


@contextmanager
def engine(name):
    url, _, sha = ENGINES[name]
    folder = LOCAL / "bin/stockfish" if name == "S" else OUT
    path = Path(os.getenv("PANEL_" + name, folder / Path(url).name))
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError("unexpected binary " + str(path))
    with chess.engine.SimpleEngine.popen_uci(str(path.resolve()), timeout=30) as e:
        opts = {"Threads": 1, "Hash": 16}
        if name == "S":
            opts["UCI_ShowWDL"] = True
        e.configure({k: v for k, v in opts.items() if k in e.options})
        yield e


def evaluate(e, name, line, nodes, depth):
    b = board_after(line)
    mover = not b.turn
    outcome = b.outcome()
    if outcome:
        y = 1000 if outcome.winner is None else 2000 * int(outcome.winner == mover)
        return [(y-1000)*30, 0, 0, None, y if name == "S" else None]
    target = chess.engine.Limit(nodes=nodes) if name == "S" else chess.engine.Limit(depth=depth)
    exact = None
    with e.analysis(b, target, game=object()) as stream:
        for update in stream:
            if ("score" in update and "nodes" in update and "pv" in update and
                    not update.get("upperbound") and not update.get("lowerbound")):
                exact = update
    if not exact:
        raise RuntimeError("No completed PV at " + b.fen())
    cp = exact["score"].pov(mover).score(mate_score=30000)
    y = None
    if name == "S":
        wdl = exact["wdl"].pov(mover)
        y = 2*wdl.wins + wdl.draws
    return [cp, exact["depth"], exact["nodes"], exact["pv"][0].uci(), y]


def grade_one(name, jobs, nodes, depth, folder):
    # Each job is a history, not just a board: retain draw rights and order.
    cache = folder / f"grades-{name}-{nodes if name=='S' else depth}.jsonl"
    cache.parent.mkdir(parents=True, exist_ok=True)
    records = dict(map(json.loads, cache.read_text().splitlines())) if cache.exists() else {}
    start = time.monotonic()
    left = [(k, line) for k, line in jobs.items() if k not in records]
    print(name, len(left), "ungraded of", len(jobs), flush=True)
    with cache.open("a", encoding="ascii") as stream:
        offset, failed = 0, set()
        while offset < len(left):
            with engine(name) as e:
                while offset < len(left):
                    k, line = left[offset]
                    try:
                        value = evaluate(e, name, line, nodes, depth)
                    except (RuntimeError, chess.engine.EngineError, TimeoutError) as exc:
                        if k in failed:
                            raise
                        failed.add(k)
                        print(name, "retry", k, exc, flush=True)
                        break
                    records[k] = value
                    print(json.dumps([k, value]), file=stream, flush=True)
                    offset += 1
    print(name, "elapsed", round(time.monotonic()-start, 1), "retries", len(failed), flush=True)
    return records


def grade(jobs, engines="SRVP", nodes=200000, depth=14, workers=4, folder=HERE/"build"):
    with ThreadPoolExecutor(workers) as pool:
        futures = {n: pool.submit(grade_one, n, jobs, nodes, depth, folder) for n in engines}
        tables = {n: f.result() for n, f in futures.items()}
    return {k: {n: t[k] for n, t in tables.items()} for k in jobs}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("split", choices=("pilot", "dev", "test"))
    ap.add_argument("source", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--nodes", type=int, default=200000)
    ap.add_argument("--depth", type=int, default=14)
    ap.add_argument("--cache", type=Path, default=HERE/"build")
    ap.add_argument("--reuse", nargs="*", type=Path, default=[])
    ap.add_argument("-j", type=int, default=4)
    args = ap.parse_args()
    target = args.out or args.source.with_name(args.source.name.replace(".jsonl.gz", "-grades.jsonl.gz"))
    if target.exists():
        ap.error("Choose a new target")
    cases = {r["id"]: r for r in read(HERE / (args.split+".jsonl.gz"))}
    queries = {}
    jobs = {}
    for r in read(args.source):
        i = r["id"]
        assert i not in queries
        queries[i] = {}
        for move in plays(r):
            line = cases[i]["past"] + [move]
            k = key(line)
            jobs[k] = line
            queries[i][move] = k
    values = {}
    if args.reuse and (args.nodes != 200000 or args.depth != 14):
        ap.error("Only reuse the development protocol at the same settings")
    for path in args.reuse:
        if not path.name.startswith(args.split + "-"):
            ap.error("Grade archive must be from the same split")
        for row in read(path):
            for move, result in row["scores"].items():
                k = key(cases[row["id"]]["past"] + [move])
                assert values.get(k, result) == result
                values[k] = result
    remaining = {k: line for k, line in jobs.items() if k not in values}
    values.update(grade(remaining, nodes=args.nodes, depth=args.depth, workers=args.j, folder=args.cache))
    write(target, [dict(id=i, scores={m: values[k] for m, k in moves.items()})
                   for i, moves in queries.items()])


if __name__ == "__main__":
    main()
