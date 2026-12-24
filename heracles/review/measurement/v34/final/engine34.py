"""Restore the locked 3.4 sources using just Git, Python 3.12+ and the release delta."""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tarfile

HERE = Path(__file__).resolve().parent
DATA = HERE/"evidence"
LAB = HERE.parents[3]
REV = "ff127dd89b762efc6fc463b621bb72fa9ae68870"
NAME = "W112_s2-loop-p1-joined"
ORIGINAL = "847a4cd6bc9918d1644b57fac33d259bca199b9727d5ca62e22b9c0acabe6395"
DISK = "febb4aee87419382bfeeb50a42775c86081f5e52400714f4d55ae7906c4b5c2e"
STOCK = "1177d087c6a21ac1c3c4bd6ae21aacea798bf28c066339ebd17f3b87886f32fe"
FLAGS = ["-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=32"]


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def freeze(path, data):
    if not isinstance(data, bytes):
        data = (json.dumps(data, indent=2)+"\n").encode()
    if path.exists():
        assert path.read_bytes() == data, f"conflict with frozen {path}"
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(data)


def inventory(root):
    return {str(p.relative_to(root)): digest(p) for p in sorted((root/"heracles").rglob("*")) if p.is_file()}


def base(root):
    root.mkdir(exist_ok=True, parents=True)
    if any(root.iterdir()):
        raise FileExistsError(f"Destination must be empty: {root}")
    tree = sp.check_output(["git", "archive", REV, "heracles/engine", "heracles/mac"], cwd=LAB.parent)
    with tarfile.open(fileobj=io.BytesIO(tree)) as tar:
        tar.extractall(root, filter="data")


def restore(root, delta, sources):
    base(root)
    sp.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"], input=gzip.decompress(delta),
           cwd=root, env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.parent)), check=True)
    assert inventory(root) == sources
    return root/"heracles"


def extract(root):
    r = load(DATA/"engine.json")
    delta = DATA/"engine.patch.gz"
    assert r["revision"] == REV and r["flags"] == FLAGS and r["disk"] == DISK
    assert r["parent"] == ORIGINAL and r["patch"] == digest(delta)
    return restore(root, delta.read_bytes(), r["sources"])


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("usage: python3 -B engine34.py EMPTY_DIRECTORY")
    print("Verified Heracles 3.4 sources:", extract(Path(sys.argv[1]).resolve()))
    print("HERACLES_CFLAGS="+repr(" ".join(FLAGS)))
