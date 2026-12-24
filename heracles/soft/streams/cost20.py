"""Price generated regions independently, then separate local and surrounding compiler effects."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

from profile20 import HERE, OUT, LOCK, PLAYER, PROFILES, attribution, b, digest, folder, lab, load, observe
from play20 import KEY, control, protocol, save
from audit_contracts import hashes
import cost19
import restore_streams as game

RECORDS = HERE/"profiles"
HASH = "6f662f0feff2292cbd75c8abebf578b44a31faa74b9a213a024039e93f46a466"
RAYS = "94221f1cc0896ee2ed58a2918e4c6b111a4ae4fd8138d653609b3dcd13f0b5f5"


def predict(plan, scout, runs, k, s, i):
    """Independent whole-region price. DBRA falls through once per slider."""
    directions, reads, writes = scout["traffic"]["suites"][s]["rows"][i]
    if k == "leaf":
        return [2*writes, 16*writes]
    table = k == "walk"
    if i == runs["index"]:
        r = runs["suites"][s]
        assert (directions, reads, writes) == (r["directions"], directions+r["writes"], r["writes"])
        # load/extend step, copy origin and final DBRA. One add/test/branch
        # per read; both the entry and the last branch fall through on
        # each productive ray, two fewer clocks apiece.
        hits = 4*directions+3*reads+(5 if table else 2)*writes
        cost = 26*directions+4*r["calls"]+28*reads-4*r["filled"]+(34 if table else 16)*writes
    else:
        assert directions == reads
        width = int(plan["sites"][i]["bound"])
        entries, rest = divmod(directions, width)
        assert not rest
        # LEA once, TST/BNE each direction. On an empty cell: not
        # taken, materialize with MOVEQ/ADD then form the output.
        hits = entries+2*directions+(6 if table else 4)*writes
        cost = 12*entries+22*directions+(36 if table else 22)*writes
    return [hits, cost]


def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def measure(r, panel, s, start, size, windows):
    subset = r["suites"][s]
    assert r["disk"] == panel["build"]["disk"] and subset["trace"] == panel["suites"][s]["trace"]
    mapping = attribution.economy.identify(r)
    targets = {}
    counts = {str(w["index"]): [0, 0] for w in windows}
    for w in windows:
        for j in range(w["begin"], w["end"], 2):
            assert j not in targets and j < size
            targets[j] = str(w["index"])
    counts.update(shell=[0, 0], other=[0, 0])
    correction = Counter()
    for key, (word, hits, clocks) in subset["counts"].items():
        pc = int(key)
        symbol, _, opcode = mapping[pc]
        assert opcode == word
        attribution.economy.budget(pc, word, hits, clocks)
        j = pc-start
        assert (symbol == "movegen_quiet") == (0 <= j < size)
        group = targets.get(j, "shell" if 0 <= j < size else "other")
        counts[group][0] += hits
        counts[group][1] += clocks
        if word in attribution.branch.ZERO:
            correction[group] += 10*(hits-clocks//8)
    assert sum(v[1] for v in counts.values()) == subset["clocks"]
    return dict(counts=counts, correction=dict(correction),
                instrument_ticks=subset["ticks"], stock_ticks=panel["suites"][s]["ticks"])


def totals(suites):
    all_costs = Counter()
    for row in suites.values():
        all_costs.update({k: v[1] for k, v in row["counts"].items()})
    templates = sum(c for k, c in all_costs.items() if k.isdecimal())
    shell = all_costs["shell"]
    return dict(injected=templates, shell=shell, quiet=templates+shell, other=all_costs["other"],
                engine=sum(all_costs.values()), correction=sum(sum(r["correction"].values()) for r in suites.values()))


def summary(table, choice, plan, runs):
    def diff(weights):
        answer = {field: sum(w*table[k]["total"][field] for k, w in weights.items())
                  for field in table["base"]["total"]}
        answer["ticks"] = sum(w*table[k]["ticks"] for k, w in weights.items())
        answer["residual"] = round(answer["ticks"]-answer["engine"]/lab.TICK, 3)
        return answer
    savings = {k: diff({"base": 1, k: -1}) for k in plan["arms"]}
    assert {k: v["ticks"] for k, v in savings.items()} == choice["saved"]
    singles = [k for k in savings if k.startswith("one")]
    group = diff({"base": 1-len(singles), "joint": -1, **dict.fromkeys(singles, 1)})
    permissions = diff(dict(base=-1, joint=-1, walk=1, leaf=1))
    write = diff(dict(walk=1, joint=-1))
    assert group["ticks"] == choice["group_surplus"] and permissions["ticks"] == choice["permission_surplus"]
    assert write["injected"] == sum(row["saved"] for row in plan["costs"])
    wrong = dict(taken=4*sum(r["filled"] for r in runs["suites"].values()),
                 lost_copy=4*sum(r["writes"] for r in runs["suites"].values()))
    assert min(wrong.values()) > 0
    ranked = sorted(singles, key=lambda k: (-savings[k]["quiet"], k))
    for k, row in table.items():
        for s, sample in row["suites"].items():
            reference = table["base"]["suites"][s]
            assert sample["counts"]["other"] == reference["counts"]["other"]
            assert sample["correction"] == reference["correction"]
            if k.startswith("one"):
                group_id = k[3:]
                assert sample["counts"][group_id] == table["joint"]["suites"][s]["counts"][group_id]
    return dict(savings=savings, group_surplus=group, permission_surplus=permissions, write=write,
                negative_controls=wrong, predicted=plan["order"], stock=choice["single_order"],
                function=[int(k[3:]) for k in ranked])


def report(root, evidence, collect=False, subset=None):
    assert digest(evidence/"protocol.json") == LOCK and load(evidence/"protocol.json") == protocol(evidence)
    assert digest(root/"rays.json") == RAYS
    runs = load(root/"rays.json")
    plan, choice, scout = [load(evidence/(k+".json")) for k in ("plan", "choice", "scout")]
    old = cost19.RECORDS
    assert digest(old/"hashes.json") == cost19.HASH and hashes(old) == load(old/"hashes.json")
    baseline = unpack(old/(KEY+".json.gz"))
    meta = baseline["metadata"]
    assert meta["instrument"] == digest(observe.HERE/"observe.py")
    index = [int(a) for a, v in baseline["code"].items() if v[0] == "movegen_quiet"]
    table = {}
    for key in ["base", *(subset or plan["arms"])]:
        if key == "base":
            r = baseline
            panel = control(PLAYER)["panel"]
            # The function entry is always executed; the upper bound
            # is the size of the independently matched C reference.
            start, size, windows = min(index), 1624, []
            if evidence != OUT:
                original = load(evidence/(PLAYER+"-parent.json"))
                assert (start, size) == (original["start"], original["signature"]["size"])
        else:
            name = PLAYER+"-"+key
            row = load(OUT/(PLAYER+"-p1-P20-"+key)/"measured.json" if evidence == OUT
                       else evidence/(name+"-panel.json"))
            panel = row["panel"]
            path = root/(key+".json.gz")
            if collect:
                shutil.copyfile(PROFILES/path.name, path)
            r = unpack(path)
            assert r["metadata"] == meta
            start = r["start"]
            link = row["links"]["windows"]
            size, windows = link["size"], link["windows"]
            if evidence != OUT:
                assert start == load(evidence/(name+"-linked.json"))["start"]
            if collect:
                attribution.economy.validate(folder(PLAYER, key), r)
        suites = {}
        for s in lab.PANEL:
            assert runs["suites"][s]["trace"] == panel["suites"][s]["trace"]
            result = measure(r, panel, s, start, size, windows)
            for i in plan["arms"].get(key, []):
                estimate = predict(plan, scout, runs, key, s, i)
                observed = result["counts"][str(i)]
                assert observed == estimate, (key, i, s, observed, estimate)
            suites[s] = result
        table[key] = dict(ticks=panel["ticks"], total=totals(suites), suites=suites)
        print(key, table[key]["total"], flush=True)
    if subset:
        return
    data = summary(table, choice, plan, runs)
    code = Path(__file__).read_bytes().replace(f'HASH = "{HASH}"'.encode(), b'HASH = "unsealed"')
    return dict(protocol=LOCK, base=cost19.HASH, table=table, contrasts=data,
                checker=hashlib.sha256(code).hexdigest(),
                files={f: digest(HERE/f) for f in ("attribution.md", "rays20.py", "profile20.py")})


if __name__ == "__main__":
    b.weave.guarded()
    lab.OUT = OUT
    if sys.argv[1:2] == ["check"]:
        assert len(sys.argv) > 2
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)
            shutil.copyfile(OUT/"rays.json", root/"rays.json")
            report(root, OUT, True, sys.argv[2:])
    else:
        evidence = game.RECORDS
        assert digest(evidence/"hashes.json") == game.HASH and hashes(evidence) == load(evidence/"hashes.json")
        if sys.argv[1:] == ["freeze"]:
            assert not RECORDS.exists()
            with tempfile.TemporaryDirectory(dir=OUT) as tmp:
                root = Path(tmp)/"profiles"
                root.mkdir()
                shutil.copyfile(OUT/"rays.json", root/"rays.json")
                data = report(root, evidence, True)
                save(root/"report.json", data)
                save(root/"hashes.json", hashes(root))
                root.rename(RECORDS)
                print("P20b", digest(RECORDS/"hashes.json"), data["contrasts"])
        else:
            assert not sys.argv[1:]
            assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
            assert report(RECORDS, evidence) == load(RECORDS/"report.json")
