"""P16: lock object, resource and time forecasts, then run untouched compiler challenges."""
import sys
import time

import campaign as run
from campaign import HERE, INITIAL, KEYS, OUT, c, d, digest, lab, load, o, read, relink
sys.path.insert(0, str(HERE))
import factors
import graft
import seal_grid


def values(rows, sizes):
    return {int(k, 8): {**item["panel"]["prices"], **item["parts"], "text": sizes[k]}
            for k, item in rows.items()}


def layout():
    return read(seal_grid, "forecast")["layout"]


def aligned(rule, anchor, row):
    a, q = rule["a"], rule["q"]
    code = anchor["code"]+c.up(row["text"], a)-c.up(anchor["text"], a)
    data = rule["low"]+(rule["residue"]-code-rule["low"]) % q
    return dict(code=code, data=data, reloc=row["reloc"], total=rule["fixed"]+code+data+row["reloc"])


def forecast(spec, raw, observations):
    assert set(raw) == set(observations) == set(spec["training"])
    objects = {int(k, 8): o.decode(buf) for k, buf in raw.items()}
    scopes = spec["maximal"]
    assert set(objects) == factors.samples(scopes)
    sizes = {KEYS[i]: len(v["text"])//2 for i, v in objects.items()}
    table = values(observations, sizes)
    rule = layout()
    start = time.process_time_ns()
    prices = factors.project(table, range(len(KEYS)), scopes)
    estimates = {KEYS[i]: dict(fields=v, aligned=aligned(rule, table[0], v)) for i, v in prices.items()}
    priced = time.process_time_ns()
    synthesize = graft.prepare(objects, spec["owners"])
    joined = {i: synthesize(i) for i in range(len(KEYS))}
    finish = time.process_time_ns()
    for i, obj in joined.items():
        k = KEYS[i]
        if i in objects:
            assert obj == objects[i] and prices[i] == table[i]
        assert prices[i]["text"] == len(obj["text"])//2
        encoded = relink.encode(raw["00"], obj)
        assert o.decode(encoded) == obj
        estimates[k].update(description=o.describe(obj), emitted=o.sha(encoded))
    print("Pricing / graft CPU ns", priced-start, finish-priced, flush=True)
    weights = {KEYS[i]: w for i, w in factors.corrections(scopes).items()}
    return dict(methods={f: digest(HERE/f) for f in ("factors.py", "graft.py", "forecast.py",
                                                   "referee.md", "referee.py")},
                calibration=seal_grid.HASH, prices=estimates, weights=weights)


def challenge():
    lock = load(OUT/"protocol.json")
    assert lock == run.protocol()
    design = load(OUT/"design.json")
    assert design["protocol"] == digest(OUT/"protocol.json")
    spec = design["normalized"]
    files = run.compile_batch(INITIAL, lock, "single")
    assert run.infer({k: o.decode(v) for k, v in files.items()})["normalized"] == spec
    files.update(run.compile_batch([k for k in spec["training"] if k not in files], lock, "projections"))
    rows = load(OUT/"learn/observations.json")
    for k, row in rows.items():
        assert o.sha(files[k]) == row["record"]["object"]
        assert row["panel"]["protocol"] == digest(OUT/"design.json")
    data = forecast(spec, files, rows)
    data.update(design=digest(OUT/"design.json"), observed=o.fingerprint(rows))
    path = OUT/"predictions.json"
    if not path.exists():
        assert not (OUT/"remaining").exists()
    o.fixed(path, data)
    print("Locked", digest(path), "price weights", data["weights"], flush=True)
    held = run.compile_batch([k for k in KEYS if k not in files], lock, "remaining")
    wrong = [k for k, raw in held.items() if o.describe(o.decode(raw)) != data["prices"][k]["description"]]
    print("Object misses", wrong, flush=True)
    tests = run.trial(held, lock, "test")
    print("Size misses", [k for k, v in tests.items() if v["parts"] != data["prices"][k]["aligned"]])


if __name__ == "__main__":
    assert not sys.argv[1:]
    o.weave.init()
    challenge()
