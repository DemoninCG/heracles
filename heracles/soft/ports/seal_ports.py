"""Audit selector regret, ABI synthesis, diagnostic coverage and chosen players."""
import difflib
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

import compete
import oracle_ports as oracle
import transfer_ports
from compete import (HERE, OUT, PLAYER, WIDE, arm, base, baseline, check_full, checks, digest, folder,
                     gates, hunk, init, lab, load, lower, match, save)
from audit_contracts import hashes
from player import guarded
from restore_ports import RECORDS, HASH, inventory, extract
from seal_tiles import verify_build

PROTOCOL = "e9e95d2466047d7601965dedc00d42714b759adc7ae0c15e040a93f5c96f62ab"
CONTROL_FILES = ("abi.S", "compare.c", "cascade.py", "guest_lasso.py", "decide.py", "witness.py")


def dependencies():
    return {f: digest(oracle.LASSO/f) for f in CONTROL_FILES} | {
        "entries.c": digest(checks.HERE/"entries.c"), "transfer_ports.py": digest(HERE/"transfer_ports.py")}


def capture(root, short):
    for name in ("protocol", "design", "routing", "choice"):
        shutil.copyfile(OUT/(name+".json"), root/(name+".json"))
    save(root/"inputs.json", dependencies())
    choice = load(root/"choice.json")
    evidence = set()
    for p in (PLAYER, WIDE):
        if short and p == WIDE:
            continue
        for k in load(root/"design.json")["arms"] if p == PLAYER else choice["advance"]:
            name = p+"-"+k
            d = folder(p, k)
            report = load(d/"measured.json")
            assert report["panel"] == load(d/"screen.json")
            assert digest(d/"probe") == report["panel"]["host"]
            verify_build(d, report["panel"]["build"])
            assert report["kernels"] == {s: checks.normalized(d, s) for s in oracle.symbols(k)}
            assert report["linked"] == compete.linked(d, load(root/"design.json")["arms"][k])
            for src, suffix in (("measured.json", "-panel.json"), ("changes.patch", ".patch")):
                shutil.copyfile(d/src, root/(name+suffix))
            test = report["diagnostic"]
            if (p, test) not in evidence:
                o = folder(p, test+"-test")
                r = load(o/"oracle.json")
                verify_build(o, r["build"])
                assert oracle.verify(p, test, o) == r["kernels"]
                shutil.copyfile(o/"oracle.json", root/(p+"-"+test+"-oracle.json"))
                evidence.add((p, test))
            if short or k not in choice["advance"] or not report["passed"]:
                continue
            qualified = load(d/"qualified.json")
            full = qualified["result"]
            assert lab.installed(d) == full["installed"] and full["sources"] == lab.bench.manifest(d)["source"]
            mem = folder(p, k+"-mem")
            assert full["sources"] == lab.bench.manifest(mem)["source"]
            assert digest(mem/"mac.dsk") == full["memory"]["diagnostic"]
            assert lab.installed(mem)["resource_bytes"] == full["diagnostic"]["resource_bytes"]
            save(root/(name+".json"), qualified)


def regenerate(root, design, p, k):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        folder = Path(tmp)/"input"
        src, flags = lower.parent(p, folder)
        files = {f: f.read_text() for f in (src/"engine/search.c", src/"mac/m68k_hot.S")}
        route = load(root/"routing.json")
        if p == WIDE:
            transfer_ports.relocate(src, route, design["arms"][k])
        r = lower.install(src, route, design["arms"][k], k == "glue")
        assert r == design["reports"][k]
        diff = []
        for f, old in files.items():
            path = str(f.relative_to(folder))
            diff.extend(difflib.unified_diff(old.splitlines(True), f.read_text().splitlines(True),
                                            "a/"+path, "b/"+path))
        assert "".join(diff) == (root/(p+"-"+k+".patch")).read_text()
        return inventory(src), flags


def validate_test(root, p, k, panel):
    t = panel["diagnostic"]
    path = root/(p+"-"+t+"-oracle.json")
    assert digest(path) == panel["oracle"]
    o = load(path)
    assert o["build"]["player"] == p and o["build"]["arm"] == arm(t+"-test")
    cases = o["cases"]
    if t == "n1_gen":
        assert cases["totals"] == list(map(sum, zip(*cases["generator"]))) and min(cases["totals"]) > 0
        assert set(o["kernels"]) == set(oracle.GEN)
    else:
        assert cases["cascade"] == [[1, 1, 0, 0], [1, 1, 0, 0]]
        assert [(x[0], x[1]) for x in cases["moves"]] == [*oracle.CASES, *((f, 1) for f in oracle.EXTRA)]
        assert cases["pairs"] == sum(x[2] for x in cases["moves"]) == 6403
        assert cases["seen"] == 255 and all(x[2] > 0 for x in cases["moves"])
        assert cases["thresholds"] == sum(cases["exchanges"]) == (5135 if t == "three" else 0)
    names = load(root/"design.json")["arms"][k]
    assert set(panel["linked"]["calls"]) == set(names)
    assert all(sum(v.values()) > 0 for v in panel["linked"]["calls"].values())
    for s in set(names) | ({"make_move_fast"} if "make_move_search" in names else set()):
        assert panel["kernels"][s] == o["kernels"][s]


def verify_trial(root, design, p, k):
    name = p+"-"+k
    t = load(root/(name+"-panel.json"))
    r = t["panel"]
    match(r, base(p)[1])
    parent, ref = baseline(p)
    assert t["wall"] > 0 and t["passed"] == (gates.wins(r, ref) and gates.wins(r, base(p)[1]))
    validate_test(root, p, k, t)
    delta = root/(name+".patch")
    assert t["hunk"] == hunk(delta) and digest(delta) == r["build"]["patch"]
    assert r["build"]["player"] == p and r["build"]["arm"] == arm(k)
    src, flags = regenerate(root, design, p, k)
    assert r["build"]["mac_flags"] == flags
    print(p, k, r["ticks"], r["build"]["bytes"], t["passed"], flush=True)
    return t, src


def evaluate(root, short=False):
    assert digest(root/"protocol.json") == PROTOCOL and dependencies() == load(root/"inputs.json")
    with patch.object(compete, "OUT", root):
        assert compete.protocol() == load(root/"protocol.json")
    # Recompute the ranking from the sealed P6 recording, without machine builds.
    design, route = load(root/"design.json"), load(root/"routing.json")
    import mine
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, _ = lower.parent(PLAYER, Path(tmp)/"src")
        profile = lower.stage.RECORDS/(PLAYER+"-pc.json.gz")
        assert digest(profile) == route["profile"] == load(lower.stage.RECORDS/"hashes.json")[profile.name]
        logs = mine.delta.unpack(profile)
        assert route == dict(mine.mine(src, logs), profile=digest(profile), disk=logs["disk"])
    path = lower.stage.RECORDS/(PLAYER+"-economy.json")
    assert digest(path) == load(lower.stage.RECORDS/"hashes.json")[path.name]
    orders, arms = lower.design(route, load(path))
    assert design["order"] == orders and design["arms"] == arms and design["algebra"] == lower.prove()
    assert digest(root/"routing.json") == design["routing"]
    lock = load(root/"choice.json")
    trials, sources = {}, {}
    for key in arms:
        panel, sources[key] = verify_trial(root, design, PLAYER, key)
        trials[key] = panel
    decision = compete.choose(design, trials, base(PLAYER)[1])
    measurements = {k: digest(root/(PLAYER+"-"+k+"-panel.json")) for k in arms}
    assert lock == dict(decision, protocol=PROTOCOL, measurements=measurements)
    print("Regret", decision["orders"], "full shortlist", lock["advance"], flush=True)
    if short:
        return
    qualified, increments = {}, {}
    for p in (PLAYER, WIDE):
        complete = {}
        qualified[p] = []
        for k in lock["advance"]:
            if p == WIDE:
                t, src = verify_trial(root, design, p, k)
                assert t["hunk"] == lock["hunks"][k]
            else:
                t, src = trials[k], sources[k]
            if not t["passed"]:
                continue
            trial = load(root/(p+"-"+k+".json"))
            full = trial["result"]
            assert full["sources"] == src
            check_full(p, full, t["panel"])
            parent, ref = baseline(p)
            passed = full["passes"] and gates.wins(t["panel"], ref) and gates.beats_full(full, parent)
            assert trial["passed"] == passed
            assert trial["speed"] == round(100*(parent["total"]["ticks"]/full["total"]["ticks"]-1), 5)
            if passed:
                qualified[p].append(k)
            complete[k] = (t["panel"], full)
        if len(complete) == 2:
            a, b = complete.values()
            panel = gates.wins(b[0], a[0])
            full = gates.beats_full(b[1], a[1])
            increments[p] = dict(panel=panel, full=full, passed=len(qualified[p]) == 2 and panel and full)
    return dict(qualified=qualified, increments=increments)


def rebuild(p, k):
    name = p+"-"+k
    r = load(RECORDS/(name+".json"))["result"]
    t = load(RECORDS/(name+"-panel.json"))
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = extract(p, k, Path(tmp)/"src")
        d = Path(tmp)/name
        lab.disks.compile_disk(src, d, r["jit"]["flags"], flags)
        lab.verify_rebuild(d, {**r["jit"], **r["installed"]})
        assert {s: checks.normalized(d, s) for s in t["kernels"]} == t["kernels"]
        assert compete.linked(d, t["linked"]["calls"]) == t["linked"]
        path = OUT/"restored"/(name+".dsk")
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            (d/"tournament.dsk").rename(path)
        assert digest(path) == r["jit"]["disk"]
        print(name, digest(path), flush=True)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] in (["preflight"], ["freeze"]):
        init()
        short = sys.argv[1] == "preflight"
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            capture(root, short)
            selected = evaluate(root, short)
            if not short:
                assert not RECORDS.exists()
                save(root/"selection.json", selected)
                save(root/"hashes.json", hashes(root))
                for p, keys in selected["qualified"].items():
                    for k in keys:
                        extract(p, k, Path(tmp)/(p+"-"+k), root)
                root.rename(RECORDS)
                print("Manifest", digest(RECORDS/"hashes.json"), selected)
    elif sys.argv[1:] in ([], ["rebuild"]):
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        selected = load(RECORDS/"selection.json")
        if len(sys.argv) == 1:
            assert evaluate(RECORDS) == selected
        else:
            init()
            for p, keys in selected["qualified"].items():
                for k in keys:
                    rebuild(p, k)
    else:
        raise SystemExit("usage: seal_ports.py [preflight|freeze|rebuild]")
