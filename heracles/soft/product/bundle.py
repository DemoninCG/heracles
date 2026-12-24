"""P13a. Re-use certificates only after assembling two new inner contracts on P9."""
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

from restore_product import (HERE, PLAYER, WIDE, callers, digest, exits, inventory, load, merge,
                             ports, read, siblings, virtual)
import weave
from weave import assemble, base, checks, fixed, gates, hunk, lab, save
# Historical experiments prepend several directories with a traffic.py.
sys.path[:0] = [str(exits.HERE), str(virtual.HERE)]
import exit_plan
import forward
import machine
import play_virtual as test
import words

OUT = lab.LAB/"build/soft/product"
FORECAST = "011d1ac8dc28f098c05fa1eda3e1fae7d6129b968f566d838940371974d9f23d"
ARM = "p1-P13-rv"


def init():
    weave.guarded()
    lab.OUT = lab.disks.OUT = gates.OUT = OUT
    lab.sources = lambda p, _, dest: callers.extract(p, "77", dest)
    lab.init()
    for p in (PLAYER, WIDE):
        d = lab.directory(p, "control")
        d.mkdir(exist_ok=True)
        fixed(d/"screen.json", base(p)[1])


def folder(p, key="rv"):
    return lab.directory(p, "p1-P13-"+key)


def install(src, maker="route", exchange="virtual"):
    if maker:
        plan = read(exits, "plans")
        assert exit_plan.transform(src, maker, plan["plan"]) == plan["proofs"][maker]
    if exchange:
        assert forward.transform(src, exchange) == read(virtual, "plans")["arms"][exchange]


def source(p):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tmp = Path(tmp)
        a, flags = callers.extract(p, "77", tmp/"source")
        old = inventory(a)
        install(a)
        manifest = inventory(a)
        assert [f for f in manifest if old[f] != manifest[f]] == ["heracles/mac/m68k_hot.S"]
        for reverse in (False, True):
            other, fmt = merge(p, tmp/str(reverse), reverse)
            assert fmt == flags and inventory(other) == manifest
    return manifest


def expected(p):
    parent = read(callers, p+"-77-built")["links"]["kernels"]
    assert parent == read(ports, p+"-three-panel")["kernels"]
    maker = machine.relocate(p, bytes.fromhex(read(exits, p+"-parent")), "route")
    see = words.expected(p, "virtual", bytes.fromhex(read(virtual, p+"-parent")))
    assert dict(parent, make_move_fast=maker) == read(exits, p+"-route-panel")["oracle"]["kernels"]
    assert dict(parent, see_ge=see) == read(virtual, p+"-virtual-panel")["oracle"]["kernels"]
    return dict(parent, make_move_fast=maker, see_ge=see)


def signatures(d, p):
    result = {n: checks.normalized(d, n) for n in test.NAMES}
    assert result == expected(p)
    return result


def diagnostic(p):
    with test.context(), patch.multiple(test, arm=lambda k: "p1-P13-"+k, folder=folder), patch.multiple(
            test.price, install=lambda k: install, signatures=signatures):
        return test.test(p, "rv")


def parents(p):
    return [(read(m, k), read(m, k+"-panel")["panel"]) for m, k in ((callers, p+"-77"), *siblings(p))]


def predict(p):
    old = read(ports, p+"-three")["result"], read(ports, p+"-three-panel")["panel"]
    prices = [assemble.price(*pair) for pair in parents(p)]
    baseline = assemble.price(*old)
    return {k: sum(v[k] for v in prices)-2*baseline[k] for k in baseline}


def protocol():
    sources = (HERE/"plan.md", HERE/"bundle.py", exits.HERE/"exit_plan.py", exits.HERE/"machine.py",
               virtual.HERE/"forward.py", virtual.HERE/"words.py", virtual.HERE/"play_virtual.py",
               exits.HERE/"play_exit.py", callers.HERE/"weave.py")
    return dict(files={path.name: digest(path) for path in sources}, forecast=FORECAST,
                inputs={m.HERE.name: m.HASH for m in (ports, callers, exits, virtual)})


def controls(p, panel):
    return {full["jit"]["arm"]: gates.wins(panel, ref) for full, ref in parents(p)}


def score(p, result, panel):
    actual = assemble.price(result, panel)
    prediction = predict(p)
    errors = {k: actual[k]-v for k, v in prediction.items()}
    comparisons = {f["jit"]["arm"]: dict(panel=gates.wins(panel, ref), full=gates.beats_full(result, f),
                    speed=round(100*(f["total"]["ticks"]/actual["full"]-1), 5)) for f, ref in parents(p)}
    return dict(actual=actual, predicted=prediction, errors=errors, comparisons=comparisons,
                passed=result["passes"] and all(v["panel"] and v["full"] for v in comparisons.values()))


def links(p, d):
    before = read(callers, p+"-77-built")["links"]
    current = weave.links(d, "77")
    assert current == dict(before, kernels=expected(p))
    checked = assemble.certificates(p, "rv", d)
    assert checked == read(callers, p+"-77-checked")["certificates"]
    return dict(links=current, certificates=checked)


def live(p, d):
    plan = read(weave.trio.tile, p+"-design")["choices"]["mixed"]
    with patch.multiple(assemble.check_tiles, OUT=OUT, folder=folder):
        state = assemble.check_tiles.inspect(p, "rv", plan)
    prior = read(callers, p+"-77-panel")["live"]
    assert state == dict(prior, bank=dict(prior["bank"], disk=digest(d/"mac.dsk")))
    return state


def play(p):
    if p == WIDE:
        assert load(folder(PLAYER)/"decision.json")["passed"]
    fixed(OUT/(p+"-predict.json"), predict(p))
    print("Forecast", p, predict(p), flush=True)
    sources = source(p)
    oracle = diagnostic(p)
    d = folder(p)
    built = lab.build(p, ARM, install)
    code = links(p, d)
    assert code["links"]["kernels"] == oracle["kernels"]
    assert lab.bench.manifest(d)["source"] == sources
    state = live(p, d)
    delta = hunk(d/"changes.patch")
    if p == WIDE:
        assert delta == load(folder(PLAYER)/"checked.json")["hunk"]
    panel = lab.screen(p, ARM, install)
    assert panel["build"] == built
    assemble.match(panel, base(p)[1])
    wins = controls(p, panel)
    fixed(d/"checked.json", dict(**code, live=state, panel=panel, oracle=oracle, sources=sources,
                                 hunk=delta, wins=wins))
    if not all(wins.values()):
        return fixed(d/"decision.json", dict(stop="panel", passed=False))
    diag = lab.build(p, ARM, install, True)
    ref = dict(base(p)[0], header=lab.rematched(p)["header"], bank=state["bank"], guest_tables=state["tables"])
    with patch.object(gates, "rematched", lambda name: ref):
        r = gates.full(p, ARM, install)
    assert r["memory"]["diagnostic"] == diag["disk"]
    result = dict(r, runtime=state["runtime"], sources=sources,
                  diagnostic=dict(resource_bytes=diag["bytes"], free=diag["free"]))
    assemble.check_full(p, result, panel, representation=state)
    fixed(d/"full.json", result)
    return fixed(d/"decision.json", score(p, result, panel))


if __name__ == "__main__":
    init()
    assert not sys.argv[1:]
    assert digest(OUT/"capacity/lock.json") == FORECAST
    fixed(OUT/"protocol.json", protocol())
    print("Protocol", digest(OUT/"protocol.json"), flush=True)
    for player in (PLAYER, WIDE):
        start = time.monotonic()
        result = play(player)
        path = folder(player)/"time.json"
        if not path.exists():
            save(path, dict(seconds=time.monotonic()-start))
        print(player, result, flush=True)
        if not result["passed"]:
            break
