#!/usr/bin/env python3
"""Fixed-sample games from frozen ten-ply starts. One worker owns both engines."""
import argparse
from collections import Counter
import json
import math
import multiprocessing as mp
from pathlib import Path
import random
import statistics
import subprocess
import time

import chess
from measure import OUT, HeraclesMacWorker, deck
from build import digest
from mac_driver import ROM_DEFAULT, MAXPLUS_DEFAULT

PERIOD = 432000
WORKERS = []


def limits(rem, done):
    usable = rem - min(rem >> 4, 120)
    soft = usable // (40 - done % 40 + 2)
    hard = min(soft * 2, 3 * usable // 5)
    # 64-count hard polls can overshoot; never send an unlimited clock.
    hard = min(max(hard, soft, 12), max(1, rem - 120))
    return min(max(12, soft), hard), hard


def debit(rem, done, used, period):
    rem -= used
    if rem <= 0:
        return 0
    return rem + (period if (done + 1) % 40 == 0 else 0)


class Mac:
    def __init__(self, name):
        self.name = name

    def start(self, prefix):
        # LOAD alone can shift the idle-to-dispatch tick after a long
        # previous game. Start each leg from a newly booted JIT as well.
        self.mac = HeraclesMacWorker(str(OUT / self.name / "mac.dsk"))
        assert self.mac.tt_bytes == (2048 if self.name == "S" else 1536) * 1024
        self.mac.reset_snapshot()
        self.mac.new_game()
        for uci in prefix:
            self.mac.play_move(uci)

    def clock(self):
        # Mac low-memory Ticks. Includes dispatch, early returns and delivery
        # through the mailbox idle transition on unmodified 3.2 as well.
        return int.from_bytes(self.mac._peek_bytes(0x16A, 4), "big")

    def search(self, rem, done, moves):
        soft, hard = limits(rem, done)
        before = self.clock()
        result = self.mac.search(soft, hard, max_nodes=0)
        total = (self.clock() - before) & 0xffffffff
        if total < result["ticks"] or not result["nodes"]:
            raise RuntimeError(("clock or book", total, result))
        del result["wall_s"], result["move_raw"]
        return dict(result, soft=soft, hard=hard, debit=total, rem=rem)

    def play(self, uci):
        self.mac.play_move(uci)

    def finish(self):
        self.mac.close()


class Host:
    def __init__(self, name, nodes):
        self.path, self.nodes = OUT / name / "uci", nodes

    def start(self, prefix):
        self.proc = subprocess.Popen([self.path], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, bufsize=1)
        self.proc.stdin.write("ucinewgame\n")

    def search(self, rem, done, moves):
        self.proc.stdin.write(f"position startpos moves {' '.join(moves)}\ngo nodes {self.nodes}\n")
        self.proc.stdin.flush()
        for line in self.proc.stdout:
            if line.startswith("bestmove "):
                return dict(move=line.split()[1], debit=0)
        raise RuntimeError("missing bestmove")

    def play(self, uci):
        pass

    def finish(self):
        self.proc.communicate("quit\n", timeout=3)


def game(prefix, white, period):
    board = chess.Board()
    moves = prefix.copy()
    for m in moves:
        board.push_uci(m)
    for w in WORKERS:
        w.start(moves)
    clocks = [period, period]
    log = []
    try:
        while True:
            out = board.outcome(claim_draw=True)
            if out:
                score = 0.5 if out.winner is None else int(out.winner == (white == 0))
                end = out.termination.name
                break
            if len(log) == 400:
                score, end = 0.5, "CAP"
                break
            player = white if board.turn else 1 - white
            done = len(moves) // 2
            choice = WORKERS[player].search(clocks[player], done, moves)
            log.append(choice)
            clocks[player] = debit(clocks[player], done, choice["debit"], period)
            if not clocks[player]:
                score, end = player, "FLAG"
                break
            try:
                board.push_uci(choice["move"])
                if not board.peek():
                    raise ValueError("null")
            except ValueError:
                score, end = player, "ILLEGAL"
                break
            moves.append(choice["move"])
            for w in WORKERS:
                w.play(moves[-1])
    finally:
        for w in WORKERS:
            w.finish()
    return dict(white=white, score=score, end=end, turns=log)


def pair(task):
    idx, row, white, args = task
    if not WORKERS:
        for name, nodes in zip(args.engines, args.nodes or [0, 0]):
            WORKERS.append(Host(name, nodes) if nodes else Mac(name))
    prefix = row["moves"][:10]
    games = [game(prefix, c, args.period) for c in [white, 1 - white]]
    if args.engines[0] == args.engines[1] and not args.nodes:
        if games[0]["turns"] != games[1]["turns"]:
            (OUT / "pairs" / args.run / f"failed-{idx}.json").write_text(json.dumps(games))
            raise AssertionError(("asymmetric", idx))
    return dict(idx=idx, cluster=row["cluster"], prefix=prefix, games=games,
                y=sum(g["score"] for g in games) / 2)


def summary(rows):
    xs = [r["y"] for r in rows]
    games = [g for r in rows for g in r["games"]]
    turns = [t for g in games for t in g["turns"]]
    margin = 100 * (statistics.mean(xs) - .5)
    se = 100 * statistics.stdev(xs) / math.sqrt(len(xs)) if len(xs) > 1 else None
    print(len(xs), "pairs", [xs.count(i / 4) for i in range(5)],
          "margin pp", round(margin, 3), "SE", se, Counter(g["end"] for g in games),
          "plies", len(turns), flush=True)
    if turns and "ticks" in turns[0]:
        print("guest ticks", sum(t["debit"] for t in turns),
              "min before credit", min(t["rem"] - t["debit"] for t in turns),
              "max over hard", max(t["ticks"] - t["hard"] for t in turns),
              "max outside search", max(t["debit"] - t["ticks"] for t in turns))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run")
    ap.add_argument("deck")
    ap.add_argument("engines", nargs=2)
    ap.add_argument("--nodes", type=int, nargs=2, help="host instead of Mac")
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--period", type=int, default=PERIOD)
    args = ap.parse_args()
    assert limits(PERIOD, 0) == (10282, 20564)
    assert [limits(PERIOD, d)[0] for d in range(37, 41)] == [86376, 107970, 143960, 10282]
    assert debit(10, 39, 10, PERIOD) == 0 and debit(10, 39, 9, PERIOD) == PERIOD + 1
    assert not args.nodes or all(n > 0 and n % 64 == 0 for n in args.nodes)
    src = OUT / "decks" / (args.deck + ".jsonl")
    assert digest(src) == json.loads((src.parent / "manifest.json").read_text())["decks"][args.deck]
    rng = random.Random(321217)
    tasks = [(i, row, rng.randrange(2), args) for i, row in enumerate(deck(args.deck))]
    rng.shuffle(tasks)
    out = OUT / "pairs" / args.run
    out.mkdir(parents=True, exist_ok=False)
    files = [src, Path(__file__), Path(__file__).with_name("measure.py")]
    files += [OUT / name / ("uci" if args.nodes else "mac.dsk") for name in args.engines]
    if not args.nodes:
        files += [Path(ROM_DEFAULT), Path(MAXPLUS_DEFAULT), Path(__file__).parents[1] / "match/mac_driver.py"]
    manifest = dict(args=vars(args), chess=chess.__version__, seed=321217,
                    files={str(f): digest(f) for f in files})
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    t = time.monotonic()
    rows = []
    with mp.Pool(args.workers) as pool:
        for row in pool.imap_unordered(pair, tasks):
            (out / f"{row['idx']:04d}.json").write_text(json.dumps(row))
            rows.append(row)
    assert sorted(r["idx"] for r in rows) == list(range(len(tasks)))
    print(args.run, "elapsed", round(time.monotonic() - t, 1), "s")
    summary(rows)


if __name__ == "__main__":
    main()
