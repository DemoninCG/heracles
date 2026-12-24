"""Replay P6 profiling, graph generation, selection and matched transfer."""
import difflib
from pathlib import Path
import shutil
import sys
import tempfile

import screen
from screen import (HERE, OUT, PLAYER, WIDE, arm, base, certificate, digest, folder, gates,
                    hunk, lab, load, resume, save)
sys.path.insert(0, str(HERE))
import lean
import delta
import economy
from observe import P3, guarded
from audit_contracts import check_full, hashes
from restore_regions import HASH, RECORDS, extract, inventory, parent

ARMS = {PLAYER: tuple(resume.ARMS), WIDE: ("lean", "lean-thread")}
FULL = {PLAYER: ("thread",), WIDE: ARMS[WIDE]}
INPUTS = ("plan.md", "transfer.md", "refusal.txt", "native.py", "observe.py", "first.py",
          "economy.py", "delta.py", "p6_resume.py", "screen.py", "lean.py")


def capture(root, short):
    files = ["first.json", "choice.json", "delta.json", PLAYER+"-thread-pc.json.gz"]
    for p in ARMS:
        files.extend(p+"-"+tag for tag in ("pc.json.gz", "economy.json", "native.json"))
    for f in files:
        shutil.copyfile(OUT/f, root/f)
    shutil.copyfile(OUT/(folder(WIDE, "thread").name+"-rejected.json"), root/"rejected.json")
    shutil.copyfile(lean.tiles.OUT/(WIDE+"-"+lean.tiles.arm("lean"))/"changes.patch", root/"startup.patch")
    save(root/"inputs.json", {f: digest(HERE/f) for f in INPUTS})
    for p, keys in ARMS.items():
        economy.validate(P3/(p+"-p1-P3-base"), delta.unpack(root/(p+"-pc.json.gz")))
        for k in keys:
            if short and p == WIDE:
                continue
            d = folder(p, k)
            name = p+"-"+k
            test = load(d/"measured.json")
            assert test["panel"] == load(d/"screen.json")
            b = test["panel"]["build"]
            assert digest(d/"mac.dsk") == b["disk"] and digest(d/"probe") == test["panel"]["host"]
            assert b["application"] == lab.bench.application(d) and digest(d/"uci") == b["uci"]
            assert b["bytes"] == lab.installed(d)["resource_bytes"]
            assert certificate(d) == test["linked"]
            shutil.copyfile(d/"measured.json", root/(name+"-panel.json"))
            shutil.copyfile(d/"changes.patch", root/(name+".patch"))
            if k == "thread":
                economy.validate(d, delta.unpack(root/(PLAYER+"-thread-pc.json.gz")))
            if short or k not in FULL[p]:
                continue
            full = dict(load(d/"result.json"), **load(d/"details.json"), cross=load(d/"cross.json"))
            assert full["installed"] == lab.installed(d)
            assert full["sources"] == lab.bench.manifest(d)["source"]
            mem = folder(p, k+"-mem")
            assert full["memory"]["diagnostic"] == digest(mem/"mac.dsk")
            assert full["diagnostic"]["resource_bytes"] == lab.installed(mem)["resource_bytes"]
            assert lab.bench.manifest(mem)["source"] == full["sources"]
            save(root/(name+".json"), full)
            if k == "lean":
                shutil.copyfile(d/"restored.json", root/"restored.json")
    if not short:
        shutil.copyfile(OUT/"lean.json", root/"lean.json")


def profiles(root):
    first = load(root/"first.json")
    assert first["source"] == digest(HERE/"first.py")
    for p in ARMS:
        path = root/(p+"-pc.json.gz")
        r = delta.unpack(path)
        prices = economy.prices(r, first if p == PLAYER else None)
        assert dict(data=digest(path), **prices) == load(root/(p+"-economy.json"))
        native = load(root/(p+"-native.json"))
        assert native["generator"] == digest(HERE/"p6_resume.py")
        assert set(native["probes"]) == ({"base", *resume.ARMS} if p == PLAYER else {"base", "thread"})
        dispatch, = (v for k, v in prices["sites"].items() if k.startswith("dispatch/ab_entry/"))
        for s, count in zip(lab.PANEL, dispatch, strict=True):
            t = native["traces"][s]
            assert count == t["inner"] == sum(t["counters"]) and 0 < t["outer"] <= count
            assert len(t["counters"]) == len(native["graph"]["states"])
        print(p, "dispatch", dispatch, flush=True)
    before, after = (delta.unpack(root/(PLAYER+k+"-pc.json.gz")) for k in ("", "-thread"))
    panel = load(root/(PLAYER+"-thread-panel.json"))["panel"]
    assert delta.explain(before, after, panel, load(root/(PLAYER+"-native.json"))) == load(root/"delta.json")


def replay(root, p, k):
    report = load(root/(p+"-"+k+"-panel.json"))
    t = report["panel"]
    lean.tiles.match(t, base(p)[1])
    assert report["passed"] == gates.wins(t, base(p)[1]) and report["wall"] > 0
    assert t["build"]["player"] == p and t["build"]["arm"] == arm(k)
    patch = root/(p+"-"+k+".patch")
    assert digest(patch) == t["build"]["patch"]
    assert report["hunk"] == (hunk(patch) if k != "lean" else None)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        dest = Path(tmp)/"src"
        src, flags = parent(p, "local", dest) if p == PLAYER else lean.source(p, k, dest)
        search = src/"engine/search.c"
        old = search.read_text()
        if k != "lean":
            graph = resume.install(src, k.removeprefix("lean-"))
            assert graph == load(root/(p+"-native.json"))["graph"]
        rel = "heracles/engine/search.c"
        changes = difflib.unified_diff(old.splitlines(True), search.read_text().splitlines(True),
                                       "a/"+rel, "b/"+rel)
        assert "".join(changes) == patch.read_text() and t["build"]["mac_flags"] == flags
        return report, inventory(src)


def evaluate(root, short=False):
    assert {f: digest(HERE/f) for f in INPUTS} == load(root/"inputs.json")
    profiles(root)
    lock = load(root/"choice.json")
    assert lock["native"] == digest(root/(PLAYER+"-native.json"))
    assert all(digest(HERE/f) == sha for f, sha in lock["files"].items())
    assert all(digest(root/(PLAYER+"-"+k+"-panel.json")) == sha for k, sha in lock["measurements"].items())
    tests, complete = {}, {}
    for p, keys in ARMS.items():
        if short and p == WIDE:
            continue
        for k in keys:
            test, src = replay(root, p, k)
            panel = test["panel"]
            if p == PLAYER:
                tests[k] = test
            print(p, k, panel["ticks"], panel["build"]["bytes"], test["passed"], flush=True)
            if short or k not in FULL[p]:
                continue
            r = load(root/(p+"-"+k+".json"))
            assert r["sources"] == src and r["cross"]["disk"] == r["jit"]["disk"]
            assert set(r["cross"]["ticks"]) == set(lab.PANEL) and min(r["cross"]["ticks"].values()) > 0
            check_full(p, r, panel)
            complete[k] = panel, r
    assert all(lock[k] == v for k, v in screen.decide(tests).items()) and lock["transfer"] == ["thread"]
    expected = lean.control()
    assert digest(root/"startup.patch") == expected["panel"]["build"]["patch"]
    assert load(root/"rejected.json")["stage"] == "production" and "volume full" in (HERE/"refusal.txt").read_text()
    if short:
        return
    assert load(root/(WIDE+"-lean-thread-panel.json"))["hunk"] == lock["hunks"]["thread"]
    a, b = [complete[k] for k in ("lean", "lean-thread")]
    original = expected["panel"]
    assert a[0] == dict(original, build=dict(original["build"], **{k: a[0]["build"][k] for k in ("arm", "patch", "disk")}))
    assert a[1]["startup"] == expected["capacity"]["boot"]
    assert a[1]["memory"]["allocations"] == expected["capacity"]["allocations"]
    for key, obj in load(root/"restored.json").items():
        prior = expected["capacity"][key]
        assert obj["disk"] == prior["disk"] and obj["resource_bytes"] == prior["installed"]
        assert obj["raw"] == a[1]["memory"]["disk" if key == "production" else "diagnostic"]
    decision = lean.decide(a, b)
    assert load(root/"lean.json") == decision
    qualified = {PLAYER: ["thread"] if complete["thread"][1]["passes"] else [],
                 WIDE: ["lean-thread"] if decision["passed"] else []}
    return dict(qualified=qualified, original_transfer=False, matched=decision)


def rebuild(p, k):
    name = p+"-"+k
    r = load(RECORDS/(name+".json"))
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = extract(p, k, Path(tmp)/"src")
        d = Path(tmp)/name
        lab.disks.compile_disk(src, d, r["jit"]["flags"], flags)
        lab.verify_rebuild(d, {**r["jit"], **r["installed"]})
        assert certificate(d) == load(RECORDS/(name+"-panel.json"))["linked"]
        out = OUT/"restored"/(name+".dsk")
        out.parent.mkdir(exist_ok=True)
        if not out.exists():
            (d/"tournament.dsk").rename(out)
        assert digest(out) == r["jit"]["disk"]
        print(name, digest(out), flush=True)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] in (["preflight"], ["freeze"]):
        screen.init()
        short = sys.argv[1] == "preflight"
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            capture(root, short)
            selection = evaluate(root, short)
            if not short:
                assert not RECORDS.exists()
                save(root/"selection.json", selection)
                save(root/"hashes.json", hashes(root))
                for p, keys in FULL.items():
                    for k in keys:
                        if k == "lean" or k in selection["qualified"][p]:
                            extract(p, k, Path(tmp)/(p+"-"+k), root)
                root.rename(RECORDS)
                print("Manifest", digest(RECORDS/"hashes.json"), selection)
    elif sys.argv[1:] in ([], ["rebuild"]):
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        selected = load(RECORDS/"selection.json")
        if len(sys.argv) == 1:
            assert evaluate(RECORDS) == selected
        else:
            screen.init()
            for p, keys in FULL.items():
                for k in keys:
                    if k == "lean" or k in selected["qualified"][p]:
                        rebuild(p, k)
    else:
        raise SystemExit("usage: seal_regions.py [preflight|freeze|rebuild]")
