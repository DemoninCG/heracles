"""Freeze the H64 generator before timing. Transfer the chosen source unchanged."""
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

from traffic19 import (HERE, OUT, PLAYER, WIDE, b, digest, fixed, gates, init, inventory, lab, load,
                       parent, read, save)
from check19 import arm, folder, linked, oracle, original, check_routes
import lower19 as lower

TRACE = "b3e457558e8ef99393c666de23f8f96be8d98a1c2bb5ea05f639018209dbb263"
FILES = ("plan.md", "traffic19.py", "lower19.py", "check19.py", "oracle.c", "play19.py")


def protocol(root):
    return dict(parent=parent.HASH, files={n: digest(HERE/n) for n in FILES},
                n1={p: digest(b.checks.HERE/p) for p in ("entries.c", "evidence/entries.json")},
                abi=digest(HERE.parent/"lasso/abi.S"), trace=TRACE, plan=digest(root/"plans.json"))


def solve(root, raw):
    assert digest(root/"traffic.json") == TRACE
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, _ = parent.extract(PLAYER, Path(tmp)/"base")
        plan = dict(lower.design(src, load(root/"traffic.json")), original=raw)
        return dict(plan, proof={k: check_routes(plan, k) for k in lower.ARMS})


def install(plan, key):
    return lambda src: lower.generate(src, plan, key)


def contracts(d, p):
    previous = read(parent, p+"-checked")
    assert b.links(p, d) == {k: previous[k] for k in ("links", "certificates")}
    return digest(parent.RECORDS/(p+"-checked.json"))


def live(d, p, key):
    spec = read(b.weave.trio.tile, p+"-design")["choices"]["mixed"]
    with patch.multiple(b.assemble.check_tiles, OUT=OUT, folder=folder):
        state = b.assemble.check_tiles.inspect(p, key, spec)
    prior = read(parent, p+"-checked")["live"]
    assert state == dict(prior, bank=dict(prior["bank"], disk=digest(d/"mac.dsk")))
    return state


def panel(p, key, plan):
    d = folder(p, key)
    if p == WIDE:
        choice = load(OUT/"choice.json")
        assert key in choice["advance"] and load(folder(PLAYER, key)/"decision.json")["passed"]
    witness = oracle(p, key, plan)
    transform = install(plan, key)
    build = lab.build(p, arm(key), transform)
    assert build["bytes"] <= 157184 and build["free"] >= 0
    assert linked(d, plan, key) == witness["kernels"]
    delta = b.hunk(d/"changes.patch")
    if p == WIDE:
        assert delta == choice["hunks"][key]
    saved = contracts(d, p)
    state = live(d, p, key)
    measured = lab.screen(p, arm(key), transform)
    control = read(parent, p+"-checked")["panel"]
    b.assemble.match(measured, control)
    assert measured["build"] == build and measured["host"] == control["host"]
    return fixed(d/"measured.json", dict(panel=measured, oracle=witness, parent_contracts=saved, hunk=delta,
                                         live=state, sources=lab.bench.manifest(d)["source"],
                                         passed=gates.wins(measured, control)))


def decide(rows, lock):
    ranked = sorted((k for k in lower.ARMS if rows[k]["passed"]), key=lambda k:
                    (rows[k]["panel"]["ticks"], rows[k]["panel"]["build"]["bytes"], k))
    advance = list(dict.fromkeys(ranked[:1]+(["direct"] if "direct" in ranked else [])))
    return dict(protocol=lock, ranked=ranked, advance=advance, hunks={k: r["hunk"] for k, r in rows.items()},
                search_over_eager=gates.wins(rows["search"]["panel"], rows["eager"]["panel"]))


def score(p, result, row):
    ref = read(parent, p)
    passed = row["passed"] and gates.beats_full(result, ref)
    return dict(passed=passed, gain=round(100*(ref["total"]["ticks"]/result["total"]["ticks"]-1), 5),
                ticks=result["total"]["ticks"], subsets=[result["jit"]["suites"][s]["ticks"] for s in lab.PANEL])


def qualify(p, key, plan):
    d = folder(p, key)
    row = panel(p, key, plan) if p == WIDE else load(d/"measured.json")
    if not row["passed"]:
        return fixed(d/"decision.json", dict(passed=False, stop="panel"))
    transform = install(plan, key)
    diag = lab.build(p, arm(key), transform, True)
    state = row["live"]
    # Keep the historical P2 denominator in the standard gate record.
    ref = dict(b.base(p)[0], header=lab.rematched(p)["header"], bank=state["bank"], guest_tables=state["tables"])
    with patch.object(gates, "rematched", lambda name: ref):
        r = gates.full(p, arm(key), transform)
    assert r["memory"]["diagnostic"] == diag["disk"]
    result = dict(r, runtime=state["runtime"], sources=row["sources"],
                  diagnostic=dict(resource_bytes=diag["bytes"], free=diag["free"]))
    b.assemble.check_full(p, result, row["panel"], representation=state)
    fixed(d/"full.json", result)
    decision = fixed(d/"decision.json", score(p, result, row))
    print(p, key, "against P13a", decision, flush=True)
    return decision


def timed(name, operation):
    start = time.monotonic()
    result = operation()
    path = OUT/(name+"-time.json")
    if not path.exists():
        save(path, dict(seconds=time.monotonic()-start))
    return result


def run():
    init()
    d = OUT.parent/"product"/(PLAYER+"-"+b.ARM)
    plan = fixed(OUT/"plans.json", solve(OUT, original(d)))
    fixed(OUT/"protocol.json", protocol(OUT))
    lock = digest(OUT/"protocol.json")
    print("Protocol", lock, "forecast", [v["saved_ticks"] for v in plan["plans"].values()], flush=True)
    rows = {k: timed(k, lambda: panel(PLAYER, k, plan)) for k in lower.ARMS}
    choice = fixed(OUT/"choice.json", decide(rows, lock))
    print("Frozen", choice, flush=True)
    for p in (PLAYER, WIDE):
        for k in choice["advance"]:
            if p == WIDE and not load(folder(PLAYER, k)/"decision.json")["passed"]:
                continue
            if not (folder(p, k)/"decision.json").exists():
                timed(p+"-"+k, lambda: qualify(p, k, plan))


if __name__ == "__main__":
    assert not sys.argv[1:]
    run()
