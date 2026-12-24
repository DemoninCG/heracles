"""Audit the frozen diagonal experiment and replay the two distinct selection rules."""
from pathlib import Path
import hashlib
import shutil
import sys
import tempfile
from unittest.mock import patch

import factor
import price_callers as price
import weave
from weave import (DIAGONAL, OUT, PLAYER, WIDE, arm, assemble, base, digest, folder, gates,
                   guarded, hunk, init, inventory, lab, load, ports, read, save, trio)
from restore_callers import HASH, RECORDS, extract
from audit_contracts import hashes
from seal_tiles import verify_build

PROTOCOL = "c925d4edca5ddf59561c2560a2556d60274380745a7f2968ae88261f9bdafb59"


def copy(root, src, name):
    shutil.copyfile(src, root/name)


def port_test(root, p, collect):
    path = root/(p+"-ports.json")
    if collect:
        d = folder(p, "ports")
        r = load(d/"oracle.json")
        verify_build(d, r["build"])
        with patch.object(weave.oracle, "OUT", ports.RECORDS):
            assert weave.oracle.verify(p, "three", d) == r["kernels"]
        save(path, r)
    r = load(path)
    assert r["build"]["player"] == p and r["build"]["arm"] == arm("ports")
    old = read(ports, p+"-three-oracle")
    assert r == dict(old, build=r["build"])
    return r["kernels"]


def collect_build(root, p, k, panel):
    name, d = p+"-"+k, folder(p, k)
    b = load(d/"built.json")
    verify_build(d, b["build"])
    assert weave.links(d, k) == b["links"]
    assert lab.bench.manifest(d)["source"] == load(OUT/(name+"-source.json"))["source"]
    copy(root, d/"built.json", name+"-built.json")
    copy(root, d/"changes.patch", name+".patch")
    copy(root, OUT/(name+"-source.json"), name+"-source.json")
    if p == PLAYER:
        record = factor.delta.unpack(d/"short.json.gz")
        factor.economy.validate(d, record)
        copy(root, d/"short.json.gz", k+"-pc.json.gz")
        copy(root, d/"prices.json", k+"-prices.json")
    if panel:
        trial = load(d/"measured.json")
        assert trial["panel"] == load(d/"screen.json") and trial["panel"]["host"] == digest(d/"probe")
        sig = assemble.certificates(p, k, d)
        old = read(trio, p+"-trio-panel")["certificates"]
        assert sig == dict(old, hits=trial["hits"], entry=b["links"]["body"])
        raw, view = gates.plus.guest_tables(d, edge_bank=p == PLAYER)
        plan = read(trio.tile, p+"-design")["choices"]["mixed"]
        live = trial["live"]
        assert view == live["screen"] and len(raw) == live["bytes"]
        assert hashlib.sha256(raw).hexdigest() == live["tables"]
        assert hashlib.sha256(assemble.check_tiles.inverse(raw, plan)).hexdigest() == live["normalized"]
        copy(root, d/"measured.json", name+"-panel.json")


def replay_builds(root, p, keys, collect, panel=True):
    """Reconstruct by rewriting and independently splicing; apply recorded patch too."""
    kernels = port_test(root, p, collect)
    built, tests = {}, {}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        dest = Path(tmp)
        with patch.object(weave, "OUT", dest):
            weave.check_source(p, keys)
        for k in keys:
            name = p+"-"+k
            if collect:
                collect_build(root, p, k, panel)
            b = built[k] = load(root/(name+"-built.json"))
            actual = b["build"]
            assert actual["player"] == p and actual["arm"] == arm(k)
            assert actual["bytes"] <= 157184 and actual["free"] >= 0
            assert b["links"]["kernels"] == kernels
            for caller, called in (token.split("/") for token in b["links"]["calls"]):
                symbol = called.removeprefix(weave.lower.PREFIX)
                assert weave.enabled(k, caller, symbol) == (symbol != called)
            delta = root/(name+".patch")
            assert digest(delta) == actual["patch"] and hunk(delta) == b["hunk"]
            if p == WIDE:
                assert b["hunk"] == load(root/(PLAYER+"-"+k+"-built.json"))["hunk"]
            src, flags = trio.extract(p, "trio", dest/k)
            trio.apply(delta, dest/k)
            saved = load(root/(name+"-source.json"))
            assert saved == load(dest/(name+"-source.json"))
            assert inventory(src) == saved["source"] and flags == actual["mac_flags"]
            if panel:
                row = tests[k] = load(root/(name+"-panel.json"))
                assert row["built"] == digest(root/(name+"-built.json"))
                assert row["panel"]["build"] == actual
                assemble.match(row["panel"], base(p)[1])
                assert row["passed"] == price.wins(p, row["panel"])
                live = read(trio, p+"-trio-panel")["live"]
                assert row["live"] == dict(live, bank=dict(live["bank"], disk=actual["disk"]))
                a = read(trio.entry, p+"-joint-panel")["canonical"]
                hits = {s: b["links"]["body"][s] == a[s] for s in a}
                assert all(row["hits"][s] == hits.get(s, True) for s in row["hits"])
    return built, tests


def replay_profiles(root, builds):
    prices, meta = {}, None
    for k, b in builds.items():
        path = root/(k+"-pc.json.gz")
        record = factor.delta.unpack(path)
        assert record["disk"] == b["build"]["disk"] and record["player"] == PLAYER
        if meta is None:
            meta = record["metadata"]
        assert record["metadata"] == meta and meta["instrument"] == factor.protocol()["observer"]
        for s, (n, lines) in base(PLAYER)[1]["inputs"].items():
            r = record["suites"][s]
            assert r["limit"]*8 == n and lines == r["lines"] and r["trace"] == factor.PIN[s]
            assert r["nodes"] > 0
        prices[k] = factor.prices(k, record)
        file = load(root/(k+"-prices.json"))
        assert file["wall"] > 0 and file["profile"] == digest(path)
        assert file["prices"] == prices[k] and file["build"] == digest(root/(PLAYER+"-"+k+"-built.json"))
    candidate = factor.predict({k: builds[k] for k in DIAGONAL}, {k: prices[k] for k in DIAGONAL})
    binds = {k: digest(root/(k+"-prices.json")) for k in DIAGONAL}
    assert load(root/"prediction.json") == dict(candidate, inputs=binds, protocol=PROTOCOL)
    assert len(candidate["predicted"]) == 64
    checks = factor.verify(candidate, builds, prices)
    assert checks == load(root/"held-out.json")
    print("Forecast", candidate["best"], "additive", candidate["additive"], flush=True)
    for k, v in checks.items():
        print(k, v["exact"], v["bytes"], [sum(t.values()) for t in v["residuals"].values()], flush=True)
    return candidate


def full(root, p, k, trial, built, control, collect):
    name = p+"-"+k
    path = root/(name+"-decision.json")
    if collect:
        copy(root, folder(p, k)/"decision.json", path.name)
    decision = load(path)
    panel = trial["panel"]
    if not trial["passed"] or (control and not gates.wins(panel, control[1])):
        assert decision == dict(stop="panel", passed=False)
        return False, None
    if collect:
        d, t, mem = [folder(p, k+n) for n in ("", "-test", "-mem")]
        r = load(d/"full.json")
        assert r["installed"] == lab.installed(d)
        assert r["sources"] == lab.bench.manifest(mem)["source"]
        assert digest(mem/"mac.dsk") == r["memory"]["diagnostic"]
        assert digest(mem/"changes.patch") == r["jit"]["patch"]
        assert r["diagnostic"] == dict(resource_bytes=lab.installed(mem)["resource_bytes"],
                                        free=lab.bench.manifest(mem)["free"])
        checks = load(d/"checked.json")
        test = checks["tests"]["entry"]
        assert checks["certificates"] == assemble.certificates(p, k, d)
        verify_build(t, test["build"])
        assert test == load(t/"oracle.json") and test["signatures"] == assemble.price_entry.signatures(t)
        assert assemble.link.canonical(t) == built["links"]["body"]
        save(root/(name+"-checked.json"), checks)
        save(root/(name+".json"), r)
    r = load(root/(name+".json"))
    checks = load(root/(name+"-checked.json"))
    old = read(trio, p+"-trio-panel")
    assert checks["certificates"] == dict(old["certificates"], entry=built["links"]["body"], hits=trial["hits"])
    assert checks["live"] == trial["live"] and checks["repeated"] == {"entry": 28260}
    assert checks["reused"] == dict(views=4622, chains=977)
    test = checks["tests"]["entry"]
    assert test["build"]["arm"] == arm(k+"-test")
    assert all(test[f] == old["tests"]["entry"][f] for f in ("source", "counts"))
    assert r["sources"] == load(root/(name+"-source.json"))["source"]
    assemble.check_full(p, r, panel, representation=trial["live"])
    assert decision == price.score(p, k, r, panel, control)
    print(p, k, decision, flush=True)
    return decision["passed"], (r, panel)


def evaluate(root, collect=False, stage="full"):
    timed = []
    if collect:
        for name in ("protocol", "prediction", "held-out"):
            copy(root, OUT/(name+".json"), name+".json")
    assert digest(root/"protocol.json") == PROTOCOL and load(root/"protocol.json") == factor.protocol()
    keys = [*DIAGONAL, *load(root/"prediction.json")["tests"]]
    built, tests = replay_builds(root, PLAYER, keys, collect, stage != "profiles")
    prediction = replay_profiles(root, built)
    if stage == "profiles":
        return
    if collect:
        copy(root, OUT/"choice.json", "choice.json")
    pick = price.choose(prediction, tests)
    indexes = {k: digest(root/(PLAYER+"-"+k+"-panel.json")) for k in keys}
    assert load(root/"choice.json") == dict(pick, files=indexes, prediction=digest(root/"prediction.json"),
                                             challenge=digest(root/"held-out.json"))
    print("Regret", pick["regret"], "advance", pick["advance"], flush=True)
    if stage == "panels":
        return
    timed.extend(["observer", *("panel-"+k for k in keys)])
    qualified = {PLAYER: [], WIDE: []}
    for p in (PLAYER, WIDE):
        selected = pick["advance"] if p == PLAYER else qualified[PLAYER]
        if not selected:
            break
        if p == WIDE:
            built, tests = replay_builds(root, p, selected, collect)
        control = None
        for k in selected:
            passed, data = full(root, p, k, tests[k], built[k], control, collect)
            if k == "77":
                control = data
            if passed:
                qualified[p].append(k)
            timed.append(p+"-"+k)
    if collect:
        save(root/"times.json", {k: load(OUT/(k+"-time.json")) for k in timed})
    times = load(root/"times.json")
    assert set(times) == set(timed)
    assert all(t["wall"] > 0 and t["protocol"] == PROTOCOL for t in times.values())
    return dict(qualified=qualified)


def rebuild(p, k):
    name = p+"-"+k
    report = load(RECORDS/(name+".json"))
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = extract(p, k, Path(tmp)/"src")
        d = Path(tmp)/name
        lab.disks.compile_disk(src, d, report["jit"]["flags"], flags)
        lab.verify_rebuild(d, {**report["jit"], **report["installed"]})
        assert weave.links(d, k) == load(RECORDS/(name+"-built.json"))["links"]
        assert assemble.certificates(p, k, d) == load(RECORDS/(name+"-checked.json"))["certificates"]
        dest = OUT/"restored"/(name+".dsk")
        dest.parent.mkdir(exist_ok=True)
        if not dest.exists():
            (d/"tournament.dsk").rename(dest)
        assert digest(dest) == report["jit"]["disk"]
        print(name, digest(dest), flush=True)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] in (["profiles"], ["panels"], ["freeze"]):
        init()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            result = evaluate(root, True, sys.argv[1])
            if sys.argv[1] == "freeze":
                assert not RECORDS.exists()
                save(root/"selection.json", result)
                save(root/"hashes.json", hashes(root))
                for p, keys in result["qualified"].items():
                    for k in keys:
                        extract(p, k, Path(tmp)/(p+"-"+k), root)
                root.rename(RECORDS)
                print("Manifest", digest(RECORDS/"hashes.json"), result)
    elif sys.argv[1:] in ([], ["rebuild"]):
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        result = load(RECORDS/"selection.json")
        if len(sys.argv) == 1:
            assert evaluate(RECORDS) == result
        else:
            init()
            for p, keys in result["qualified"].items():
                for k in keys:
                    rebuild(p, k)
    else:
        raise SystemExit("usage: seal_callers.py [profiles|panels|freeze|rebuild]")
