"""Freeze the P21 generated images, then compare the three permissions on stock disks."""
import sys
from unittest.mock import patch

from traffic21 import (HERE, KEY, OUT, PLAYER, WIDE, b, control, digest, fixed, gates, init, lab,
                       load, parent, prev, save)
from check21 import arm, folder, linked, lower, oracle, transform
from solve21 import solve, TABLE

sys.path.insert(0, str(HERE.parent/"streams"))
import play20 as campaign

FILES = ("plan.md", "traffic21.py", "lower21.py", "words21.py", "verify21.c", "solve21.py",
         "guest21.c", "check21.py", "play21.py")
score = campaign.score


def protocol(root):
    assert digest(root/"traffic.json") == lower.TRACE
    return dict(parent=parent.HASH, key=KEY, files={f: digest(HERE/f) for f in FILES},
                plan=digest(root/"plan.json"), trace=lower.TRACE, abi=digest(HERE.parent/"lasso/abi.S"),
                harness={f: digest(prev.HERE/f) for f in ("oracle.c", "play19.py", "check19.py")},
                stock=digest(TABLE), campaign=digest(campaign.HERE/"play20.py"),
                n1=digest(b.checks.HERE/"entries.c"))


def live(d, p, k):
    with patch.multiple(prev, OUT=OUT, folder=folder):
        return prev.live(d, p, k)


def contracts(d, p):
    stamp = prev.contracts(d, p)
    assert stamp == control(p)["parent_contracts"]
    return stamp


def panel(p, k, plan):
    d = folder(p, k)
    if p == WIDE:
        choice = load(OUT/"choice.json")
        assert k in choice["advance"] and load(folder(PLAYER, k)/"decision.json")["passed"]
    test = oracle(p, k, plan)
    program = transform(plan, k)
    build = lab.build(p, arm(k), program)
    assert build["bytes"] <= 157184 and build["free"] >= 0
    assert linked(d, plan, k) == test["kernels"]
    stamp = contracts(d, p)
    delta = b.hunk(d/"changes.patch")
    if p == WIDE:
        assert delta == choice["hunks"][k]
    state = live(d, p, k)
    trial = lab.screen(p, arm(k), program)
    ref = control(p)["panel"]
    b.assemble.match(trial, ref)
    assert trial["build"] == build and trial["host"] == ref["host"] and build["uci"] == ref["build"]["uci"]
    row = dict(panel=trial, oracle=test, parent_contracts=stamp, live=state, hunk=delta,
               sources=lab.bench.manifest(d)["source"], passed=gates.wins(trial, ref))
    print(p, k, "saved", ref["ticks"]-trial["ticks"], "installed", build["bytes"], row["passed"], flush=True)
    return fixed(d/"measured.json", row)


def decide(rows, lock):
    panels = {k: r["panel"] for k, r in rows.items()}
    ranked = sorted(rows, key=lambda k: (panels[k]["ticks"], panels[k]["build"]["bytes"], k))
    passed = [k for k in ranked if rows[k]["passed"]]
    advance = passed[:1]
    if len(passed) > 1 and gates.wins(panels[passed[0]], panels[passed[1]]):
        advance.append(passed[1])
    reference = control(PLAYER)["panel"]["ticks"]
    return dict(protocol=lock, ranked=ranked, passed=passed, advance=advance,
                saved={k: reference-v["ticks"] for k, v in panels.items()},
                split_over={k: gates.wins(panels["split"], panels[k]) for k in ("flat", "bytes")},
                hunks={k: r["hunk"] for k, r in rows.items()})


def run():
    init()
    plan = fixed(OUT/"plan.json", solve(OUT))
    fixed(OUT/"protocol.json", protocol(OUT))
    lock = digest(OUT/"protocol.json")
    print("P21 frozen", lock, flush=True)
    with patch.multiple(campaign, OUT=OUT, panel=panel, arm=arm, folder=folder, transform=transform):
        rows = {k: campaign.timed(PLAYER, k, "panel", plan) for k in lower.ARMS}
        choice = fixed(OUT/"choice.json", decide(rows, lock))
        print("Frozen H64", choice, flush=True)
        for p in (PLAYER, WIDE):
            for k in choice["advance"]:
                if p == WIDE:
                    if not load(folder(PLAYER, k)/"decision.json")["passed"]:
                        continue
                    campaign.timed(p, k, "panel", plan)
                campaign.timed(p, k, "full", plan)


if __name__ == "__main__":
    assert not sys.argv[1:]
    run()
