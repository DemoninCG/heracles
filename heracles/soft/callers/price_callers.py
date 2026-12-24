"""Compare the predictions to stock screens; qualify the frozen integrations."""
import sys
from unittest.mock import patch

import weave
import factor
from weave import (DIAGONAL, OUT, PLAYER, WIDE, arm, assemble, base, digest, fixed,
                   folder, gates, init, install, lab, load, ports, read, trio)


def children(p):
    a, b = p+"-trio", p+"-three"
    first = read(trio, a)
    second = read(ports, b)["result"]
    panels = [read(trio, a+"-panel"), read(ports, b+"-panel")]
    for t, r in zip(panels, (first, second)):
        assert r["passes"] and r["jit"]["disk"] == t["panel"]["build"]["disk"]
    return [first, second], panels, weave.compete.baseline(p)


def wins(p, panel):
    _, panels, _ = children(p)
    return all(gates.wins(panel, t) for t in [base(p)[1], *(s["panel"] for s in panels)])


def screen(p, k):
    d = folder(p, k)
    built = load(d/"built.json")
    b = built["build"]
    assert digest(d/"mac.dsk") == b["disk"]
    old = read(trio, p+"-trio-panel")
    cert = assemble.certificates(p, k, d)
    assert cert["entry"] == built["links"]["body"]
    assert all(cert[f] == old["certificates"][f] for f in ("readers", "updates"))
    plan = read(trio.tile, p+"-design")["choices"]["mixed"]
    with patch.multiple(assemble.check_tiles, OUT=OUT, folder=folder):
        live = assemble.check_tiles.inspect(p, k, plan)
    assert live == dict(old["live"], bank=dict(old["live"]["bank"], disk=b["disk"]))
    panel = lab.screen(p, arm(k), lambda src: install(src, k))
    assemble.match(panel, base(p)[1])
    assert panel["build"] == b
    data = fixed(d/"measured.json", dict(panel=panel, live=live, passed=wins(p, panel),
                                         built=digest(d/"built.json"), hits=cert["hits"]))
    print(p, k, panel["ticks"], [v["ticks"] for v in panel["suites"].values()], b["bytes"],
          "all panel gates", data["passed"], flush=True)
    return data


def choose(prediction, tests):
    assert set(tests) == set(DIAGONAL) | set(prediction["tests"])
    panels = {k: v["panel"] for k, v in tests.items()}
    assert all(t["passed"] == wins(PLAYER, t["panel"]) for t in tests.values())
    def actual(k):
        return panels[k]["ticks"], panels[k]["build"]["bytes"], k
    def forecast(k, field):
        t = prediction["predicted"][k]
        return t[field], t["bytes"], k
    regret = {}
    for label, arms in (("diagonal", DIAGONAL), ("measured", list(tests))):
        best = min(arms, key=actual)
        routes = {"uniform": "77", "actual": best}
        for field in ("clocks", "additive"):
            routes[field] = min(arms, key=lambda k: forecast(k, field))
        regret[label] = {f: dict(key=k, ticks=actual(k)[0], regret=actual(k)[0]-actual(best)[0])
                         for f, k in routes.items()}
    assert regret["measured"]["clocks"]["key"] == prediction["best"]
    assert regret["diagonal"]["clocks"]["key"] == prediction["diagonal"][0]
    ranks = sorted(tests, key=actual)
    winner = ranks[0]
    advance = ["77"] if tests["77"]["passed"] else []
    if tests[winner]["passed"] and gates.wins(panels[winner], panels["77"]):
        advance.append(winner)
    return dict(ranks=ranks, advance=advance, regret=regret,
                incremental=gates.wins(panels[winner], panels["77"]))


def select():
    prediction = factor.lock()
    held = load(OUT/"held-out.json")
    assert set(held) == set(DIAGONAL) | set(prediction["tests"])
    keys = [*DIAGONAL, *prediction["tests"]]
    files = {k: folder(PLAYER, k)/"measured.json" for k in keys}
    r = choose(prediction, {k: load(f) for k, f in files.items()})
    return fixed(OUT/"choice.json", dict(r, files={k: digest(f) for k, f in files.items()},
                 prediction=digest(OUT/"prediction.json"), challenge=digest(OUT/"held-out.json")))


def score(p, k, full, panel, control=None):
    pair, tests, shared = children(p)
    decision = assemble.score(p, full, panel, pair, tests, shared)
    if k != "77":
        ref, t = control
        win = dict(panel=gates.wins(panel, t), full=gates.beats_full(full, ref),
                   speed=round(100*(ref["total"]["ticks"]/full["total"]["ticks"]-1), 5))
        decision["comparisons"][ref["jit"]["arm"]] = win
        decision["passed"] &= win["panel"] and win["full"]
    return decision


def qualify(p, k):
    if p == WIDE:
        assert load(folder(PLAYER, k)/"decision.json")["passed"]
        weave.check_source(p, [k])
        weave.challenge(p)
        weave.build(p, k)
        screen(p, k)
    d = folder(p, k)
    row = load(d/"measured.json")
    panel = row["panel"]
    control = None
    if k != "77":
        prior = folder(p, "77")
        control = load(prior/"full.json"), load(prior/"screen.json")
    if not row["passed"] or (control and not gates.wins(panel, control[1])):
        print(p, k, fixed(d/"decision.json", dict(passed=False, stop="panel")), flush=True)
        return
    def transform(src):
        install(src, k)
    diag = lab.build(p, arm(k), transform, True)
    with patch.multiple(assemble, arm=arm, folder=folder, OUT=OUT):
        verification = assemble.verify(p, k, d, transform)
    assert verification["repeated"] == {"entry": 28260}
    assert verification["reused"] == {"views": 4622, "chains": 977}
    assert verification["live"] == row["live"]
    fixed(d/"checked.json", verification)
    ref = base(p)[0]
    data = row["live"]
    parent = dict(ref, header=lab.rematched(p)["header"], bank=data["bank"], guest_tables=data["tables"])
    with patch.object(gates, "rematched", lambda name: parent):
        r = gates.full(p, arm(k), transform)
    assert r["memory"]["diagnostic"] == diag["disk"]
    full = dict(r, runtime=data["runtime"], sources=lab.bench.manifest(d)["source"],
                diagnostic=dict(resource_bytes=diag["bytes"], free=diag["free"]))
    assemble.check_full(p, full, panel, representation=data)
    fixed(d/"full.json", full)
    result = score(p, k, full, panel, control)
    print(p, k, fixed(d/"decision.json", result), flush=True)


if __name__ == "__main__":
    init()
    assert factor.protocol() == load(OUT/"protocol.json")
    if sys.argv[1:] == ["panel"]:
        assert (OUT/"held-out.json").exists()
        for key in [*DIAGONAL, *factor.lock()["tests"]]:
            screen(PLAYER, key)
        decision = select()
        print(decision["regret"], decision["advance"], flush=True)
    elif sys.argv[1:] in (["64"], ["112"]):
        for key in select()["advance"]:
            qualify(PLAYER if sys.argv[1] == "64" else WIDE, key)
    else:
        raise SystemExit("usage: price_callers.py panel | 64 | 112")
