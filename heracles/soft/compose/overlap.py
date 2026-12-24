"""P7c: check order independence of two transforms inside the same AB."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

from restore_compose import (HERE, PLAYER, WIDE, apply, digest, entry, inventory, join, load,
                             mode, read, tile, verified)
from lab_tiles import LAB, base, lab
import lower

sys.path.insert(0, str(HERE.parent/"regions"))
import restore_regions as stage
import native
import p6_resume


def name(p):
    return "thread" if p == PLAYER else "lean-thread"


def inputs(p, out):
    decision = read(stage, "selection")
    assert not decision["original_transfer"] and decision["matched"]["passed"]
    for q in (PLAYER, WIDE):
        assert name(q) in decision["qualified"][q]
        assert load(out/(q+"-p1-P7-pair")/"decision.json")["passed"]
    pair = out/(p+"-p1-P7-pair")
    prior = load(pair/"full.json")
    test = load(pair/"checked.json")
    target = p+"-"+name(p)
    second = read(stage, target)
    measure = read(stage, target+"-panel")
    assert measure["hunk"] == read(stage, "choice")["hunks"]["thread"]
    assert all(r["reference"] == base(p)[0]["jit"]["disk"] and r["passes"] for r in (prior, second))
    assert prior["jit"]["disk"] == test["panel"]["build"]["disk"]
    assert second["jit"]["disk"] == measure["panel"]["build"]["disk"]
    shared = (read(stage, p+"-lean"), read(stage, p+"-lean-panel")["panel"]) if p == WIDE else base(p)
    return [prior, second], [test, measure], shared


def transform(p):
    ref = read(stage, p+"-native")
    assert digest(stage.HERE/"p6_resume.py") == ref["generator"]
    def install(src):
        assert p6_resume.install(src, "thread") == ref["graph"]
    return install


def apply_frozen(p, src):
    apply(verified(stage, p+"-"+name(p)+".patch"), src.parent)


def native_entry(path, trees):
    """Expose the same decision tree on host. Only the CMP/DBEQ leaf is scalar."""
    def scan(t):
        assert t[0] == "filter" and t[3:] == [2, "hi"]
        return f"""uint16_t first = {lower.expr(t[1])};
    uint16_t count = {lower.expr(t[2])};
    for (int i = 0; i < count; ++i)
        if (brd->hist_hash_hi[first-2*i] == brd->hash_hi) return p3_again(brd);
    return 0;"""
    original = lower.verified(trees)
    with patch.object(lower, "scan_program", scan):
        scalar = lower.verified(trees)
    s = path.read_text()
    key = "#ifdef __m68k__\n"+original
    assert s.count(key) == 1
    s = s.replace(key, "#ifdef P6_NATIVE\n"+scalar)
    for n in (8, 12):
        line = "#ifdef __m68k__\n"+" "*n+"if (p3_window("
        assert s.count(line) == 1
        s = s.replace(line, line.replace("__m68k__", "P6_NATIVE"))
    path.write_text(s)


def precheck(p):
    ref = read(stage, p+"-native")
    trees = read(entry, p+"-joint-panel")["trees"]
    with tempfile.TemporaryDirectory(dir=lab.OUT) as tmp:
        root = Path(tmp)
        left, flags = join(p, root/"left")
        transform(p)(left)
        expected = inventory(left)
        right, mac = tile.extract(p, mode(p), root/"right")
        transform(p)(right)
        lower.install(right, trees)
        assert flags == mac and inventory(right) == expected
        # Reconstruct the second child independently. P4 must have the
        # exact same startup, with differences only in evaluator sources.
        prior, mac = stage.extract(p, name(p), root/"prior")
        assert mac == flags
        lower.install(prior, trees)
        before = inventory(prior)
        assert before.keys() == expected.keys()
        assert {k for k in before if expected[k] != before[k]} == {
            "heracles/engine/nnue.c", "heracles/engine/rice.h", "heracles/mac/m68k_hot.S"}
        # Check the independent textual patch and log stage/exit events
        # with both changed entry tests active on the native probe.
        src, mac = join(p, root/"instrument")
        assert mac == flags
        native_entry(src/"engine/search.c", trees)
        assert p6_resume.install(src, "thread", log=True) == ref["graph"]
        exe = root/"probe"
        sp.run(["gcc", "-O3", "-std=gnu11", "-DRELEASE_PROBE", "-DP6_NATIVE", *mac,
                "-I", src/"engine", LAB/"trials/probe.c", "-o", exe], check=True)
        with patch.object(native, "OUT", stage.RECORDS):
            traces = native.trace(root, exe, base(p)[1], ref["graph"]["states"])
        assert traces == ref["traces"]
        print(p, "both orders and native transitions match", flush=True)
        return dict(merged=expected, streams=traces, probe=digest(exe))
