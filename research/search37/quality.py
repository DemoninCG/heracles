"""The rating project's quick check by move quality, for host players at a fixed count.

    python -B research/search37/quality.py judge-check        # does this Stockfish repeat the stored verdicts?
    python -B research/search37/quality.py play 3.6 C2 -j 1   # resumes
    python -B research/search37/quality.py judge -j 6         # resumes
    python -B research/search37/quality.py show 3.6 C2
    python -B research/search37/quality.py compare C2 3.6 [--judge sf10]    # after judge with the same --judge

`compare` takes the value of one player's move less the other's, so no "best move" enters.
Stockfish 19 taught 3.6's network; Stockfish 10 (hand-written evaluation) taught nobody.

Positions, the 2400 player's expected loss, the verdicts so far and the losses of
3.3 and 3.6 come from heracles/rating/moves (commit 1c46322). There 3.6 played on
the emulated Mac by the clock, 141,656 counts a move on average. Here every player
gets 141,632, so versions are compared at equal counts and no cost is charged.
The raw number is not a FIDE rating; heracles/rating/moves/README.md converts it.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import queue
import subprocess
import threading
import time

import chess
import numpy as np

from foreign import PLAYERS, player
from match import HERE, ROOT

COMMIT, CAP = "1c46322", 141632
OUT = HERE / "quality"
# folder, file, and the nodes with which each repeats the stored verdicts exactly
JUDGES = {"sf19": ("stockfish-19", OUT / "verdicts.jsonl", 200000), "sf10": ("stockfish-10", OUT / "verdicts-sf10.jsonl", 400000)}


def stored(name):
    path = HERE / "build/rating" / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(subprocess.check_output(["git", "show", f"{COMMIT}:heracles/rating/moves/{name}"], cwd=ROOT))
    return path.read_text(encoding="utf8")


BASE = [json.loads(s) for s in stored("baseline.jsonl").splitlines()]
META = json.loads(stored("baseline.json"))
SCALE = {"sf19": META["scale"], "sf10": 119}            # moves/era86.py


def lines(path):
    return [json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []


def spread(jobs, workers, start, answer, path, label):
    """Give jobs to workers that each own one engine; append every answer to path."""
    todo, lock, t, n = queue.Queue(), threading.Lock(), time.monotonic(), [0]
    for j in jobs:
        todo.put(j)
    print(f"{label}: {len(jobs)} to do", flush=True)

    def work():
        engine = start()
        try:
            while True:
                try:
                    j = todo.get_nowait()
                except queue.Empty:
                    return
                row = answer(engine, j)
                with lock:
                    with path.open("a") as f:
                        f.write(json.dumps(row, separators=(",", ":"))+"\n")
                    n[0] += 1
                    if n[0] % 2000 == 0:
                        print(f"{label}: {n[0]}, {time.monotonic()-t:.0f}s", flush=True)
        finally:
            engine.close()
    with ThreadPoolExecutor(workers) as pool:
        for r in [pool.submit(work) for _ in range(workers)]:
            r.result()


def play(name, workers):
    OUT.mkdir(exist_ok=True)
    path = OUT / f"{name}.jsonl"
    done = {r[0] for r in lines(path)}

    def answer(engine, row):
        engine.ask("new")
        a = json.loads(engine.ask(row["fen"]))
        return [row["id"], a[0], a[1], a[2]]
    spread([r for r in BASE if r["id"] not in done], workers, lambda: player(name, CAP), answer, path, name)


class Judge:
    """moves/judge.py's question: the value of one move from a cleared hash at equal nodes."""
    def __init__(self, which="sf19"):
        folder, _, self.nodes = JUDGES[which]
        exe = HERE / f"build/strangers/{folder}/{folder}.exe"
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, cwd=exe.parent, creationflags=0x4000)
        self.say("uci", "setoption name Hash value 32", "isready")
        self.until("readyok")

    def say(self, *text):
        self.p.stdin.write("\n".join(text)+"\n")
        self.p.stdin.flush()

    def until(self, word):
        last = None
        for line in self.p.stdout:
            if line.startswith("info") and " score " in line and "bound" not in line:
                last = line
            if line.startswith(word):
                return line, last
        raise RuntimeError("the judge died")

    def value(self, fen, move):
        self.say("ucinewgame", "position fen "+fen, f"go nodes {self.nodes} searchmoves {move}")
        kind, v = self.until("bestmove")[1].split(" score ")[1].split()[:2]
        return int(v) if kind == "cp" else (10000 if int(v) > 0 else -10000)

    def close(self):
        self.p.kill()


def verdicts(which):
    """All stored values of the rating project for our positions."""
    if which == "sf19":
        return {r["id"]: r["values"] for r in BASE}
    want = {r["id"] for r in BASE}
    return {r["id"]: r["values"] for r in map(json.loads, stored("judge_sf10.jsonl").splitlines()) if r["id"] in want}


def known(which="sf19"):
    v = {i: dict(x) for i, x in verdicts(which).items()}
    for i, m, x in lines(JUDGES[which][1]):
        v[i][m] = x
    return v


def judge(workers, which):
    have, fen = known(which), {r["id"]: r["fen"] for r in BASE}
    jobs = sorted({(r[0], r[1]) for n in PLAYERS for r in lines(OUT / f"{n}.jsonl") if r[1] not in have[r[0]]})
    spread(jobs, workers, lambda: Judge(which), lambda e, j: [j[0], j[1], e.value(fen[j[0]], j[1])], JUDGES[which][1], "verdicts "+which)


def judge_check(which, n=60):
    """`values` also holds the unrestricted best move, whose value came from another search; take the others."""
    rng, e, same, off, V = np.random.default_rng(3), Judge(which), 0, [], verdicts(which)
    pick = [(BASE[i]["fen"], m, v) for i in rng.permutation(len(BASE)) for m, v in list(V[BASE[i]["id"]].items())[1:2]][:n]
    for fen, m, v in pick:
        got = e.value(fen, m)
        same += got == v
        off.append(abs(max(-1000, min(1000, got))-max(-1000, min(1000, v))))
    e.close()
    print(f"{which}: {same} of {len(pick)} stored verdicts repeated exactly; largest difference {max(off)} cp")


def compare(a, b, which):
    V, scale = known(which), SCALE[which]
    moves = {n: {r[0]: r[1] for r in lines(OUT / f"{n}.jsonl")} for n in (a, b)}
    E = lambda c: 1/(1+np.exp(-np.clip(np.asarray(c, float), -3000, 3000)/scale))
    rows = [r for r in BASE if r["id"] in moves[a] and r["id"] in moves[b]]
    d = np.array([1000*(E(V[r["id"]][moves[a][r["id"]]])-E(V[r["id"]][moves[b][r["id"]]])) for r in rows])
    print(f"{a} less {b}, judged by {which}: {d.mean():+.2f} +- {d.std()/len(d)**.5:.2f} points per 1000 moves ({len(d)} positions, "
          f"{np.mean([moves[a][r['id']] != moves[b][r['id']] for r in rows]):.1%} with different moves); better {np.sum(d > 0)}, worse {np.sum(d < 0)}")
    h = {n: np.array([1000*E(V[r["id"]].get(x["move"], np.nan)) for r in rows for x in [MAC[n][r["id"]]]]) for n in ("h33", "h36")}
    g = h["h36"]-h["h33"]
    print(f"  the same measure for 3.6 over 3.3 on the Mac, 331 self-play Elo: {np.nanmean(g):+.2f} +- {np.nanstd(g)/len(g)**.5:.2f}")


MAC = {n: {} for n in ("h33", "h36")}


def mac_moves():
    for r in map(json.loads, stored("moves.jsonl").splitlines()):
        MAC[r["engine"]][r["id"]] = r


def losses(names):
    """Points lost per move by each named player, on the positions that all have played. The best move is the best known to anyone."""
    value = known()
    moves = {n: {r[0]: r[1] for r in lines(OUT / f"{n}.jsonl")} for n in names}
    rows = [r for r in BASE if all(r["id"] in m for m in moves.values())]
    E = lambda c: 1/(1+np.exp(-np.clip(np.asarray(c, float), -3000, 3000)/META["scale"]))
    best = E([max(r["values"].values()) for r in rows])     # as quick.py: a later player cannot move the goal
    return rows, best, {n: np.maximum(0, best-E([value[r["id"]][moves[n][r["id"]]] for r in rows])) for n in names}


def show(names):
    rows, best, L = losses(names)
    base, slope = np.array([r["base"] for r in rows]), META["slope"]
    L["3.3 on the Mac"], L["3.6 on the Mac"] = (np.array([r[k] for r in rows]) for k in ("h33", "h36"))
    rng = np.random.default_rng(1)

    def raw(a, b):
        return 100*np.log(a.sum(-1)/b.sum(-1))/slope
    def report(m, text):
        i = np.flatnonzero(m)
        k = i[rng.integers(len(i), size=(1000, len(i)))]
        first = names[0]
        print(f"{text} ({len(i)} positions)")
        for n in L:
            print(f"  {n:15s} loss {1000*L[n][i].mean():5.1f} per 1000   raw {2400+raw(L[n][i], base[i]):5.0f} +- {raw(L[n][k], base[k]).std():3.0f}"
                  f"   against {first}: {raw(L[n][i], L[first][i]):+5.0f} +- {raw(L[n][k], L[first][k]).std():3.0f}")
    report(np.ones(len(rows), bool), "all")
    boards = [chess.Board(r["fen"]) for r in rows]
    quiet = np.array([not b.is_capture(chess.Move.from_uci(max(r["values"], key=r["values"].get))) for b, r in zip(boards, rows)])
    pieces = np.array([sum(len(b.pieces(t, c))*w for t, w in ((2, 1), (3, 1), (4, 2), (5, 4)) for c in (True, False)) for b in boards])
    report(quiet, "best move quiet")
    report(pieces >= 16, "most pieces on")
    report(pieces <= 10, "endings")
    report(best >= .6, "ahead")
    report((best >= .4) & (best < .6), "about equal")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=("judge-check", "play", "judge", "show", "compare"))
    p.add_argument("names", nargs="*", default=["3.6", "C2"])
    p.add_argument("-j", type=int, default=6)
    p.add_argument("--judge", choices=JUDGES, default="sf19")
    a = p.parse_args()
    assert all(n in PLAYERS for n in a.names)
    if a.mode == "play":
        for n in a.names:
            play(n, a.j)
    else:
        if a.mode == "compare":
            mac_moves()
        {"judge-check": lambda: judge_check(a.judge), "judge": lambda: judge(a.j, a.judge), "show": lambda: show(a.names),
         "compare": lambda: compare(*a.names, a.judge)}[a.mode]()
