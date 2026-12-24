"""Reprice children together, checking certificate dependencies after linking."""
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

from restore_compose import (HERE, PLAYER, WIDE, digest, entry, inventory, join, load,
                             mode, read, tile)
from lab_tiles import LAB, base, checks, gates, lab, match, save
from audit_contracts import check_full
import check_tiles
import link
import lower
import price_entry
import read_proof
import stack_tiles

OUT = LAB/"build/soft/compose"


def arm(key):
    return "p1-P7-"+key


def folder(p, key):
    return lab.directory(p, arm(key))


def fixed(path, r):
    if not path.exists():
        save(path, r)
    assert load(path) == r


def init():
    lab.OUT = lab.disks.OUT = gates.OUT = OUT
    lab.sources = lambda p, k, path: tile.extract(p, mode(p), path)
    lab.init()
    for p in (PLAYER, WIDE):
        d = lab.directory(p, "control")
        d.mkdir(exist_ok=True)
        fixed(d/"screen.json", base(p)[1])


def inputs(p):
    left = p+"-joint"
    right = p+"-"+mode(p)
    assert "joint" in read(entry, "selection")["both"]
    assert read(tile, "choice")["winner"] == "mixed"
    assert all(mode(x) in read(tile, "selection")["qualified"][x] for x in (PLAYER, WIDE))
    children = [read(entry, left), read(tile, right)]
    panels = [read(entry, left+"-panel"), read(tile, right+"-panel")]
    assert all(r["passes"] and r["reference"] == base(p)[0]["jit"]["disk"] for r in children)
    assert all(r["jit"]["disk"] == s["panel"]["build"]["disk"] for r, s in zip(children, panels))
    return children, panels


def install(p, key):
    assert key == "pair"
    children, (a, b) = inputs(p)
    target = dict(children[1]["sources"])
    search = "heracles/engine/search.c"
    parent = base(p)[0]["sources"]
    left, right = [r["sources"] for r in children]
    assert {k for k in left if left[k] != parent.get(k)} == {search}
    assert right[search] == parent[search]
    target[search] = left[search]

    def transform(src):
        lower.install(src, a["trees"])
        assert inventory(src) == target
    return transform


def certificates(p, key, d):
    _, (a, b) = inputs(p)
    plan = read(tile, p+"-design")["choices"]["mixed"]
    images = read_proof.check(d, plan)
    updates = {s: checks.normalized(d, s) for s in stack_tiles.SYMS}
    chains = read(tile, p+"-"+mode(p)+"-chains")
    current = link.canonical(d)
    orig = a["canonical"]
    assert set(current) == set(orig)
    hits = {s: current[s] == orig[s] for s in current}
    hits.update({s: images[s] == b["images"][s] for s in images})
    hits.update({s: updates[s] == chains["signatures"][s] for s in updates})
    return dict(entry=current, readers=images, updates=updates, hits=hits)


def verify(p, key, d, source):
    _, (a, b) = inputs(p)
    plan = read(tile, p+"-design")["choices"]["mixed"]
    sig = certificates(p, key, d)
    hits = sig["hits"]
    print(p, key, "certificate hits", hits, flush=True)
    reused, repeated, tests = {}, {}, {}
    # Reuse only inside a checked source union and with unchanged effects
    # at each call. Linking the search again can invalidate the entry.
    if key == "pair" and all(hits[s] for s in sig["entry"]):
        reused["entry"] = sum(a["oracle"]["counts"])
    else:
        def diagnostic(src, trees):
            assert trees == a["trees"]
            source(src)
        with patch.multiple(price_entry, arm=arm, folder=folder, lower=SimpleNamespace(install=diagnostic)):
            tests["entry"] = price_entry.diagnostic(p, key, a["trees"])
        assert link.canonical(folder(p, key+"-test")) == sig["entry"]
        repeated["entry"] = sum(tests["entry"]["counts"])
    with patch.multiple(check_tiles, OUT=OUT, arm=arm, folder=folder, installer=lambda p, k: source):
        live = check_tiles.inspect(p, key, plan)
        assert live == dict(b["data"], bank=dict(b["data"]["bank"], disk=digest(d/"mac.dsk")))
        if all(hits[s] for s in (*sig["readers"], *sig["updates"])):
            reused["views"] = b["oracle"]["artificial"]+sum(map(sum, b["oracle"]["cases"].values()))
            reused["chains"] = sum(row["checks"] for row in stack_tiles.lines()[1])
        else:
            # Independent no-book disks use different suffixes for each oracle.
            def name(k):
                return k.replace("-test", "-views")
            with patch.multiple(check_tiles, arm=lambda k: arm(name(k)), folder=lambda p, k: folder(p, name(k))):
                v = tests["views"] = check_tiles.oracle(p, key, plan, sig["readers"])
            repeated["views"] = v["artificial"]+sum(map(sum, v["cases"].values()))
            def chain_folder(player, k):
                return folder(player, k if k.endswith("-chains") else key)
            with patch.multiple(stack_tiles, OUT=tile.RECORDS, arm=arm, folder=chain_folder,
                                installer=lambda p, k: source, choice=lambda: read(tile, "choice")):
                stack_tiles.challenge(p, key+"-mixed")
            tests["chains"] = load(folder(p, key+"-mixed-chains")/"stack.json")
            repeated["chains"] = sum(row["checks"] for row in tests["chains"]["cases"])
    return dict(certificates=sig, live=live, reused=reused, repeated=repeated, tests=tests)


def price(full, panel):
    return dict(panel=panel["ticks"], full=full["total"]["ticks"],
                production=panel["build"]["bytes"], diagnostic=full["diagnostic"]["resource_bytes"],
                **{s: full["jit"]["suites"][s]["ticks"] for s in lab.PANEL})


def score(p, result, panel, children, panels, shared=None):
    parent, ref = base(p)
    start = price(*(shared or (parent, ref)))
    a, b = [price(f, s["panel"]) for f, s in zip(children, panels, strict=True)]
    actual = price(result, panel)
    predictions = {k: a[k]+b[k]-start[k] for k in start}
    errors = {k: actual[k]-predictions[k] for k in predictions}
    comparisons = {f["jit"]["arm"]: dict(panel=gates.wins(panel, s["panel"]),
                                         full=gates.beats_full(result, f),
                                         speed=round(100*(f["total"]["ticks"]/actual["full"]-1), 5))
                   for f, s in zip([parent, *children], [dict(panel=ref), *panels], strict=True)}
    return dict(actual=actual, prediction=predictions, errors=errors, comparisons=comparisons,
                passed=all(row["panel"] and row["full"] for row in comparisons.values()))


def advance(p, key):
    start = time.monotonic()
    if p == WIDE:
        assert load(folder(PLAYER, key)/"decision.json")["passed"]
    d = folder(p, key)
    shared, extra = None, {}
    if key == "pair":
        source = install(p, key)
        children, panels = inputs(p)
    else:
        assert key == "trio"
        import overlap
        children, panels, shared = overlap.inputs(p, OUT)
        extra = overlap.precheck(p)
        source = overlap.transform(p)
        lab.sources = lambda name, k, path: join(name, path)
    ref, control = base(p)
    built = lab.build(p, arm(key), source)
    if key == "pair":
        assert built["patch"] == children[0]["jit"]["patch"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = join(p, Path(tmp)/"pair")
        if key == "trio":
            overlap.apply_frozen(p, src)
            assert inventory(src) == extra["merged"]
        assert inventory(src) == lab.bench.manifest(d)["source"] and flags == built["mac_flags"]
    diag = lab.build(p, arm(key), source, True)
    assert diag["patch"] == built["patch"]
    report = verify(p, key, d, source)
    panel = lab.screen(p, arm(key), source)
    match(panel, control)
    assert panel["build"] == built
    fixed(d/"checked.json", dict(panel=panel, **report, **extra))
    if not all(gates.wins(panel, r) for r in [control, *(s["panel"] for s in panels)]):
        fixed(d/"decision.json", dict(passed=False, stop="panel"))
        print("Panel rejected", panel["ticks"], flush=True)
        return
    data = report["live"]
    parent = dict(ref, header=lab.rematched(p)["header"], bank=data["bank"], guest_tables=data["tables"])
    with patch.object(gates, "rematched", lambda name: parent):
        result = gates.full(p, arm(key), source)
    assert result["memory"]["diagnostic"] == diag["disk"]
    full = dict(result, runtime=data["runtime"], sources=lab.bench.manifest(d)["source"],
                diagnostic=dict(resource_bytes=diag["bytes"], free=diag["free"]))
    check_full(p, full, panel, representation=data)
    fixed(d/"full.json", full)
    decision = score(p, full, panel, children, panels, shared)
    fixed(d/"decision.json", decision)
    print(p, key, decision, "wall", round(time.monotonic()-start, 2), flush=True)


if __name__ == "__main__":
    init()
    assert sys.argv[1:] in (["64"], ["112"], ["64", "trio"], ["112", "trio"])
    advance(PLAYER if sys.argv[1] == "64" else WIDE, "trio" if len(sys.argv) == 3 else "pair")
