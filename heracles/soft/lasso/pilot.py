"""Private N1 restores and comparable guest runs for L1."""
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"next"))
import lab_next as lab
import gates
import checks
import sweep
from restore_next import MANIFEST, SEALED, extract, inventory
from player import LAB, PLAYER, WIDE, digest, edit, load, save

sys.path.insert(0, str(HERE))  # prefer the pilot generators over the older trials
OUT = LAB/"build/soft/lasso"
PARENT = "p1-joined"


def base(player):
    assert digest(SEALED/"hashes.json") == MANIFEST
    files = load(SEALED/"hashes.json")
    name = player+"-"+PARENT+".json"
    assert all(digest(SEALED/key) == files[key] for key in (name, "panels.json"))
    return load(SEALED/name), load(SEALED/"panels.json")[player][PARENT]


def init():
    # All L1 builds start at the sealed patch, even in the no-change arm.
    lab.OUT = gates.OUT = OUT
    lab.sources = lambda player, arm, path: extract(player, PARENT, path)
    lab.init()
    for player in (PLAYER, WIDE):
        # lab.screen uses the original layout's host trace for all exact
        # comparisons. Seed that independent reference from the archive.
        _, panel = base(player)
        path = lab.directory(player, "control")
        path.mkdir(exist_ok=True)
        reference = load(SEALED/"panels.json")[player]["control"]
        assert all(row["trace"] == panel["suites"][k]["trace"] for k, row in reference["suites"].items())
        if not (path/"screen.json").exists():
            save(path/"screen.json", reference)
        assert load(path/"screen.json") == reference


def arm(key):
    return "p1-L1-"+key


def folder(player, key):
    return lab.directory(player, arm(key))


def baseline(player):
    ref, panel = base(player)
    t = time.monotonic()
    r = lab.screen(player, arm("base"))
    assert r["inputs"] == panel["inputs"] and r["suites"] == panel["suites"]
    assert all(r["build"][k] == panel["build"][k] for k in ("application", "uci", "flags", "bytes", "free"))
    assert r["host"] == panel["host"]
    path = folder(player, "base")
    lab.verify_rebuild(path, {**ref["jit"], **ref["installed"]})
    print("Reproduced N1", player, r["ticks"], round(time.monotonic()-t, 2), flush=True)
    return path


if __name__ == "__main__":
    init()
    for player in sys.argv[1:] or (PLAYER, WIDE):
        baseline(player)
