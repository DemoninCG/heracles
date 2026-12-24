"""Save the exact candidate source delta against 3.3, including any trained data."""
import difflib
import gzip
import hashlib
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from lab import OUT, REV, digest, guarded, macbuild, source
from evidence import DEST, load, save
from handoff import application

# Offsets in the pinned System 6 image: master directory block, System Folder,
# Heracles creation and modification, alternate master directory block.
HFS_DATES = (1030, 652578, 660706, 660710, 818182)


def installed(folder):
    """Check the installed, contiguous resource fork on this particular floppy."""
    disk = (folder/"mac.dsk").read_bytes()
    binary = (folder/"heracles/build/Heracles.bin").read_bytes()
    size = int.from_bytes(binary[87:91], "big")
    assert len(disk) == 819200 and disk[0x5a:0x63] == b"\x08Heracles"
    assert disk[660992:660992+size] == binary[128:128+size]
    assert disk[660706:660714] == binary[91:99]
    return dict(resource_bytes=size, hfs_dates=[disk[i:i+4].hex() for i in HFS_DATES])


def archive(player):
    guarded()
    folder = OUT/player
    base = load(OUT/"base/manifest.json")
    manifest = load(folder/"manifest.json")
    choice = load(DEST/"choice.json")
    assert player == choice["player"] and REV == choice["revision"]
    assert manifest["uci"] == digest(folder/"uci") == choice["uci"]
    assert manifest["disk"] == digest(folder/"mac.dsk") == choice["disk"]
    assert application(folder) == choice["application"]
    assert base["source"].keys() <= manifest["source"].keys()
    patch = []
    changed = {}
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        root = Path(tmp)
        source(root)
        for path, sha in manifest["source"].items():
            old, new = root/path, folder/path
            assert digest(new) == sha
            if path in base["source"]:
                assert digest(old) == base["source"][path]
                if digest(old) == sha:
                    continue
            else:
                assert not old.exists()
            patch.extend(difflib.unified_diff(
                old.read_text().splitlines(True) if old.exists() else [],
                new.read_text().splitlines(True), "a/"+path if old.exists() else "/dev/null", "b/"+path))
            changed[path] = sha
        delta = "".join(patch).encode()
        if delta:
            sp.run(["git", "apply", "--whitespace=nowarn", "-"], input=delta, cwd=root, check=True)
        assert all(digest(root/path) == sha for path, sha in manifest["source"].items())
        exe = root/"uci"
        sp.run(["gcc", "-O3", "-Wall", "-Wextra", "-std=c99", *manifest["flags"],
                "engine_unity.c", "uci.c", "-o", exe], cwd=root/"heracles/engine", check=True)
        assert digest(exe) == manifest["uci"]
    path = DEST/"player.patch.gz"
    path.write_bytes(gzip.compress(delta, mtime=0))
    save("player", dict(revision=REV, flags=manifest["flags"], name=player, changed=changed,
                        compressed_sha256=digest(path), uci=manifest["uci"], disk=manifest["disk"],
                        application=choice["application"], **installed(folder)))


def rebuild():
    """Recreate the nominated disk from the archived delta alone; no game or training data."""
    guarded()
    player = load(DEST/"player.json")
    delta = DEST/"player.patch.gz"
    assert player["revision"] == REV and digest(delta) == player["compressed_sha256"]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        root = Path(tmp)
        src = source(root)
        sp.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=root,
               input=gzip.decompress(delta.read_bytes()), check=True)
        assert all(digest(root/path) == sha for path, sha in player["changed"].items())
        os.environ["HERACLES_CFLAGS"] = " ".join(player["flags"])
        macbuild.WT, macbuild.OUT = src, OUT
        folder = macbuild.make("rebuild", player["flags"])
    verify_rebuild(folder, player)


def verify_rebuild(folder, player):
    assert digest(folder/"uci") == player["uci"] and application(folder) == player["application"]
    assert installed(folder)["resource_bytes"] == player["resource_bytes"]
    # Keep the raw output and its manifest intact. Restore only the five
    # four-byte dates, and require a match on every byte of the resulting disk.
    disk = bytearray((folder/"mac.dsk").read_bytes())
    for offset, value in zip(HFS_DATES, player["hfs_dates"], strict=True):
        disk[offset:offset+4] = bytes.fromhex(value)
    assert hashlib.sha256(disk).hexdigest() == player["disk"]
    exact = folder/"tournament.dsk"
    exact.write_bytes(disk)
    print("Rebuilt UCI, application and tournament disk match:", exact)


if __name__ == "__main__":
    if sys.argv[1:] == ["rebuild"]:
        rebuild()
    elif sys.argv[1:] == ["verify"]:
        verify_rebuild(OUT/"rebuild", load(DEST/"player.json"))
    elif len(sys.argv) == 1:
        archive(load(DEST/"choice.json")["player"])
    else:
        raise SystemExit("usage: package.py [rebuild|verify]")
