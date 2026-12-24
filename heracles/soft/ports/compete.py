"""P8a selection. The routed candidates and the choice rule precede screens."""
from collections import Counter
import sys
import time
from unittest.mock import patch

from oracle_ports import (HERE, OUT, PLAYER, WIDE, arm, base, checks, digest, fixed, folder,
                          gates, init, installer, lab, load, lower, oracle, save, symbols)
from arena import sweep
from run_picker import hunk
from audit_contracts import check_full
sys.path.insert(0, str(HERE.parent/"tiles"))
from lab_tiles import match

FILES = ("plan.md", "mine.py", "lower_ports.py", "oracle_ports.py", "see.c", "compete.py")


def protocol():
    return dict(files={f: digest(HERE/f) for f in FILES},
                parent=lower.stage.HASH, design=digest(OUT/"design.json"), route=digest(OUT/"routing.json"))


def baseline(p):
    if p == PLAYER:
        return base(p)
    a = lower.stage.RECORDS
    assert digest(a/"hashes.json") == lower.stage.HASH
    full, screen = [a/(p+"-lean"+suffix) for suffix in (".json", "-panel.json")]
    assert all(digest(f) == load(a/"hashes.json")[f.name] for f in (full, screen))
    return load(full), load(screen)["panel"]


def linked(d, names):
    data, _ = sweep.dump(d)
    found = {}
    for k in names:
        callers = Counter(s for _, s, op in data if op.startswith(("jsr ", "bsr", "jmp "))
                          and op.endswith("<"+lower.PREFIX+k+">"))
        assert callers and set(callers) <= {"ab_entry", "q_entry", "search_go", "movegen_tactical"}, (k, callers)
        assert not [(s, op) for _, s, op in data if s in ("ab_entry", "q_entry") and op.endswith("<"+k+">")]
        found[k] = dict(callers)
    return dict(calls=found, sizes={s: len(lab.binary(d, s)[1]) for s in ("ab_entry", "q_entry")})


def panel(p, k):
    start = time.monotonic()
    design = load(OUT/"design.json")
    names = design["arms"][k]
    diagnostic = k if k in ("glue", "n1_gen") else "three"
    witness = oracle(p, diagnostic)
    transform = installer(k)
    d = folder(p, k)
    production = lab.build(p, arm(k), transform)
    actual = {s: checks.normalized(d, s) for s in symbols(k)}
    needed = set(names)
    if "make_move_search" in names:
        needed.add("make_move_fast")
    if "n1_gen" in names:
        needed.update(actual)
    for name, sig in actual.items():
        if name in needed:
            assert sig == witness["kernels"][name], (k, name)
        else:
            # The rest of the shared region must still be the original.
            from observe import P3
            assert sig == checks.normalized(P3/(p+"-p1-P3-base"), name), (k, name)
    evidence = linked(d, names)
    r = lab.screen(p, arm(k), transform)
    assert r["build"] == production
    match(r, base(p)[1])
    ref = baseline(p)[1]
    if p == WIDE:
        assert hunk(d/"changes.patch") == load(OUT/"choice.json")["hunks"][k]
    result = dict(panel=r, diagnostic=diagnostic, oracle=digest(folder(p, diagnostic+"-test")/"oracle.json"),
                  linked=evidence, kernels=actual, hunk=hunk(d/"changes.patch"),
                  passed=gates.wins(r, ref) and gates.wins(r, base(p)[1]))
    file = d/"measured.json"
    if not file.exists():
        save(file, dict(result, wall=time.monotonic()-start))
    row = load(file)
    assert row == dict(result, wall=row["wall"])
    print(p, k, r["ticks"], "saved", ref["ticks"]-r["ticks"], production["bytes"],
          evidence["sizes"], result["passed"], flush=True)
    return row


def choose(design, tests, parent):
    """Compute top-k regret before comparing either bespoke glue or joins."""
    assert set(tests) == set(design["arms"])
    panels = {k: v["panel"] for k, v in tests.items()}
    def rank(k):
        return panels[k]["ticks"], panels[k]["build"]["bytes"], k
    prices = {k: rank(k)[0] for k in tests}
    series = {}
    best = min(prices[k] for k in tests if k in design["order"]["estimate"])
    for selector, order in design["order"].items():
        series[selector] = []
        for n in (1, 2, 3):
            first = min(order[:n], key=rank)
            series[selector].append(dict(best=first, ticks=prices[first], regret=prices[first]-best))
    wins = {k: {j: gates.wins(r, t) for j, t in panels.items() if j != k} for k, r in panels.items()}
    eligible = [k for k in tests if tests[k]["passed"]]
    individual = sorted((k for k in eligible if len(design["arms"][k]) == 1), key=rank)
    joins = sorted((k for k in eligible if len(design["arms"][k]) > 1), key=rank)
    advance = individual[:1]
    if advance and joins and wins[joins[0]][advance[0]]:
        advance.append(joins[0])
    errors = {k: prices[k]-parent["ticks"]-sum(prices[c]-parent["ticks"] for c in design["arms"][k])
              for k in ("two", "three")}
    return dict(prices=prices, orders=series, wins=wins, individual=individual, joins=joins,
                advance=advance, errors=errors, hunks={k: v["hunk"] for k, v in tests.items()})


def lock():
    design = load(OUT/"design.json")
    tests = {k: load(folder(PLAYER, k)/"measured.json") for k in design["arms"]}
    decision = choose(design, tests, base(PLAYER)[1])
    selection = dict(decision, protocol=digest(OUT/"protocol.json"),
                     measurements={k: digest(folder(PLAYER, k)/"measured.json") for k in tests})
    fixed(OUT/"choice.json", selection)
    return selection


def qualify(p, k):
    selection = lock()
    assert k in selection["advance"]
    if p == WIDE:
        assert load(folder(PLAYER, k)/"qualified.json")["passed"]
        t = panel(p, k)
        if not t["passed"]:
            print(p, k, "panel gate missed", flush=True)
            return
    else:
        t = load(folder(p, k)/"measured.json")
    ref = base(p)[0]
    d = folder(p, k)
    transform = installer(k)
    diag = lab.build(p, arm(k), transform, diagnostic=True)
    with patch.object(gates, "rematched", lambda name: dict(ref, header=lab.rematched(name)["header"])):
        result = gates.full(p, arm(k), transform)
    assert diag["disk"] == result["memory"]["diagnostic"]
    full = dict(result, runtime=checks.installed_state(d, True), sources=lab.bench.manifest(d)["source"],
                diagnostic=dict(resource_bytes=diag["bytes"], free=diag["free"]))
    check_full(p, full, t["panel"])
    a, b = baseline(p)
    speed = round(100*(a["total"]["ticks"]/full["total"]["ticks"]-1), 5)
    passed = result["passes"] and gates.beats_full(full, a) and gates.wins(t["panel"], b)
    fixed(d/"qualified.json", dict(result=full, passed=passed, speed=speed))
    print(p, k, "vs matched control", passed, speed, flush=True)


def compare(p):
    selected = lock()["advance"]
    if len(selected) == 2:
        a, b = [folder(p, k) for k in selected]
        first, second = [load(d/"qualified.json") for d in (a, b)]
        panel = gates.wins(load(b/"screen.json"), load(a/"screen.json"))
        full = gates.beats_full(second["result"], first["result"])
        r = dict(panel=panel, full=full, passed=first["passed"] and second["passed"] and panel and full)
        print(p, selected, fixed(OUT/(p+"-increment.json"), r))


if __name__ == "__main__":
    init()
    if sys.argv[1:] == ["freeze"]:
        assert lower.synthesize() == load(OUT/"design.json")
        fixed(OUT/"protocol.json", protocol())
        print("Locked", digest(OUT/"protocol.json"), flush=True)
    else:
        assert load(OUT/"protocol.json") == protocol()
        if sys.argv[1] == "panel":
            for key in sys.argv[2:] or load(OUT/"design.json")["arms"]:
                panel(PLAYER, key)
        elif sys.argv[1:] == ["choose"]:
            print(lock())
        elif sys.argv[1] in ("64", "112"):
            p = PLAYER if sys.argv[1] == "64" else WIDE
            for key in sys.argv[2:] or lock()["advance"]:
                qualify(p, key)
        elif sys.argv[1:] in (["compare", "64"], ["compare", "112"]):
            compare(PLAYER if sys.argv[2] == "64" else WIDE)
        else:
            raise SystemExit("usage: compete.py freeze | panel [KEY ...] | choose | [compare] 64|112 [KEY ...]")
