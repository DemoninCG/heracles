"""M3: within-contrast slope, clustering all comparisons by opening pair."""
from collections import Counter, defaultdict
from pathlib import Path
import gzip
import hashlib
import json
import math
import statistics as st

HERE = Path(__file__).resolve().parent


def load(name):
    return json.loads(gzip.decompress((HERE/name).read_bytes()))


def digest(name):
    return hashlib.sha256((HERE/name).read_bytes()).hexdigest()


def publish(name, value):
    path = HERE/name
    if path.exists():
        assert json.loads(path.read_bytes()) == value
        print("Reproduced", name)
    else:
        with path.open("x") as out:
            json.dump(value, out, indent=2, allow_nan=False)
            out.write("\n")


def interval(m, influences):
    totals = Counter()
    for g, u in influences:
        totals[g] += u
    n = len(totals)
    radius = 1.96*math.sqrt(n/(n-1)*sum(x*x for x in totals.values()))
    return [round(v, 5) for v in (m, m-radius, m+radius)]


def within(rows, field):
    groups = defaultdict(list)
    for row in rows:
        groups[row["contrast"]].append(row)
    centered = []
    for group in groups.values():
        x = st.mean(r[field] for r in group)
        y = st.mean(r["game"] for r in group)
        centered.extend((r["g"], r[field]-x, r["game"]-y) for r in group)
    xx = sum(x*x for _, x, y in centered)
    beta = sum(x*y for _, x, y in centered)/xx
    return interval(beta, [(g, x*(y-beta*x)/xx) for g, x, y in centered])


def direction(rows):
    points = [(r["g"], 100*r["game"]*((r["p"] > 0)-(r["p"] < 0))) for r in rows]
    m = st.mean(d for _, d in points)
    return dict(n=len(points), better=sum(d > 0 for _, d in points),
                worse=sum(d < 0 for _, d in points),
                margin_pp=interval(m, [(g, (d-m)/len(points)) for g, d in points]))


def analyze():
    data = load("continuations.json.gz")
    for path in ("M3.md", "games.py", "../children.json.gz"):
        assert digest(path) == data["pins"][Path(path).name]
    goods = load("../children.json.gz")
    games, prices = data["games"], goods["prices"]
    assert games.keys() == prices["sf"].keys() == prices["pat"].keys()
    assert data["cap"] == 4096
    rows, coverage = [], {}
    fit, tune = goods["rows"][:1280], goods["rows"][1280:]
    for name, panel, i, j in (("flat", fit, 1, 0), ("counts", fit, 3, 2),
                              ("A", tune, 1, 0), ("R", tune, 2, 0), ("AR", tune, 3, 0)):
        shifts = []
        for (g, leg, ply), cells, history in panel:
            left, right = [history+" "+cells[t][0] for t in (i, j)]
            assert len(history.split()) == ply+10
            if left == right:
                continue
            sf, pat = [prices[k][left][1]-prices[k][right][1] for k in ("sf", "pat")]
            d = (games[left][0]-games[right][0]) * (-1 if ply % 2 else 1)
            p = (sf+pat)/2
            shifts.append(dict(contrast=name, g=g, sf=sf, pat=pat, p=p, game=d,
                               strong=sf*pat > 0 and abs(p) >= .05))
        picks = [r for r in shifts if r["strong"] and r["p"] > 0]
        coverage[name] = dict(roots=len(panel), changed=len(shifts), substitutions=len(picks),
                              extra_points=sum(r["game"] for r in picks),
                              per_root_pp=round(100*sum(r["game"] for r in picks)/len(panel), 5))
        rows.extend(shifts)
    assert [v["changed"] for v in coverage.values()] == [302, 52, 61, 59, 58]
    ends = Counter(game[1] for game in games.values())
    assert ends["CAP"] == 0
    return dict(ledger=digest("continuations.json.gz"), n=len(rows),
                openings=len({r["g"] for r in rows}), games=len(games), ends=dict(ends),
                turns=sum(len(g[2]) for g in games.values()),
                nodes=sum(t[3] for g in games.values() for t in g[2]),
                replayed=data["replayed"], seconds=data["seconds"],
                primary=within(rows, "p"), flat=within(rows[:302], "p"),
                others=within(rows[302:], "p"), sf=within(rows, "sf"), pat=within(rows, "pat"),
                strong=direction([r for r in rows if r["strong"]]),
                rest=direction([r for r in rows if not r["strong"]]), coverage=coverage)


if __name__ == "__main__":
    assert __debug__
    results = analyze()
    publish("local.json", results)
    print(results)
