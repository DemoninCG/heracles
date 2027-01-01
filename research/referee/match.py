"""Color-reversed games against Heracles 3.6 on starts no study has used.

    python -B research/referee/match.py ram1c H+RC --cap 65536 --n 256
    python -B research/referee/match.py --report
    python -B research/referee/match.py --versus stack ram1c    # paired by start
    python -B research/referee/match.py --verify                # replay bigdata's published games
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import math
from pathlib import Path
import subprocess
import sys
import time

import chess
import numpy as np

from make import BIG, EXE, HERE, ROOT

sys.path.append(str(BIG))
from match_big import cluster_ci as interval, elo  # noqa: E402

DATA = HERE / "matches"
POLICY = BIG / "models/P1c_Policy68k_T80_K16_R16.pol68k"
TEACHER = ROOT / "heracles/build/ceiling/dl/nn-1a298aa575a0.nnue"


def read(path):
    with gzip.open(path, "rt") as f:
        return [json.loads(s) for s in f]


def engine(policy, cap):
    model = TEACHER if policy.startswith("ORD:T") else POLICY if policy.startswith("POL") else "none"
    p = subprocess.Popen([EXE, model, str(cap), policy], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, bufsize=1, creationflags=0x4000)
    assert p.stdout.readline().strip() == "ready"
    return p


def ask(p, text):
    p.stdin.write(text+"\n")
    p.stdin.flush()
    answer = p.stdout.readline()
    if not answer:
        raise RuntimeError("engine died on "+text)
    return answer.strip()


def play(fen, players, white):
    """players[0] is the challenger. Returns its half points, the reason and every answer."""
    board, line, turns = chess.Board(fen), [], []
    first = board.turn
    for p in players:
        assert ask(p, "new") == "ready"
    while True:
        end = board.outcome(claim_draw=True)
        if end:
            mine = end.winner is not None and (end.winner == first) == white
            return [1 if end.winner is None else 2*int(mine), end.termination.name, turns]
        if len(line) >= 400:
            return [1, "cap", turns]
        who = 0 if (board.turn == first) == white else 1
        answer = json.loads(ask(players[who], fen+("\t"+" ".join(line) if line else "")))
        board.push_uci(answer[0])       # raises on an illegal move
        line.append(answer[0])
        turns.append(answer)


def run(policy, cap, other, starts, workers):
    def work(k):
        pair = engine(policy, cap), engine("H", other)
        done = [dict(id=s["id"], games=[play(s["fen"], pair, c) for c in (True, False)])
                for s in starts[k::workers]]
        for p in pair:
            p.kill()
        return done
    with ThreadPoolExecutor(workers) as pool:
        return sorted((r for part in pool.map(work, range(workers)) for r in part), key=lambda r: r["id"])


def points(rows):
    return {r["id"]: sum(g[0] for g in r["games"])/4 for r in rows}


def clusters():
    return {r["id"]: r["cluster"] for r in read(HERE / "starts.jsonl.gz")}


def describe(path, group):
    header, *rows = read(path)
    x = points(rows)
    m, lo, hi = interval(list(x.values()), [group[i] for i in x])
    games = [g for r in rows for g in r["games"]]
    w = Counter(g[0] for g in games)
    mine = np.array([t[2:6] for r in rows for k, g in enumerate(r["games"]) for t in g[2][k::2]], float).mean(0)
    print(f"{path.name[:-9]:18s} {header['policy']:>12s}@{header['cap']} v H@{header['other']}  +{w[2]} ={w[1]} -{w[0]}  "
          f"{100*m:.2f}% [{100*lo:.2f}, {100*hi:.2f}]  {elo(m):+.1f} [{elo(lo):+.1f}, {elo(hi):+.1f}]  "
          f"depth {mine[0]:.2f}  sorted {mine[2]:.0f}  evaluations {mine[3]:.0f}  of {mine[1]:.0f}")


def versus(a, b, group):
    x, y = (points(read(DATA / f"{n}.jsonl.gz")[1:]) for n in (a, b))
    ids = sorted(x.keys() & y.keys())
    m, lo, hi = interval([x[i]-y[i] for i in ids], [group[i] for i in ids])
    k = 1600/math.log(10)
    print(f"{a} - {b}: {100*m:+.2f} [{100*lo:+.2f}, {100*hi:+.2f}] points on {len(ids)} starts, "
          f"about {k*m:+.0f} [{k*lo:+.0f}, {k*hi:+.0f}] Elo near an even score")


def verify():
    """Our binary must reproduce bigdata's published games exactly."""
    book = read(ROOT / "research/live/matches/screen.jsonl.gz")
    for name, policy in (("TB1_PORD_D2_16k", "ORD:T:2"), ("TB1_P1c_POLB2_2_16k", "POLB:2:2"),
                         ("TB4_RAM1C_65k", "H+RC"), ("TB1_4_COMBO_P1c_RAM1C_65k", "POLB:2:2+RC")):
        header, *old = read(BIG / f"matches/{name}.jsonl.gz")
        new = run(policy, header["cap"], header["other"], book[:6], 6)
        for r, s in zip(old, new):
            for g, h in zip(r["games"], s["games"]):
                assert g[:2] == h[:2] and [t[:4] for t in g[2]] == [t[:4] for t in h[2]], (name, r["id"])
        print("identical:", name, sum(len(g[2]) for s in new for g in s["games"]), "moves", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("name", nargs="?")
    p.add_argument("policy", nargs="?")
    p.add_argument("--cap", type=int, default=65536)
    p.add_argument("--other", type=int)
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--n", type=int, default=256)
    p.add_argument("-j", type=int, default=7)
    p.add_argument("--report", action="store_true")
    p.add_argument("--verify", action="store_true")
    p.add_argument("--versus", nargs=2, metavar=("A", "B"))
    a = p.parse_args()
    if a.verify:
        return verify()
    group = clusters()
    if a.versus:
        return versus(*a.versus, group)
    if a.report:
        for path in sorted(DATA.glob("*.jsonl.gz"), key=lambda q: q.stat().st_mtime):
            describe(path, group)
        return
    DATA.mkdir(exist_ok=True)
    out = DATA / f"{a.name}.jsonl.gz"
    if out.exists():
        p.error("already played")
    begin = time.monotonic()
    rows = run(a.policy, a.cap, a.other or a.cap, read(HERE / "starts.jsonl.gz")[a.first:a.first+a.n], a.j)
    header = dict(policy=a.policy, cap=a.cap, other=a.other or a.cap, seconds=round(time.monotonic()-begin))
    with gzip.open(out, "wt") as f:
        for r in [header, *rows]:
            f.write(json.dumps(r, separators=(",", ":"))+"\n")
    describe(out, group)


if __name__ == "__main__":
    main()
