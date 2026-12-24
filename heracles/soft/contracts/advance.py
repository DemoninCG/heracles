"""Advance only frozen H64 finalists. Price unchanged linked players at both widths."""
import sys
import time
import traceback
from unittest.mock import patch

from arena import OUT, PLAYER, WIDE, arm, base, baseline, checks, digest, folder, gates, init, lab, load
import lower
import price_entry
from round3 import ATTEMPTS, LOCK, TASKS, check_panel, decide, hunk, locked, verify


def choice(task):
    verify()
    data = load(OUT/(task+"-choice.json"))
    assert data["protocol"] == digest(LOCK)
    assert data["attempts"] == [digest(ATTEMPTS/(task+x+".json")) for x in ("C1", "C2")]
    trials = {}
    for k, tree in data["trees"].items():
        path = folder(PLAYER, k)/"measured.json"
        assert digest(path) == data["measurements"][k]
        trials[k] = load(path)
        assert trials[k]["trees"] == {task: tree}
        assert data["hunks"][k] == hunk(path.parent/"changes.patch")
    for k, v in decide(task, trials, base(PLAYER)[1]).items():
        assert data[k] == v
    return data


def qualify(player, key, trees, expected=None, parents=()):
    ref, panel = base(player)
    row = price_entry.check(player, key, trees)
    d = folder(player, key)
    check_panel(row["panel"], panel)
    signature = hunk(d/"changes.patch")
    if expected is not None:
        assert signature == expected
    result = dict(panel=row["panel"]["ticks"], hunk=signature,
                  bytes=row["panel"]["build"]["bytes"], passed=False)
    if not row["qualifies"] or not all(gates.wins(row["panel"], load(folder(player, p)/"screen.json"))
                                       for p in parents):
        return dict(result, stop="panel")
    header = lab.rematched(player)["header"]
    with patch.object(gates, "rematched", lambda p: dict(ref, header=header)):
        full = gates.full(player, arm(key), lambda src: lower.install(src, trees))
    assert full["reference"] == ref["jit"]["disk"] and full["baseline"] == ref["total"]
    assert full["memory"]["guest_perft"] == ref["memory"]["guest_perft"]
    assert full["passes"] == gates.beats_full(full, ref)
    assert all(v == dict(ref["jit"]["suites"][k], ticks=v["ticks"])
               for k, v in full["jit"]["suites"].items())
    runtime = checks.installed_state(d, True)
    assert runtime == ref["runtime"]
    diag = folder(player, key+"-mem")
    size = lab.installed(diag)["resource_bytes"]
    assert size <= 157184 and lab.bench.manifest(diag)["disk"] == full["memory"]["diagnostic"]
    locked(d/"details.json", dict(runtime=runtime, sources=lab.bench.manifest(d)["source"],
                                  diagnostic=dict(resource_bytes=size, free=lab.bench.manifest(diag)["free"]),
                                  hunks=signature))
    passed = full["passes"] and all(gates.beats_full(full, load(folder(player, p)/"result.json"))
                                    for p in parents)
    return dict(result, passed=passed, full=full["total"]["ticks"], speed_pct=full["speed_pct"],
                diagnostic=size, disk=full["jit"]["disk"])


def advance(player, key, trees, expected=None, parents=()):
    path = OUT/(player+"-"+key+".json")
    if path.exists():
        r = load(path)
        assert r["trees"] == trees and r["expected"] == expected
        return r
    start = time.monotonic()
    try:
        result = qualify(player, key, trees, expected, parents)
    except Exception:
        failure = traceback.format_exc()
        print(failure, flush=True)
        result = dict(passed=False, stop="verification", failure=failure)
    result.update(trees=trees, expected=expected, wall=time.monotonic()-start)
    locked(path, result)
    print(player, key, result, flush=True)
    return result


def individual(player, task):
    decision = choice(task)
    for k in decision["transfer"]:
        advance(player, k, {task: decision["trees"][k]}, decision["hunks"][k])


def joint():
    trees, parents = {}, []
    for t in TASKS:
        c = choice(t)
        for p in (PLAYER, WIDE):
            assert all((OUT/(p+"-"+k+".json")).exists() for k in c["transfer"])
        if not c["rank"]:
            return
        key = c["rank"][0]
        if not all(load(OUT/(p+"-"+key+".json"))["passed"] for p in (PLAYER, WIDE)):
            return
        trees[t] = c["trees"][key]
        parents.append(key)
    data = advance(PLAYER, "joint", trees, parents=parents)
    if data["passed"]:
        advance(WIDE, "joint", trees, data["hunk"], parents)


if __name__ == "__main__":
    init()
    if sys.argv[1:] == ["joint"]:
        joint()
    elif sys.argv[1] in ("64", "112"):
        player = PLAYER if sys.argv[1] == "64" else WIDE
        baseline(player)
        for task in sys.argv[2:] or TASKS:
            individual(player, task)
    else:
        raise SystemExit("usage: advance.py 64|112 [R|W] | joint")
