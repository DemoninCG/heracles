"""Choose on H64, freeze before looking at transfer and full costs."""
from contextlib import closing
import hashlib
import re
import sys
import time
from unittest.mock import patch

from pilot import (OUT, PLAYER, WIDE, arm, base, checks, digest, folder,
                   gates, init, lab, load, save)
from guest_lasso import run, SYMBOLS
from join import installer
from witness import FENS
import tables

FIRST = ("reg", "R", "alloc", "safeM", "M-opt", "safeF", "repair")
SECOND = ("cold", "directed", "both", "packed", "cold-opt")
EXTRA = FENS[1:]+[
    "4r1k1/8/8/8/8/4R3/8/4K3 w - - 0 1",  # inwards, outwards and away
    "7k/8/8/8/8/8/1n6/K6R w - - 0 1",     # swaps a knight next to king
    "7k/8/8/8/8/8/8/K2r3R w - - 0 1",     # check along first rank
    "4k3/8/8/2n5/8/4p3/4r3/4K3 w - - 0 1",
    "r3k3/8/1b6/8/3P4/8/8/6K1 b - - 0 1",
    "4k1n1/8/5N2/8/8/8/8/r3K3 w - - 0 1",   # assigned: Nxe8 while checked
    "4r3/8/8/8/8/8/k3R3/4K3 w - - 0 1",     # open: Rxa2 exposes Re8
    "2r1k3/1P6/8/8/8/8/r7/K7 w - - 0 1",    # illegal promotion captures
    "4k3/8/8/8/3K3r/8/6n1/3r4 w - - 0 1",
]


def hunk_hash(raw):
    # The two N1 assembly files differ above unmake. Check every byte of
    # the edit, including context and line counts, except the line numbers.
    delta = re.sub(rb"^@@ -\d+(,\d+)? \+\d+(,\d+)? @@", rb"@@ -\1 +\2 @@", raw, flags=re.M)
    assert delta.startswith(b"--- a/heracles/mac/m68k_hot.S\n") and raw.count(b"\n--- ") == 0
    return hashlib.sha256(delta).hexdigest()


def locked(path, row):
    if not path.exists():
        save(path, row)
    assert load(path) == row


def extra(player, key, entry, tag="-test"):
    test = folder(player, key+tag)
    assert digest(test/"mac.dsk") == entry["check"]["build"]["disk"]
    path = (folder(player, key) if tag == "-test" else test)/"regression.json"
    if path.exists():
        r = load(path)
        assert list(r) == EXTRA and all(r.values())
        return r
    r = {}
    with closing(lab.bench.guest.HeraclesMacWorker(str(test/"mac.dsk"), core="interp")) as w:
        for fen in EXTRA:
            w.set_fen(fen)
            n, _, _ = w.perft(1)
            assert n & 0xffffff, (key, fen)
            r[fen] = n
    save(path, r)
    return r


def choice(rows):
    ref = base(PLAYER)[1]
    screens = {k: v["panel"] for k, v in rows.items()}
    checks_passed = {}
    for key in FIRST+SECOND:
        trial = screens[key]
        assert trial["inputs"] == ref["inputs"]
        assert all(s == dict(ref["suites"][k], ticks=s["ticks"]) for k, s in trial["suites"].items())
        assert trial["ticks"] == sum(s["ticks"] for s in trial["suites"].values())
        assert rows[key]["advances"] == gates.wins(trial, ref)
        assert rows[key]["check"]["tests"] == rows["reg"]["check"]["tests"]
        tests = dict(N1=gates.wins(trial, ref))
        if key in SECOND:
            tests["safeM"] = gates.wins(trial, screens["safeM"])
        if key in ("both", "packed", "cold-opt"):
            tests["M-opt"] = gates.wins(trial, screens["M-opt"])
        if key in ("both", "packed"):
            for s in ("cold", "directed", "cold-opt"):
                tests[s] = gates.wins(trial, screens[s])
        checks_passed[key] = tests
    allowed = [key for key, v in checks_passed.items() if all(v.values())]
    key = min(allowed, key=lambda k: (screens[k]["ticks"], screens[k]["build"]["bytes"]))
    return dict(tests=checks_passed, chosen=key, patch=screens[key]["build"]["patch"],
                vs_alloc=gates.wins(screens[key], screens["alloc"]),
                directed_vs_opt=gates.wins(screens["directed"], screens["M-opt"]))


def select():
    rows = {}
    for key in FIRST+SECOND:
        assert (folder(PLAYER, key)/"measured.json").exists(), key
        rows[key] = run(PLAYER, key, installer(key))
        assert extra(PLAYER, key, rows[key]) == extra(PLAYER, "reg", rows["reg"])
    d = choice(rows)
    d["hunks"] = hunk_hash((folder(PLAYER, d["chosen"])/"changes.patch").read_bytes())
    d["tables"] = tables.audit()
    locked(OUT/"decision.json", d)
    print(d, flush=True)
    return d


def applied(path, player, key, row):
    ref, _ = base(player)
    parent = {symbol: checks.normalized(path, symbol) for symbol in ref["kernels"]}
    assert parent == ref["kernels"]
    sig = {name: checks.normalized(path, name) for name in SYMBOLS}
    assert sig == row["check"]["signatures"]
    blobs = []
    if key in ("directed", "packed", "both"):
        g, r = tables.responses()
        if key == "packed":
            g, r, _ = tables.compact()
        blobs.extend((g, r))
    if key in ("cold", "cold-opt", "both"):
        blobs.append(tables.exposure())
    if key == "repair" or key.startswith("joint-"):
        blobs.append(bytes((0, 1, 4, 8, 16, 32, 64, 0, 0, 2, 4, 8, 16, 32, 64, 0)))
    for blob in blobs:
        assert lab.binary(path, "make_move_fast")[1].count(blob) == 1
        assert blob in (path/"mac.dsk").read_bytes()
    state = checks.installed_state(path, True)
    assert state == ref["runtime"]
    return dict(kernels={**parent, **sig}, runtime=state)


CONTROLS = {"alloc": "alloc", "pair": "alloc-shared"}
DECISIONS = {"initial": "decision.json", "safe": "safe.json", "joint": "joint.json"}


def qualify(player, phase):
    start = time.monotonic()
    if phase in CONTROLS:
        key = CONTROLS[phase]
    else:
        decision = load(OUT/DECISIONS[phase])
        key = decision["chosen"]
    install = installer(key)
    trial = run(player, key, install)
    parent = folder(PLAYER, key)/"changes.patch"
    if phase in DECISIONS:
        assert digest(parent) == decision["patch"] and hunk_hash(parent.read_bytes()) == decision["hunks"]
    delta = folder(player, key)/"changes.patch"
    assert hunk_hash(delta.read_bytes()) == hunk_hash(parent.read_bytes())
    assert digest(delta) == trial["panel"]["build"]["patch"]
    assert extra(player, key, trial) == load(folder(PLAYER, "reg")/"regression.json")
    assert trial["advances"]
    if phase == "joint":
        first = folder(player, load(OUT/"safe.json")["chosen"])
        assert gates.wins(trial["panel"], load(first/"screen.json"))
    path = folder(player, key)
    details = applied(path, player, key, trial)
    ref, _ = base(player)
    # Feed the N1 report to the existing gate. Layout and header are
    # still from P1; the clock denominator and disk ID must be N1's.
    header = lab.rematched(player)["header"]
    with patch.object(gates, "rematched", lambda p: dict(ref, header=header)):
        result = gates.full(player, arm(key), install)
    assert result["reference"] == ref["jit"]["disk"] and result["baseline"] == ref["total"]
    assert result["passes"] and gates.beats_full(result, ref)
    if phase == "joint":
        assert gates.beats_full(result, load(first/"result.json"))
    assert result["memory"]["guest_perft"] == ref["memory"]["guest_perft"]
    details.update(sources=lab.bench.manifest(path)["source"])
    locked(path/"details.json", details)
    print("Qualified", player, key, result["speed_pct"], "wall seconds", round(time.monotonic()-start, 2))
    return result


if __name__ == "__main__":
    init()
    args = sys.argv[1:]
    if args == ["select"]:
        select()
    elif 1 <= len(args) <= 2 and args[0] in ("64", "112") and (len(args) == 1 or args[1] in (*CONTROLS, *DECISIONS)):
        qualify(PLAYER if args[0] == "64" else WIDE, args[1] if len(args) == 2 else "initial")
    else:
        raise SystemExit("decide.py select | 64|112 [initial|alloc|pair|safe|joint]")
