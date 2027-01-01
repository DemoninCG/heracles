"""Obtain ordinal referee and teacher scores on the frozen children."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import time

import chess
import chess.engine

from build import HERE, OUT, LOCAL
from study import CASES, proposals, read, write


# Official release assets, with SHA-256 verified against GitHub release metadata.
ENGINES = {
    "P": ("Adam-Kulju/Patricia/5.1/patricia_v3.exe", (4, 8, 12),
          "86390f3bd328eb6d2de6e3ad07d139f719cad5187df8d6cb52f84815244ab2fb"),
    "R": ("codedeliveryservice/Reckless/v0.9.0/reckless-windows-avx2.exe", (8, 12),
          "b74ead5648cfa7a7a9f51d04566cf00f56dcf90dacd1252990906223bf1891b8"),
    "V": ("cosmobobak/viridithas/v20.0.0/viridithas-20-win-x86-64-v3.exe", (8, 12),
          "c7fa86b2b46fe1c34b0ea3715ad3b4a61d3d984ec63d50b1d6b4f187332fbc51"),
    "S": ("official-stockfish/Stockfish/sf_19/stockfish-windows-x86-64-universal.exe", (8, 12),
          "45bc8e4969147db9c2eb533810637994619bff0eacc81ccfd9854394901bcbd0"),
}


def grade(engine, board, depth):
    outcome = board.outcome()
    if outcome:
        return [0 if outcome.winner is None else (10000 if outcome.winner else -10000), 0, 0]
    # Read individual info lines: a stale fail-high flag from an earlier
    # iteration can survive in python-chess's aggregated info dictionary.
    info = {}
    with engine.analysis(board, chess.engine.Limit(depth=depth), game=object()) as stream:
        for update in stream:
            if "score" in update:
                info = update
    if not info or info.get("upperbound") or info.get("lowerbound"):
        raise ValueError(f"Incomplete evaluation at {board.fen()}: {info}")
    # Store from White's perspective. Preserve mate order.
    cp = info["score"].white().score(mate_score=30000)
    return [cp, info["depth"], info["nodes"]]


def run(name, folder):
    url, depths, pin = ENGINES[name]
    default = LOCAL / "bin/stockfish" if name == "S" else OUT
    path = Path(os.getenv("PANEL_" + name, default / Path(url).name))
    if hashlib.sha256(path.read_bytes()).hexdigest() != pin:
        raise ValueError(f"Wrong binary: {path}")
    target = folder / f"panel-{name}.jsonl.gz"
    if target.exists():
        raise FileExistsError(target)
    log = folder / f"panel-{name}.partial"
    done = list(map(json.loads, log.read_text().splitlines())) if log.exists() else []
    inputs = [r for r in read(CASES) if len(proposals(r)) > 1]
    assert [r["id"] for r in done] == [r["id"] for r in inputs[:len(done)]]
    print(name, "resuming at", len(done), flush=True)
    start = time.monotonic()
    with chess.engine.SimpleEngine.popen_uci(str(path.resolve()), timeout=30) as engine, \
            log.open("a", encoding="ascii") as f:
        print(name, engine.id, flush=True)
        engine.configure({k: v for k, v in {"Hash": 16, "Threads": 1}.items() if k in engine.options})
        for case in inputs[len(done):]:
            board = chess.Board(case["start"])
            for move in case["past"]:
                board.push_uci(move)
            result = {"id": case["id"], "side": 1 if board.turn else -1, "children": {}}
            for m in proposals(case):
                board.push_uci(m)
                phase = sum(w * len(board.pieces(t, c)) for t, w in ((2, 1), (3, 1), (4, 2), (5, 4))
                            for c in (chess.WHITE, chess.BLACK))
                result["children"][m] = {"phase": phase, **{str(d): grade(engine, board, d) for d in depths}}
                board.pop()
            print(json.dumps(result), file=f, flush=True)
            done.append(result)
    write(target, done)
    log.unlink()
    print(name, "seconds for this pass", round(time.monotonic() - start, 1), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engines", default="PRVS")
    parser.add_argument("-j", type=int, default=3)
    parser.add_argument("--out-dir", type=Path, default=OUT / "replay")
    args = parser.parse_args()
    if len(set(args.engines)) != len(args.engines) or not set(args.engines) <= set(ENGINES):
        parser.error("Use each of P, R, V and S at most once")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(args.j) as pool:
        list(pool.map(run, args.engines, [args.out_dir] * len(args.engines)))
