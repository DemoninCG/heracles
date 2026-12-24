"""Replay the P1 data and decisions with only Git, Python and archived evidence."""
import gzip
import hashlib
from pathlib import Path
import re
import struct
import sys
import tempfile

from layout import ARMS, DATA, HEADER, HERE, LAB, OUT, PINS, PLAYER, control, digest, load, materialize, reference
from player import W2
sys.path.insert(0, str(W2))
import table_audit

SUITES = ("ordinary", "late", "second")


def image_check(name, arm, sha):
    """Undo just three on-disk data arrays. All other bytes must be S3."""
    def regions(folder):
        text = (folder/HEADER).read_text()
        bodies = re.findall(r"NNUE_(L0_COMP|W1|B0)\[\d+\] = \{([^}]+)\}", text)
        assert len(bodies) == 3
        for key, body in bodies:
            data = [int(s, 0) for s in body.split(",") if s.strip()]
            yield bytes(data) if key == "L0_COMP" else struct.pack(f">{len(data)}h", *data)

    original, candidate = [OUT/(name+"-"+key) for key in ("identity", arm)]
    before = (original/"mac.dsk").read_bytes()
    changed = bytearray((candidate/"mac.dsk").read_bytes())
    assert hashlib.sha256(changed).hexdigest() == sha
    assert len(before) == len(changed) == 819200 and hashlib.sha256(before).hexdigest() == PINS[name]
    n = 0
    for old, new in zip(regions(original), regions(candidate), strict=True):
        assert len(old) == len(new) and before.count(old) == 1
        pos = before.index(old)
        assert changed[pos:pos+len(new)] == new
        n += sum(x != y for x, y in zip(old, new, strict=True))
        changed[pos:pos+len(new)] = old
    assert changed == before
    print(name, arm, n, "changed disk bytes, all in the three arrays")


def check_fit(name, fit, width):
    counts = DATA/(name+"-counts.gz")
    assert digest(counts) == fit["counts"] and fit["plan"] == digest(HERE/"plan.md")
    raw = gzip.decompress(counts.read_bytes())
    assert len(raw) == width**2 * 64 and fit["design"]["searches"] == 192
    assert fit["disk"] == PINS[name] and fit["host"] == reference(name)["jit"]["host"]
    prices = load(LAB/"discovery/pilot/lanes/nomination.json")["book"]["2:84"]["cost"]
    assert fit["prices"] == prices

    def edge(i, j):
        pos = (min(i, j)*width+max(i, j))*64
        v = struct.unpack_from("<16I", raw, pos)
        return v if i < j else [v[k%4*4+k//4] for k in range(16)]

    def cost(bins):
        return sum(n*p for n, p in zip(bins, prices, strict=True))

    for arm in ARMS:
        plan = fit["arms"][arm]
        order = plan["order"]
        assert sorted(order) == list(range(width)) and plan["inverse"] == [order.index(i) for i in range(width)]
        pairs = list(zip(order[::2], order[1::2], strict=True))
        if arm == "identity":
            assert order == list(range(width))
        if arm != "match":
            assert [sorted(p) for p in pairs] == [[i, i+1] for i in range(0, width, 2)]
        if arm != "identity":
            assert all((cost(edge(i, j)), i) < (cost(edge(j, i)), j) for i, j in pairs)
        bins = list(map(sum, zip(*(edge(*p) for p in pairs), strict=True)))
        assert bins == plan["bins"] and cost(bins) == plan["clocks"]
        assert sum(bins) == width*fit["design"]["evaluations"]


def check(name):
    ref = reference(name)
    fit_path, pred_path = [DATA/(name+"-"+k+".json") for k in ("fit", "predict")]
    fit, pred = map(load, (fit_path, pred_path))
    width = control(name)["net"]["H"]
    check_fit(name, fit, width)
    assert pred["fit"] == digest(fit_path) and pred["tick"] == 123728
    base = ref["total"]["ticks"]
    models = load(W2/"evidence"/("models.json" if name == PLAYER else "models112.json"))
    model = models["players"][name.split("-")[0]+("-loop" if name == PLAYER else "-host")]["net"]
    s3 = ref["jit"]["suites"]
    reports, scores = {}, {}
    body = load(LAB/"discovery/pilot/joint/J-audit.json")["body"]["programs"]["2:84"]
    expected_bank = load(W2/"evidence"/(name+".json"))["bank"]
    for arm in ARMS:
        tag = name+"-"+arm
        forecast = pred["estimates"][arm]
        predicted = sum(s["arms"]["identity"]["clocks"]-s["arms"][arm]["clocks"] for s in pred["suites"].values())
        assert predicted == forecast["clocks"] and forecast["pct"] == round(100*predicted/(base*123728), 6)
        assert forecast["build"] == (arm == "identity" or 500*predicted >= base*123728)
        if not forecast["build"]:
            continue
        r = reports[arm] = load(DATA/(tag+".json"))
        jit, interp, data, mem = r["jit"], r["interp"], r["data"], r["memory"]
        assert r["prediction"] == digest(pred_path) and r["reference"] == PINS[name]
        assert jit["disk"] == interp["disk"] == mem["disk"] == data["bank"]["disk"]
        assert jit["layout"] == arm and jit["decoder"] == ref["jit"]["decoder"]
        assert jit["tt_bytes"] == interp["tt_bytes"] == mem["tt"] == 2097152 and mem["free_heap"] > 120*1024
        assert mem["guest_perft"] == ref["memory"]["guest_perft"] and min(jit["remaining"].values()) > 0
        assert mem["accelerator_mask"] == ref["memory"]["accelerator_mask"]
        assert all(0 < r["startup"][k] <= 2400 for k in ("jit", "interp"))
        assert r["installed"] == ref["installed"] and jit["free"] >= ref["jit"]["free"]
        assert r["linked"] == reports["identity"]["linked"] and data["screen"] == ref["screen"]
        assert r["linked"]["pair_body"] == body and r["linked"]["copies"] == (32 if name == PLAYER else 4)
        assert data["normalized"] == ref["guest_tables"] and (data["tables"] == data["normalized"]) == (arm == "identity")
        assert all(data["bank"][k] == expected_bank[k] for k in ("paths", "stored", "direct_rows"))
        if name == PLAYER:
            assert (data["bank"]["deltas"] == expected_bank["deltas"]) == (arm == "identity")
        assert data["phase_bounds"] == model["k90t8_by_phase"] and data["lane_bound"] == model["lane_bound"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, flags = materialize(name, arm, root)
            assert jit["flags"] == flags and r["sources"] == {
                str(p.relative_to(root)): digest(p) for p in src.rglob("*") if p.is_file()}
            table_audit.verify((root/HEADER).read_text(), dict(model, header=r["sources"][HEADER]), data)
        path = DATA/(tag+"-visits.json")
        visits = load(path)
        assert digest(path) == r["visits"] and visits["disk"] == jit["disk"]
        assert set(visits["suites"]) == set(pred["suites"]) == set(SUITES)
        for k, census in visits["suites"].items():
            suite = pred["suites"][k]
            assert suite["ticks"] == s3[k]["ticks"] and suite["trace"] == s3[k]["trace"]
            assert scores.setdefault(k, census["scores"]) == census["scores"]
            assert len(census["pairs"]) == width//2 and all(sum(b) == 2*suite["evaluations"] for b in census["pairs"])
            bins = list(map(sum, zip(*census["pairs"], strict=True)))
            assert bins == suite["arms"][arm]["bins"]
            assert sum(x*y for x, y in zip(bins, fit["prices"], strict=True)) == suite["arms"][arm]["clocks"]
        if arm == "identity":
            assert jit["disk"] == PINS[name] and jit["suites"] == s3
        if "--disks" in sys.argv:
            image_check(name, arm, jit["disk"])
        for record, count in ((jit, 299), (interp, 51)):
            assert sum(s["searches"] for s in record["suites"].values()) == count
            for k, s in record["suites"].items():
                assert all(s[x] == s3[k][x] for x in ("searches", "trace", "nodes"))
        ticks = sum(jit["suites"][k]["ticks"] for k in SUITES)
        assert r["total"] == dict(ticks=ticks, nodes=ref["total"]["nodes"])
        assert r["tick_saving_pct"] == round(100*(base-ticks)/base, 6)
        assert r["speed_pct"] == round(100*(base-ticks)/ticks, 6)
        faster = all(jit["suites"][k]["ticks"] < s3[k]["ticks"] for k in SUITES)
        assert r["qualifies"] == (faster and ticks*500 <= base*499)
        print(tag, ticks, "ticks;", r["speed_pct"], "% faster")
    choice = load(DATA/"decision.json")[name]
    arm = min((a for a in reports if reports[a]["qualifies"]), key=lambda a: reports[a]["total"]["ticks"],
              default="identity")
    assert choice == dict(arm=arm, disk=reports[arm]["jit"]["disk"], header=reports[arm]["sources"][HEADER],
                          report=digest(DATA/(name+"-"+arm+".json")))
    print("Accepted:", name, arm, choice["disk"])


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in ([], ["--disks"]):
        raise SystemExit("usage: audit.py [--disks]")
    for player in PINS:
        check(player)
