"""Regenerate the P20 cuts, check all emitted instruction fields and replay stock decisions."""
import difflib
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

import play20 as game
from play20 import (HERE, KEY, OUT, PLAYER, WIDE, arm, b, control, digest, folder, gates, grow20,
                    lab, load, parent, prev, save, signature, transform, windows)
import scout20
from check20 import check_bytes
from profile20 import LOCK
from restore_streams import HASH, RECORDS, extract, inventory
import seal19
from seal19 import hashes, verify_build


def image(d, plan, name):
    local = dict(plan, sites=[dict(s, function=name) for s in plan["sites"]])
    sig = signature(d, local)
    pc, data = lab.binary(d, name)
    raw = bytearray(data)
    for offset, _ in sig["refs"]:
        raw[offset:offset+4] = bytes(4)
    assert scout20.sha(raw) == sig["code"]
    return dict(start=pc, code=raw.hex(), signature=sig)


def capture(root, p, k, plan, parent_image):
    name = p+"-"+k
    d, test = folder(p, k), folder(p, k+"-cabi")
    r = load(d/"measured.json")
    assert r["panel"] == load(d/"screen.json") and digest(d/"probe") == r["panel"]["host"]
    assert r["oracle"] == load(test/"oracle.json")
    verify_build(d, r["panel"]["build"])
    verify_build(test, r["oracle"]["build"])
    assert lab.bench.manifest(d)["source"] == r["sources"]
    assert game.live(d, p, k) == r["live"]
    assert game.contracts(d, p, plan, k) == r["links"]
    assert windows(test, plan, k) == r["oracle"]["linked"]
    old = image(test, plan, "old_quiets")
    assert dict(old, start=parent_image["start"]) == parent_image
    production = image(d, plan, "movegen_quiet")
    assert signature(test, plan) == production["signature"]
    save(root/(name+"-linked.json"), production)
    shutil.copyfile(d/"changes.patch", root/(name+".patch"))
    shutil.copyfile(d/"measured.json", root/(name+"-panel.json"))


def inspect(link, body, plan, k):
    sig = body["signature"]
    code = bytes.fromhex(body["code"])
    assert link["quiet"] == sig and scout20.sha(code) == sig["code"]
    assert len(code) == sig["size"] == link["windows"]["size"]
    fields = set()
    tables = {s["tab"] for s in plan["sites"]} | {v for s in plan["sites"] for v in s["tables"]}
    for addr, label in sig["refs"]:
        assert label in tables | {"is_square_attacked"}
        assert code[addr:addr+4] == bytes(4)
        fields.update(range(addr, addr+4))
    last = 0
    indices = set()
    for w in link["windows"]["windows"]:
        i, a, z = w["index"], w["begin"], w["end"]
        assert last <= a < z <= len(code) and not (a | z) & 1
        assert fields.isdisjoint(range(a, z)) and code[a:z].hex() == w["code"]
        assert check_bytes(code[a:z], plan["sites"][i], k) == w["regs"]
        indices.add(i)
        last = z
    assert indices == set(plan["arms"][k])


def panel(root, p, k, plan):
    name = p+"-"+k
    r = load(root/(name+"-panel.json"))
    trial, oracle = r["panel"], r["oracle"]
    build = trial["build"]
    assert (build["arm"], build["player"]) == (arm(k), p)
    assert build["bytes"] <= 157184 and build["free"] >= 0
    assert oracle["build"]["arm"] == arm(k+"-cabi") and oracle["build"]["player"] == p
    tests = dict(zip(b.checks.CASES, ([21, 16], [49, 19], [23, 16], [35, 12]), strict=True))
    assert oracle["tests"] == dict(cases=tests, synthetic=[1280, 1280])
    assert oracle["linked"] == r["links"]["windows"]
    assert r["links"]["parent"] == digest(parent.RECORDS/(p+"-"+KEY+"-panel.json"))
    inspect(r["links"], load(root/(name+"-linked.json")), plan, k)
    delta = root/(name+".patch")
    assert build["patch"] == digest(delta) and b.hunk(delta) == r["hunk"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = parent.extract(p, KEY, Path(tmp)/"src")
        f = src/"engine"/plan["sites"][0]["file"]
        path = str(f.relative_to(src.parent))
        original = f.read_text().splitlines(True)
        transform(plan, k)(src)
        change = difflib.unified_diff(original, f.read_text().splitlines(True), "a/"+path, "b/"+path)
        assert "".join(change) == delta.read_text()
        assert inventory(src) == r["sources"] and flags == build["mac_flags"]
    prior = control(p)
    state = prior["live"]
    assert r["live"] == dict(state, bank=dict(state["bank"], disk=build["disk"]))
    b.assemble.match(trial, prior["panel"])
    assert r["passed"] == gates.wins(trial, prior["panel"])
    print(name, trial["ticks"], build["bytes"], len(oracle["linked"]["windows"]), r["passed"], flush=True)
    return r


def evaluate(root, collect=False, short=False):
    if collect:
        for stem in ("protocol", "scout", "plan", "choice"):
            shutil.copyfile(OUT/(stem+".json"), root/(stem+".json"))
    assert digest(root/"protocol.json") == LOCK and load(root/"protocol.json") == game.protocol(root)
    scout = load(root/"scout.json")
    assert scout["input"] == control(PLAYER)["panel"]["build"]["disk"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        (src, flags), _ = scout20.source(Path(tmp)/"tree")
        engine = src/"engine"
        report = scout20.discover(engine, flags)
        sites = report.pop("sites")
        assert report == scout["recognition"]
        assert scout20.perturb(engine, flags, sites) == scout["tests"]
    for s, suite in scout["traffic"]["suites"].items():
        assert suite["trace"] == control(PLAYER)["panel"]["suites"][s]["trace"]
    plan = grow20.inputs(scout)
    assert plan == load(root/"plan.json")
    times, qualified, increments = {}, {}, {}
    selection = load(root/"choice.json")
    for p in (PLAYER, WIDE):
        if collect:
            base = prev.OUT/(p+"-"+prev.arm(KEY))
            verify_build(base, control(p)["panel"]["build"])
            save(root/(p+"-parent.json"), image(base, plan, "movegen_quiet"))
        original = load(root/(p+"-parent.json"))
        assert scout20.sha(bytes.fromhex(original["code"])) == original["signature"]["code"]
        rows = {}
        for k in plan["arms"] if p == PLAYER else qualified[PLAYER]:
            if collect:
                capture(root, p, k, plan, original)
                times[p+"-"+k+"-panel"] = load(folder(p, k)/"panel-time.json")["seconds"]
            rows[k] = panel(root, p, k, plan)
            assert rows[k]["hunk"] == selection["hunks"][k]
        if p == PLAYER:
            assert game.decide(rows, LOCK) == selection
            if short:
                return
        completed = {}
        for k in selection["advance"] if p == PLAYER else qualified[PLAYER]:
            with patch.multiple(seal19, game=game, folder=folder):
                result = seal19.full(root, p, k, rows[k], collect)
            if collect:
                times[p+"-"+k+"-full"] = load(folder(p, k)/"full-time.json")["seconds"]
            if result:
                completed[k] = result
        qualified[p] = list(completed)
        if len(completed) == 2:
            winner, second = completed
            a, c = completed.values()
            increments[p] = dict(winner=winner, control=second,
                                 panel=gates.wins(rows[winner]["panel"], rows[second]["panel"]),
                                 full=gates.beats_full(a, c), saved=c["total"]["ticks"]-a["total"]["ticks"],
                                 gain=round(100*(c["total"]["ticks"]/a["total"]["ticks"]-1), 5))
    if collect:
        save(root/"times.json", times)
    wall = load(root/"times.json")
    names = {f.stem for f in root.glob("*-panel.json")}
    names.update(f.name.removesuffix("-decision.json")+"-full" for f in root.glob("*-decision.json"))
    assert names == wall.keys() and min(wall.values()) > 0
    return dict(protocol=LOCK, qualified=qualified, incremental=increments)


def rebuild(p, k):
    name = p+"-"+k
    full = load(RECORDS/(name+".json"))
    plan = load(RECORDS/"plan.json")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)/"src"
        sp.run(["python3", "-SB", HERE/"restore_streams.py", p, k, root], check=True)
        d = Path(tmp)/"rebuilt"
        jit = full["jit"]
        lab.disks.compile_disk(root/"heracles", d, jit["flags"], jit["mac_flags"])
        lab.verify_rebuild(d, {**jit, **full["installed"]})
        assert game.contracts(d, p, plan, k) == load(RECORDS/(name+"-panel.json"))["links"]
        assert image(d, plan, "movegen_quiet") == load(RECORDS/(name+"-linked.json"))
        disk = OUT/"restored"/(name+".dsk")
        disk.parent.mkdir(exist_ok=True)
        if not disk.exists():
            (d/"tournament.dsk").rename(disk)
        assert digest(disk) == jit["disk"]
        print(name, digest(disk), flush=True)


if __name__ == "__main__":
    b.weave.guarded()
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] in (["panels"], ["freeze"]):
        game.init()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            choice = evaluate(root, True, sys.argv[1:] == ["panels"])
            if choice is not None:
                assert not RECORDS.exists()
                save(root/"selection.json", choice)
                save(root/"hashes.json", hashes(root))
                for player, keys in choice["qualified"].items():
                    for key in keys:
                        extract(player, key, Path(tmp)/(player+"-"+key), root)
                root.rename(RECORDS)
                print("Manifest", digest(RECORDS/"hashes.json"), choice)
    else:
        assert sys.argv[1:] in ([], ["rebuild"])
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        choice = load(RECORDS/"selection.json")
        if len(sys.argv) == 1:
            assert evaluate(RECORDS) == choice
        else:
            game.init()
            for player, keys in choice["qualified"].items():
                for key in keys:
                    rebuild(player, key)
