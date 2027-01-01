"""Reopen the answer to the selected defense; see answers.md."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path

import chess
import chess.engine

from panel import ENGINES, grade
from study import CASES, HERE, RESULTS, read, write
from build import LOCAL, OUT

EVIDENCE = HERE / "answers.jsonl.gz"


def decisions():
    results = {r["id"]: r for r in read(RESULTS)}
    rows = []
    for c in read(CASES):
        a, b = c["proposals"][:2]
        if a == b or not results[c["id"]]["cert"][0]:
            continue
        info = results[c["id"]]["moves"]
        for j, name in enumerate("HS"):
            second = info[b]["scores"][15][2+j] > info[a]["scores"][15][2+j]
            move = b if second else a
            pv = info[move]["pv"][j]
            delta = c["grades"][int(second)] - c["grades"][int(not second)]
            rows.append(dict(id=c["id"], model=name, move=move, line=pv[:2], delta=delta))
    assert len(rows) == 196
    return rows


@contextmanager
def referee(name):
    url, _, pin = ENGINES[name]
    default = LOCAL / "bin/stockfish" if name == "S" else OUT
    path = Path(os.getenv("PANEL_" + name, default / Path(url).name))
    if hashlib.sha256(path.read_bytes()).hexdigest() != pin:
        raise ValueError(f"Wrong engine: {path}")
    with chess.engine.SimpleEngine.popen_uci(str(path.resolve())) as e:
        e.configure({k: v for k, v in {"Hash": 16, "Threads": 1}.items() if k in e.options})
        yield e


def after_reply(cases, row):
    c = cases[row["id"]]
    b = chess.Board(c["start"])
    for m in [*c["past"], row["move"], row["line"][0]]:
        b.push_uci(m)
    return b


def run(target):
    rows = decisions()
    cases = {c["id"]: c for c in read(CASES)}
    with referee("R") as r:
        for row in rows:
            if len(row["line"]) < 2:
                continue
            b = after_reply(cases, row)
            out = r.analyse(b, chess.engine.Limit(depth=14), game=object())
            row["rival"] = out["pv"][0].uci()
            row["effort"] = [out["depth"], out["nodes"]]

    def evaluate(name):
        grades = []
        with referee(name) as e:
            for row in rows:
                if "rival" not in row or row["rival"] == row["line"][1]:
                    grades.append(None)
                    continue
                b = after_reply(cases, row)
                side = 1 if b.turn else -1
                pair = []
                for m in (row["line"][1], row["rival"]):
                    b.push_uci(m)
                    cp, depth, nodes = grade(e, b, 14)
                    b.pop()
                    pair.append([side * cp, depth, nodes])
                grades.append(pair)
        return grades

    with ThreadPoolExecutor(2) as pool:
        for name, values in zip("PV", pool.map(evaluate, "PV")):
            for r, pair in zip(rows, values, strict=True):
                if pair:
                    r[name] = pair
    write(target, rows)


def report(path):
    rows = read(path)
    for stored, expected in zip(rows, decisions(), strict=True):
        assert all(stored[k] == v for k, v in expected.items())
    for model in "HS":
        data = [r for r in rows if r["model"] == model]
        for label, subset in (("all", data), ("positive", [r for r in data if r["delta"] > 0]),
                              ("at least 10 pp", [r for r in data if r["delta"] >= 200]),
                              ("negative", [r for r in data if r["delta"] < 0])):
            challenged = [r for r in subset if "P" in r]
            margins = [[r[e][1][0] - r[e][0][0] for e in "PV"] for r in challenged]
            print(model, label, "n", len(subset), "missing", sum("rival" not in r for r in subset),
                  "challenged", len(challenged), "both prefer rival by 20/50/100:",
                  [sum(min(m) >= t for m in margins) for t in (20, 50, 100)],
                  "both prefer original by 50:", sum(max(m) <= -50 for m in margins))
    print("nominator depths", Counter(r["effort"][0] for r in rows if "effort" in r))
    print("referee depths", Counter(v[1] for r in rows if "P" in r for e in "PV" for v in r[e]))
    for row in rows:
        if row["id"] == 461:
            print(row)


def example():
    """Repeat the depth-16 spot check that motivated the follow-up."""
    case = next(c for c in read(CASES) if c["id"] == 461)
    for name in "PRVS":
        with referee(name) as engine:
            for line in (["g4f6"], ["g4f2"], ["g4f2", "g1f2", "f5h3"]):
                board = chess.Board(case["start"])
                for move in case["past"] + line:
                    board.push_uci(move)
                info = engine.analyse(board, chess.engine.Limit(depth=16), game=object())
                print(name, *line, info["score"].black(), board.variation_san(info["pv"][:4]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--example", action="store_true")
    parser.add_argument("--file", type=Path, default=EVIDENCE)
    args = parser.parse_args()
    if args.run:
        if args.file.exists():
            parser.error("Use a new --file path to preserve the evidence")
        run(args.file)
    report(args.file)
    if args.example:
        example()
