"""Does a gain in self-play survive against engines that are not Heracles?

    python -B research/search37/foreign.py pilot stockfish -j 1
    python -B research/search37/foreign.py run NAME        # as written in PLAN.md
    python -B research/search37/foreign.py show NAME

Released 3.6 and the new player meet the same opponent from the same starts with
both colours, so the opponent's own strength cancels. Stockfish gets a fixed number
of nodes, Ethereal 12.00 a fixed depth (it has no node limit); neither depends on
how busy the machine is. Both forget everything between games.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import math
from pathlib import Path
import queue
import subprocess
import threading
import time

import numpy as np

import factorial
from match import DATA, HERE, Engine, defaults, game, read

STRANGERS = {"stockfish": ("stockfish-19", "go nodes {}", ["Hash value 16", "Threads value 1"]),
             "ethereal": ("ethereal-12.00", "go depth {}", ["Hash value 16", "Threads value 1", "ContemptDrawPenalty value 0",
                                                          "ContemptComplexity value 0"]),
             "sf10": ("stockfish-10", "go nodes {}", ["Hash value 16", "Threads value 1", "Contempt value 0", "Analysis Contempt value Off"]),
             "clover": ("clover-9.1", "go nodes {}", ["Hash value 16", "Threads value 1"]),
             "igel": ("igel-3.9.0", "go nodes {}", ["Hash value 16", "Threads value 1"]),
             "monolith3": ("monolith-3", "go nodes {}", ["Hash value 16", "Threads value 1"]),
             # these four need one to two million nodes a move to hold 65,536 counts of ours: too slow
             "zevra": ("zevra-2.5", "go nodes {}", ["Hash value 16"]),
             "blunder": ("blunder-8.5.5", "go nodes {}", ["Hash value 16", "UseBook value false"]),
             "monolith": ("monolith-1.02", "go nodes {}", ["Hash value 16", "Threads value 1", "OwnBook value false", "Contempt value 0"]),
             "topple": ("topple-0.3.5", "go depth {}", ["Hash value 16", "Threads value 1"])}
PLAYERS = {"3.6": ("f2-x1", {"rc": 0}), "C2": ("f3-wise4t", factorial.C2), "C3": ("f3-p17g2", factorial.C3), "C4": ("f4-p17g2", factorial.C4)}
RUNS = {"S1": dict(book="dev", first=512, n=512, cap=65536, players=["3.6", "C2"], levels={"ethereal": 12, "stockfish": 3600}),
        "S2": dict(book="dev", first=1024, n=512, cap=65536, players=["3.6", "C2", "C3"], levels={"ethereal": 12, "stockfish": 3600}),
        "S4": dict(book="dev3", first=2048, n=256, cap=65536, players=["C3", "C4"],
                   levels={"ethereal": 12, "stockfish": 3600, "sf10": 55000, "clover": 6000, "igel": 6500, "monolith3": 80000}),
        "S3": dict(book="dev", first=1536, n=512, cap=65536, players=["3.6", "C3"], levels={'sf10': 55000, 'clover': 6000, 'igel': 6500, 'monolith3': 80000})}


class Stranger:
    """Answers the two questions that match.game asks."""
    def __init__(self, name, level):
        folder, self.go, options = STRANGERS[name]
        exe = HERE / "build/strangers" / folder / f"{folder}.exe"
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, cwd=exe.parent,
                                  creationflags=0x4000, errors="replace")
        self.level = level
        self.say("uci")
        self.until("uciok")
        for o in options:
            self.say("setoption name "+o)
        self.ask("new")

    def say(self, text):
        self.p.stdin.write(text+"\n")
        self.p.stdin.flush()

    def until(self, word):
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("the opponent died")
            if line.startswith(word):
                return line

    def ask(self, text):
        if text == "new":
            self.say("ucinewgame")
            self.say("isready")
            self.until("readyok")
            return "ready"
        fen, _, moves = text.partition("\t")
        self.say(f"position fen {fen}"+(f" moves {moves}" if moves else ""))
        # Ethereal once spent over 17 minutes on one move at depth 12. After 30 s it must play what it has.
        rescue = threading.Timer(30, self.say, ["stop"])
        rescue.start()
        self.say(self.go.format(self.level))
        move = self.until("bestmove").split()[1]
        rescue.cancel()
        return json.dumps([move, 0, 0, 0, 0])

    def close(self):
        self.p.kill()


def player(name, cap):
    exe, setting = PLAYERS[name]
    e = Engine(cap, factorial.program(exe))
    e.settle(setting, defaults(factorial.program(exe)))
    return e


def pair(start, ours, theirs):
    """Half points for ours, first as the side to move and then as the other."""
    g, h = game(start["fen"], ours, theirs), game(start["fen"], theirs, ours)
    return [g[0], 2-h[0]], [g[1], h[1]], [len(g[2]), len(h[2])]


def pilot(name, pairs, cap, who_plays=("3.6", "C3")):
    """One step up after a won pair, one down after a lost one, the two players in turn: it settles between them."""
    starts = read(HERE / "dev.jsonl.gz")[2048:2048+pairs]
    nodes = "nodes" in STRANGERS[name][1]
    step, level = (2, {"stockfish": 4000.0, "sf10": 20000.0}.get(name, 6000.0)) if nodes else (1, 8 if name == "ethereal" else 12)
    them = Stranger(name, 1)
    us = {k: player(k, cap) for k in who_plays}
    log = {}
    seen, t = [], time.monotonic()
    for i, s in enumerate(starts):
        who = who_plays[i % 2]
        them.level = round(level)
        score, _, plies = pair(s, us[who], them)
        log.setdefault(them.level, {k: [] for k in who_plays})[who].append(sum(score)/4)
        seen.append(math.log2(level) if nodes else level)
        up = (sum(score) > 2)-(sum(score) < 2)
        if i == 7 and nodes:
            step = 2**(1/3)     # small steps once it is near
        level = level*step**up if nodes else max(1, level+up)
        print(f"{i+1:3d} {who:4s} level {them.level:7d} score {sum(score)/4:.2f} plies {plies}  {time.monotonic()-t:5.0f}s", flush=True)
    tail = np.mean(seen[pairs//4:])
    print("settled near", round(2**tail) if nodes else round(tail, 1))
    for k in sorted(log):
        print(k, {w: (round(float(np.mean(v)), 2), len(v)) for w, v in log[k].items() if v})
    for e in [them, *us.values()]:
        e.close()


def run(name, workers):
    d = RUNS[name]
    DATA.mkdir(exist_ok=True)
    part, out = DATA / f"{name}.part", DATA / f"{name}.jsonl.gz"
    assert not out.exists(), "already played"
    done = {tuple(json.loads(s)[k] for k in ("row", "player", "opponent")) for s in part.read_text().splitlines()} if part.exists() else set()
    starts = read(HERE / f"{d['book']}.jsonl.gz")[d["first"]:d["first"]+d["n"]]
    jobs, lock, t, count = queue.Queue(), threading.Lock(), time.monotonic(), [0]
    for i, s in enumerate(starts):
        for o in d["levels"]:
            for w in d["players"]:
                if (i, w, o) not in done:
                    jobs.put((i, s, w, o))
    print(f"{name}: {jobs.qsize()} pairs to play, {len(done)} done", flush=True)

    def work():
        pool = {}
        try:
            while True:
                try:
                    i, s, w, o = jobs.get_nowait()
                except queue.Empty:
                    return
                if w not in pool:
                    pool[w] = player(w, d["cap"])
                if o not in pool:
                    pool[o] = Stranger(o, d["levels"][o])
                score, end, plies = pair(s, pool[w], pool[o])
                with lock:
                    with part.open("a") as f:
                        f.write(json.dumps(dict(row=i, cluster=s["cluster"], player=w, opponent=o, score=score, end=end, plies=plies),
                                           separators=(",", ":"))+"\n")
                    count[0] += 1
                    if count[0] % 256 == 0:
                        print(f"{count[0]} pairs, {time.monotonic()-t:.0f}s", flush=True)
        finally:
            for e in pool.values():
                e.close()
    with ThreadPoolExecutor(workers) as pool:
        for r in [pool.submit(work) for _ in range(workers)]:
            r.result()
    got = sorted(map(json.loads, part.read_text().splitlines()), key=lambda r: (r["row"], r["opponent"], r["player"]))
    assert len(got) == d["n"]*len(d["levels"])*len(d["players"])
    with gzip.open(out, "wt") as f:
        for r in [dict(design=d), *got]:
            f.write(json.dumps(r, separators=(",", ":"))+"\n")
    part.unlink()
    show(name)


def show(name):
    """Elo of each player against each opponent, and differences with errors resampled by opening family."""
    d = RUNS[name]
    _, *got = read(DATA / f"{name}.jsonl.gz")
    opponents, players = list(d["levels"]), d["players"]
    table = np.zeros((d["n"], len(opponents), len(players)))
    cluster = np.zeros(d["n"], int)
    for r in got:
        table[r["row"], opponents.index(r["opponent"]), players.index(r["player"])] = sum(r["score"])/4
        cluster[r["row"]] = r["cluster"]
    _, c = np.unique(cluster, return_inverse=True)
    total = np.zeros((c.max()+1, *table.shape[1:]))
    np.add.at(total, c, table)
    size = np.bincount(c)
    rng = np.random.default_rng(1)

    def elo(score):
        return 400*np.log10(score/(1-score))
    draw = rng.integers(0, len(size), (10000, len(size)))
    sample = elo(total[draw].sum(1)/size[draw].sum(1)[:, None, None])
    point = elo(table.mean(0))
    for i, o in enumerate(opponents):
        print(f"{o} at {d['levels'][o]}: "+", ".join(f"{w} {point[i, j]:+.0f} ({table[:, i, j].mean():.3f})" for j, w in enumerate(players)))
    for j, w in enumerate(players[1:], 1):
        rows = [(o, point[i, j]-point[i, 0], sample[:, i, j]-sample[:, i, 0]) for i, o in enumerate(opponents)]
        rows.append(("both, equal weight", np.mean([r[1] for r in rows]), np.mean([r[2] for r in rows], 0)))
        for o, e, s in rows:
            print(f"  {w} over {players[0]} against {o}: {e:+.1f} [{np.quantile(s, .025):+.1f}, {np.quantile(s, .975):+.1f}]")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=("pilot", "run", "show"))
    p.add_argument("name")
    p.add_argument("-j", type=int, default=6)
    p.add_argument("--pairs", type=int, default=40)
    p.add_argument("--cap", type=int, default=163840)
    a = p.parse_args()
    pilot(a.name, a.pairs, a.cap) if a.mode == "pilot" else run(a.name, a.j) if a.mode == "run" else show(a.name)
