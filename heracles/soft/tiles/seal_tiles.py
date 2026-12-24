"""Reconstruct tile choices, replay linked proofs and audit matched storage costs."""
import difflib
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

import check_tiles as check
from lab_tiles import (HERE, OUT, PLAYER, V35, WIDE, arm, base, checks, digest, folder, gates,
                       init, installer, lab, load, match, resources, save, shape, sources)
from audit_contracts import check_full, hashes
from player import guarded
from restore_tiles import HASH, RECORDS, extract, inventory
import read_proof
import stack_tiles

ARMS = {PLAYER: ("late", "mixed"),
        WIDE: tuple(p+"-"+m for p in ("lean", "packed1") for m in ("flat", "late", "mixed"))}
FULL = {PLAYER: ARMS[PLAYER], WIDE: ("lean-flat", "lean-late", "lean-mixed", "packed1-mixed")}
INPUTS = ("plan.md", "shape.py", "ranges.py", "read_proof.py", "oracle.c", "lab_tiles.py",
          "check_tiles.py", "advance_tiles.py", "mailboxes.py", "stack_tiles.py", "stack.c")


def verify_build(d, build):
    assert digest(d/"mac.dsk") == build["disk"] and digest(d/"changes.patch") == build["patch"]
    assert lab.bench.application(d) == build["application"] and digest(d/"uci") == build["uci"]
    assert lab.installed(d)["resource_bytes"] == build["bytes"]


def capture(root, short):
    for p in ("choice", "mailboxes", PLAYER+"-design", WIDE+"-design"):
        shutil.copyfile(OUT/(p+".json"), root/(p+".json"))
    save(root/"inputs.json", inputs())
    controls = {}
    for player, k in ((PLAYER, "base"), (WIDE, "lean"), (WIDE, "packed1")):
        d = folder(player, k)
        p = load(d/"screen.json")
        verify_build(d, p["build"])
        controls[k] = dict(panel=p, capacity=load(d/"capacity.json") if k != "base" else None)
        if k == "base":
            controls[k]["restored"] = digest(d/"tournament.dsk")
    save(root/"controls.json", controls)
    for k, row in load(root/"mailboxes.json").items():
        d = folder(WIDE, k)
        assert digest(d/"mac.dsk") == row["disk"] and resources(d, k.startswith("packed")) == row["resources"]
    for player, keys in ARMS.items():
        if short and player != PLAYER:
            continue
        for k in keys:
            name = player+"-"+k
            d, t = folder(player, k), folder(player, k+"-test")
            shutil.copyfile(d/"report.json", root/(name+"-panel.json"))
            r = load(d/"report.json")
            assert r["panel"] == load(d/"screen.json") and r["capacity"] == load(d/"capacity.json")
            assert r["oracle"] == load(t/"oracle.json") and digest(d/"probe") == r["panel"]["host"]
            verify_build(d, r["panel"]["build"])
            verify_build(t, r["oracle"]["build"])
            plan = load(root/(player+"-design.json"))["choices"][k.split("-")[-1]]
            assert read_proof.check(d, plan) == r["images"] == read_proof.check(t, plan)
            # Read live tables again, independently of the cached screen.
            raw, screen = gates.plus.guest_tables(d, edge_bank=(player == PLAYER))
            assert screen == r["data"]["screen"] and hashlib.sha256(raw).hexdigest() == r["data"]["tables"]
            assert hashlib.sha256(check.inverse(raw, plan)).hexdigest() == r["data"]["normalized"]
            for field, suffix in (("production", ""), ("diagnostic", "-mem")):
                build = folder(player, k+suffix)
                man = lab.bench.manifest(build)
                sz = resources(build, k.startswith("packed1"))
                assert digest(build/"mac.dsk") == man["disk"]
                assert dict(sz, disk=man["disk"], free=man["free"]) == r["capacity"][field]
                assert man["source"] == lab.bench.manifest(d)["source"]
            if k.endswith("mixed"):
                s = folder(player, k+"-chains")
                trial = load(s/"stack.json")
                verify_build(s, trial["build"])
                assert trial["signatures"] == {i: checks.normalized(s, i) for i in stack_tiles.SYMS}
                assert trial["signatures"] == {i: checks.normalized(d, i) for i in stack_tiles.SYMS}
                assert read_proof.check(s, plan) == r["images"]
                save(root/(name+"-chains.json"), trial)
            if not short and k in FULL[player]:
                full = dict(load(d/"result.json"), **load(d/"details.json"))
                assert lab.installed(d) == full["installed"]
                assert full["sources"] == lab.bench.manifest(d)["source"]
                save(root/(name+".json"), full)
                shutil.copyfile(d/"changes.patch", root/(name+".patch"))


def inputs():
    return dict(local={f: digest(HERE/f) for f in INPUTS},
                upstream={f: digest(V35/f) for f in ("build_s19.py", "crt_inflate.c", "crt_wrap.S", "mac_rsrc.py")},
                views=digest(checks.HERE/"views.c"))


def regenerate(player, k):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)/"input"
        src, flags = sources(player, arm(k), root)
        initial = {p: p.read_text() for p in src.rglob("*") if p.is_file()}
        installer(player, k)(src)
        delta = []
        for p, before in sorted(initial.items()):
            if before != p.read_text():
                rel = str(p.relative_to(root))
                delta.extend(difflib.unified_diff(before.splitlines(True), p.read_text().splitlines(True),
                                                   "a/"+rel, "b/"+rel))
        return hashlib.sha256("".join(delta).encode()).hexdigest(), inventory(src), flags


def capacity(cap, panel, packed):
    assert set(cap["boot"]) == {"jit", "interp"} and max(cap["boot"].values()) <= 2400
    assert cap["allocations"][9] > 120*1024
    b = panel["build"]
    assert b["disk"] == cap["production"]["disk"] and cap["production"]["installed"] == b["bytes"]
    assert b["free"] == cap["production"]["free"]
    for field in ("production", "diagnostic"):
        r = cap[field]
        assert 0 < r["installed"] <= 157184 and r["free"] == (157184-r["installed"])//512*512
        assert 0 < r["stored"] <= r["code"] < r["linked"]
        assert (r["code"] != r["stored"]) == packed
        assert abs(r["linked"]-r["installed"]-(r["code"]-r["stored"])) <= 1


def controls(root):
    refs = load(root/"controls.json")
    mail = load(root/"mailboxes.json")
    for k, row in refs.items():
        player = PLAYER if k == "base" else WIDE
        ref, p = base(player)
        trial = row["panel"]
        match(trial, p)
        assert trial["suites"] == p["suites"] and trial["build"]["arm"] == arm(k)
        assert trial["build"]["patch"] == regenerate(player, k)[0]
        if k == "base":
            assert row["restored"] == ref["jit"]["disk"]
        else:
            cap = row["capacity"]
            capacity(cap, trial, k == "packed1")
            assert cap["production"]["disk"] == mail[k]["disk"]
    for k, row in mail.items():
        expected = [0, 0, 2097152] if k in ("packed", "packed-mem") else [2097152]
        for core in ("jit", "interp"):
            assert [n for a, n in row[core]] == expected
            assert row[core] == sorted(row[core])
    assert refs["packed1"]["capacity"]["diagnostic"]["disk"] == mail["packed1-mem"]["disk"]
    return refs


def review(root, player, k, plan):
    name = player+"-"+k
    trial = load(root/(name+"-panel.json"))
    ref, panel = base(player)
    p, o, d = (trial[f] for f in ("panel", "oracle", "data"))
    assert trial["key"] == k and trial["wall"] > 0
    match(p, panel)
    assert trial["passes"] == gates.wins(p, panel)
    assert p["build"]["arm"] == arm(k) and p["build"]["player"] == player
    assert o["build"]["arm"] == arm(k+"-test")
    assert o["sources"] == [digest(HERE/"oracle.c"), digest(checks.HERE/"views.c")]
    assert o["cases"] == load(checks.HERE/"evidence/views.json")["cases"] and o["artificial"] == 800
    capacity(trial["capacity"], p, k.startswith("packed1"))
    assert d["normalized"] == ref["guest_tables"] and d["screen"] == ref["screen"]
    assert d["runtime"] == ref["runtime"] and d["bytes"] == 5634*len(plan["scales"])+16
    assert d["bank"] == dict(ref["bank"], disk=p["build"]["disk"], deltas=d["bank"]["deltas"])
    assert (d["tables"] == d["normalized"]) == (plan["mode"] == "flat")
    assert set(trial["images"]) == ({"nnue_eval_m68k", "n1_sync"} if player == WIDE else {"nnue_eval_m68k"})
    for sym, image in trial["images"].items():
        raw = bytes.fromhex(image["image"])
        sig = image["signature"]
        assert len(raw) == sig["size"] and hashlib.sha256(raw).hexdigest() == sig["code"]
        proof = read_proof.check_image(raw, plan, sym == "n1_sync", sig["refs"])
        assert dict(proof, signature=sig, image=raw.hex()) == image
    if plan["mode"] == "mixed":
        chain = load(root/(name+"-chains.json"))
        assert chain["cases"] == stack_tiles.lines()[1] and chain["body"] == digest(HERE/"stack.c")
        assert chain["production"] == p["build"]["disk"] and set(chain["signatures"]) == set(stack_tiles.SYMS)
    sha, src, flags = regenerate(player, k)
    assert p["build"]["patch"] == sha and p["build"]["mac_flags"] == flags
    return trial, src


def evaluate(root, short=False):
    assert load(root/"inputs.json") == inputs()
    choice = load(root/"choice.json")
    assert all(digest(HERE/k) == value for k, value in choice["files"].items())
    refs = controls(root)
    panels, results, qualified, comparisons = ({} for _ in range(4))
    for player, keys in ARMS.items():
        path = root/(player+"-design.json")
        assert digest(path) == choice["designs"][player] and shape.design(player) == load(path)
        if short and player != PLAYER:
            continue
        designs = load(path)["choices"]
        trials, full = panels[player], results[player] = {}, {}
        for k in keys:
            mode = k.split("-")[-1]
            name = player+"-"+k
            if player == PLAYER:
                assert digest(root/(name+"-panel.json")) == choice["panels"][k]
            trial, src = review(root, player, k, designs[mode])
            trials[k] = trial
            p = trial["panel"]
            print(name, "panel", p["ticks"], "pass", trial["passes"], flush=True)
            if short or k not in FULL[player]:
                continue
            r = full[k] = load(root/(name+".json"))
            assert r["sources"] == src and digest(root/(name+".patch")) == p["build"]["patch"]
            cap = trial["capacity"]
            assert r["memory"]["diagnostic"] == cap["diagnostic"]["disk"]
            assert r["memory"]["allocations"] == cap["allocations"] and r["startup"] == cap["boot"]
            assert r["diagnostic"] == dict(resource_bytes=cap["diagnostic"]["installed"], free=cap["diagnostic"]["free"])
            assert r["normalized"] == trial["data"]["normalized"]
            check_full(player, r, p, representation=trial["data"])
        if player == PLAYER:
            ranked = sorted((k for k in keys if trials[k]["passes"]),
                            key=lambda k: (trials[k]["panel"]["ticks"], trials[k]["panel"]["build"]["bytes"], k))
            assert ranked == choice["order"] and ranked[0] == choice["winner"] == "mixed"
            assert choice["incremental"] == gates.wins(trials["mixed"]["panel"], trials["late"]["panel"])
        if short:
            continue
        qualified[player] = [k for k in full if full[k]["passes"] and trials[k]["passes"]]
        comparisons[player] = {k: {j: dict(panel=gates.wins(trials[k]["panel"], trials[j]["panel"]),
                                            full=gates.beats_full(r, s))
                                    for j, s in full.items() if k != j} for k, r in full.items()}
    if short:
        return
    storage = {}
    for mode in ("control", *shape.MODES):
        a, b = ([refs[k] for k in ("lean", "packed1")] if mode == "control" else
                [panels[WIDE][k+"-"+mode] for k in ("lean", "packed1")])
        if mode != "control":
            assert a["images"] == b["images"]
            assert a["data"]["tables"] == b["data"]["tables"]
        saved = {k: a["capacity"][k]["installed"]-b["capacity"][k]["installed"]
                 for k in ("production", "diagnostic")}
        storage[mode] = dict(saved, ticks=b["panel"]["ticks"]-a["panel"]["ticks"])
    best = min((k for k in qualified[WIDE] if k.startswith("lean-")),
               key=lambda k: results[WIDE][k]["total"]["ticks"])
    a, b = [results[WIDE][k]["total"]["ticks"] for k in (best, "packed1-mixed")]
    credit = (storage["mixed"]["production"] >= 8192 and a*1000 >= b*1003 and
              "packed1-mixed" in qualified[WIDE])
    print("Storage", storage, "vs", best, "incremental", a-b, "credit", credit)
    return dict(qualified=qualified, comparisons=comparisons, storage=storage,
                uncompressed=best, incremental=a-b, credit=credit)


def rebuild(player, k):
    name = player+"-"+k
    r = load(RECORDS/(name+".json"))
    trial = load(RECORDS/(name+"-panel.json"))
    plan = load(RECORDS/(player+"-design.json"))["choices"][k.split("-")[-1]]
    jit = r["jit"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, mac = extract(player, k, Path(tmp)/"src")
        folder = Path(tmp)/name
        lab.disks.compile_disk(src, folder, jit["flags"], mac)
        lab.verify_rebuild(folder, {**jit, **r["installed"]})
        assert read_proof.check(folder, plan) == trial["images"]
        size = resources(folder, k.startswith("packed1"))
        assert dict(size, disk=jit["disk"], free=jit["free"]) == trial["capacity"]["production"]
        out = OUT/"restored"/(name+".dsk")
        out.parent.mkdir(exist_ok=True)
        if not out.exists():
            (folder/"tournament.dsk").rename(out)
        assert digest(out) == jit["disk"]
        print(name, digest(out), flush=True)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] in (["freeze"], ["preflight"]):
        init()
        short = sys.argv[1] == "preflight"
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            capture(root, short)
            decision = evaluate(root, short)
            if not short:
                assert not RECORDS.exists()
                save(root/"selection.json", decision)
                save(root/"hashes.json", hashes(root))
                for p, keys in decision["qualified"].items():
                    for k in keys:
                        extract(p, k, Path(tmp)/(p+"-"+k), root)
                root.rename(RECORDS)
                print("Manifest", digest(RECORDS/"hashes.json"))
    elif sys.argv[1:] in ([], ["rebuild"]):
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        selected = load(RECORDS/"selection.json")
        if len(sys.argv) == 1:
            with patch("lab_tiles.OUT", RECORDS):
                assert evaluate(RECORDS) == selected
        else:
            init()
            for p, keys in selected["qualified"].items():
                for k in keys:
                    rebuild(p, k)
    else:
        raise SystemExit("usage: seal_tiles.py [preflight|freeze|rebuild]")
