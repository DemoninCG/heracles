"""P6b: one unchanged transfer and its freshly rebuilt matched control."""
import sys
import time

import screen
from screen import (HERE, OUT, PLAYER, WIDE, arm, base, certificate, digest, fixed, folder,
                    gates, hunk, lab, load, qualify, save)
sys.path.insert(0, str(HERE.parent/"tiles"))
import lab_tiles as tiles
import restore_tiles


def control():
    root = restore_tiles.RECORDS
    assert digest(root/"hashes.json") == restore_tiles.HASH
    files = load(root/"hashes.json")
    assert all(digest(root/k) == files[k] for k in ("controls.json", "inputs.json"))
    for f, sha in load(root/"inputs.json")["upstream"].items():
        assert digest(tiles.V35/f) == sha
    return load(root/"controls.json")["lean"]


def source(player, name, root):
    assert player == WIDE
    src, flags = tiles.sources(player, tiles.arm("lean"), root)
    tiles.startup(src, False)
    return src, flags


def run(k):
    failed = OUT/(folder(WIDE, "thread").name+"-rejected.json")
    assert load(failed)["stage"] == "production"
    lock = load(OUT/"choice.json")
    assert lock["transfer"] == ["thread"]
    assert all(digest(HERE/f) == sha for f, sha in lock["files"].items())
    assert digest(OUT/(PLAYER+"-native.json")) == lock["native"]
    assert all(digest(folder(PLAYER, i)/"measured.json") == sha for i, sha in lock["measurements"].items())
    start = time.monotonic()
    expected = control()
    lab.sources = source
    d = folder(WIDE, k)
    transform = None if k == "lean" else screen.installer(WIDE, "thread")
    ref = base(WIDE)[1]
    trial = lab.screen(WIDE, arm(k), transform)
    tiles.match(trial, ref)
    delta = d/"changes.patch"
    cert = certificate(d)
    diagnostic = lab.build(WIDE, arm(k), transform, True)
    if k == "lean":
        assert not delta.stat().st_size
        compare = expected["panel"]
        assert trial == dict(compare, build=dict(compare["build"], arm=arm(k), patch=digest(delta),
                                                  disk=trial["build"]["disk"]))
        restored = {}
        for f, suffix in (("production", ""), ("diagnostic", "-mem")):
            path = folder(WIDE, k+suffix)
            original = tiles.OUT/(WIDE+"-"+tiles.arm("lean")+suffix)
            prior = expected["capacity"][f]
            assert digest(original/"mac.dsk") == prior["disk"]
            # A fresh HFS install dates five fields. Restore just those
            # before checking every byte against the sealed P4 disk.
            dates = lab.installed(original)
            lab.verify_rebuild(path, dict(dates, disk=prior["disk"], application=lab.bench.application(original),
                                         uci=digest(original/"uci")))
            r = tiles.resources(path, False)
            data = lab.bench.manifest(path)
            assert dict(r, disk=digest(path/"tournament.dsk"), free=data["free"]) == prior
            restored[f] = dict(dates, disk=prior["disk"], raw=digest(path/"mac.dsk"))
        fixed(d/"restored.json", restored)
        fingerprint = None
    else:
        fingerprint = hunk(delta)
        assert fingerprint == lock["hunks"]["thread"]
        assert gates.wins(trial, expected["panel"]) and gates.wins(trial, ref)
    report = dict(panel=trial, passed=gates.wins(trial, ref), linked=cert, hunk=fingerprint)
    if not (d/"measured.json").exists():
        save(d/"measured.json", dict(report, wall=time.monotonic()-start))
    r = load(d/"measured.json")
    assert r == dict(report, wall=r["wall"])
    print(k, trial["ticks"], trial["build"]["bytes"], diagnostic["bytes"], flush=True)
    full = qualify(WIDE, k, r, transform)
    assert full["memory"]["diagnostic"] == diagnostic["disk"]
    if k == "lean":
        assert full["startup"] == expected["capacity"]["boot"]
        assert full["memory"]["allocations"] == expected["capacity"]["allocations"]


def decide(a, b):
    panel, full = [fn(b[i], a[i]) for i, fn in enumerate((gates.wins, gates.beats_full))]
    return dict(panel=panel, full=full, passed=panel and full and b[1]["passes"] and gates.wins(b[0], base(WIDE)[1]),
                speed=round(100*(a[1]["total"]["ticks"]/b[1]["total"]["ticks"]-1), 5))


if __name__ == "__main__":
    screen.init()
    assert sys.argv[1:] in (["lean"], ["lean-thread"], ["decide"])
    if sys.argv[1] == "decide":
        data = [[load(folder(WIDE, k)/(f+".json")) for f in ("screen", "result")] for k in ("lean", "lean-thread")]
        print(fixed(OUT/"lean.json", decide(*data)))
    else:
        run(sys.argv[1])
