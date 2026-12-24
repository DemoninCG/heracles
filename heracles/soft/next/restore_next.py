"""Recover a qualified N1 source tree with Git and the Python standard library."""
import os
from pathlib import Path
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from materialize import apply
from player import MEASURE, PLAYER, WIDE, digest, load

ARCHIVE = HERE.parent/"evidence/quiet"
SEALED = HERE/"evidence"
MANIFEST = "e0dcb9456c41615a0ed1c90cfca8e808a77d3bf56e7eddad7c7ed9403628a18c"
TARGETS = {PLAYER: ("joined", "p1-joined"), WIDE: ("batch", "joined", "p1-batch", "p1-joined")}


def reference(name):
    record = ARCHIVE/(name+".json")
    assert digest(ARCHIVE/"hashes.json") == "471869c2260ecdf3c1c3035d84e3eb47c893aaa862fdcaea287b77a5bd93f2f6"
    assert digest(record) == load(ARCHIVE/"hashes.json")[record.name]
    return load(record)


def rematched(name):
    """P1 chose the layout independently. Pin the decision and its parent."""
    data = MEASURE/"architecture/wide_pairs/evidence"
    decision = data/"decision.json"
    assert digest(decision) == "627b6b002f8b258330dc6e6a8315a34acc4309c2adc75f46dbe4f32f556bb8ff"
    spec = load(decision)[name]
    report = data/(name+"-match.json")
    assert spec["arm"] == "match" and digest(report) == spec["report"]
    r, base = load(report), reference(name)
    assert r["reference"] == base["jit"]["disk"] and r["qualifies"]
    assert r["data"]["normalized"] == base["guest_tables"] and r["jit"]["disk"] == spec["disk"]
    assert r["sources"]["heracles/engine/nnue_data_v33.h"] == spec["header"]
    return dict(r, guest_tables=r["data"]["tables"], screen=r["data"]["screen"],
                bank=r["data"]["bank"], header=spec["header"])


def sources(name, arm, root):
    if not arm.startswith("p1-"):
        reference(name)
        return apply(ARCHIVE, name, root)
    sys.path.insert(0, str(MEASURE/"architecture/wide_pairs"))
    import layout
    src, mac = layout.materialize(name, "match", root)
    assert inventory(src) == rematched(name)["sources"]
    return src, mac


def inventory(src):
    return {str(p.relative_to(src.parent)): digest(p) for p in src.rglob("*") if p.is_file()}


def extract(player, arm, root, folder=SEALED):
    assert arm in TARGETS[player]
    name = player+"-"+arm
    record = folder/(name+".json")
    delta = folder/(player+"-"+arm.removeprefix("p1-")+".patch")
    if folder == SEALED:
        assert digest(folder/"hashes.json") == MANIFEST
    hashes = load(folder/"hashes.json")
    assert all(digest(p) == hashes[p.name] for p in (record, delta))
    report = load(record)
    jit = report["jit"]
    assert report["passes"] and jit["player"] == player and jit["arm"] == arm
    assert jit["patch"] == digest(delta)
    src, mac = sources(player, arm, root)
    sp.run(["git", "apply", "--no-index", delta.resolve()], cwd=root,
           env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.resolve().parent)), check=True)
    assert inventory(src) == report["sources"] and mac == jit["mac_flags"]
    return src, mac


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4 or sys.argv[2] not in TARGETS.get(sys.argv[1], ()):
        raise SystemExit("usage: restore_next.py PLAYER ARM EMPTY_DIRECTORY")
    src, mac = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(mac)))
