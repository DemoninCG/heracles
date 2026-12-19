#!/usr/bin/env python3
"""Recompute paired selection contrasts from the portable score ledger.

`--export` needs the archived, audited logs. The ordinary command needs
only Python and the bundled JSON. `--intervals` repeats the statistical
analysis from per-color results with the campaign's scientific packages.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
import statistics

from build import OUT, digest
from reference import GOLDEN

RUNS = ("price", "host-a", "host-d", "host-ad", "host-adp", "fresh-clock",
        "control-cost", "select-fe", "select-ad", "increment")
PATH = GOLDEN/"matches.json"


def teachers():
    """Reconcile planned and completed teacher calls before retiring the deck."""
    versions, planned = {}, set()
    for path in sorted(OUT.glob("*-calls.json")):
        batch = json.loads(path.read_text())
        for name, sha in batch["versions"].items():
            assert versions.setdefault(name, sha) == sha
        for row in batch["planned"]:
            key = tuple(row)
            assert key not in planned
            planned.add(key)
    calls = Counter()
    path = OUT/"labels.jsonl"
    with path.open() as f:
        for line in f:
            engine, depth, board, _, _, actual, _, kind = json.loads(line)
            planned.remove((engine, depth, board))
            assert kind != "bound" and (actual >= depth or kind == "terminal")
            calls[f"{engine}-{depth}"] += 1
    assert not planned and sum(calls.values()) <= 100000
    return dict(sha256=digest(path), versions=versions, calls=dict(sorted(calls.items())))


def export():
    result = dict(decks={}, matches={}, baseline=baseline(), teachers=teachers())
    for run in RUNS:
        base = OUT/"pairs"/run
        summary = json.loads((base/"summary.json").read_text())
        manifest = json.loads((base/"manifest.json").read_text())
        cfg = manifest["args"]
        name = cfg["deck"]
        deck = OUT/"decks"/(name+".jsonl")
        clusters = [json.loads(line)["cluster"] for line in deck.read_text().splitlines()]
        ids = {c:i for i,c in enumerate(sorted(set(clusters)))}
        assert digest(deck) == manifest["files"][str(deck)]
        result["decks"][name] = dict(sha256=digest(deck), clusters=[ids[c] for c in clusters])
        logs = [p.read_bytes() for p in sorted(base.glob("[0-9]*.json"))]
        assert hashlib.sha256(b"".join(logs)).hexdigest() == summary["games_sha256"]
        rows = [json.loads(log) for log in logs]
        assert [r["cluster"] for r in rows] == clusters
        assert [r["idx"] for r in rows] == list(range(len(rows)))
        assert cfg["engines"] == summary["engines"]
        # Store each color, too: identical pair scores can be WL, LW or DD.
        legs = []
        for row in rows:
            games = sorted(row["games"], key=lambda g:g["white"])
            assert [g["white"] for g in games] == [0,1]
            legs.extend(g["score"] for g in games)
            assert row["y"]*2 == sum(g["score"] for g in row["games"])
        summary.update(deck=name, nodes=cfg["nodes"], period=None if cfg["nodes"] else cfg["period"],
                       manifest=digest(base/"manifest.json"),
                       quarters="".join(str(int(r["y"]*4)) for r in rows),
                       white_black="".join("LDW"[int(2*v)] for v in legs),
                       wdl=[legs.count(i) for i in (1, .5, 0)])
        if not cfg["nodes"]:
            turns = [t for r in rows for g in r["games"] for t in g["turns"]]
            assert sum(t["debit"] for t in turns) == sum(s["ticks"] for s in summary["clock"])
            summary.update(counts_searched=sum(t["nodes"] for t in turns),
                           unfinished=sum(not t["depth"] for t in turns),
                           max_debit_over=max(t["debit"]-t["hard"] for t in turns))
        if name == "mac":
            errors = json.loads((base/"parity-01.json").read_text())
            assert not errors or run == "control-cost"
            if run == "control-cost":
                assert len(errors) == 8 and not json.loads((base/"parity-01-Bsafe.json").read_text())
            summary["divergent_sides"] = [e[:3] for e in errors]
            phases = json.loads((base/"phases.json").read_text())
            assert phases.pop("games_sha256") == summary["games_sha256"]
            summary["phases"] = phases
        result["matches"][run] = summary
    return result


def baseline():
    """Export the last two completed milestones of S on the common fixed-work lines."""
    src = OUT/"S"
    early = json.loads((src/"reference.json").read_text())["suites"][0]
    late = json.loads((src/"late-102400.json").read_text())
    control = json.loads((GOLDEN/"Bsafe.json").read_text())["suites"][0]
    assert early["lines"] == control["lines"] and early["nodes"] == control["nodes"] == 102400
    assert [" ".join(row) for row in late["rows"]] == json.loads((GOLDEN/"late.json").read_text())["moves"]
    milestones = []
    for line in early["host"] + late["host"]:
        fields = line.split()
        if int(fields[-1]) != 102400:
            milestones.append(None)  # Forced move or mate
            continue
        depth = int(fields[-2])
        assert depth >= 2 and len(fields) == depth + 4
        milestones.append([depth, int(fields[-6].split(":")[2]), int(fields[-5].split(":")[2])])
    return dict(reference=digest(src/"reference.json"), late=digest(src/"late-102400.json"),
                milestones=milestones)


def depth_costs(baseline):
    """Lower bounds, conditional on all arms using the full count budget."""
    builds = json.loads((GOLDEN/"builds.json").read_text())
    late = json.loads((GOLDEN/"late.json").read_text())
    traces = {}
    for arm, info in builds.items():
        path = GOLDEN/f"{arm}.json"
        assert digest(path) == info["reference"] and digest(GOLDEN/"late.json") == info["late"]
        timing = json.loads(path.read_text())["suites"][0]
        traces[arm] = [s.split() for s in timing["host"] + late[arm]["host"]]
        assert len(traces[arm]) == len(baseline) == 152
    for label, indices in (("timing", range(56)), ("late", range(56,152))):
        use = [i for i in indices if baseline[i] and all(t[i][-1] == "102400" for t in traces.values())]
        for arm, rows in traces.items():
            for offset in (-1, 0):
                ratios = []
                reached = 0
                for i in use:
                    target = baseline[i][0]+offset
                    # A missing iteration costs strictly more than 102,400.
                    work = 102400
                    if int(rows[i][-2]) >= target:
                        reached += 1
                        work = int(rows[i][target-1].split(":")[2])
                    ratios.append(work / baseline[i][2+offset])
                print(f"{label} {arm:8} D{offset:+}: {reached}/{len(use)}, "
                      f"median ratio >= {statistics.median(ratios):.3f}, >2x: {sum(r > 2 for r in ratios)}")


def intervals(values, clusters):
    from scipy.stats import t
    from grade import interval
    mean = statistics.mean(values)
    half = t.ppf(.975, len(values)-1)*statistics.stdev(values)/math.sqrt(len(values))
    return [mean-half, mean+half], interval(values, clusters)


def contrast(left, right, clusters=None):
    assert left["deck"] == right["deck"]
    delta = [25*(int(x)-int(y)) for x,y in zip(left["quarters"], right["quarters"], strict=True)]
    assert len(delta) == 96
    mean = statistics.mean(delta)
    se = statistics.stdev(delta)/math.sqrt(len(delta))
    print(left["engines"][0], "minus", right["engines"][0], f"{mean:+.3f}, paired SE {se:.4f}",
          "better/equal/worse:", sum(v > 0 for v in delta), delta.count(0), sum(v < 0 for v in delta))
    if clusters is not None:
        ci, bootstrap = intervals(delta, clusters)
        print("Paired t:", [round(float(v), 3) for v in ci], "cluster bootstrap:", bootstrap)
    return mean, se


def verify(data, recompute=False):
    matches = data["matches"]
    assert set(matches) == set(RUNS)
    games = Counter()
    guest = Counter()
    for name in RUNS:
        m = matches[name]
        scores = list(map(int, m["quarters"]))
        clusters = data["decks"][m["deck"]]["clusters"]
        assert len(scores) == m["pairs"] == len(clusters) and len(set(clusters)) == m["clusters"]
        assert m["counts"] == [scores.count(i) for i in range(5)]
        legs = m["white_black"]
        assert [legs.count(i) for i in "WDL"] == m["wdl"]
        assert scores == ["LDW".index(a)+"LDW".index(b)
                          for a,b in zip(legs[::2], legs[1::2], strict=True)]
        w,d,l = m["wdl"]
        assert 2*w+d == sum(scores) and w+d+l == 2*len(scores) == sum(m["ends"].values())
        se = 25 * statistics.stdev(scores) / math.sqrt(len(scores))
        assert abs(se-m["se"]) < 1e-10
        assert abs(25*(statistics.mean(scores)-2)-m["margin"]) < 1e-10
        assert abs(m["margin"] - 25*m["ends"].get("CAP",0)/len(scores) - m["pessimistic"]) < 1e-10
        if recompute:
            ci, bootstrap = intervals([25*(x-2) for x in scores], clusters)
            assert all(abs(x-y) < 1e-10 for x,y in zip(ci, m["ci"], strict=True))
            assert bootstrap == m["bootstrap"]
        if not m["nodes"]:
            assert m["period"] == 432000 and sum(s["turns"] for s in m["clock"]) == m["plies"]
            assert all(s["minimum_left"] > 0 for s in m["clock"])
            assert not ({"FLAG","ILLEGAL"} & m["ends"].keys())
            assert m["counts_searched"] == sum(round(s["nps"]*s["ticks"]/60) for s in m["clock"])
            guest.update(plies=m["plies"], ticks=sum(s["ticks"] for s in m["clock"]),
                         counts=m["counts_searched"], unfinished=m["unfinished"])
        if m["deck"] == "mac":
            assert not m["divergent_sides"] or name == "control-cost"
            phase = m["phases"]
            assert phase["engines"] == m["engines"] and abs(phase["final"]["points"]-m["margin"]) < .001
            matrix = phase["wdl_by_result"]
            assert sum(map(sum, matrix)) == phase["entries"]
            delta = sum(n*(j-i) for i,row in enumerate(matrix) for j,n in enumerate(row))
            assert abs(25*delta/len(scores) - phase["after_entry"]["points"]) < .001
        games["host" if m["nodes"] else "mac"] += len(scores)*2
        print(f"{name:13} {m['margin']:+7.3f} pp  SE {se:.3f}  {w}/{d}/{l}")
    assert games == {"host":1088, "mac":800}
    print("Games:", dict(games), "guest totals:", dict(guest))
    print("Teacher calls:", sum(data["teachers"]["calls"].values()))
    fe, ad = matches["select-fe"], matches["select-ad"]
    assert fe["engines"] == ["Sprint","S"] and ad["engines"] == ["SprintAD","S"]
    mean, se = contrast(ad, fe, data["decks"]["mac"]["clusters"] if recompute else None)
    chosen = ad if mean > se else fe
    inc = matches["increment"]
    assert inc["deck"] == fe["deck"] == "mac" and inc["engines"] == [chosen["engines"][0], "Bsafe"]
    print("Preferred:", inc["engines"][0], "positive against both:",
          chosen["margin"] > 0 and inc["margin"] > 0)
    depth_costs(data["baseline"]["milestones"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--export", action="store_true")
    ap.add_argument("--intervals", action="store_true")
    args = ap.parse_args()
    data = export() if args.export else json.loads(PATH.read_text())
    verify(data, args.intervals)
    if args.export:
        with PATH.open("x") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
