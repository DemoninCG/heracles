"""Pondering in real games, with the guesses and thinking times of people.

    python -B research/search37/pondermatch.py natural       # how often does C3 guess its own reply?
    python -B research/search37/pondermatch.py run P1 -j 7   # 3.6's system against no pondering
    python -B research/search37/pondermatch.py run P2 -j 7   # banked time against 3.6's system
    python -B research/search37/pondermatch.py show P1

Both sides are the same player with the same clock: one budget T of counts a move on
average. The opponent's thinking time that a ponderer can use is drawn from guess.py's
clock readings, separately for right and wrong guesses, and right guesses are thinned
to the rate found against people. A thinned guess is not searched at all.

  none  no pondering
  old   3.6: search the expected position for that long, then an ordinary search with T
  bank  after a right guess go on from that search, and let the time already pondered
        count: own time moves to the moves whose guess was wrong, same clock per 40 moves
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import queue
import sys
import threading
import time

import chess
import numpy as np

import factorial
from match import DATA, HERE, Engine, defaults, describe, read

RATE = 0.59                     # guess.py: right guesses against players of 2600 or more
FLOOR, MOST = 0.08, 3.0         # least and most own time on a move, in units of T
RUNS = {"P1": dict(a="old", b="none", cap=163840, book="dev", first=2048, n=1024),
        "P2": dict(a="bank", b="old", cap=65536, book="dev", first=3072, n=2048)}


def people():
    """Thinking times in units of the mean, for right and for wrong guesses."""
    rows = [x for s in (HERE / "quality/guess-C2.txt").read_text().splitlines() for x in json.loads(s)[1] if x[9] is not None]
    t = np.maximum(0, np.array([x[9] for x in rows], float))
    t /= t.mean()
    hit = np.array([x[2] == x[3] for x in rows])
    return t[hit], t[~hit]


RIGHT, WRONG = people()
# the share of right guesses is set to RATE, so rescale the times to a mean of one again
SCALE = 1/(RATE*RIGHT.mean()+(1-RATE)*WRONG.mean())
RIGHT, WRONG = RIGHT*SCALE, WRONG*SCALE


def levels():
    """Search per move, own and pondered together, that a mean own time can keep up."""
    have = np.r_[np.repeat(RIGHT, 100), np.zeros(round(100*len(RIGHT)*(1-RATE)/RATE))]
    grid = np.linspace(.02, 4, 200)
    out = []
    for budget in grid:
        lo, hi = 0.0, 60.0
        for _ in range(40):
            mid = (lo+hi)/2
            lo, hi = (mid, hi) if np.clip(mid-have, FLOOR, MOST).mean() < budget else (lo, mid)
        out.append(lo)
    return grid, np.array(out)


GRID, LEVEL = levels()


def counts(x, cap):
    return max(64, round(x*cap/64)*64)


class Player:
    def __init__(self, system, cap, keep):
        self.system, self.cap, self.keep = system, cap, keep
        exe = factorial.program("ponder-p17g2")
        self.e = Engine(cap, exe)
        self.e.settle(factorial.C3, defaults(exe))

    def new(self, rng, done):
        self.e.ask("new")
        self.rng, self.guess, self.done, self.left = rng, None, done, float(40-done % 40)
        self.log = Counter()

    def limit(self, x):
        assert self.e.ask(f"limit {counts(x, self.cap)}") == "ok"

    def move(self, fen, line):
        have = 0.0
        if self.system != "none" and self.guess:
            natural = self.guess == line[-1]
            self.log["guesses"] += 1
            self.log["natural"] += natural
            if not natural or self.rng.random() < self.keep:
                x = float(self.rng.choice(RIGHT if natural else WRONG))
                self.limit(x)
                self.e.ask(fen+"\t"+" ".join([*line[:-1], self.guess]))
                self.log["right"] += natural
                self.log["pondered"] += x
                have = x if natural else 0.0
        own = 1.0
        if self.system == "bank":
            togo = 40-self.done % 40
            own = float(np.clip(np.interp(self.left/togo, GRID, LEVEL)-have, FLOOR, MOST))
            own = min(own, self.left-FLOOR*(togo-1))
            if have:
                assert self.e.ask("resume") == "ok"
        self.limit(own)
        a = json.loads(self.e.ask(fen+("\t"+" ".join(line) if line else "")))
        self.left -= own
        self.done += 1
        if self.done % 40 == 0:
            self.left += 40
        self.log["moves"] += 1
        self.log["own"] += own
        self.guess = None if a[5] == "-" else a[5]
        return a[0]


def game(fen, first, second, seed):
    board, line = chess.Board(fen), []
    for k, p in enumerate((first, second)):
        p.new(np.random.default_rng([*seed, k]), board.fullmove_number-1)
    while True:
        end = board.outcome(claim_draw=True)
        if end:
            won = end.winner is not None and end.winner == chess.Board(fen).turn
            return 1 if end.winner is None else 2*won, end.termination.name, len(line)
        if len(line) >= 400:
            return 1, "cap", len(line)
        m = (first, second)[len(line) % 2].move(fen, line)
        board.push_uci(m)
        line.append(m)


def natural(workers, n=48, cap=65536):
    """Self-play guesses with nothing thinned."""
    starts = read(HERE / "dev.jsonl.gz")[3072:3072+n]

    def one(s):
        a, b = Player("old", cap, 1.0), Player("none", cap, 1.0)
        game(s["fen"], a, b, (1, s["id"]))
        a.e.close()
        b.e.close()
        return a.log
    with ThreadPoolExecutor(workers) as pool:
        log = sum(pool.map(one, starts), Counter())
    print(dict(log))
    print("right in self-play:", round(log["natural"]/log["guesses"], 3), "+-", round(.5/log["guesses"]**.5, 3))


def run(name, workers, keep):
    d = RUNS[name]
    DATA.mkdir(exist_ok=True)
    part, out = DATA / f"{name}.part", DATA / f"{name}.jsonl.gz"
    assert not out.exists(), "already played"
    done = {json.loads(s)["id"] for s in part.read_text().splitlines()} if part.exists() else set()
    starts = [s for s in read(HERE / f"{d['book']}.jsonl.gz")[d["first"]:d["first"]+d["n"]] if s["id"] not in done]
    jobs, lock, t, count = queue.Queue(), threading.Lock(), time.monotonic(), [0]
    for s in starts:
        jobs.put(s)
    print(f"{name}: {len(starts)} pairs to play, {len(done)} done, right guesses kept with {keep:.3f}", flush=True)

    def work():
        a, b = Player(d["a"], d["cap"], keep), Player(d["b"], d["cap"], keep)
        try:
            while True:
                try:
                    s = jobs.get_nowait()
                except queue.Empty:
                    return
                g = game(s["fen"], a, b, (s["id"], 0))
                logs = [a.log, b.log]
                h = game(s["fen"], b, a, (s["id"], 1))
                logs = [dict(x+y) for x, y in zip(logs, (a.log, b.log))]
                row = dict(id=s["id"], cluster=s["cluster"], score=[g[0], 2-h[0]], end=[g[1], h[1]], plies=[g[2], h[2]], log=logs)
                with lock:
                    with part.open("a") as f:
                        f.write(json.dumps(row, separators=(",", ":"))+"\n")
                    count[0] += 1
                    if count[0] % 128 == 0:
                        print(f"{count[0]} pairs, {time.monotonic()-t:.0f}s", flush=True)
        finally:
            a.e.close()
            b.e.close()
    with ThreadPoolExecutor(workers) as pool:
        for r in [pool.submit(work) for _ in range(workers)]:
            r.result()
    rows = sorted(map(json.loads, part.read_text().splitlines()), key=lambda r: r["id"])
    assert len(rows) == d["n"]
    with gzip.open(out, "wt") as f:
        for r in [dict(design=d, keep=keep), *rows]:
            f.write(json.dumps(r, separators=(",", ":"))+"\n")
    part.unlink()
    show(name)


def show(name):
    from match import interval
    h, *rows = read(DATA / f"{name}.jsonl.gz")
    m, lo, hi = interval([sum(r["score"])/4 for r in rows], [r["cluster"] for r in rows])
    e = lambda p: 400*np.log10(p/(1-p))
    w = Counter(x for r in rows for x in r["score"])
    print(f"{name}: {h['design']['a']} against {h['design']['b']}, {len(rows)} pairs: +{w[2]} ={w[1]} -{w[0]}  {e(m):+.1f} [{e(lo):+.1f}, {e(hi):+.1f}]")
    for k, who in enumerate((h["design"]["a"], h["design"]["b"])):
        t = sum((Counter(r["log"][k]) for r in rows), Counter())
        text = f"  {who}: own time {t['own']/t['moves']:.3f} a move"
        if t["guesses"]:
            text += f", guesses right {t['natural']/t['guesses']:.3f} by itself and {t['right']/t['guesses']:.3f} after thinning, pondered {t['pondered']/t['guesses']:.2f} a guess"
        print(text)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=("natural", "run", "show"))
    p.add_argument("name", nargs="?")
    p.add_argument("-j", type=int, default=7)
    p.add_argument("--natural-rate", type=float, help="from `natural`")
    a = p.parse_args()
    if a.mode == "run" and not a.natural_rate:
        p.error("--natural-rate is needed")
    natural(a.j) if a.mode == "natural" else run(a.name, a.j, min(1, RATE/a.natural_rate)) if a.mode == "run" else show(a.name)
