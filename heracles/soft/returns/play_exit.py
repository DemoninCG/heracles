"""Install the inferred local return contracts, exercise them and price stock players."""
from contextlib import closing
from pathlib import Path
import sys
import time
from unittest.mock import patch

import exit_plan
from exit_plan import ARMS, HERE, OUT, PLAYER, digest, guarded, load, ports, save
from traffic import PIN, WIDE, lab, read
import oracle_ports as oracle
from oracle_ports import checks, fixed, gates
from compete import base, check_full, hunk, match

FILES = ("plan.md", "traffic.py", "exit_plan.py", "play_exit.py")
NAMES = (*oracle.MAKE, *oracle.SEE)


def arm(k):
    return "p1-P10-"+k


def folder(p, k):
    return lab.directory(p, arm(k))


def init():
    guarded()
    lab.OUT = lab.disks.OUT = gates.OUT = OUT
    lab.sources = lambda p, _, path: ports.extract(p, "three", path)
    lab.init()
    for p in (PLAYER, WIDE):
        assert read(ports, "selection")["increments"][p]["passed"]
        d = lab.directory(p, "control")
        d.mkdir(exist_ok=True)
        fixed(d/"screen.json", base(p)[1])


def protocol(root):
    return dict(files={n: digest(HERE/n) for n in FILES}, parent=ports.HASH, profiles=PIN,
                design=digest(root/"plans.json"), traffic=digest(root/"traffic.json"))


def install(k, root=OUT):
    assert k in ARMS
    plans = load(root/"plans.json")
    def rewrite(src):
        report = exit_plan.transform(src, k, plans["plan"])
        assert report == plans["proofs"][k]
    return rewrite


def diagnostic(k):
    old = oracle.duplicate
    def duplicate(text, names):
        return old(text, names).replace("p8_regs_", "p10_ref_")
    def transform(src):
        with patch.multiple(oracle, OUT=ports.RECORDS, installer=lambda _: install(k), duplicate=duplicate):
            oracle.diagnostic(src, "three")
    return transform


def previous(p):
    name = p+"-three"
    return read(ports, name)["result"], read(ports, name+"-panel")["panel"]


def signatures(d, p):
    reference = read(ports, p+"-three-panel")["kernels"]
    signatures = {s: checks.normalized(d, s) for s in NAMES}
    assert [s for s in NAMES if signatures[s] != reference[s]] == ["make_move_fast"]
    return signatures


def witness(t, p):
    for s in NAMES:
        ref = checks.normalized(t, "original_"+s)
        for row in ref["refs"]:
            row[1] = row[1].removeprefix("original_")
        assert ref == read(ports, p+"-three-panel")["kernels"][s], (p, s, ref)
    return signatures(t, p)


def test(p, k):
    t = folder(p, k+"-test")
    b = lab.build(p, arm(k+"-test"), diagnostic(k))
    sig = witness(t, p)
    path = t/"oracle.json"
    if not path.exists():
        with closing(lab.bench.guest.HeraclesMacWorker(str(t/"mac.dsk"), core="interp")) as worker:
            r = oracle.exercise(worker, NAMES)
        save(path, dict(build=b, kernels=sig, cases=r))
    old = read(ports, p+"-three-oracle")["cases"]
    r = fixed(path, dict(build=b, kernels=sig, cases=old))
    print(p, k, "paired", old["pairs"], "SEE", old["thresholds"],
          "body", sig["make_move_fast"]["size"], flush=True)
    return r


def panel(p, k):
    oracle_result = test(p, k)
    d = folder(p, k)
    src = install(k)
    b = lab.build(p, arm(k), src)
    assert signatures(d, p) == oracle_result["kernels"]
    delta = hunk(d/"changes.patch")
    if p == WIDE:
        assert delta == load(OUT/"choice.json")["hunks"][k]
    t = lab.screen(p, arm(k), src)
    assert t["build"] == b
    ref = previous(p)[1]
    match(t, base(p)[1])
    assert t["host"] == ref["host"]
    result = fixed(d/"measured.json", dict(panel=t, hunk=delta, oracle=oracle_result,
                                           passed=gates.wins(t, ref)))
    print(p, k, "ticks", t["ticks"], "saved", ref["ticks"]-t["ticks"],
          "bytes", b["bytes"], "passed", result["passed"], flush=True)
    return result


def choose(rows):
    assert set(rows) == set(ARMS)
    def key(k):
        return rows[k]["panel"]["ticks"], rows[k]["panel"]["build"]["bytes"], k
    ranked = sorted(rows, key=key)
    advance = [k for k in ranked if k != "both" and rows[k]["passed"]][:1]
    wins = {k: {j: gates.wins(v["panel"], w["panel"]) for j, w in rows.items() if j != k}
            for k, v in rows.items()}
    if advance and rows["both"]["passed"] and wins["both"][advance[0]]:
        advance.append("both")
    return dict(ranked=ranked, wins=wins, advance=advance, hunks={k: v["hunk"] for k, v in rows.items()})


def lock():
    files = {k: folder(PLAYER, k)/"measured.json" for k in ARMS}
    data = choose({k: load(f) for k, f in files.items()})
    return fixed(OUT/"choice.json", dict(data, panels={k: digest(f) for k, f in files.items()},
                                         protocol=digest(OUT/"protocol.json")))


def score(p, report, refs):
    results = {}
    for ref in refs:
        speed = 100*(ref["total"]["ticks"]/report["total"]["ticks"]-1)
        results[ref["jit"]["arm"]] = dict(speed=round(speed, 5), passed=gates.beats_full(report, ref))
    return dict(passed=all(r["passed"] for r in results.values()), comparisons=results)


def qualify(p, k):
    d = folder(p, k)
    selected = lock()["advance"]
    assert k in selected
    r = panel(p, k) if p == WIDE else load(d/"measured.json")
    ref, prior = previous(p)[0], []
    if k == "both":
        previous_arm = folder(p, selected[0])
        prior = [load(previous_arm/"full.json")]
    if not r["passed"] or (prior and not gates.wins(r["panel"], load(previous_arm/"screen.json"))):
        return fixed(d/"decision.json", dict(stop="panel", passed=False))
    transform = install(k)
    diag = lab.build(p, arm(k), transform, True)
    with patch.object(gates, "rematched", lambda name: dict(base(p)[0], header=lab.rematched(name)["header"])):
        result = gates.full(p, arm(k), transform)
    assert diag["disk"] == result["memory"]["diagnostic"]
    full = dict(result, runtime=checks.installed_state(d, True), sources=lab.bench.manifest(d)["source"],
                diagnostic=dict(resource_bytes=diag["bytes"], free=diag["free"]))
    check_full(p, full, r["panel"])
    fixed(d/"full.json", full)
    decision = fixed(d/"decision.json", score(p, full, [ref, *prior]))
    print(p, k, decision, flush=True)
    return decision


def timed(name, op):
    path = OUT/(name+"-wall.json")
    start = time.monotonic()
    r = op()
    if not path.exists():
        save(path, dict(seconds=time.monotonic()-start))
    return r


def run():
    fixed(OUT/"plans.json", exit_plan.generate(load(OUT/"traffic.json")))
    fixed(OUT/"protocol.json", protocol(OUT))
    print("Locked", digest(OUT/"protocol.json"), flush=True)
    for k in ARMS:
        timed(k, lambda: panel(PLAYER, k))
    choice = lock()
    print("Choice", choice["ranked"], choice["wins"], choice["advance"], flush=True)
    for p in (PLAYER, WIDE):
        for k in choice["advance"]:
            if p == WIDE and not load(folder(PLAYER, k)/"decision.json")["passed"]:
                continue
            done = timed(p+"-"+k, lambda: qualify(p, k))
            if not done["passed"]:
                break


if __name__ == "__main__":
    init()
    if sys.argv[1:] == ["preflight"]:
        fixed(OUT/"plans.json", exit_plan.generate(load(OUT/"traffic.json")))
        for key in ARMS:
            timed(key+"-test", lambda: test(PLAYER, key))
    elif not sys.argv[1:]:
        run()
    else:
        raise SystemExit("usage: play_exit.py [preflight]")
