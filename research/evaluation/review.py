"""Recount the independent reviewer's local game and move records; no engines run."""

from collections import Counter, defaultdict
import json
from math import log10, sqrt
from pathlib import Path
from statistics import mean, stdev


LAB = Path(__file__).resolve().parents[2] / "heracles/build/ceiling/work/out"


def read(name):
    with (LAB / (name + ".jsonl")).open(encoding="utf-8") as f:
        yield from map(json.loads, f)


def elo(s):
    return 400 * log10(s / (1 - s))


def matches():
    for name in ("main1", "q1"):
        for experiment in read(name):
            rows = experiment["results"]
            assert experiment["b"] == ["HH", 160000]
            assert sorted(row[0] for row in rows) == list(range(100))
            scores = [(r[1] + r[2]) / 2 for r in rows]
            games = Counter(g for r in rows for g in r[1:3])
            wdl = [games[s] for s in (1, .5, 0)]
            avg = mean(scores)
            half = 1.96 * stdev(scores) / sqrt(len(rows))
            values = [round(elo(p), 1) for p in (avg, avg - half, avg + half)]
            assert wdl == experiment["wdl"]
            assert values == [experiment[k] for k in ("elo", "lo", "hi")]
            print(*experiment["a"], wdl, f"{avg:.2%}", values)


def decisions():
    rows = [r for r in read("errors") if "choice" in r]
    print("turns, openings:", len(rows), len({r["start"] for r in rows}))

    def grade(row, player):
        # Stockfish's WDL per mille, including half points for draws.
        return round(2000 * row["grades"][row["choice"][player]][0])

    for a, b in (("hs", "x1"), ("sh", "x1"), ("x8", "x1"),
                 ("name", "control"), ("value", "control")):
        diffs = [grade(r, a) - grade(r, b) for r in rows]
        avg = mean(diffs)
        # Paired difference per turn. Cluster all turns from an opening together.
        totals = defaultdict(float)
        for row, diff in zip(rows, diffs):
            totals[row["start"]] += diff - avg
        n = len(totals)
        se = sqrt(n / (n - 1) * sum(t * t for t in totals.values())) / len(rows)
        print(f"{a} vs {b}: {avg/20:+.3f} [{(avg-1.96*se)/20:+.3f}, "
              f"{(avg+1.96*se)/20:+.3f}] percentage points")
        if a == "hs":
            large = [d for d in diffs if abs(d) >= 200]
            print("swings >= 10 pp, helped / hurt:", sum(d > 0 for d in large),
                  sum(d < 0 for d in large), "net / all net:", sum(large)/20, sum(diffs)/20)


if __name__ == "__main__":
    if not LAB.is_dir():
        raise SystemExit(f"Needs the local reviewer's match data in {LAB}")
    matches()
    decisions()
