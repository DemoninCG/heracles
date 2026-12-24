"""Extract an S3 or S1 engine from its verified W2/W3 source and a small patch."""
import os
from pathlib import Path
import subprocess as sp
import sys

from player import HERE, PLAYER, TRANSFER, WIDE, W2, digest, load, restore


def apply(folder, target, dest):
    report = load(folder/(target+".json"))
    jit = report["jit"]
    player = jit["player"]
    update = folder/(target+".patch")
    assert digest(update) == jit["patch"]
    src = restore(dest, player)
    sp.run(["git", "apply", "--no-index", update.resolve()], cwd=dest,
           env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(dest.resolve().parent)), check=True)
    parent = load(W2/"evidence"/(player+".json"))
    assert jit["flags"] == parent["plus"]["jit"]["flags"]
    expected = {**parent["sources"], **report["changed"]}
    assert expected == {str(p.relative_to(dest)): digest(p) for p in src.rglob("*") if p.is_file()}
    return src, parent.get("mac_flags", jit["flags"])


if __name__ == "__main__":
    args = sys.argv[1:]
    history_only = args[:1] == ["--history"]
    if history_only:
        args = args[1:]
    choices = (PLAYER, WIDE) if history_only else (PLAYER, WIDE, *TRANSFER)
    if not __debug__ or len(args) != 2 or args[0] not in choices:
        raise SystemExit("usage: python3 -B materialize.py [--history] PLAYER EMPTY_DIRECTORY")
    folder = HERE/"evidence"
    src, flags = apply(folder if history_only else folder/"quiet", args[0], Path(args[1]).resolve())
    print("Verified sources:", src)
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
