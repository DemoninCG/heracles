"""Replay the sampled disagreements without needing the reviewer's build tree."""

import argparse
import csv
from pathlib import Path
from statistics import mean, stdev

import chess
import chess.engine


def assess(sf, fen, move):
    board = chess.Board(fen)
    board.push_uci(move)
    assert not board.is_check() and any(board.legal_moves)
    # The original data presents each child as a standalone FEN.
    board.clear_stack()
    info = sf.analyse(board, chess.engine.Limit(nodes=50000), game=object())
    return info["wdl"].relative.expectation() * 100


def compare(sf, row):
    h1, h2, q1, q2, t1, t2, s1, s2 = (float(row[k]) for k in
        ("h1", "h2", "q1", "q2", "tree1", "tree2", "sf1", "sf2"))
    assert q1 >= h1 and q2 >= h2 and (q1 - q2) * (t1 - t2) < 0
    assert (q1 > h1 or q2 > h2) == bool(int(row["raised"]))
    # The child faces the opponent, so a lower score is preferred.
    t, q = row["move1"], row["move2"]
    if t1 > t2:
        t, q, s1, s2 = q, t, s2, s1
    static = 100 / (1 + 10**(-s2 / 1400)) - 100 / (1 + 10**(-s1 / 1400))
    searched = assess(sf, row["fen"], q) - assess(sf, row["fen"], t)
    return static, searched


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("judge", type=Path, help="Stockfish 19 UCI executable")
    parser.add_argument("--sample", type=Path, default=Path(__file__).with_name("disagreements.csv"))
    args = parser.parse_args()
    with args.sample.open(encoding="ascii") as stream:
        cases = list(csv.DictReader(stream))
    with chess.engine.SimpleEngine.popen_uci(str(args.judge.resolve())) as sf:
        print(sf.id, flush=True)
        sf.configure({"Hash": 16, "Threads": 1, "UCI_ShowWDL": True})
        for raised in ("0", "1"):
            group = [row for row in cases if row["raised"] == raised]
            assert len({r["line"] for r in group}) == len(group)
            results = [compare(sf, r) for r in group]
            print("raised:", raised, "sampled:", len(results))
            for label, values in zip(("static", "50k WDL"), zip(*results)):
                half = 1.96 * stdev(values) / len(values)**.5
                print(f"{label}: tree / tie / Q {sum(v > 0 for v in values)} / "
                      f"{sum(v == 0 for v in values)} / {sum(v < 0 for v in values)}; "
                      f"mean advantage {mean(values):+.3f} +/- {half:.3f}", flush=True)


if __name__ == "__main__":
    main()
