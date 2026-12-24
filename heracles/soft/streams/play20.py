"""Freeze the three permissions, the site ranking and the emitted sources before pricing."""
import sys
import time
from unittest.mock import patch

from check20 import (HERE, KEY, OUT, PLAYER, WIDE, arm, b, digest, fixed, folder, gates, grow20,
                     init, lab, load, oracle, parent, prev, read, save, signature, transform, windows)

FILES = ("plan.md", "scout20.py", "grow20.py", "check20.py", "guest20.c", "play20.py")


def control(p):
    return read(parent, p+"-"+KEY+"-panel")


def protocol(root):
    assert digest(root/"scout.json") == grow20.TRACE
    return dict(parent=parent.HASH, key=KEY, files={f: digest(HERE/f) for f in FILES},
                plan=digest(root/"plan.json"), scout=grow20.TRACE, abi=digest(HERE.parent/"lasso/abi.S"),
                harness={f: digest(prev.HERE/f) for f in ("oracle.c", "play19.py", "check19.py")})


def contracts(d, p, plan, k):
    old = control(p)
    assert prev.contracts(d, p) == old["parent_contracts"]
    assert prev.linked(d, read(parent, "plans"), KEY) == old["oracle"]["kernels"]
    return dict(quiet=signature(d, plan), windows=windows(d, plan, k), parent=digest(
        parent.RECORDS/(p+"-"+KEY+"-panel.json")))


def live(d, p, k):
    with patch.multiple(prev, OUT=OUT, folder=folder):
        return prev.live(d, p, k)


def panel(p, k, plan):
    d = folder(p, k)
    if p == WIDE:
        assert k in load(OUT/"choice.json")["advance"] and load(folder(PLAYER, k)/"decision.json")["passed"]
    test = oracle(p, plan, k)
    program = transform(plan, k)
    build = lab.build(p, arm(k), program)
    assert build["bytes"] <= 157184 and build["free"] >= 0
    links = contracts(d, p, plan, k)
    assert links["windows"] == test["linked"]
    assert links["quiet"] == signature(folder(p, k+"-cabi"), plan)
    delta = b.hunk(d/"changes.patch")
    if p == WIDE:
        assert delta == load(OUT/"choice.json")["hunks"][k]
    state = live(d, p, k)
    trial = lab.screen(p, arm(k), program)
    ref = control(p)["panel"]
    b.assemble.match(trial, ref)
    assert trial["build"] == build
    row = dict(panel=trial, oracle=test, links=links, live=state, hunk=delta,
               sources=lab.bench.manifest(d)["source"], passed=gates.wins(trial, ref))
    print(p, k, "saved", ref["ticks"]-trial["ticks"], "installed", build["bytes"], row["passed"], flush=True)
    return fixed(d/"measured.json", row)


def decide(rows, lock):
    panels = {k: r["panel"] for k, r in rows.items()}
    ranked = sorted(rows, key=lambda k: (panels[k]["ticks"], panels[k]["build"]["bytes"], k))
    passed = [k for k in ranked if rows[k]["passed"]]
    next_keys = passed[:1]
    if len(passed) > 1 and gates.wins(panels[passed[0]], panels[passed[1]]):
        next_keys.append(passed[1])
    base = control(PLAYER)["panel"]["ticks"]
    singles = [k for k in ranked if k.startswith("one")]
    saved = {k: base-r["ticks"] for k, r in panels.items()}
    return dict(protocol=lock, ranked=ranked, passed=passed, advance=next_keys, saved=saved,
                single_order=[int(k[3:]) for k in singles],
                joint_over={k: gates.wins(panels["joint"], r) for k, r in panels.items() if k != "joint"},
                group_surplus=saved["joint"]-sum(saved[k] for k in singles),
                permission_surplus=saved["joint"]-saved["walk"]-saved["leaf"],
                hunks={k: row["hunk"] for k, row in rows.items()})


def score(p, result, row):
    ref = read(parent, p+"-"+KEY)
    ticks = result["total"]["ticks"]
    return dict(passed=row["passed"] and gates.beats_full(result, ref), ticks=ticks,
                gain=round(100*(ref["total"]["ticks"]/ticks-1), 5),
                subsets=[result["jit"]["suites"][s]["ticks"] for s in lab.PANEL])


def qualify(p, k, plan):
    row = load(folder(p, k)/"measured.json")
    if not row["passed"]:
        return fixed(folder(p, k)/"decision.json", dict(passed=False, stop="panel"))
    program = transform(plan, k)
    diag = lab.build(p, arm(k), program, True)
    assert diag["bytes"] <= 157184 and diag["free"] >= 0
    state = row["live"]
    ref = dict(b.base(p)[0], header=lab.rematched(p)["header"], bank=state["bank"], guest_tables=state["tables"])
    with patch.object(gates, "rematched", lambda name: ref):
        r = gates.full(p, arm(k), program)
    assert r["memory"]["diagnostic"] == diag["disk"]
    result = dict(r, runtime=state["runtime"], sources=row["sources"],
                  diagnostic=dict(resource_bytes=diag["bytes"], free=diag["free"]))
    b.assemble.check_full(p, result, row["panel"], representation=state)
    fixed(folder(p, k)/"full.json", result)
    decision = fixed(folder(p, k)/"decision.json", score(p, result, row))
    print(p, k, "against P19", decision, flush=True)
    return decision


def timed(p, k, phase, plan):
    d = folder(p, k)
    name = "decision" if phase == "full" else "measured"
    start = time.monotonic()
    if (d/(name+".json")).exists():
        return load(d/(name+".json"))
    row = (qualify if phase == "full" else panel)(p, k, plan)
    save(d/(phase+"-time.json"), dict(seconds=time.monotonic()-start))
    return row


def run():
    init()
    plan = fixed(OUT/"plan.json", grow20.inputs(load(OUT/"scout.json")))
    fixed(OUT/"protocol.json", protocol(OUT))
    lock = digest(OUT/"protocol.json")
    print("P20 frozen", lock, plan["order"], flush=True)
    rows = {k: timed(PLAYER, k, "panel", plan) for k in plan["arms"]}
    selection = fixed(OUT/"choice.json", decide(rows, lock))
    print("Choice", selection, flush=True)
    for p in (PLAYER, WIDE):
        for k in selection["advance"]:
            if p == WIDE:
                if not load(folder(PLAYER, k)/"decision.json")["passed"]:
                    continue
                timed(p, k, "panel", plan)
            timed(p, k, "full", plan)


if __name__ == "__main__":
    assert not sys.argv[1:]
    run()
