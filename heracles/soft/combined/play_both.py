"""One stock comparison with P19 and both independently qualified sibling edits."""
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

from restore_combined import (ARM, HERE, PARTS, PLAYER, WIDE, digest, install, load, parent, patches,
                              pawns, quiet, read, sources)
import play21 as filters
import traffic21 as traffic
from play21 import b, fixed, gates, lab, prev, save
from check20 import signature, windows

OUT = filters.OUT.parent/"combined"


def init():
    with patch.object(traffic, "OUT", OUT):
        traffic.init()


def folder(p, k=""):
    return lab.directory(p, ARM+k)


def references(p):
    return {key: (read(mod, p+"-"+key), read(mod, p+"-"+key+"-panel")["panel"])
            for mod, key in [(parent, "search"), (quiet, "joint"), (pawns, "split")]}


def forecast(p):
    a, q, t = [b.assemble.price(*v) for v in references(p).values()]
    return {k: q[k]+t[k]-a[k] for k in a}


def protocol():
    files = [HERE/"plan.md", HERE/"play_both.py", quiet.HERE/"check20.py", pawns.HERE/"words21.py",
             parent.HERE/"play19.py", b.HERE/"bundle.py", Path(gates.__file__)]
    return dict(files={f.name: digest(f) for f in files}, parent=parent.HASH,
                parts={k: mod.HASH for mod, k, _ in PARTS},
                forecasts={p: forecast(p) for p in (PLAYER, WIDE)})


def expected(p):
    q, t = read(quiet, p+"-joint-panel"), read(pawns, p+"-split-panel")
    return dict(quiet=q["links"]["quiet"], windows=q["oracle"]["linked"],
                kernels=t["oracle"]["kernels"], parent=t["parent_contracts"])


def links(d, p):
    plan = read(quiet, "plan")
    actual = dict(quiet=signature(d, plan), windows=windows(d, plan, "joint"),
                  kernels=filters.linked(d, read(pawns, "plan"), "split"), parent=prev.contracts(d, p))
    assert actual == expected(p)
    return actual


def score(p, result, panel):
    actual = b.assemble.price(result, panel)
    errors = {k: actual[k]-v for k, v in forecast(p).items()}
    comparisons = {k: dict(panel=gates.wins(panel, r), full=gates.beats_full(result, f),
                           saved=f["total"]["ticks"]-actual["full"],
                           gain=round(100*(f["total"]["ticks"]/actual["full"]-1), 5))
                   for k, (f, r) in references(p).items()}
    return dict(actual=actual, errors=errors, comparisons=comparisons,
                passed=result["passes"] and all(v["panel"] and v["full"] for v in comparisons.values()))


def live(p):
    with patch.multiple(prev, OUT=OUT, folder=folder):
        return prev.live(folder(p), p, "")


def play(p):
    d = folder(p)
    if p == WIDE:
        assert load(folder(PLAYER)/"decision.json")["passed"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, _ = parent.extract(p, "search", Path(tmp)/"src")
        install(p, src, True)
    program = lambda src: install(p, src)
    built = lab.build(p, ARM, program)
    delta = d/"changes.patch"
    assert delta.read_bytes() == b"".join(f.read_bytes() for f in patches(p))
    hunk = b.hunk(delta)
    if p == WIDE:
        assert hunk == load(folder(PLAYER)/"checked.json")["hunk"]
    assert lab.bench.manifest(d)["source"] == sources(p)
    certificates = links(d, p)
    diag = lab.build(p, ARM, program, True)
    assert diag["patch"] == built["patch"]
    assert all(r["bytes"] <= 157184 and r["free"] >= 0 for r in (built, diag))
    state = live(p)
    panel = lab.screen(p, ARM, program)
    assert built == panel["build"]
    wins = {}
    for key, (_, ref) in references(p).items():
        b.assemble.match(panel, ref)
        assert ref["host"] == panel["host"] and ref["build"]["uci"] == built["uci"]
        wins[key] = gates.wins(panel, ref)
    fixed(d/"checked.json", dict(panel=panel, diagnostic=diag, hunk=hunk, links=certificates,
                                 live=state, wins=wins))
    print(p, "panel", wins, "bytes", built["bytes"], diag["bytes"], flush=True)
    if not all(wins.values()):
        return fixed(d/"decision.json", dict(passed=False, stop="panel"))
    ref = dict(b.base(p)[0], header=lab.rematched(p)["header"], bank=state["bank"], guest_tables=state["tables"])
    with patch.object(gates, "rematched", lambda name: ref):
        r = gates.full(p, ARM, program)
    assert r["memory"]["diagnostic"] == diag["disk"]
    full = dict(r, runtime=state["runtime"], sources=sources(p),
                diagnostic=dict(resource_bytes=diag["bytes"], free=diag["free"]))
    b.assemble.check_full(p, full, panel, representation=state)
    fixed(d/"full.json", full)
    return fixed(d/"decision.json", score(p, full, panel))


if __name__ == "__main__":
    assert not sys.argv[1:]
    init()
    lock = fixed(OUT/"protocol.json", protocol())
    print("P20+21", digest(OUT/"protocol.json"), lock["forecasts"], flush=True)
    for player in (PLAYER, WIDE):
        d = folder(player)
        if not (d/"decision.json").exists():
            start = time.monotonic()
            decision = play(player)
            save(d/"time.json", dict(seconds=time.monotonic()-start))
        else:
            decision = load(d/"decision.json")
        print(player, decision, flush=True)
        if not decision["passed"]:
            break
