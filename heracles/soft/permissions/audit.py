"""Check discovery, edge cover and calibration rank independently on all fixed menus."""
from collections import Counter
from functools import cache
from itertools import combinations, permutations
import json
import lzma
from pathlib import Path
import sys
import tempfile
import time

import design

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"probes"))
import experiment as prior
from experiment import KEYS, SPACE, archive, d, digest, forecast, hashes, learn, load, o, read, run, seal_groups

ROOT = archive.OUT.parent/"permissions"
RECORDS = HERE/"evidence"
HASH = "1b317afafb9605fdcc484b065ec1a4452cdacb13459bf9af17070ec24019f3fd"
RULES = ("sequential", "adaptive")


def permissions(bits):
    yield "plain", {}
    for x, y in permutations(bits, 2):
        yield "single", {x: y}
    for b in bits:
        others = [x for x in bits if x != b]
        for x, y in combinations(others, 2):
            yield "and", {b: x | y}
            yield "shared", {x: b, y: b}
    for a, b in combinations(bits, 2):
        for x, y in permutations((k for k in bits if k not in (a, b)), 2):
            yield "disjoint", {a: x, b: y}


def rank(edges, ids):
    pivots = {}
    for i in ids:
        a, b = edges[i]
        value = (1 << a[1]) | (1 << (len(KEYS)+b[1]))
        while value:
            j = value.bit_length()
            if j in pivots:
                value ^= pivots[j]
            else:
                pivots[j] = value
                break
    return len(pivots)


def cover(edges, paid):
    """Independent exact set cover, ignoring which side has which state."""
    needed = set().union(*edges.values())-set().union(*(edges[i] for i in paid))
    incidence = Counter(v for edge in edges.values() for v in edge)
    names = sorted(needed, key=lambda v: (incidence[v], v))
    rows = {sum(1 << j for j, v in enumerate(names) if v in e) for e in edges.values()}
    options = {1 << j: [r for r in rows if r & (1 << j)] for j in range(len(names))}

    @cache
    def best(uncovered):
        if not uncovered:
            return 0
        return 1+min(best(uncovered & ~r) for r in options[uncovered & -uncovered])
    result = best((1 << len(names))-1)
    best.cache_clear()
    return result


def observations():
    links = read(run.seal_relink, "report")["joined"]["rows"]
    prices, _ = seal_groups.panel_prices(seal_groups.RECORDS, False, links)
    p16 = read(archive, "screens")
    def menu(p, sizes):
        return {i: tuple(p[k][s] for s in d.lab.PANEL) for i, k in enumerate(KEYS)}, [sizes[k] for k in KEYS]
    return dict(P15=menu(prices, {k: v["resource_bytes"] for k, v in links.items()}),
                P16=menu({k: r["panel"]["prices"] for k, r in p16.items()},
                         {k: r["parts"]["total"] for k, r in p16.items()}))


def accuracy(edges, basis, actual, sizes):
    estimate = design.price(edges, {i: actual[i] for i in basis})
    def compare(data):
        t = {k: sum(data[k]) for k in edges}
        ranks = {(a, b) for a, b in combinations(edges, 2) if (t[a], sizes[a], a) < (t[b], sizes[b], b)}
        passed = {(a, b) for a, b in permutations(edges, 2) if 500*t[a] <= 499*t[b] and
                  all(x < y for x, y in zip(data[a], data[b]))}
        return t, ranks, passed
    t, order, gates = compare(actual)
    p, predicted, passes = compare(estimate)
    errors = [abs(t[k]-p[k]) for k in edges if k not in basis]
    return dict(held=len(errors), ticks=sum(errors), worst=max(errors, default=0),
                reversals=len(order ^ predicted), false_pass=len(passes-gates), false_refusal=len(gates-passes),
                directions=len(edges)*(len(edges)-1))


def trial(kind, truth, columns, parts, costs, first, adaptive):
    def apply(x):
        return sum(b for b in d.KNOBS if x & b and (b not in truth or (x | truth[b]) == x))
    index = list(map(apply, SPACE))
    requests = []
    def query(x):
        requests.append(x)
        return tuple(c[index[x]] for c in columns)
    probes, rules, owners = design.discover(d.KNOBS, query, adaptive)
    assert probes == requests and rules == truth
    assert [design.effective(x, rules) for x in SPACE] == index
    assert owners == parts["support"]
    legal = set(index)
    edges = design.graph(legal, learn.maximal(owners))
    assert len(set(edges.values())) == len(edges)
    paid = {index[x] for x in probes}
    extra = design.donors(edges, paid)
    oracle = cover(edges, paid)
    assert oracle == len(extra) and extra.isdisjoint(paid)
    got = paid | extra
    for col, mask in zip(columns, owners):
        table = {k & mask: col[k] for k in got}
        assert all(table[i & mask] == col[i] for i in index)
    if first:
        objects = parts["objects"]
        fn = forecast.graft.prepare({i: objects[i] for i in sorted(got)}, dict(zip(parts["names"], owners)))
        assert all(fn(i) == objects[i] for i in legal)

    basis = design.forest(edges, paid)
    rank_all = rank(edges, edges)
    rank_seen = rank(edges, paid)
    assert rank(edges, basis) == len(basis) == rank_all
    assert len(paid.intersection(basis)) == rank_seen
    assert set().union(*(edges[i] for i in basis)) == set().union(*edges.values())
    after = design.forest(edges, got)
    assert len(after) == rank_all and len(got.intersection(after)) == rank(edges, got)
    joint = len(probes)+len(set(basis)-paid)
    staged = len(probes)+len(extra)+len(set(after)-got)
    assert joint <= staged and joint == len(probes)+rank_all-rank_seen
    return dict(probes=[KEYS[x] for x in probes], aliases=len(probes)-len(paid),
                code=[KEYS[x] for x in sorted(extra)], timing=[KEYS[x] for x in basis], rank_seen=rank_seen,
                counts=dict(discover=len(probes), code=len(probes)+oracle, joint=joint, staged=staged,
                            all_compiles=len(probes)+len(legal-paid), panels=len(basis), all_panels=len(legal)),
                errors=accuracy(edges, basis, *costs))


def summarize(cases):
    result = {}
    for rule in RULES:
        rows = [x[rule] for x in cases]
        counts = {}
        for name in rows[0]["counts"]:
            values = [r["counts"][name] for r in rows]
            counts[name] = dict(total=sum(values), mean=round(sum(values)/len(rows), 5),
                                low=min(values), high=max(values))
        errors = {key: sum(r["errors"][key] for r in rows) for key in rows[0]["errors"]}
        errors["worst"] = max(r["errors"]["worst"] for r in rows)
        errors["mae"] = round(errors["ticks"]/errors["held"], 5) if errors["held"] else None
        result[rule] = dict(counts=counts, errors=errors, aliases=sum(r["aliases"] for r in rows))
    wins = {}
    for name in ("discover", "code", "joint"):
        diffs = [row["sequential"]["counts"][name]-row["adaptive"]["counts"][name] for row in cases]
        wins[name] = dict(win=sum(x > 0 for x in diffs), tie=diffs.count(0), lose=sum(x < 0 for x in diffs),
                          saved=sum(diffs), worst=min(diffs), best=max(diffs))
    return dict(n=len(cases), adaptive_vs_sequential=wins, **result)


def evaluate():
    assert digest(prior.RECORDS/"hashes.json") == prior.HASH
    assert hashes(prior.RECORDS) == load(prior.RECORDS/"hashes.json")
    menus = prior.inputs(False)
    costs = observations()
    examples = list(permissions(d.KNOBS))
    assert len(set(tuple(sorted(t.items())) for _, t in examples)) == len(examples) == 331
    records, summaries = {}, {}
    for name, (objects, _) in menus.items():
        start = time.process_time()
        images = [d.images(obj) for obj in objects]
        names = images[0]["order"]
        columns = [tuple(i["normalized"][s] for i in images) for s in names]
        support = tuple(map(learn.support, columns))
        assert all(len(set(col)) == 1 << m.bit_count() for col, m in zip(columns, support))
        parts = dict(objects=objects, support=support, names=names)
        cases, kinds = [], set()
        for kind, truth in examples:
            rows = {rule: trial(kind, truth, columns, parts, costs[name], kind not in kinds, rule == "adaptive")
                    for rule in RULES}
            kinds.add(kind)
            cases.append(dict(family=kind, need={KEYS[b]: KEYS[p] for b, p in truth.items()}, **rows))
        records[name] = cases
        table = {kind: summarize([t for t in cases if t["family"] == kind]) for kind in sorted(kinds)}
        table["all"] = summarize(cases)
        summaries[name] = table
        print(name, "CPU s", round(time.process_time()-start, 3), table["all"], flush=True)
    return dict(inputs=[prior.HASH, archive.HASH, seal_groups.HASH],
                methods={str(f.relative_to(HERE.parent)): digest(f) for f in
                         (HERE/"plan.md", HERE/"design.py", prior.HERE/"learn.py", archive.HERE/"graft.py")},
                results=summaries), records


if __name__ == "__main__":
    o.guarded()
    ROOT.mkdir(parents=True, exist_ok=True)
    archive.OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["freeze"]:
        assert not RECORDS.exists()
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            store = Path(tmp)/"evidence"
            store.mkdir()
            summary, details = evaluate()
            o.save(store/"report.json", summary)
            (store/"cases.json.xz").write_bytes(lzma.compress(json.dumps(details).encode(), preset=2))
            o.save(store/"hashes.json", hashes(store))
            store.rename(RECORDS)
            print("Permission manifest", digest(RECORDS/"hashes.json"))
    else:
        assert not sys.argv[1:]
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        summary, details = evaluate()
        assert load(RECORDS/"report.json") == summary
        assert json.loads(lzma.decompress((RECORDS/"cases.json.xz").read_bytes())) == details
