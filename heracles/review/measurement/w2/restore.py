"""Extract one W2 source tree using only Git, Python 3.12+ and the archived evidence."""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tarfile

import port

HERE = Path(__file__).resolve().parent
I1 = HERE.parent/"v34/evidence"
W2 = HERE/"evidence"


def checked(path, sha):
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == sha, path
    return raw


def restore(name, root):
    """Start in an empty directory so local engine edits cannot affect the build."""
    data = json.loads((W2/(name+".json")).read_text())
    player = json.loads((I1/"player.json").read_text())
    assert data["revision"] == player["revision"] and data["plus"]["name"] == name
    assert data["i1"] == player["compressed_sha256"]
    patch = checked(I1/"player.patch.gz", data["i1"])
    headers = json.loads(gzip.decompress(checked(W2/(name+".headers.gz"), data["headers"])))
    assert set(headers) == {"nnue_config.h", "nnue_data_v33.h"}
    tree = sp.check_output(["git", "archive", data["revision"], "heracles/engine", "heracles/mac"],
                           cwd=HERE.parents[3])
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise FileExistsError(f"Destination must be empty: {root}")
    with tarfile.open(fileobj=io.BytesIO(tree)) as archive:
        archive.extractall(root, filter="data")
    # If the destination is under build/, do not resolve paths against the enclosing checkout.
    sp.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"], cwd=root,
           env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.resolve().parent)),
           input=gzip.decompress(patch), check=True)
    src = root/"heracles"
    for key, contents in headers.items():
        (src/"engine"/key).write_text(contents)
    width = data["plus"]["net"]["H"]
    port.decoder(src/"engine")
    port.mac(src, width, name.endswith("-unroll"), shared=data["plus"]["net"].get("shared_updates", False))
    for filename, sha in data["sources"].items():
        checked(root/filename, sha)
    assert data["plus"]["jit"]["flags"] == player["flags"]
    assert data.get("mac_flags", player["flags"]) == port.mac_flags(player["flags"], width)
    return src, player["flags"]


if __name__ == "__main__":
    if len(sys.argv) != 3 or not __debug__:
        raise SystemExit("usage: python3 restore.py PLAYER EMPTY_DIRECTORY")
    src, flags = restore(sys.argv[1], Path(sys.argv[2]))
    print("Verified sources:", src)
    mac_flags = json.loads((W2/(sys.argv[1]+".json")).read_text()).get("mac_flags", flags)
    print("HERACLES_CFLAGS=" + repr(" ".join(mac_flags)))
