"""Portable M4–6 reductions. Conditional inference on the locked predictions."""
from collections import Counter, defaultdict
from itertools import combinations, permutations, product
import math
import random
import statistics as st
import sys

from local import digest, load, publish, within
from ranking import forecasts


def estimate(arrays):
    # Equal weight per matchup and 16 independent reversed pairs in each.
    assert all(len(v) == 16 for v in arrays)
    m = st.mean(st.mean(v) for v in arrays)
    h = 1.96*math.sqrt(sum(st.variance(v)/16 for v in arrays))/len(arrays)
    return [round(x, 4) for x in (m, m-h, m+h)]


def sign(values, a, b):
    return (values[a] > values[b])-(values[b] > values[a])


def random_orders(margins, edits):
    """Descriptive benchmark: all 8! possible rankings on these same games."""
    net = {(a, b): sum(margins[a, b]) for a, b in edits}
    net.update({(b, a): -net[a, b] for a, b in edits})
    players = sorted({p for k in edits for p in k})
    return Counter(sum(net[k] for k in combinations(order, 2)) for order in permutations(players))


def tournament():
    menu = load("menu.json.gz")
    arms = menu["arms"]
    assert digest("menu.py") == menu["pins"]["menu.py"]
    f = load("forecasts.json.gz")
    t = load("tournament.json.gz")
    assert digest("forecasts.json.gz") == t["predictions"]
    assert t["pins"] == f["pins"] and t["cap"] == f["cap"] == 4096
    for name in ("games.py", "M4.md", "arena.py", "ranking.py", "menu.json.gz"):
        assert digest(name) == f["pins"][name]
    roots, book = f["roots"], f["prices"]
    assert len(roots) == 448 and len(t["matches"]) == 576
    assert len({r[0] for r in roots} | {r[2] for r in t["matches"]}) == 1024
    assert all(book[k].keys() == book["sf"].keys() for k in ("native", "pat"))
    scores = f["scores"]
    replay = forecasts(arms, roots, book)
    # Python 3.12 changed floating-point sum. Check the recovered values,
    # then use the exact published forecasts for ties and reporting.
    assert scores.keys() == replay.keys()
    for name, row in scores.items():
        assert row.keys() == arms.keys()
        assert all(math.isclose(v, replay[name][k], rel_tol=0, abs_tol=1e-12) for k, v in row.items())
    halves = [forecasts(arms, part, book) for part in (roots[:224], roots[224:])]
    margins, penalty, legs = defaultdict(list), defaultdict(list), defaultdict(list)
    totals, against = defaultdict(list), {}
    for a, b, idx, moves, ((w1, e1, _), (w2, e2, _)) in t["matches"]:
        margin = 50*(w1-w2)
        margins[a, b].append(margin)
        legs[a, b].extend((w1, 1-w2))
        penalty[a, b].append(25*((e1 == "CAP")+(e2 == "CAP")))
        if a != "X" and b != "X":
            totals[a].append(margin)
            totals[b].append(-margin)
        else:
            assert a == "X"
            against.setdefault(b, []).append(-margin)
    assert set(margins) == set(combinations(sorted(arms), 2))
    edits = list(combinations(sorted(totals), 2))
    assert len(edits) == 28
    orders = random_orders(margins, edits)
    assert sum(orders.values()) == 40320
    families = sorted({k[:-1] for k in totals})
    values, reports = {}, {}
    for name, s in scores.items():
        vals, worst = {}, {}
        for (a, b), series in margins.items():
            q = sign(s, a, b)
            vals[a, b] = [q*v for v in series]
            worst[a, b] = [q*v-abs(q)*p for v, p in zip(series, penalty[a, b], strict=True)]
        values[name] = vals
        main = estimate([vals[k] for k in edits])
        adverse = estimate([worst[k] for k in edits])
        points = [p if sign(s, *k) == 1 else 1-p for k in edits if sign(s, *k) for p in legs[k]]
        credit = sum(sum(vals[k]) for k in edits)
        assert (sum(points)-len(points)/2)*50 == credit
        half_picks = [[sign(h[name], *k) for k in edits] for h in halves]
        supported = [i for i in range(len(edits)) if half_picks[0][i]*half_picks[1][i] > 0]
        reports[name] = dict(
            primary=main, adverse=adverse, positive=min(main[1], adverse[1]) > 0,
            wdl=[points.count(v) for v in (1, .5, 0)],
            orders_as_good=sum(n for value, n in orders.items() if value >= credit),
            vs_X=estimate([vals["X", b] for b in sorted(totals)]),
            within=estimate([vals[a, b] for a, b in edits if a[:-1] == b[:-1]]),
            omit={k: estimate([vals[a, b] for a, b in edits if k not in (a[:-1], b[:-1])])
                  for k in families},
            split_same=None if name == "static" else len(supported),
            half_returns=None if name == "static" else [
                round(st.mean(q*st.mean(margins[k]) for q, k in zip(row, edits)), 4)
                for row in half_picks],
            picks=sum(sign(s, a, b) != 0 for a, b in edits),
            positive_matchups=sum(sum(vals[k]) > 0 for k in edits),
            negative_matchups=sum(sum(vals[k]) < 0 for k in edits))
    differences = {}
    for p, q in combinations(scores, 2):
        differences[p+"-"+q] = estimate([[a-b for a, b in zip(values[p][k], values[q][k])]
                                         for k in edits])
    games = [g for row in t["matches"] for g in row[-1]]
    return dict(ledger=digest("tournament.json.gz"), forecasts=digest("forecasts.json.gz"),
                diverse=sum(len({v[0] for v in r[-1].values()}) > 1 for r in roots),
                children=len(book["sf"]), judge_nodes={k: sum(v[3] for v in p.values())
                                                      for k, p in book.items()},
                panel_nodes=f["warm_nodes"]+sum(v[3] for r in roots for v in r[-1].values()),
                seconds={**f["seconds"], "tournament_and_checks": t["seconds"]},
                games=len(games), ends=dict(Counter(g[1] for g in games)),
                turns=sum(len(g[2]) for g in games), replayed=t["replayed"],
                nodes=sum(t[3] for g in games for t in g[2]),
                metrics=reports, paired=differences, scores=scores,
                played={k: dict(vs_others=st.mean(totals[k]), vs_X=st.mean(against[k]))
                        for k in sorted(totals)},
                matchup_pp={a+" v "+b: st.mean(series) for (a, b), series in margins.items()})


def scope():
    """Post hoc: how much is left when both simple controls are removed?"""
    f = load("forecasts.json.gz")
    t = load("tournament.json.gz")
    strata = {k: defaultdict(list) for k in f["scores"]}
    for a, b, idx, moves, pair in t["matches"]:
        if a == "X":
            continue
        group = sum(k[:-1] in ("consensus", "split") for k in (a, b))
        for name, scores in f["scores"].items():
            strata[name][group, a, b].append(sign(scores, a, b)*50*(pair[0][0]-pair[1][0]))
    by_type = {name: [estimate([v for (j, a, b), v in groups.items() if j == i])
                      for i in range(3)] for name, groups in strata.items()}
    scores = f["scores"]["native"]
    axes = {}
    for family in ("bias", "consensus", "gain", "split"):
        a, b = sorted((family+"+", family+"-"), key=scores.get, reverse=True)
        # Paired dispersion over the 448 roots, including all zeroes. Orient
        # the displayed difference by the full-panel pick; no directional test.
        prices, diffs = f["prices"]["native"], []
        for _, _, h, cells in f["roots"]:
            x, y = cells[a][0], cells[b][0]
            diffs.append(0 if x == y else 100*(prices[h+" "+x][1]-prices[h+" "+y][1]))
        gap = scores[a]-scores[b]
        assert abs(st.mean(diffs)-gap) < 1e-12
        axes[family] = dict(pick=a, center=(scores[a]+scores[b])/2, half_gap=gap/2,
                            full_gap_se=st.stdev(diffs)/math.sqrt(len(diffs)),
                            reversals=sum(d > len(diffs)*gap for d in diffs))
    selected, rejected = defaultdict(list), defaultdict(list)
    for a, b, idx, moves, pair in t["matches"]:
        if a == "X":
            group = selected if b == axes[b[:-1]]["pick"] else rejected
            group[b].append(50*(pair[1][0]-pair[0][0]))
    assert len(selected) == len(rejected) == 4
    preferred, other = list(selected.values()), list(rejected.values())
    against_x = dict(preferred=estimate(preferred), other=estimate(other),
                     center=estimate(preferred+other),
                     half_gap=estimate(preferred+[[-v for v in row] for row in other]))
    return dict(ledger=digest("tournament.json.gz"), by_fitted_arms=by_type, axes=axes,
                native_signs_vs_X=against_x)


def divergence():
    data = load("first.json.gz")
    for name in ("M5.md", "divergence.py", "games.py", "arena.py"):
        assert digest(name) == data["pins"][name]
    samples = defaultdict(list)
    assert data["prices"]["pat"].keys() == data["prices"]["native"].keys()
    for name, idx, cluster, d, prefix, a, b in data["rows"]:
        if not prefix:
            assert a is b is None and d == 0
            continue
        values = {who: p[prefix+" "+a][1]-p[prefix+" "+b][1]
                  for who, p in data["prices"].items()}
        group = "price" if name == "price" else ("host" if name.startswith("host-") else "40/2")
        row = dict(g=cluster, contrast=name, idx=idx, game=d, ply=len(prefix.split())-9, **values)
        samples["all"].append(row)
        samples[group].append(row)
    # Post-plan sensitivity: all binary resolutions of the six cap draws.
    endpoints = []
    for awards in product((-.5, .5), repeat=len(data["caps"])):
        shifts = Counter()
        for (name, i, white), change in zip(data["caps"], awards, strict=True):
            shifts[name, i] += change
        rows = [dict(r, game=r["game"]+shifts[r["contrast"], r["idx"]]) for r in samples["all"]]
        endpoints.append(within(rows, "pat"))
    return dict(ledger=digest("first.json.gz"), seconds=data["seconds"],
                children=len(data["prices"]["pat"]), pairs=len(data["rows"]),
                pat_cap_ranges=[[min(v), max(v)] for v in zip(*endpoints)],
                samples={name: dict(n=len(rows), clusters=len({r["g"] for r in rows}),
                                    median_ply=st.median(r["ply"] for r in rows),
                                    pat=within(rows, "pat"), native=within(rows, "native"))
                         for name, rows in samples.items()})


def transfer():
    data = load("deep.json.gz")
    for f in ("M6.md", "transfer.py", "games.py", "arena.py", "audit.py", "screen.py",
              "forecasts.json.gz", "menu.json.gz", "ranking.json"):
        assert data["pins"][f] == digest(f)
    ref = load("forecasts.json.gz")
    assert data["builds"] == {k: v for k, v in ref["builds"].items() if k != "X"}
    assert ref["cap"] == 4096 and data["cap"] == 98304
    ids = list(range(3328))
    random.Random(321940).shuffle(ids)
    assert ids[1024:1088] == [r[2] for r in data["matches"]]
    games = [g for *_, pair in data["matches"] for g in pair]
    assert len(games) == 128 and sum(len(g[2]) for g in games) == data["audited"]
    results = {}
    for name, scores in ref["scores"].items():
        series, caps, wdl, signs = defaultdict(list), defaultdict(list), Counter(), {}
        for a, b, idx, prefix, pair in data["matches"]:
            family = a[:-1]
            assert a == family+"+" and b == family+"-"
            q = sign(scores, a, b)
            assert q
            signs[family] = "+" if q == 1 else "-"
            points = [g[0] if color == q else 1-g[0] for color, g in zip((1, -1), pair, strict=True)]
            wdl.update(points)
            series[family].append(50*(sum(points)-1))
            caps[family].append(25*sum(g[1] == "CAP" for g in pair))
        assert sorted(series) == ["bias", "consensus", "gain", "split"]

        def adjusted(direction):
            return estimate([[p+direction*c for p, c in zip(v, caps[k])] for k, v in series.items()])

        results[name] = dict(signs=signs, wdl=[wdl[v] for v in (1, .5, 0)],
                             margin=estimate(series.values()), adverse=adjusted(-1), favorable=adjusted(1),
                             family={k: estimate([v]) for k, v in series.items()},
                             fitted=estimate([series["consensus"], series["split"]]),
                             omit={k: estimate([series[j] for j in series if j != k]) for k in series})
    assert results["native"]["signs"] == dict(bias="-", consensus="-", gain="-", split="+")
    return dict(ledger=digest("deep.json.gz"), games=len(games), seconds=data["seconds"],
                replayed=data["replayed"], turns=data["audited"], nodes=sum(t[3] for g in games for t in g[2]),
                ends=dict(Counter(g[1] for g in games)), results=results)


if __name__ == "__main__":
    assert __debug__
    if "M4" in sys.argv:
        t = tournament()
        publish("ranking.json", t)
        publish("scope.json", scope())
        print(t["metrics"])
    if "M5" in sys.argv:
        d = divergence()
        publish("first.json", d)
        print(d)
    if "M6" in sys.argv:
        d = transfer()
        publish("deep.json", d)
        print(d["results"]["native"])
