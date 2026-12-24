"""Audit every P16 compiler result, installed disk and decision, then replay offline."""
import gzip
import lzma
from pathlib import Path
import shutil
import sys
import tempfile

import forecast
from forecast import HERE, INITIAL, KEYS, OUT, c, d, digest, lab, load, o, read, relink, run, seal_grid
import donors
import referee
import score
import seal_groups
from audit_contracts import hashes

LOCK = "177f4a5d6e3375dc6eb73b197398b712e35de75d673395aa1d3287a40d573e26"
DESIGN = "3252da330895048d7990470c7647fe13b18d85540fb35253564ae4074e753451"
FORECAST = "bb8bb5fcd99afda7d23550b7cfc3c55e8ed6bf5c85ee66534bc0c4754b3b8e69"
RECORDS = HERE/"evidence"
HASH = "ee451e25f704ea0c4507d1dbc477cfc0f42162ac42bf3ad84c44aa84875218cb"


def capture(root):
    for file in ("protocol.json", "design.json", "predictions.json"):
        shutil.copyfile(OUT/file, root/file)
    assert run.protocol() == load(root/"protocol.json")
    builds, screens = {}, {}
    data = bytearray()
    for batch in ("single", "projections", "remaining"):
        for k, row in load(OUT/batch/"builds.json").items():
            assert k not in builds
            file = OUT/batch/(k+".obj")
            raw = file.read_bytes()
            assert o.sha(raw) == row["object"]
            relink.evidence.actual(file, o.decode(raw))
            builds[k] = dict(row, batch=batch, length=len(raw))
            data.extend(raw)
    # Keep the originals (no template disk or ROM) so replay can retest
    # coupling and object generation without treating a prediction as truth.
    (root/"originals.xz").write_bytes(lzma.compress(bytes(data), preset=2))
    o.save(root/"builds.json", builds)
    for batch in ("learn", "test"):
        folder = OUT/batch
        observations = load(folder/"observations.json")
        for k, row in observations.items():
            assert k not in screens
            directory = folder/k
            run.seal_relink.check_disk(directory, row["record"])
            assert row["parts"] == c.parts(directory)
            if k == "00":
                assert row["panel"] == run.screen(k, directory, row, DESIGN, None)
            else:
                assert row["panel"] == load(directory/"panel.json")
            screens[k] = row
    o.save(root/"screens.json", screens)


def sources(root):
    assert digest(root/"protocol.json") == LOCK
    assert digest(root/"design.json") == DESIGN
    assert digest(root/"predictions.json") == FORECAST
    protocol = load(root/"protocol.json")
    assert protocol["parent"] == run.base.HASH and protocol["compiler"] == o.FLAGS
    prior = read(run.seal_relink, "protocol")
    assert protocol["sys6"] == prior["sys6"]
    assert protocol["common"][str(relink.COMMON[0])] == prior["common"][str(relink.COMMON[0])]
    assert digest(seal_grid.RECORDS/"hashes.json") == seal_grid.HASH
    assert hashes(seal_grid.RECORDS) == load(seal_grid.RECORDS/"hashes.json")
    original = seal_grid.raw(seal_grid.RECORDS)
    assert protocol["common"][str(relink.COMMON[1])] == original["builds"]["rv"]["object"]
    modules = [HERE, d.HERE, d.p.HERE, o.HERE]
    for name, sha in protocol["files"].items():
        assert any((path/name).is_file() and digest(path/name) == sha for path in modules)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = run.base.extract(run.PLAYER, Path(tmp)/"src")
        text = (src/"engine/search.c").read_text()
        assert flags == o.FLAGS.split()[6:-1]
        assert protocol["groups"] == run.options(text)
        for k in KEYS:
            edited = run.variant(text, protocol["groups"], k)
            assert protocol["sources"][k] == o.sha(edited.encode())
    parent = read(run.base, run.PLAYER+"-checked")["panel"]
    assert all(v == parent[s] for s, v in protocol["inputs"].items())
    base = original["rows"]["77rv"]["record"]
    return protocol, parent, base


def inventory(root):
    protocol, parent, base = sources(root)
    builds = load(root/"builds.json")
    rows = load(root/"screens.json")
    assert set(builds) == set(rows) == set(KEYS)
    data = lzma.decompress((root/"originals.xz").read_bytes())
    pos, files, costs = 0, {}, {}
    for k, info in builds.items():
        end = pos+info["length"]
        files[k] = data[pos:end]
        pos = end
        assert info["source"] == protocol["sources"][k]
        record, panel = rows[k]["record"], rows[k]["panel"]
        assert o.sha(files[k]) == info["object"] == record["object"]
        costs[k] = round(sum(info["times"][:2]), 3)
        assert costs[k] > 0 and sum(record["times"][:2]) > 0
        assert record["resource_bytes"] == rows[k]["parts"]["total"] <= 157184
        assert panel["key"] == k and panel["disk"] == record["disk"] and panel["protocol"] == DESIGN
        assert set(panel["prices"]) == set(lab.PANEL) and min(panel["prices"].values()) > 0
        if k == "00":
            assert panel["reused"] == parent["build"]["disk"]
            assert panel["prices"] == {s: r["ticks"] for s, r in parent["suites"].items()}
            assert all(base[s] == record[s] for s in ("normalized", "application", "resource_bytes"))
            assert info["object"] == read(relink.evidence, "report")["inputs"]["77"]
        else:
            assert panel["wall"] > 0 and panel["tt"] == 2097152
    assert pos == len(data)
    return files, builds, rows, costs


def calibration():
    control = read(seal_groups, "report")["estimators"]["detected"]
    data = read(seal_groups, "forecast")
    prices, _ = seal_groups.panel_prices(seal_groups.RECORDS, False,
                                         read(run.seal_relink, "report")["joined"]["rows"])
    judged = referee.evaluate(data["predicted"], prices, data["training"], control)
    report = read(relink.evidence, "report")
    template = gzip.decompress(o.trio.verified(run.seal_relink, "template.gz").read_bytes())
    # P9d regenerates all decoded originals, with hashes independently checked in P9c.
    files, _ = relink.products(template, KEYS)
    assert all(o.describe(o.decode(v)) == report["actual"][k] for k, v in files.items())
    costs = {k: sum(v["times"][:2]) for k, v in report["compile"].items()}
    paired = donors.evaluate(files, report["actual"], read(run.seal_relink, "protocol")["emitted"], costs)
    return control, dict(manifest=seal_groups.HASH, referee=judged, donors=paired)


def evaluate(root):
    raw, builds, rows, costs = inventory(root)
    design = load(root/"design.json")
    first = {k: o.decode(raw[k]) for k in INITIAL}
    assert design == dict(protocol=LOCK, **run.infer(first))
    spec = design["normalized"]
    train = spec["training"]
    for k, row in builds.items():
        assert row["batch"] == ("single" if k in INITIAL else "projections" if k in train else "remaining")
    training = {k: rows[k] for k in train}
    pred = forecast.forecast(spec, {k: raw[k] for k in train}, training)
    assert dict(pred, design=DESIGN, observed=o.fingerprint(training)) == load(root/"predictions.json")
    objects = {k: o.decode(buf) for k, buf in raw.items()}
    actual = {k: o.describe(v) for k, v in objects.items()}
    images = {k: d.images(obj) for k, obj in objects.items()}
    assert all((v["order"], v["data"]) == (images["00"]["order"], images["00"]["data"]) for v in images.values())
    missed = {k: [name for name in v["normalized"] if v["normalized"][name] !=
              images[KEYS[int(k, 8) & spec["owners"].get(name, 0)]]["normalized"][name]]
              for k, v in images.items()}
    bad = [k for k in KEYS if actual[k] != pred["prices"][k]["description"]]
    assert not any(missed.values()) and not bad, (bad, missed)
    emit = {k: o.sha(relink.encode(raw["00"], obj)) for k, obj in objects.items()}
    assert all(emit[k] == pred["prices"][k]["emitted"] for k in KEYS)
    stats = score.evaluate(spec, rows, pred["prices"])
    control, old = calibration()
    proposed = {k: {s: v["fields"][s] for s in lab.PANEL} for k, v in pred["prices"].items()}
    price = {k: r["panel"]["prices"] for k, r in rows.items()}
    judged = referee.evaluate(proposed, price, train, control)
    paired = donors.evaluate(raw, actual, emit, costs)
    assert not paired["mismatches"] and not old["donors"]["mismatches"]
    charges = {}
    for name, keys in (("training", train), ("tests", sorted(set(KEYS)-set(train)))):
        charges[name] = dict(compiler_cpu=round(sum(costs[k] for k in keys), 3),
                             link_cpu=round(sum(sum(rows[k]["record"]["times"][:2]) for k in keys), 3),
                             panel_wall=round(sum(rows[k]["panel"].get("wall", 0) for k in keys), 3))
    print("Charges", charges, "donors", paired)
    print(stats["scope"], "leaders", stats["leaders"], stats["ranked"][:4])
    for name in ("individual", "quadratic", "detected"):
        row = stats["models"][name]
        print(name, row["held"], row["decisions"], row["mistaken_pass"], row["mistaken_refusal"])
    print("Sizes", stats["sizes"])
    print("Referee", judged["outside"], judged["upfront"],
          [(n, len(judged[n]["reveals"]), judged[n]["final"]) for n in ("ambiguous", "fast")], flush=True)
    return dict(locks=[LOCK, DESIGN, FORECAST], objects=len(actual), emitted=len(set(emit.values())),
                applications=len({v["record"]["application"] for v in rows.values()}),
                methods={n: digest(HERE/n) for n in ("donors.py", "score.py")}, charges=charges,
                calibration=old, referee=judged, paired=paired, scores=stats)


if __name__ == "__main__":
    o.guarded()
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["freeze"]:
        o.weave.init()
        assert not RECORDS.exists()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            capture(root)
            o.save(root/"report.json", evaluate(root))
            o.save(root/"hashes.json", hashes(root))
            root.rename(RECORDS)
            print("Overlap manifest", digest(RECORDS/"hashes.json"))
    else:
        assert not sys.argv[1:]
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        assert evaluate(RECORDS) == load(RECORDS/"report.json")
