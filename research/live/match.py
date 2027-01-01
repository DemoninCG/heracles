"""Frozen, paired host games with independent legality and stop auditing."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import subprocess
import time

import chess
import numpy as np

from positions import HERE, read, write
from live_build import EXE, NET
from results import ci

MATCH = HERE / "matches"
SCRATCH = HERE / "build/matches"


def input_model(name):
    if name.startswith("net:"):
        if not name[4:].isalnum():
            raise ValueError("Expected a full network name")
        return HERE.parent/"settled/build"/(name[4:]+".net")
    if name.startswith("bits:"):
        base=name[5:]
        if not base.isalnum():
            raise ValueError("Expected a classifier name")
        return HERE.parent/"threshold/models"/f"{base}.bits"
    if name.startswith(("branch:","promo:","qwrite:","every:")) or (name.startswith("q") and ":" in name):
        base=name.split(":")[1]
        if not base or not base.isalnum() or name.count(":")!=1:
            raise ValueError("Expected a board model name")
        return HERE.parent/"revisit/models"/f"{base}.bin"
    if not name.startswith("lut:"):
        return None
    base = name[4:]
    if not base or not base.isalnum():
        raise ValueError("Use an alphanumeric readout name")
    return HERE.parent / "readout/build" / f"{base}.lut"


@contextmanager
def player(exe, config):
    name, cap = config
    model = input_model(name)
    argument = model or name
    if model and model.suffix in (".bin",".bits"):
        argument=name.split(":")[0]+":"+str(model)
    proc = subprocess.Popen([exe, NET, str(cap), "play", argument], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True, bufsize=1)
    try:
        if proc.stdout.readline().strip() != "ready":
            raise RuntimeError(f"Unable to initialize {name}")

        def ask(command):
            proc.stdin.write(command + "\n")
            proc.stdin.flush()
            answer = proc.stdout.readline()
            if not answer:
                raise RuntimeError(f"Engine {name} died: {command}")
            return answer.strip()

        yield ask
    finally:
        try:
            proc.communicate("quit\n", timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()


def outcome(board, first, plies):
    result = board.outcome(claim_draw=True)
    if result:
        return [1 if result.winner is None else 2*int(result.winner == first), result.termination.name]
    if plies >= 400:
        return [1, "cap"]
    return None


def play(fen, players, challenger_white):
    b = chess.Board(fen)
    assert b.turn
    for agent in players:
        if agent("new") != "ready":
            raise RuntimeError("Reset failed")
    line, turns = [], []
    while not (result := outcome(b, challenger_white, len(line))):
        which = int(b.turn != challenger_white)
        answer = json.loads(players[which](fen + "\t" + " ".join(line)))
        b.push_uci(answer[0])
        line.append(answer[0])
        turns.append(answer)
    return [*result, turns]


def block(exe, configs, batch, folder):
    if not batch:
        return []
    rows = []
    with player(exe, configs[0]) as a, player(exe, configs[1]) as b:
        for r in batch:
            target = folder / f"{r['id']}.json"
            if target.is_file():
                result = json.loads(target.read_text())
            else:
                games = [play(r["fen"], (a, b), color) for color in (True, False)]
                result = dict(id=r["id"], games=games)
                tmp = target.with_suffix(".tmp")
                tmp.write_text(json.dumps(result, separators=(",", ":")), encoding="ascii")
                tmp.replace(target)
            rows.append(result)
    return rows


def verify(data, starts):
    header, *rows = data
    configurations = header["players"]
    assert len(rows) == header["n"]
    for ix, r in enumerate(rows):
        i = r["id"]
        assert i == starts[i]["id"] == ix + header["first"]
        games = r["games"]
        assert len(games) == 2
        for leg, (score, reason, turns) in enumerate(games):
            board = chess.Board(starts[i]["fen"])
            for ply, (m, s, d, nodes, calls, work) in enumerate(turns):
                name, budget = configurations[(ply+leg) % 2]
                assert outcome(board, leg == 0, ply) is None
                assert 0 < nodes <= budget and 0 <= calls <= work
                assert work == nodes or name == "R" and nodes < work <= 2*budget
                if name == "H":
                    assert calls == 0
                if nodes < budget:
                    assert abs(s) > 28872 or d == 63 or (nodes == 1 and board.legal_moves.count() == 1)
                board.push_uci(m)
            assert outcome(board, leg == 0, len(turns)) == [score, reason]
        if configurations[0] == configurations[1]:
            assert games[0][2] == games[1][2] and games[0][0] + games[1][0] == 2


def elo(score):
    if score <= 0:
        return -math.inf
    if score >= 1:
        return math.inf
    return 400 * math.log10(score/(1-score))


def report(data, starts):
    header, *rows = data
    pairs = [sum(g[0] for g in r["games"]) for r in rows]
    scores = [g[0] for r in rows for g in r["games"]]
    clusters = np.array([starts[r["id"]]["cluster"] for r in rows])
    print(header)
    print("WDL", *(scores.count(j) for j in (2,1,0)), "pair counts", [pairs.count(j) for j in range(5)])
    print("ends", dict(Counter(g[1] for r in rows for g in r["games"])))
    if len(set(clusters)) > 1:
        values = ci(np.array(pairs)/4, clusters)
        print("clusters", len(set(clusters)), "score and approximate interval",
              *(round(100*x, 3) for x in values), "Elo", *(round(elo(x), 2) for x in values))
    for k, name in enumerate(header["players"]):
        turns = [t for r in rows for j, g in enumerate(r["games"]) for t in g[2][(j+k)%2::2]]
        stats = np.asarray([t[2:] for t in turns])
        print(name, "turns", len(turns), "mean depth/nodes/calls/work", np.round(stats.mean(axis=0),2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name", help="Unique archive stem")
    p.add_argument("--run", action="store_true")
    p.add_argument("--exe", type=Path, default=EXE)
    p.add_argument("--set", default="smoke")
    p.add_argument("--first", default=0, type=int)
    p.add_argument("--n", type=int)
    p.add_argument("--a", default="H")
    p.add_argument("--b", default="H")
    p.add_argument("--cap", type=int, default=16384)
    p.add_argument("--other", type=int)
    p.add_argument("-j", type=int, default=3)
    args = p.parse_args()
    if Path(args.name).name != args.name:
        p.error("An archive name must be one path component")
    path = MATCH / (args.name+".games.gz")
    if args.run:
        if path.exists():
            p.error("Game file already exists")
        book = MATCH / (args.set+".jsonl.gz")
        starts = read(book)
        n = args.n or len(starts)-args.first
        if args.first < 0 or n < 1 or n+args.first > len(starts) or not 1 <= args.j <= 6:
            p.error("Invalid span or worker count")
        players = [[args.a, args.cap], [args.b, args.other or args.cap]]
        header = dict(book=book.name, players=players, n=n, first=args.first,
                       book_sha=hashlib.sha256(book.read_bytes()).hexdigest(),
                       exe_sha=hashlib.sha256(args.exe.read_bytes()).hexdigest())
        models = {name:hashlib.sha256(file.read_bytes()).hexdigest()
                  for name,_ in players if (file:=input_model(name))}
        if models:
            header["models"] = models
        folder = SCRATCH / args.name
        folder.mkdir(parents=True, exist_ok=True)
        key = folder / "spec.json"
        if key.exists():
            assert json.loads(key.read_text()) == header
        else:
            key.write_text(json.dumps(header))
        t = time.monotonic()
        panel = starts[args.first:args.first+n]
        with ThreadPoolExecutor(args.j) as pool:
            jobs = [pool.submit(block, args.exe.resolve(), players, panel[k::args.j], folder)
                    for k in range(args.j)]
            rows = sorted((r for job in jobs for r in job.result()), key=lambda r: r["id"])
        data = [header, *rows]
        print("Wall time", round(time.monotonic()-t, 2), "seconds", flush=True)
        verify(data, starts)
        write(path, data)
    else:
        data = read(path)
        book = MATCH / data[0]["book"]
        assert hashlib.sha256(book.read_bytes()).hexdigest() == data[0]["book_sha"]
        starts = read(book)
        verify(data, starts)
    report(data, starts)


if __name__ == "__main__":
    main()
