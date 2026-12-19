"""M1B: reduce only the three public, parity-clean selection matches to pairs."""
from pathlib import Path
import gzip
import hashlib
import json
import statistics as st
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUILD = ROOT/"build/push"
MARKS = (40, 80, 120)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshots(pair, ply, sf):
    n = ply - len(pair["prefix"])
    assert n > 0 and n % 2 == 0
    ticks, oracle, own = 0, 0, 0
    for g in pair["games"]:
        turns = g["turns"][:n]
        ticks += sum(t["debit"] for t in turns)
        if len(g["turns"]) <= n:
            oracle += g["score"]
            own += g["score"]
            continue
        key = "moves " + " ".join(pair["prefix"] + [t["move"] for t in turns])
        white = sf[key]
        cp = (turns[-2]["score"] - turns[-1]["score"])/2
        forecast = 1/(1+10**(-cp/400))
        oracle += 1-white if g["white"] else white
        own += 1-forecast if g["white"] else forecast
    return [ticks, oracle/2, own/2]


def collect():
    path = ROOT/"trials/golden/matches.json"
    assert digest(path) == "1685fb448c5f98aa1d417a92641c1d3de918c8ea23e626d50f7d9cc8b07a5d2b"
    golden = json.loads(path.read_bytes())
    labels = BUILD/"labels.jsonl"
    assert digest(labels) == golden["teachers"]["sha256"]
    with labels.open() as stream:
        sf = {s: u for engine, d, s, cp, u, depth, nodes, tag in map(json.loads, stream)
              if engine == "sf" and d == 15 and tag in ("wdl", "mate", "terminal")}
    matches = {}
    for run in ("select-fe", "select-ad", "increment"):
        expected = golden["matches"][run]
        assert not expected["divergent_sides"] and expected["pairs"] == 96
        files = [(BUILD/"pairs"/run/f"{i:04d}.json").read_bytes() for i in range(96)]
        assert hashlib.sha256(b"".join(files)).hexdigest() == expected["games_sha256"]
        rows, turns = [], []
        for i, pair in enumerate(map(json.loads, files)):
            assert i == pair["idx"] and pair["y"]*4 == int(expected["quarters"][i])
            assert sorted(g["white"] for g in pair["games"]) == [0, 1]
            ticks = sum(t["debit"] for g in pair["games"] for t in g["turns"])
            rows.append([pair["y"], ticks, *[snapshots(pair, m, sf) for m in MARKS]])
            if run == "select-fe":
                for g in pair["games"]:
                    turns.extend(g["turns"][1-g["white"]::2])
        assert sum(r[1] for r in rows) == sum(x["ticks"] for x in expected["clock"])
        for i, m in enumerate(MARKS, 2):
            margin = 100*(st.mean(r[i][1] for r in rows)-.5)
            assert abs(margin-expected["phases"]["sf15"][str(m)]["points"]) <= .00051
        if turns:
            ref = expected["clock"][1]
            assert expected["engines"][1] == "S" and len(turns) == ref["turns"]
            assert sum(t["debit"] for t in turns) == ref["ticks"]
            counts = [t["nodes"] for t in turns]
        matches[run] = rows
    return dict(golden=digest(path), script=digest(Path(__file__)), marks=MARKS,
                s_counts=counts, matches=matches)


if __name__ == "__main__":
    assert __debug__
    data = collect()
    with Path(sys.argv[1]).open("xb") as out:
        out.write(gzip.compress(json.dumps(data, separators=(",", ":")).encode(), mtime=0))
