"""Matched teachers for N1. One fresh pair per fixed block, independent of scheduling."""
import json
import multiprocessing as mp
from pathlib import Path
import random
import re

import numpy as np

from collect import DATA, SEED
from lab import digest, guarded
from common import UCI

WORK = Path("/home/corban/heracles_review_work")
SF = WORK/"stockfish_dl/stockfish/stockfish-linux-x86-64-universal"
PAT = Path("/home/corban/chessmaster/eval/engines/patricia/patricia")
SIZES = dict(old=65536, warm=65536, check=4096)


def cp(engine, fen, depth):
    engine.send(f"position fen {fen} 0 1")
    engine.send(f"go depth {depth}")
    score = None
    for row in engine.until("bestmove"):
        if not row.startswith("info ") or "bound" in row:
            continue
        m = re.search(r" score (cp|mate) (-?\d+)", row)
        if m:
            score = int(m[2])
            if m[1] == "mate":
                score = 10000 if score > 0 else -10000
    if score is None:
        # The previous labeller discarded unscored positions. Retain
        # terminal child boards here with their known game result.
        import chess
        board = chess.Board(fen)
        assert not any(board.legal_moves), (fen, engine.exe)
        score = -10000 if board.is_check() else 0
    return score if fen.split()[1] == "w" else -score


def label(task):
    number, rows = task
    path = DATA/"blocks"/f"{number:04d}.json"
    if not path.exists():
        sf, pat = UCI(SF), UCI(PAT)
        try:
            for e in (sf, pat):
                e.send("setoption name Hash value 16")
                e.send("setoption name Threads value 1")
                e.ready()
            results = [(key, i, fen, cp(sf, fen, 8), cp(pat, fen, 4)) for key, i, fen in rows]
        finally:
            sf.close()
            pat.close()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(results))
        tmp.replace(path)
    results = json.loads(path.read_text())
    assert [r[:3] for r in results] == rows
    return results


def labels():
    guarded()
    assert digest(SF) == "0f83d24cc46d2c66c60f16001af5444873bc112b7d028594513426894c12da19"
    assert digest(PAT) == "3378f3c5712c5c2080fd6c095fd75a451d8be9326d187daedd3e9397f2ee941a"
    tasks, checks = [], []
    for key, n in SIZES.items():
        rows = (DATA/f"{key}.txt").read_text().splitlines()
        assert len(rows) == n
        group = checks if key == "check" else tasks
        group.extend([key, i, row.split("|")[1]] for i, row in enumerate(rows))
    random.Random(SEED).shuffle(tasks)
    assert len(tasks) % 512 == 0
    tasks += checks
    (DATA/"blocks").mkdir(exist_ok=True)
    blocks = [tasks[i:i+512] for i in range(0, len(tasks), 512)]
    results = []
    with mp.Pool(12) as pool:
        for i, batch in enumerate(pool.imap(label, enumerate(blocks)), 1):
            results.extend(batch)
            if not i % 64:
                print("teachers", i, "/", len(blocks), flush=True)

    # Same convention as tuner/make_avg.py; learn the scale only on train.
    k = np.log(10)/400
    s, p = np.array([r[-2:] for r in results], dtype=float).T
    ok = (np.abs(s) < 10000) & (np.abs(p) < 10000)
    ok[-len(checks):] = False
    mapped = np.where(np.abs(s) >= 10000, s, np.interp(s, np.sort(s[ok]), np.sort(p[ok])))
    sig = lambda x: 1/(1+np.exp(-k*x))
    prob = np.clip((sig(mapped)+sig(p))/2, 1e-9, 1-1e-9)
    value = np.rint(np.log(prob/(1-prob))/k).astype(int)
    targets = {key: [None]*n for key, n in SIZES.items()}
    for (key, i, fen, _, _), v in zip(results, value):
        targets[key][i] = f"{fen} | {v} | -1\n"
    pins = dict(stockfish=digest(SF), patricia=digest(PAT), mapped=int(ok.sum()))
    for key, group in targets.items():
        path = DATA/f"{key}.epd"
        path.write_text("".join(group))
        pins[key] = digest(path)
    (DATA/"labels.json").write_text(json.dumps(pins, indent=2)+"\n")
    print(pins, flush=True)


if __name__ == "__main__":
    labels()
