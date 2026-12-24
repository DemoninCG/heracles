"""Relocate the *unchanged* H64 patch on a wider source tree."""
import os
import subprocess as sp
import sys
from unittest.mock import patch

import compete
import mine
import oracle_ports as oracle
from compete import OUT, PLAYER, WIDE, digest, folder, hunk, init, load


def relocate(src, route, names):
    """Independent regeneration only: re-find source lines, never re-rank."""
    for name in names:
        route["choices"][name]["source"]["search.c"] = mine.site_map(src, name)["search.c"]
    return route


def installer(k):
    choice = compete.lock()
    assert k in choice["advance"]
    delta = folder(PLAYER, k)/"changes.patch"
    assert hunk(delta) == choice["hunks"][k]
    assert digest(delta) == load(folder(PLAYER, k)/"qualified.json")["result"]["jit"]["patch"]
    def apply(src):
        root = src.parent
        sp.run(["git", "apply", "--no-index", "--whitespace=nowarn", delta.resolve()], cwd=root,
               env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(root.resolve().parent)), check=True)
    return apply


if __name__ == "__main__":
    init()
    assert load(OUT/"protocol.json") == compete.protocol()
    assert load(OUT/(PLAYER+"-increment.json"))["passed"]
    with patch.object(oracle, "installer", installer), patch.object(compete, "installer", installer):
        for key in sys.argv[1:] or compete.lock()["advance"]:
            compete.qualify(WIDE, key)
