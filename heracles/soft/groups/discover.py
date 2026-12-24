"""Infer a factor graph from opaque one-edit compiler artifacts, then challenge it."""
from bisect import bisect_right
from contextlib import closing
from itertools import combinations
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"portfolio"))
import portfolio as p
from portfolio import PLAYER, digest, grid, lab, load, o, read, seal_relink

OUT = p.OUT.parent/"groups"
MASK = 63
KNOBS = [1 << i for i in range(MASK.bit_length())]
KEYS = [f"{k:02o}" for k in range(MASK+1)]
INITIAL = [KEYS[k] for k in (0, *KNOBS)]
KNOWN = o.LINKED


def images(obj):
    """Canonicalize moves of a whole function. Retain internal targets and import identities."""
    text = bytes.fromhex(obj["text"])
    names = sorted(obj["functions"], key=lambda n: obj["functions"][n][0])
    starts = [obj["functions"][n][0] for n in names]
    assert starts[0] == 0 and len(set(starts)) == len(names)
    def target(pos):
        assert 0 <= pos < len(text)
        i = bisect_right(starts, pos)-1
        return names[i], pos-starts[i]
    refs = {n: [] for n in names}
    for pos, name, add in obj["relocs"]:
        owner, off = target(pos)
        refs[owner].append([off, name, add])
    raw, normalized = {}, {}
    for s, start, stop in zip(names, starts, starts[1:]+[len(text)], strict=True):
        body = text[start:stop]
        shape = obj["functions"][s][1:]
        assert len(body) >= shape[0]
        raw[s] = o.fingerprint([shape, body.hex(), refs[s]])
        new = bytearray(body)
        symbolic = []
        for at, label, add in refs[s]:
            assert at+4 <= len(body)
            symbolic.append([at, label, target(add) if label == ".text" else add])
        for i in range(0, len(body)-3, 2):
            if body[i:i+2] == b"\x4e\xba":
                location = start+i+2+int.from_bytes(body[i+2:i+4], "big", signed=True)
                assert location in starts
                new[i+2:i+4] = bytes(2)
                symbolic.append([i+2, "call", target(location)])
        normalized[s] = o.fingerprint([shape, new.hex(), symbolic])
    data = obj["data"]
    allocated = dict(data, symbols={k: v for k, v in data["symbols"].items() if v[0]})
    return dict(order=names, data=o.fingerprint(allocated), raw=raw, normalized=normalized)


def components(changes):
    groups = []
    for bit in KNOBS:
        effect = set(changes[KEYS[bit]])
        group = bit
        for other, touched in list(groups):
            if not effect.isdisjoint(touched):
                group |= other
                effect.update(touched)
                groups.remove((other, touched))
        groups.append((group, effect))
    return sorted(group for group, _ in groups)


def design(groups):
    return [k for i, k in enumerate(KEYS) if any(i & g == i for g in groups)]


def learn(rows):
    assert set(rows) == set(INITIAL)
    base = rows["00"]
    assert all(v["order"] == base["order"] and v["data"] == base["data"] for v in rows.values())
    model = {}
    for field in ("raw", "normalized"):
        changes = {k: [s for s in base["order"] if v[field][s] != base[field][s]] for k, v in rows.items()}
        groups = components(changes)
        model[field] = dict(changes=changes, groups=groups, training=design(groups))
    balanced = {}
    for choice in combinations(KNOBS[1:], 2):
        a = sum(choice)+KNOBS[0]
        g = sorted([a, MASK ^ a])
        balanced["+".join(KEYS[i] for i in g)] = g
    assert len(balanced) == 10
    methods = dict(individual=KNOBS, detected=model["normalized"]["groups"], **balanced)
    training = {n: design(g) for n, g in methods.items()}
    training["quadratic"] = [k for i, k in enumerate(KEYS) if i.bit_count() <= 2]
    return dict(functions=len(base["order"]), features=model, methods=methods, training=training)


def predict(groups, train):
    assert set(train) == set(design(groups))
    return {k: {s: train["00"][s]+sum(train[KEYS[i & g]][s]-train["00"][s] for g in groups)
                for s in lab.PANEL} for i, k in enumerate(KEYS)}


def check_images(rows, plan):
    """Does any unseen combination depend on a group we missed?"""
    base = rows["00"]
    result = {}
    for field, spec in plan["features"].items():
        owners = {}
        for bit in KNOBS:
            group, = [g for g in spec["groups"] if g & bit]
            for name in spec["changes"][KEYS[bit]]:
                assert owners.setdefault(name, group) == group
        wrong = {}
        for i, k in enumerate(KEYS):
            assert rows[k]["order"] == base["order"] and rows[k]["data"] == base["data"]
            missed = [name for name in base["order"] if rows[k][field][name] !=
                      rows[KEYS[i & owners.get(name, 0)]][field][name]]
            if missed:
                wrong[k] = missed
        result[field] = dict(owners=owners, wrong=wrong)
    return result


def original(k, inputs):
    path = o.existing(k) if k in KNOWN else o.WORK/(k+".obj")
    assert digest(path) == inputs["inputs"][k]
    body = o.decode(path.read_bytes())
    assert o.describe(body) == inputs["actual"][k]
    return body


def protocol(plan, records):
    return dict(files={name: digest(HERE/name) for name in ("discover.py", "plan.md")},
                compiled=grid.relink.evidence.HASH, emitted=seal_relink.HASH, panels=p.bundle.callers.HASH,
                helpers=digest(p.HERE/"portfolio.py"), disks={k: v["disk"] for k, v in records.items()},
                known=KNOWN, design=plan)


def measure(key, record, tasks, lock):
    d = grid.relink.ROOT/"result/joined"/key
    seal_relink.check_disk(d, record)
    if key in KNOWN:
        old = p.baseline(key)
        assert old["build"]["application"] == record["application"]
        ref = o.folder(PLAYER, key)/"mac.dsk"
        assert digest(ref) == old["build"]["disk"]
        seal_relink.match((d/"mac.dsk").read_bytes(), ref.read_bytes())
        return {s: t["ticks"] for s, t in old["suites"].items()}
    path = OUT/(key+".json")
    if not path.exists():
        start = time.monotonic()
        with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), core="jit")) as worker:
            assert worker.tt_bytes == 2097152
            prices = {}
            for s, (n, lines, rows) in tasks.items():
                lab.bench.guest.REF[s] = rows
                prices[s] = lab.bench.guest.drive(worker, s, n, lines)
        assert digest(d/"mac.dsk") == record["disk"]
        o.save(path, dict(key=key, disk=record["disk"], prices=prices, protocol=lock,
                          wall=time.monotonic()-start, tt=worker.tt_bytes))
        print(key, sum(prices.values()), flush=True)
    row = load(path)
    assert row["key"] == key and row["disk"] == record["disk"] and row["protocol"] == lock
    return row["prices"]


def run():
    o.weave.init()
    OUT.mkdir(exist_ok=True)
    inputs = read(grid.relink.evidence, "report")
    assert KEYS == o.KEYS
    start = time.process_time_ns()
    first = {k: images(original(k, inputs)) for k in INITIAL}
    plan = learn(first)
    print("Object discovery CPU ns", time.process_time_ns()-start, plan["features"], flush=True)
    records = read(seal_relink, "report")["joined"]["rows"]
    o.fixed(OUT/"protocol.json", protocol(plan, records))
    lock = digest(OUT/"protocol.json")
    print("Locked", lock, flush=True)
    rows = {k: first[k] if k in first else images(original(k, inputs)) for k in KEYS}
    o.fixed(OUT/"validation.json", check_images(rows, plan))
    tasks = p.references()
    train = {k: measure(k, records[k], tasks, lock) for k in plan["training"]["detected"]}
    estimate = predict(plan["methods"]["detected"], train)
    o.fixed(OUT/"forecast.json", dict(protocol=lock, training=train, predicted=estimate))
    print("Frozen", digest(OUT/"forecast.json"), flush=True)
    for k in KEYS:
        if k not in train:
            measure(k, records[k], tasks, lock)


if __name__ == "__main__":
    assert not sys.argv[1:]
    run()
