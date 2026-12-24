"""Check the archived Heracles 3.5 vs 3.3 match without the simulator, executables or opening book."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
DATA = HERE / "evidence"
STOCK = "1177d087c6a21ac1c3c4bd6ae21aacea798bf28c066339ebd17f3b87886f32fe"

sys.path.insert(0, str(HERE.parents[1]))
from v34.replay import elo, sign_flip


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text())


def identity():
    cfg = load(DATA / "pins.json")
    spec = load(DATA / "engine.json")
    assert cfg["name"] == "Heracles-3.5-vs-3.3"
    assert cfg["engine"] == digest(DATA / "engine.json")
    assert spec["version"] == "3.5" and spec["name"] == "v35_d37r4_p22"
    assert spec["flags"] == ["-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31"]
    assert cfg["disks"] == [spec["disk"], STOCK]
    assert cfg["probes"][0] == spec["probe"]
    assert cfg["expected_tt"] == [1048576, 2097152]
    assert cfg["period"] == 432000 and cfg["sprt"] is None
    assert cfg["blocks"] == [[29368, 29600], [30624, 31000], [32624, 33000], [34484, 34700]]
    return cfg


def estimate(rows, cap=0.5):
    scores = [statistics.mean(cap if g["end"] == "CAP" else g["a_score"] for g in r["games"]) for r in rows]
    mean = statistics.mean(scores)
    radius = 1.96 * statistics.stdev(scores) / math.sqrt(len(scores))
    return mean, radius, [round(elo(p), 1) for p in (mean, mean - radius, mean + radius)]


def verify(moves):
    cfg = identity()
    result, stops = (load(DATA / (k + ".json")) for k in ("clock", "stops"))
    raw = gzip.decompress((DATA / "clock.jsonl.gz").read_bytes())
    assert hashlib.sha256(raw).hexdigest() == result["ledger"] == stops["ledger"]
    assert result["pins"] == digest(DATA / "pins.json") and stops["probes"] == cfg["probes"]
    header, *rows = map(json.loads, raw.splitlines())
    assert header == cfg and len(rows) == result["pairs"] == 1200
    assert [r["line"] for r in rows] == [i for lo, hi in cfg["blocks"] for i in range(lo, hi)]
    assert hashlib.sha256("\n".join(r["fen"] for r in rows).encode()).hexdigest() == cfg["starts"]
    assert all([g["a_white"] for g in r["games"]] == [True, False] for r in rows)
    assert all(r["y"] * 2 == sum(g["a_score"] for g in r["games"]) for r in rows)
    games = [g for r in rows for g in r["games"]]
    assert all(g["a_score"] in (0, 0.5, 1) and 0 <= g["plies"] <= 400 for g in games)
    assert all(g["plies"] == 400 and g["a_score"] == 0.5 for g in games if g["end"] == "CAP")
    assert Counter(g["end"] for g in games) == result["ends"]
    assert round(statistics.mean(g["plies"] for g in games), 1) == result["mean_plies"]
    freq = Counter(r["y"] for r in rows)
    assert result["penta"] == [freq[i / 4] for i in range(5)]
    mean, radius, (point, low, high) = estimate(rows)
    assert result["score"] == round(mean, 4) and result["elo"] == point and result["ci95"] == [low, high]
    passed = low > 0 and not ({"FLAG", "ILLEGAL"} & result["ends"].keys())
    assert result["passed"] == passed
    print(f"3.5 vs 3.3: {mean:.5%} [{mean - radius:.5%}, {mean + radius:.5%}]",
          f"{point:+} [{low:+}, {high:+}], confirmed gain: {passed}")
    for label, sample in (("White", games[::2]), ("Black", games[1::2]), ("Both", games)):
        wdl = [sum(g["a_score"] == v for g in sample) for v in (1, 0.5, 0)]
        points = wdl[0] + wdl[1] / 2
        print(label, wdl, f"{points}/{len(sample)} ({points / len(sample):.4%})")
    assert wdl == result["wdl"]
    print("Pair histogram:", result["penta"], "two-sided sign-flip p:", sign_flip(result["penta"]))
    print("Endings:", result["ends"], "caps as losses/wins:", estimate(rows, 0)[2], estimate(rows, 1)[2])
    if moves:
        from v34.clock_audit import review
        assert review(rows) == result["audit"]
    for who, stats in enumerate(result["audit"]):
        turns = [t for g in games for t in g["turns"] if t[0] == who]
        assert len(turns) == stats["turns"] == stops["turns"][who]
        assert sum(g[("a_nodes", "b_nodes")[who]] for g in games) == stats["nodes"]
        for k, field in ((4, "depth"), (5, "nodes"), (6, "ticks"), (7, "debit"), (9, "hard")):
            assert sum(t[k] for t in turns) == stats[field]
        print(("3.5", "3.3")[who], stats, "counts/s", round(60 * stats["nodes"] / stats["debit"], 2),
              "mean depth", round(stats["depth"] / len(turns), 2))
    a, b = result["audit"]
    assert result["node_ratio_a_over_b"] == round(a["nodes"] / b["nodes"], 3)
    print("3.5/3.3", {k: round(a[k] / b[k], 5) for k in ("debit", "nodes")}, sum(stops["turns"]), "submissions")
    return rows


def export(rows, path: Path):
    """Each leg starts at its actual move-nine FEN; no invented book moves."""
    import chess
    import chess.pgn

    names = ["Heracles 3.5", "Heracles 3.3"]
    with path.open("x", encoding="utf-8") as dest:
        for i, row in enumerate(rows, 1):
            for leg, g in enumerate(row["games"]):
                game = chess.pgn.Game()
                board = chess.Board(row["fen"])
                game.setup(board)
                white = g["a_score"] if g["a_white"] else 1 - g["a_score"]
                game.headers.update(
                    Event="Heracles 3.5 vs 3.3", Site="Max Plus", Date="2026.12.21",
                    Round=f"{i}.{leg + 1}", White=names[leg], Black=names[1 - leg],
                    Result={1: "1-0", 0: "0-1", 0.5: "1/2-1/2"}[white],
                    TimeControl="40/7200", OpeningLine=str(row["line"]), EndReason=g["end"],
                )
                node = game
                for turn in g["turns"][:g["plies"]]:
                    node = node.add_variation(board.push_uci(turn[3]))
                if g["end"] not in ("FLAG", "ILLEGAL", "CAP"):
                    assert board.result(claim_draw=True) == game.headers["Result"]
                print(game, file=dest, end="\n\n")
    print("PGN:", path, digest(path))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--moves", action="store_true", help="reconstruct every clock and legal result")
    parser.add_argument("--pgn", type=Path, help="also write all 2,400 games to a new PGN file")
    options = parser.parse_args()
    rows = verify(options.moves or options.pgn)
    if options.pgn:
        export(rows, options.pgn)
