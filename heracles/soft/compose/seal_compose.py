"""Replay joins from frozen children; reprice and check diagnostic dependencies."""
import difflib
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile

import assemble as run
from assemble import (HERE, OUT, PLAYER, WIDE, arm, base, certificates, check_full, digest, entry,
                      fixed, folder, gates, init, inventory, join, lab, load, match, mode, read,
                      read_proof, save, stack_tiles, tile)
import overlap
from restore_compose import RECORDS, HASH, extract
from audit_contracts import hashes
from player import guarded
from seal_tiles import verify_build

STAGE = overlap.stage
PLAYERS = (PLAYER, WIDE)


def dependencies():
    inputs = ("plan.md", "lean.md", "assemble.py", "overlap.py")
    return dict(components=[c.HASH for c in (entry, tile, STAGE)],
                local={f: digest(HERE/f) for f in inputs})


def capture(root, p, k):
    name = p+"-"+k
    d = folder(p, k)
    r = load(d/"checked.json")
    assert r["panel"] == load(d/"screen.json")
    b = r["panel"]["build"]
    assert digest(d/"probe") == r["panel"]["host"]
    verify_build(d, b)
    assert certificates(p, k, d) == r["certificates"]
    raw, window = gates.plus.guest_tables(d, edge_bank=(p == PLAYER))
    live = r["live"]
    plan = read(tile, p+"-design")["choices"]["mixed"]
    assert len(raw) == live["bytes"] and live["screen"] == window
    assert hashlib.sha256(raw).hexdigest() == live["tables"]
    assert hashlib.sha256(run.check_tiles.inverse(raw, plan)).hexdigest() == live["normalized"]
    mem = folder(p, k+"-mem")
    info = lab.bench.manifest(mem)
    assert info["source"] == lab.bench.manifest(d)["source"]
    assert digest(mem/"mac.dsk") == info["disk"] and digest(mem/"changes.patch") == b["patch"]
    capacity = dict(resource_bytes=lab.installed(mem)["resource_bytes"], free=info["free"])
    assert capacity["resource_bytes"] <= 157184
    if "entry" in r["tests"]:
        t = folder(p, k+"-test")
        test = r["tests"]["entry"]
        verify_build(t, test["build"])
        assert test == load(t/"oracle.json") and run.link.canonical(t) == r["certificates"]["entry"]
        assert run.price_entry.signatures(t) == test["signatures"]
    shutil.copyfile(d/"changes.patch", root/(name+".patch"))
    decision = load(d/"decision.json")
    save(root/(name+"-panel.json"), dict(r, capacity=capacity, diagnostic=info["disk"]))
    save(root/(name+"-decision.json"), decision)
    if decision.get("stop") is None:
        full = load(d/"full.json")
        assert lab.installed(d) == full["installed"]
        assert full["sources"] == info["source"] and full["diagnostic"] == capacity
        assert full["memory"]["diagnostic"] == info["disk"]
        save(root/(name+".json"), full)


def regenerate(root, p, k):
    """Independent patch and generator paths, including swapped application order."""
    _, (a, _) = run.inputs(p)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        d = Path(tmp)
        src, mac = tile.extract(p, mode(p), d/"tile")
        saved = (src/"engine/search.c").read_text()
        if k == "trio":
            overlap.transform(p)(src)
        run.lower.install(src, a["trees"])
        other, flags = join(p, d/"pair")
        if k == "trio":
            saved = (other/"engine/search.c").read_text()
            overlap.apply_frozen(p, other)
            direct, _ = join(p, d/"direct")
            overlap.transform(p)(direct)
            assert inventory(direct) == inventory(other)
        assert flags == mac and inventory(other) == inventory(src)
        rel = "heracles/engine/search.c"
        patch = "".join(difflib.unified_diff(saved.splitlines(True),
                        (other/"engine/search.c").read_text().splitlines(True), "a/"+rel, "b/"+rel))
        assert patch == (root/(p+"-"+k+".patch")).read_text()
        return inventory(src), mac


def reuse(p, k, r):
    _, (left, right) = run.inputs(p)
    cert = r["certificates"]
    canonical = cert["entry"]
    assert set(canonical) == set(left["canonical"])
    expected = {s: canonical[s] == orig for s, orig in left["canonical"].items()}
    plan = read(tile, p+"-design")["choices"]["mixed"]
    assert cert["readers"] == right["images"]
    for s, image in cert["readers"].items():
        raw = bytes.fromhex(image["image"])
        sig = image["signature"]
        assert hashlib.sha256(raw).hexdigest() == sig["code"]
        proved = read_proof.check_image(raw, plan, s == "n1_sync", sig["refs"])
        assert dict(proved, signature=sig, image=raw.hex()) == image
    chains = read(tile, p+"-"+mode(p)+"-chains")
    assert cert["updates"] == chains["signatures"]
    expected.update({s: True for s in (*cert["readers"], *cert["updates"])})
    assert expected == cert["hits"]
    assert r["live"] == dict(right["data"], bank=dict(right["data"]["bank"], disk=r["panel"]["build"]["disk"]))
    views = right["oracle"]["artificial"]+sum(map(sum, right["oracle"]["cases"].values()))
    cases = sum(row["checks"] for row in stack_tiles.lines()[1])
    count = sum(left["oracle"]["counts"])
    assert (count, views, cases) == (28260, 4622, 977)
    if k == "pair":
        assert all(expected.values()) and not r["tests"] and not r["repeated"]
        assert r["reused"] == dict(entry=count, views=views, chains=cases)
    else:
        assert not expected["ab_entry"]
        assert r["repeated"] == dict(entry=count) and r["reused"] == dict(views=views, chains=cases)
        assert set(r["tests"]) == {"entry"}
        test = r["tests"]["entry"]
        assert test["counts"] == left["oracle"]["counts"] and test["source"] == left["oracle"]["source"]
        assert test["build"]["arm"] == arm(k+"-test")
        assert all(canonical[s]["size"] == v["size"] for s, v in test["signatures"].items())
        assert r["streams"] == read(STAGE, p+"-native")["traces"]
        assert len(r["probe"]) == 64


def replay(root, p, k):
    name = p+"-"+k
    trial = load(root/(name+"-panel.json"))
    panel = trial["panel"]
    build = panel["build"]
    match(panel, base(p)[1])
    assert build["arm"] == arm(k) and build["player"] == p
    assert build["patch"] == digest(root/(name+".patch"))
    src, flags = regenerate(root, p, k)
    assert flags == build["mac_flags"]
    reuse(p, k, trial)
    if k == "pair":
        children, panels = run.inputs(p)
        assert build["patch"] == children[0]["jit"]["patch"]
        shared = None
    else:
        assert trial["merged"] == src
        prior = p+"-pair"
        second = p+"-"+overlap.name(p)
        children = [load(root/(prior+".json")), read(STAGE, second)]
        panels = [load(root/(prior+"-panel.json")), read(STAGE, second+"-panel")]
        shared = (read(STAGE, p+"-lean"), read(STAGE, p+"-lean-panel")["panel"]) if p == WIDE else base(p)
        assert all(r["passes"] for r in children)
    decision = load(root/(name+"-decision.json"))
    assert all(0 < size <= 157184 for size in (build["bytes"], trial["capacity"]["resource_bytes"]))
    if not all(gates.wins(panel, ref) for ref in [base(p)[1], *(s["panel"] for s in panels)]):
        assert decision == dict(passed=False, stop="panel")
    else:
        full = load(root/(name+".json"))
        assert full["sources"] == src and full["diagnostic"] == trial["capacity"]
        assert full["memory"]["diagnostic"] == trial["diagnostic"]
        check_full(p, full, panel, representation=trial["live"])
        assert decision == run.score(p, full, panel, children, panels, shared)
    print(p, k, decision["passed"], trial["reused"], trial["repeated"], decision.get("errors"), flush=True)
    return decision["passed"]


def evaluate(root, short=False, collect=False):
    if collect:
        save(root/"inputs.json", dependencies())
    assert load(root/"inputs.json") == dependencies()
    transfer = read(STAGE, "selection")
    assert not transfer["original_transfer"] and transfer["matched"]["passed"]
    qualified = {p: [] for p in PLAYERS}
    for k in ("pair",) if short else ("pair", "trio"):
        if k == "trio" and not all(qualified.values()):
            break
        for p in PLAYERS:
            if collect:
                capture(root, p, k)
            if not replay(root, p, k):
                break
            qualified[p].append(k)
    return dict(qualified=qualified, unpruned_trio=False)


def check_build(p, k):
    name = p+"-"+k
    full = load(RECORDS/(name+".json"))
    test = load(RECORDS/(name+"-panel.json"))
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, mac = extract(p, k, Path(tmp)/"source")
        dest = Path(tmp)/"player"
        lab.disks.compile_disk(src, dest, full["jit"]["flags"], mac)
        lab.verify_rebuild(dest, {**full["jit"], **full["installed"]})
        assert certificates(p, k, dest) == test["certificates"]
        disk = OUT/"restored"/(name+".dsk")
        disk.parent.mkdir(exist_ok=True)
        if not disk.exists():
            (dest/"tournament.dsk").rename(disk)
        assert digest(disk) == full["jit"]["disk"]
        print(name, digest(disk), flush=True)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] in (["preflight"], ["freeze"]):
        init()
        short = sys.argv[1] == "preflight"
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            decision = evaluate(root, short, True)
            if not short:
                assert not RECORDS.exists()
                save(root/"selection.json", decision)
                save(root/"hashes.json", hashes(root))
                for p, keys in decision["qualified"].items():
                    for k in keys:
                        extract(p, k, Path(tmp)/(p+"-"+k), root)
                root.rename(RECORDS)
                print("Manifest", digest(RECORDS/"hashes.json"), decision)
    elif sys.argv[1:] in ([], ["rebuild"]):
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        decision = load(RECORDS/"selection.json")
        if len(sys.argv) == 1:
            assert evaluate(RECORDS) == decision
        else:
            init()
            for p, keys in decision["qualified"].items():
                for k in keys:
                    check_build(p, k)
    else:
        raise SystemExit("usage: seal_compose.py [preflight|freeze|rebuild]")
