"""Replay the call inventory, loop bindings, guard search, linked code and player gates."""
import difflib
from pathlib import Path
import shutil
import sys
import tempfile

import play_exit as run
from play_exit import (ARMS, HERE, OUT, PLAYER, WIDE, arm, base, check_full, digest, exit_plan,
                       folder, gates, guarded, hunk, init, lab, load, match, ports, read, save)
from restore_exit import HASH, RECORDS, extract, inventory
from audit_contracts import hashes
from seal_tiles import verify_build
import machine
import traffic

PROTOCOL = "4182c7c5fe1fa4254453426162fb7e790e91a88e57c16dbc4b447a568441cf59"


def costs(plans):
    """Bound savings on the *input* trace. Pawn exits have no caller tag."""
    data = traffic.baseline()
    plan = plans["plan"]
    addr = plan["pc"]-machine.START
    assert [r["pc"]-addr for r in plan["calls"]] == [642, 856]
    results = {}
    for i, (s, suite) in enumerate(data["suites"].items()):
        def counts(off):
            return suite["counts"][str(addr+off)][1:]
        first, second = [r["weights"][i] for r in plan["calls"]]
        assert counts(642) == [first, first*18] and counts(856) == [second, second*18]
        pawn = counts(1324)[0]
        assert sum(counts(j)[0] for j in machine.ANSWERS) == first+second
        assert counts(646)[0] == first and counts(860) == [second, second*8]
        # A short BEQ costs 8 on fallthrough, 10 taken. A word BEQ is
        # 12 or 10. Charge the three widened branches in both clones.
        wide = 0
        for pc in machine.LONGER:
            n, c = counts(pc)
            assert 8*n <= c <= 10*n and c % 2 == 0
            wide += 4*((10*n-c)//2)
        clone = 24*(first+second)-wide
        route = 28*first+counts(646)[1]+42*second-wide
        low, high = max(0, second-pawn), min(second, first+second-pawn)
        guard = sum(site["winner"]["saved"][i] for site in plan["guards"])
        results[s] = dict(widen=wide, clone=[clone]*2, route=[route+8*low, route+8*high],
                          guard=[guard]*2, both=[guard+route+8*low, guard+route+8*high])
    return results


def regenerate(root, p, k):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = ports.extract(p, "three", Path(tmp)/"src")
        f = src/"mac/m68k_hot.S"
        old = f.read_text()
        run.install(k, root)(src)
        file = "heracles/mac/m68k_hot.S"
        comparison = difflib.unified_diff(old.splitlines(True), f.read_text().splitlines(True),
                                           "a/"+file, "b/"+file)
        assert "".join(comparison) == (root/(p+"-"+k+".patch")).read_text()
        return inventory(src), flags


def capture(root, p, k):
    d, t = folder(p, k), folder(p, k+"-test")
    name = p+"-"+k
    row = load(d/"measured.json")
    test = row["oracle"]
    assert row["panel"] == load(d/"screen.json") and digest(d/"probe") == row["panel"]["host"]
    verify_build(d, row["panel"]["build"])
    verify_build(t, test["build"])
    assert test == load(t/"oracle.json")
    assert run.signatures(d, p) == test["kernels"] == run.witness(t, p)
    old = machine.parent(t, p, True)
    ref = root/(p+"-parent.json")
    if not ref.exists():
        save(ref, old)
    assert old == load(ref)
    shutil.copyfile(d/"changes.patch", root/(name+".patch"))
    shutil.copyfile(d/"measured.json", root/(name+"-panel.json"))


def trial(root, p, k, collect):
    if collect:
        capture(root, p, k)
    name = p+"-"+k
    src, flags = regenerate(root, p, k)
    r = load(root/(name+"-panel.json"))
    t, oracle = r["panel"], r["oracle"]
    b = t["build"]
    assert b["arm"] == arm(k) and b["player"] == p and b["mac_flags"] == flags
    assert b["patch"] == digest(root/(name+".patch"))
    assert r["hunk"] == hunk(root/(name+".patch"))
    assert oracle["build"]["player"] == p and oracle["build"]["arm"] == arm(k+"-test")
    assert oracle["cases"] == read(ports, p+"-three-oracle")["cases"]
    size = machine.verify(p, k, load(root/(p+"-parent.json")), oracle["kernels"])
    match(t, base(p)[1])
    ref = run.previous(p)[1]
    assert t["host"] == ref["host"] and r["passed"] == gates.wins(t, ref)
    assert b["bytes"] <= 157184 and b["free"] >= 0
    print(p, k, "body", size, "ticks", t["ticks"], "saved", ref["ticks"]-t["ticks"], r["passed"], flush=True)
    return r, src


def qualify(root, p, k, row, sources, prior, collect):
    d = folder(p, k)
    name = p+"-"+k
    ref = run.previous(p)[0]
    if collect:
        shutil.copyfile(d/"decision.json", root/(name+"-decision.json"))
    decision = load(root/(name+"-decision.json"))
    if not row["passed"] or (prior and not gates.wins(row["panel"], prior[1])):
        assert decision == dict(stop="panel", passed=False)
        return None
    if collect:
        full = load(d/"full.json")
        mem = folder(p, k+"-mem")
        assert full["installed"] == lab.installed(d)
        assert full["sources"] == lab.bench.manifest(d)["source"] == lab.bench.manifest(mem)["source"]
        assert digest(mem/"mac.dsk") == full["memory"]["diagnostic"]
        assert digest(mem/"changes.patch") == full["jit"]["patch"]
        assert full["diagnostic"] == dict(resource_bytes=lab.installed(mem)["resource_bytes"],
                                           free=lab.bench.manifest(mem)["free"])
        save(root/(name+".json"), full)
    full = load(root/(name+".json"))
    assert full["sources"] == sources
    check_full(p, full, row["panel"])
    assert decision == run.score(p, full, [ref, prior[0]] if prior else [ref])
    print(decision, flush=True)
    return (full, row["panel"]) if decision["passed"] else None


def evaluate(root, collect=False, short=False):
    if collect:
        for file in ("protocol", "choice", "traffic", "plans"):
            shutil.copyfile(OUT/(file+".json"), root/(file+".json"))
    assert digest(root/"protocol.json") == PROTOCOL and load(root/"protocol.json") == run.protocol(root)
    plans = exit_plan.generate(load(root/"traffic.json"))
    assert plans == load(root/"plans.json")
    assert [g["winner"]["mask"] for g in plans["plan"]["guards"]] == [8, 2056]
    rows, sources = {}, {}
    for k in ARMS:
        rows[k], sources[k] = trial(root, PLAYER, k, collect)
    pick = run.choose(rows)
    panels = {k: digest(root/(PLAYER+"-"+k+"-panel.json")) for k in ARMS}
    assert load(root/"choice.json") == dict(pick, panels=panels, protocol=PROTOCOL)
    accounting = costs(plans)
    for k in ARMS:
        bounds = [sum(r[k][i] for r in accounting.values()) for i in (0, 1)]
        print(k, "input trace clock interval", bounds, "tick equivalents", [v/lab.TICK for v in bounds])
    print("Selection", pick["advance"], "incremental over clone", pick["wins"]["route"]["clone"], flush=True)
    if short:
        return
    selected = {PLAYER: [], WIDE: []}
    timed = [*ARMS, *(k+"-test" for k in ARMS)]
    for p in (PLAYER, WIDE):
        prior = None
        for k in pick["advance"] if p == PLAYER else selected[PLAYER]:
            if p == WIDE:
                rows[k], sources[k] = trial(root, p, k, collect)
                assert rows[k]["hunk"] == pick["hunks"][k]
            prior = qualify(root, p, k, rows[k], sources[k], prior, collect)
            timed.append(p+"-"+k)
            if not prior:
                break
            selected[p].append(k)
    if collect:
        save(root/"times.json", {k: load(OUT/(k+"-wall.json"))["seconds"] for k in timed})
    times = load(root/"times.json")
    assert set(timed) == set(times) and min(times.values()) > 0
    return dict(qualified=selected, clocks=accounting, checker=digest(HERE/"machine.py"))


def rebuild(p, k):
    name = p+"-"+k
    full = load(RECORDS/(name+".json"))
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = extract(p, k, Path(tmp)/"src")
        d = Path(tmp)/name
        lab.disks.compile_disk(src, d, full["jit"]["flags"], flags)
        lab.verify_rebuild(d, {**full["jit"], **full["installed"]})
        sig = run.signatures(d, p)
        assert sig == load(RECORDS/(name+"-panel.json"))["oracle"]["kernels"]
        machine.verify(p, k, load(RECORDS/(p+"-parent.json")), sig)
        path = OUT/"restored"/(name+".dsk")
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            (d/"tournament.dsk").rename(path)
        assert digest(path) == full["jit"]["disk"]
        print(name, digest(path), flush=True)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] in (["panels"], ["freeze"]):
        init()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            result = evaluate(root, True, sys.argv[1] == "panels")
            if sys.argv[1] == "freeze":
                assert not RECORDS.exists()
                save(root/"selection.json", result)
                save(root/"hashes.json", hashes(root))
                for p, keys in result["qualified"].items():
                    for k in keys:
                        extract(p, k, Path(tmp)/(p+"-"+k), root)
                root.rename(RECORDS)
                print("Manifest", digest(RECORDS/"hashes.json"), result["qualified"])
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
        raise SystemExit("usage: seal_exit.py [panels|freeze|rebuild]")
