"""Recreate a selected S3 image using the archived source delta, without the optimizer."""
from pathlib import Path
import sys
import tempfile

from disks import bench, compile_disk, inputs
from materialize import apply
from player import HERE, OUT, PLAYER, TRANSFER, WIDE, digest, load
from v34.package import verify_rebuild


def rebuild(name):
    archive = HERE/"evidence/quiet"
    report = load(archive/(name+".json"))
    jit = report["jit"]
    assert jit["player"] == name and jit["arm"] == "quiet-joint"
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        src, mac_flags = apply(archive, name, root/"source")
        folder = root/name
        compile_disk(src, folder, jit["flags"], mac_flags)
        man = bench.manifest(folder)
        assert man["source"] == {str(p.relative_to(src.parent)): digest(p) for p in src.rglob("*") if p.is_file()}
        assert man["free"] == jit["free"]
        verify_rebuild(folder, {**jit, **report["installed"]})
        # Keep a ready-to-use, verified disk. The raw builds stay separate.
        dest = OUT/"restored"/(name+".dsk")
        dest.parent.mkdir(exist_ok=True)
        if dest.exists():
            assert digest(dest) == jit["disk"]
        else:
            (folder/"tournament.dsk").rename(dest)
        print(digest(dest), dest, flush=True)


if __name__ == "__main__":
    choices = (PLAYER, WIDE, *TRANSFER)
    if not sys.argv[1:] or not all(name in choices for name in sys.argv[1:]):
        raise SystemExit("usage: rebuild.py PLAYER [PLAYER ...]")
    inputs()
    for player in sys.argv[1:]:
        rebuild(player)
