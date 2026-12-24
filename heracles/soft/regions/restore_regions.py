"""Restore the P6 dispatcher or its matched lean control with Python and Git."""
import os
from pathlib import Path
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"paths"))
from restore_paths import PLAYER, WIDE, digest, extract as parent, inventory, load

RECORDS = HERE/"evidence"
HASH = "7c6b28efc51ff877a864eaacd3835afe8239e0bf86ce618f8dbf560f35228993"


def extract(p, key, root, records=RECORDS):
    assert __debug__ and p in (PLAYER, WIDE)
    if records == RECORDS:
        assert digest(records/"hashes.json") == HASH
    hashes = load(records/"hashes.json")

    def checked(file):
        path = records/file
        assert digest(path) == hashes[file]
        return path

    def apply(path):
        sp.run(["git", "apply", "--no-index", path.resolve()], cwd=root, check=True,
               env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.resolve().parent)))

    chosen = load(checked("selection.json"))
    control = (p, key) == (WIDE, "lean")
    assert control or key in chosen["qualified"][p]
    data = load(checked(p+"-"+key+".json"))
    jit = data["jit"]
    assert data["passes"] or control
    assert jit["player"] == p and jit["arm"] == "p1-P6-"+key
    src, flags = parent(p, "local", root)
    if p == WIDE:
        for f in ("segs.txt", "crt_inflate.c"):
            (src/"mac"/f).touch(exist_ok=False)
        apply(checked("startup.patch"))
    if not control:
        patch = checked(p+"-"+key+".patch")
        assert jit["patch"] == digest(patch)
        apply(patch)
    assert inventory(src) == data["sources"] and flags == jit["mac_flags"]
    return src, flags


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit("usage: restore_regions.py PLAYER KEY NEW_DIRECTORY")
    src, flags = extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
