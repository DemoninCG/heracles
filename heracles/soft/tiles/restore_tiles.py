"""Recover a qualified tile disk's sources with Git and Python's standard library."""
import os
from pathlib import Path
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"paths"))
from restore_paths import PLAYER, WIDE, digest, extract as previous, inventory, load

RECORDS = HERE/"evidence"
HASH = "8f46aca803026eb208deeb33fb82e5062e39b2afa22cb0f26e9c178a6a3ac6ef"


def extract(player, key, root, records=RECORDS):
    assert __debug__ and player in (PLAYER, WIDE)
    if records == RECORDS:
        assert digest(records/"hashes.json") == HASH
    hashes = load(records/"hashes.json")
    assert digest(records/"selection.json") == hashes["selection.json"]
    assert key in load(records/"selection.json")["qualified"][player]
    name = player+"-"+key
    report, patch = (records/(name+ext) for ext in (".json", ".patch"))
    assert all(digest(p) == hashes[p.name] for p in (report, patch))
    data = load(report)
    jit = data["jit"]
    assert data["passes"] and jit["player"] == player and jit["arm"] == "p1-P4-"+key
    assert jit["patch"] == digest(patch)
    src, flags = previous(player, "local", root)
    # The build adapter uses empty files as the base for newly added
    # sources. The empty segment map has no diff hunk of its own.
    if player == WIDE:
        extra = ["segs.txt", "crt_inflate.c"]
        if key.startswith("packed1-"):
            extra += ["crt_wrap.S", "mac_rsrc.py"]
        for f in extra:
            (src/"mac"/f).touch(exist_ok=False)
    sp.run(["git", "apply", "--no-index", patch.resolve()], cwd=root, check=True,
           env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.resolve().parent)))
    assert inventory(src) == data["sources"] and flags == jit["mac_flags"]
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4 or sys.argv[1] not in (PLAYER, WIDE):
        raise SystemExit("usage: restore_tiles.py PLAYER KEY NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
