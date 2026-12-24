"""Private, digest-checked Lasso restores for path experiments."""
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"lasso"))
from restore_lasso import HASH, RECORDS, extract
import lab_next as lab
import gates
import checks
import sweep
from player import LAB, PLAYER, WIDE, digest, edit, load, save

sys.path.insert(0, str(HERE))
OUT = LAB/"build/soft/paths"
PARENT = "joint-compact"


def base(player):
    assert digest(RECORDS/"hashes.json") == HASH
    hashes = load(RECORDS/"hashes.json")
    files = [RECORDS/(player+"-"+k+".json") for k in (PARENT, "panels")]
    assert all(digest(p) == hashes[p.name] for p in files)
    full, screens = map(load, files)
    panel = screens[PARENT]["panel"]
    assert full["passes"] and full["jit"]["disk"] == panel["build"]["disk"]
    return full, panel


def arm(key):
    return "p1-P2-"+key


def folder(player, key):
    return lab.directory(player, arm(key))


def init():
    lab.OUT = gates.OUT = lab.disks.OUT = OUT
    lab.sources = lambda player, arm, path: extract(player, PARENT, path)
    lab.init()
    for player in (PLAYER, WIDE):
        ref = base(player)[1]
        path = lab.directory(player, "control")
        path.mkdir(exist_ok=True)
        if not (path/"screen.json").exists():
            save(path/"screen.json", ref)
        assert load(path/"screen.json") == ref


def baseline(player):
    ref, panel = base(player)
    t = time.monotonic()
    r = lab.screen(player, arm("base"))
    assert r["suites"] == panel["suites"] and r["inputs"] == panel["inputs"]
    assert all(r["build"][k] == panel["build"][k] for k in ("application", "uci", "flags", "bytes", "free"))
    assert r["host"] == panel["host"]
    path = folder(player, "base")
    lab.verify_rebuild(path, {**ref["jit"], **ref["installed"]})
    print("Reproduced", player, PARENT, r["ticks"], round(time.monotonic()-t, 2), flush=True)
    return path


if __name__ == "__main__":
    init()
    for player in sys.argv[1:] or (PLAYER, WIDE):
        baseline(player)
