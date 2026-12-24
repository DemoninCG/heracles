"""P17: replay adaptive scope selection against two sealed fixed compiler menus."""
from collections import Counter
import gzip
from itertools import permutations
from pathlib import Path
import sys
import tempfile
import time

import learn

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"overlap"))
import seal_overlap as archive
from seal_overlap import KEYS, d, digest, donors, forecast, hashes, load, o, read, relink, run, seal_groups

ROOT = archive.OUT.parent/"probes"
RECORDS = HERE/"evidence"
HASH = "b42dedb754c89b495daf32d2331e36d43089b6b04e8cc9075782fe9ac5674a7a"
BITS = len(d.KNOBS)
SPACE = range(len(KEYS))
SAME = learn.masks(BITS)
RULES = ("single", "information", "discount")


def inputs(collect):
    assert digest(archive.RECORDS/"hashes.json") == archive.HASH
    assert hashes(archive.RECORDS) == load(archive.RECORDS/"hashes.json")
    raw, _, _, costs = archive.inventory(archive.RECORDS)
    old = read(relink.evidence, "report")
    if collect:
        earlier = [d.original(k, old) for k in KEYS]
    else:
        template = gzip.decompress(o.trio.verified(run.seal_relink, "template.gz").read_bytes())
        files, _ = relink.products(template, KEYS)
        earlier = [o.decode(files[k]) for k in KEYS]
    assert all(o.describe(obj) == old["actual"][k] for obj, k in zip(earlier, KEYS))
    return {"P15": (earlier, {}), "P16": ([o.decode(raw[k]) for k in KEYS], costs)}


def finish(owners, queries):
    scopes = learn.maximal(owners)
    if len(scopes) == 2:
        return donors.pair(scopes, set(queries))[0]
    # Defensive fallback for a malformed inference on gated inputs.
    return sorted(set(queries) | forecast.factors.samples(scopes))


def infer(table, rule, check=False):
    seen = []
    def ask(i):
        assert i not in seen
        seen.append(i)
        return table[i]
    if rule == "single":
        probes, owners = learn.single(BITS, ask)
    else:
        probes, owners = learn.query(SAME, ask, rule == "discount")
        if check:
            learn.check_choices(SAME, table, rule == "discount", probes, owners)
    assert probes == seen
    return probes, owners


def one(columns, rule, check=False):
    table = list(zip(*columns, strict=True))
    probes, owners = infer(table, rule, check)
    row = dict(probes=probes)
    if owners is None:
        return dict(row, status="contradiction")
    chosen = finish(owners, probes)
    result = learn.validate(columns, owners, chosen)
    truth = tuple(map(learn.support, columns))
    if result["conflicts"]:
        status = "donor_conflict"
    elif result["wrong"]:
        status = "silent"
    else:
        status = "correct"
    return dict(row, status=status, chosen=chosen, owners=list(owners), wrong_scope=truth != owners, **result)


def real(objects, costs, names, columns):
    truth = tuple(map(learn.support, columns))
    distinct = [len(set(col)) for col in columns]
    assert all(n == 1 << m.bit_count() for m, n in zip(truth, distinct))
    scopes = {s: KEYS[m] for s, m in zip(names, truth) if m}
    stats = {}
    for policy in (*RULES, "supplied"):
        if policy == "supplied":
            owners, probes = truth, []
            chosen = finish(owners, probes)
        else:
            row = one(columns, policy, check=True)
            assert row["status"] == "correct" and not row["wrong_scope"] and not row["missing"]
            owners, probes, chosen = row["owners"], row["probes"], row["chosen"]
        fn = forecast.graft.prepare({k: objects[k] for k in chosen}, dict(zip(names, owners)))
        for k, obj in enumerate(objects):
            assert fn(k) == obj, (policy, k)
        stat = dict(probes=[KEYS[k] for k in probes], compiles=[KEYS[k] for k in chosen])
        if costs:
            stat.update(compile_cpu=round(sum(costs[KEYS[k]] for k in chosen), 3),
                        probe_cpu=round(sum(costs[KEYS[k]] for k in probes), 3))
        stats[policy] = stat
    return dict(scopes=scopes, functions=len(truth), distinct=sum(distinct), policies=stats)


def permutations_test(columns):
    groups = Counter()
    for bits in permutations(d.KNOBS):
        order = [sum(b for a, b in zip(d.KNOBS, bits) if i & a) for i in SPACE]
        groups[learn.canonical(columns, order)] += 1
    trials, summary = [], {}
    for cols, count in sorted(groups.items()):
        results = {}
        for rule in RULES:
            row = one(cols, rule)
            assert row["status"] == "correct" and not row["wrong_scope"] and not row["missing"]
            results[rule] = [len(row["probes"]), len(row["chosen"])]
        trials.append(dict(multiplicity=count, scopes=sorted({KEYS[m] for m in row["owners"] if m}), **results))
    n = sum(groups.values())
    assert n == 720
    for rule in RULES:
        freq, probe, score = Counter(), Counter(), Counter()
        for t in trials:
            p, total = t[rule]
            count = t["multiplicity"]
            freq[str(total)] += count
            probe[str(p)] += count
            baseline = t["single"][1]
            score["win" if total < baseline else "lose" if total > baseline else "tie"] += count
        def avg(c):
            return round(sum(int(v)*k for v, k in c.items())/n, 6)
        summary[rule] = dict(probes=dict(probe), totals=dict(freq), mean=avg(freq), mean_probes=avg(probe),
                             worst=max(map(int, freq)), vs_single=dict(score))
    return dict(permutations=n, unique=len(groups), summary=summary, trials=trials)


def gated(columns):
    tests = {}
    controls = {rule: one(columns, rule) for rule in RULES}
    for dependent, prerequisite in permutations(d.KNOBS, 2):
        order = [x if x & prerequisite else x & ~dependent for x in SPACE]
        cols = [tuple(c[i] for i in order) for c in columns]
        results = {}
        for rule in RULES:
            row = one(cols, rule)
            # Control: compile in the underlying space; apply the permission
            # before looking up any function. Do not train only on legal requests.
            base = controls[rule]
            for col, mask in zip(columns, base["owners"], strict=True):
                lookup = {i & mask: col[i] for i in base["chosen"]}
                assert all(lookup[order[x] & mask] == col[order[x]] for x in SPACE)
            record = dict(status=row["status"], probes=[KEYS[i] for i in row["probes"]])
            if "owners" in row:
                record.update(compiles=len(row["chosen"]), missed_images=row["missing"],
                              wrong_scope=row["wrong_scope"], conflicts=row["conflicts"])
                if not row["conflicts"]:
                    record.update(wrong=len(row["wrong"]), example=[KEYS[x] for x in row["wrong"][:1]])
            results[rule] = record
        tests[KEYS[dependent]+"<-"+KEYS[prerequisite]] = results
    summary = {}
    for rule in RULES:
        cases = [t[rule] for t in tests.values()]
        summary[rule] = dict(outcomes=dict(Counter(r["status"] for r in cases)),
                             wrong_scope=sum(r.get("wrong_scope", False) for r in cases),
                             missing=sum(r.get("missed_images", 0) > 0 for r in cases),
                             wrong_requests=sum(r.get("wrong", 0) for r in cases), revealed_errors=0)
    return dict(summary=summary, cases=tests)


def evaluate(collect):
    rows = {}
    for name, (objects, costs) in inputs(collect).items():
        images = [d.images(obj) for obj in objects]
        names = images[0]["order"]
        assert all(i["order"] == names and i["data"] == images[0]["data"] for i in images)
        columns = [tuple(i["normalized"][s] for i in images) for s in names]
        start = time.process_time()
        result = real(objects, costs, names, columns)
        aligned = time.process_time()
        perms = permutations_test(columns)
        varied = time.process_time()
        faults = gated(columns)
        stop = time.process_time()
        print(name, "CPU original, permutations, gated", *(round(x, 3) for x in
              (aligned-start, varied-aligned, stop-varied)), flush=True)
        print(result, perms["summary"], faults["summary"], flush=True)
        rows[name] = dict(original=result, relabel=perms, gated=faults)
    return dict(menus=rows, inputs=[seal_groups.HASH, relink.evidence.HASH, archive.HASH],
                methods={f.name: digest(f) for f in (HERE/"plan.md", HERE/"learn.py", archive.HERE/"donors.py",
                                                      archive.HERE/"graft.py", d.HERE/"discover.py")})


if __name__ == "__main__":
    o.guarded()
    ROOT.mkdir(parents=True, exist_ok=True)
    archive.OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["freeze"]:
        o.weave.init()
        assert not RECORDS.exists()
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            dest = Path(tmp)/"evidence"
            dest.mkdir()
            o.save(dest/"report.json", evaluate(True))
            o.save(dest/"hashes.json", hashes(dest))
            dest.rename(RECORDS)
            print("Probes manifest", digest(RECORDS/"hashes.json"))
    else:
        assert not sys.argv[1:]
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        assert load(RECORDS/"report.json") == evaluate(False)
