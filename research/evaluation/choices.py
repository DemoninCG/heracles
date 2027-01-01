"""Compare static score error with choices between legal moves in the review data."""

import argparse
import csv
from itertools import combinations
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parents[1] / "heracles/engine"
DATA = ENGINE.parent / "build/ceiling/tree"

# Prefer the active Python environment, then the reviewer's local installation.
sys.path.append(str(DATA.parent / "dl/lgbm"))
import chess
import lightgbm as lgb
import numpy as np


def alternatives(x, fens, line, off, unplayed):
    """Find sibling moves, optionally excluding the actual game move from both sides."""
    # gen.py orders each game position (off=0) before its random samples.
    # A positive off is a sample number, NOT the distance from the parent.
    games = np.flatnonzero((off == 0) & (line % 5 == 0))
    pieces = x[:, -64:]  # mover's view, with ranks reversed for Black
    other = -pieces.reshape(-1, 8, 8)[:, ::-1, :].reshape(-1, 64)

    for i, j in zip(games, games[1:]):
        if line[i] != line[j] or j == i + 1:
            continue
        board = chess.Board(fens[i])
        flip = 0 if board.turn else 56

        def child(k):
            # Two squares only: omit castling, en passant and promotions.
            squares = np.flatnonzero(pieces[i] != other[k])
            if len(squares) != 2:
                return None
            a, b = map(int, squares)
            if other[k, a]:
                a, b = b, a
            move = chess.Move(a ^ flip, b ^ flip)
            if not board.is_legal(move):
                return None
            board.push(move)
            valid = board.fen() == fens[k]
            board.pop()
            return move if valid else None

        played = child(j)
        if played is None:
            continue
        others = {}
        for k in range(i + 1, j):
            if off[k] <= off[k - 1]:
                break
            move = child(k)
            if move is not None and move != played:
                others.setdefault(move, k)
        if unplayed:
            for (m, first), (n, second) in combinations(others.items(), 2):
                yield first, second, (fens[i], m.uci(), n.uci())
        else:
            for move, k in others.items():
                yield j, k, (fens[i], played.uci(), move.uci())


def load(unplayed):
    names = (DATA / "names.txt").read_text().split()
    assert names[-64:] == ["s_" + sq for sq in chess.SQUARE_NAMES]
    parts, pairs, samples, moves = [], [], [], []
    start = 0
    for part in range(8):
        path = DATA / f"part{part}.npz"
        with np.load(path) as z:
            x, ev, line, off = (z[key] for key in ("X", "ev", "line", "off"))
        fens = path.with_suffix(".fen").read_text().splitlines()
        assert len(fens) == len(x) == len(line) == len(off) == len(ev)
        local = list(alternatives(x, fens, line, off, unplayed))
        samples.extend(fens[k] for k in sorted({k for j, m, _ in local for k in (j, m)}))
        pairs.extend((start + j, start + k) for j, k, _ in local)
        moves.extend(item for _, _, item in local)
        parts.append((x, ev, line))
        start += len(x)
    return names, *map(np.concatenate, zip(*parts)), np.array(pairs).T, samples, moves


def captures(fens, h):
    with TemporaryDirectory() as d:
        exe = Path(d) / ("captures.exe" if os.name == "nt" else "captures")
        subprocess.run([
            "gcc", "-O2", "-std=c11", "-I", ENGINE, "-DHERACLES_V33", "-DC3=3",
            "-DQ_MARGIN=31", HERE / "captures.c", HERE / "../simple/history.c",
            HERE / "../simple/evaluation.c", ENGINE / "board.c", ENGINE / "movegen.c",
            ENGINE / "tt.c", "-o", exe,
        ], check=True)
        output = subprocess.run([exe], input="\n".join(fens) + "\n", text=True,
                                stdout=subprocess.PIPE, check=True).stdout
        start = changes = 0
        for part in range(8):
            path = DATA / f"part{part}.fen"
            with path.open("rb") as stream:
                log = subprocess.run([exe, "--check-cache"], stdin=stream, check=True,
                                     text=True, stdout=subprocess.PIPE).stdout
            for row in log.splitlines():
                i, saved, cold = map(int, row.split())
                assert h[start + i] == saved
                h[start + i] = cold
                changes += 1
            with np.load(path.with_suffix(".npz")) as z:
                start += len(z["line"])
        print("eval cache collisions corrected across all rows:", changes)
    return np.fromstring(output, sep=" ", dtype=int).reshape(len(fens), 3).T


def points(cp):
    return 100 / (1 + 10 ** (-np.clip(cp, -3000, 3000) / 400))


def calibrate(h, y, phase, train):
    """Reproduce the reviewer's fit2.py grid using per-score sufficient statistics."""
    result = np.empty(len(y))
    band = np.clip(phase // 8, 0, 7)
    for b in range(8):
        rows = band == b
        scores, ids, n = np.unique(h[rows & train], return_inverse=True, return_counts=True)
        sums = np.bincount(ids, weights=y[rows & train])
        best = float("inf")
        for scale in np.arange(.7, 1.6, .05):
            for offset in range(-30, 31, 10):
                v = points(scores * scale + offset)
                err = np.sum(v * (v * n - 2 * sums))
                if err < best:
                    best, g, t = err, scale, offset
        result[rows] = points(h[rows] * g + t)
    return result


def sample(path, moves, line, a, b, settled, correction, after, ev):
    """Save strict disagreements for grading independently of the training data."""
    rng = np.random.default_rng(20261227)
    disagree = (correction[a] - correction[b]) * (after[a] - after[b]) < 0
    with path.open("x", newline="", encoding="ascii") as stream:
        out = csv.writer(stream, lineterminator="\n")
        out.writerow(("line", "raised", "fen", "move1", "move2", "h1", "h2",
                      "q1", "q2", "tree1", "tree2", "sf1", "sf2"))
        for raised, mask in enumerate((settled, ~settled)):
            print("raised:", raised, "disagreements:", (disagree & mask).sum())
            for opening in np.unique(line[a]):
                candidates = np.flatnonzero(disagree & mask & (line[a] == opening))
                if not len(candidates):
                    continue
                i = rng.choice(candidates)
                ix = [a[i], b[i]]
                out.writerow((opening, raised, *moves[i], *ev[ix, 0], *after[ix],
                              *correction[ix], *ev[ix, 1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, help="Create a fresh CSV for grade.py")
    parser.add_argument("--unplayed", action="store_true", help="Pair two unplayed alternatives")
    args = parser.parse_args()
    if not (DATA / "names.txt").exists():
        parser.error(f"Needs the local reviewer's tree data in {DATA}")
    names, x, ev, line, (a, b), fens, moves = load(args.unplayed)
    test = line % 5 == 0
    train = ~test
    assert np.all(test[a] & test[b] & (line[a] == line[b]))
    h = ev[:, 0]
    y = points(ev[:, 1] / 3.5)
    used = np.union1d(a, b)
    raw, q, counts = captures(fens, h)
    print("cold static mismatches:", np.sum(h[used] != raw))
    assert np.array_equal(h[used], raw)
    raised = np.zeros(len(h), dtype=bool)
    raised[used] = q > raw
    settled = ~raised[a] & ~raised[b]
    print("mean quiescence counts per child:", counts.mean())
    phase, material, loose = map(names.index, ("m_phase", "m_diff", "a_opphangmax"))
    base = calibrate(h, y, x[:, phase], train)
    masks = {
        "all": np.ones(len(a), dtype=bool),
        "different maximum": x[a, loose] != x[b, loose],
        "both zero": (x[a, loose] == 0) & (x[b, loose] == 0),
        "Q raised neither": settled,
        "Q raised at least one": ~settled,
    }
    print("train/test rows", train.sum(), test.sum(), "distinct first child rows", len(set(a)))
    print("pair counts:", {k: int(v.sum()) for k, v in masks.items()})
    print("model | test RMS | for each group: mean loss, wrong choices % (half for ties)")

    def report(label, prediction, rms=True):
        # Both child scores face the opponent. Prefer the lower score.
        margin = y[a] - y[b]
        wrong = (1 - np.sign(prediction[a] - prediction[b]) * np.sign(margin)) / 2
        loss = np.abs(margin) * wrong
        error = f"{np.mean((prediction[test] - y[test])**2)**.5:6.3f}" if rms else "     -"
        print(f"{label:27} {error}", end="")
        for mask in masks.values():
            print(f" | {loss[mask].mean():6.3f} {100*wrong[mask & (margin != 0)].mean():5.2f}", end="")
        print(flush=True)

    def tree(label, cols, use_net=True):
        features = x[:, cols]
        if use_net:
            features = np.column_stack((features, h.clip(-2000, 2000).astype(np.int16)))
        init = base if use_net else y[train].mean()
        model = lgb.train(
            dict(objective="l2", learning_rate=1, boost_from_average=False,
                 num_leaves=64 if use_net else 4096, min_data_in_leaf=200 if use_net else 100,
                 lambda_l2=5, num_threads=4, verbosity=-1, force_col_wise=True),
            lgb.Dataset(features[train], (y - init)[train]), num_boost_round=1)
        prediction = np.empty_like(y)
        prediction[test] = (base[test] if use_net else init) + model.predict(features[test], num_threads=4)
        report(label, prediction)
        return prediction

    report("Heracles", points(h))
    after = np.zeros_like(h)
    after[used] = q
    report("Heracles after captures", after, rms=False)
    report("phase calibration", base)
    tree("+ score, phase, material", [phase, material])
    tree("+ also max loose target", [phase, material, loose])
    correction = tree("+ all features", slice(None))
    tree("tree alone", slice(None), use_net=False)
    if args.sample:
        sample(args.sample, moves, line, a, b, settled, correction, after, ev)


if __name__ == "__main__":
    main()
