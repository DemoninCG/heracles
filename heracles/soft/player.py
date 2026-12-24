"""S1 uses the frozen W2 source, never the live engine or someone else's build."""
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
OUT = LAB/"build/soft"
MEASURE = LAB/"review/measurement"
W2 = MEASURE/"w2"
V34 = MEASURE/"v34"
PLAYER = "W64_s2-unroll"
WIDE = "W112_s2-loop"
TRANSFER = ("W96_s2-loop", "W128_s2-loop")


def load(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.write_text(json.dumps(value, indent=2)+"\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def edit(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError(f"expected a unique site in {path}: {old}")
    path.write_text(text.replace(old, new))


def control(name=PLAYER):
    pins = {PLAYER: "25100c73a2622ebc5126fb10f2bc62b82bdc86cd647e388d86740ebe04068650",
            WIDE: "c4376bd24fb7ea53dc98060c6f68445cc7861a59d0a79e5e5ddf0bfd192eb0e4",
            TRANSFER[0]: "a1d3e5497be7bff50d32764d8ed96f56bcaf7656034b63e58703c7adff3e00c7",
            TRANSFER[1]: "b7d6dc0215b4dd590dc613ac9dfc01fd16126b471abe9eb2851f55c561c2697c"}
    data = load(W2/"evidence"/(name+".json"))["plus"]
    assert data["jit"]["disk"] == pins[name]
    return data


def build_name(player, arm):
    return {PLAYER: "dev-", WIDE: "wide-", TRANSFER[0]: "h96-", TRANSFER[1]: "h128-"}[player]+arm


def guarded():
    if not __debug__:
        raise RuntimeError("checks require assertions")
    sys.path.insert(0, str(MEASURE/"method"))
    from common import guarded as check
    assert check() == "guard.py"
    OUT.mkdir(parents=True, exist_ok=True)


def restore(root, name=PLAYER):
    # Import W2's port before v34's unrelated port.py.
    sys.path.insert(0, str(W2))
    import restore as archive
    src, flags = archive.restore(name, root)
    assert flags == control(name)["jit"]["flags"]
    return src


def compile_host(src, exe, probe=None):
    cmd = ["gcc", "-O3", "-std=c99", *control()["jit"]["flags"], "-I", src/"engine"]
    if probe:
        cmd += ["-DRELEASE_PROBE", probe]
    else:
        cmd += ["engine_unity.c", "uci.c"]
    sp.run([*cmd, "-o", exe], cwd=src/"engine", check=True)


def raw_channel(src):
    """Mirror exactly the writes of valid eval_stack entries; same ply for SE."""
    s = src/"engine/search.c"
    edit(s, '#include "quiet.h"', 'static Score raw_parent[MAX_PLY];\n#include "quiet.h"')
    edit(s, "g_ctx.eval_stack[ply] = static_eval;",
         "raw_parent[ply] = raw_eval;\n            g_ctx.eval_stack[ply] = static_eval;")
