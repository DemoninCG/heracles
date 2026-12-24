"""Measure the frozen graph realizations on unchanged P2a players."""
from contextlib import closing
import subprocess as sp
import sys
import time
from unittest.mock import patch

from observe import HERE, OUT, PLAYER, WIDE, base, digest, lab, load, save, sweep
from arena import PARENT, checks, extract, gates
from run_picker import hunk
import p6_resume as resume


def init():
    lab.OUT = lab.disks.OUT = gates.OUT = OUT
    lab.sources = lambda p, k, path: extract(p, PARENT, path)
    lab.init()
    for player in (PLAYER, WIDE):
        control = lab.directory(player, "control")
        control.mkdir(exist_ok=True)
        fixed(control/"screen.json", base(player)[1])


def fixed(path, record):
    if not path.exists():
        save(path, record)
    assert load(path) == record
    return record


def arm(k):
    return "p1-P6-"+k


def folder(p, k):
    return lab.directory(p, arm(k))


def installer(player, k):
    data = load(OUT/(player+"-native.json"))
    assert k in data["probes"] and digest(HERE/"p6_resume.py") == data["generator"]
    def transform(src):
        assert resume.install(src, k) == data["graph"]
    return transform


def certificate(d):
    # Retain actual jumps and frame shape, including computed jumps with
    # no relocation. This is a link identity check, not a compiler proof.
    code, _ = sweep.dump(d)
    ab = [(p, text) for p, s, text in code if s == "ab_entry"]
    origin = ab[0][0]
    ops = [[p-origin, text] for p, text in ab if text.startswith(("jmp ", "linkw ", "unlk "))]
    return dict(jumps=ops, ab=checks.normalized(d, "ab_entry"), q=checks.normalized(d, "q_entry"))


def panel(p, k):
    start = time.monotonic()
    ref = base(p)[1]
    trial = lab.screen(p, arm(k), installer(p, k))
    d = folder(p, k)
    assert trial == dict(ref, build=trial["build"], ticks=trial["ticks"], suites=trial["suites"])
    assert all(trial["build"][f] == ref["build"][f] for f in ("uci", "flags", "mac_flags"))
    assert all(v == dict(ref["suites"][s], ticks=v["ticks"]) for s, v in trial["suites"].items())
    assert trial["ticks"] == sum(v["ticks"] for v in trial["suites"].values())
    cert = certificate(d)
    result = dict(panel=trial, passed=gates.wins(trial, ref), hunk=hunk(d/"changes.patch"), linked=cert)
    path = d/"measured.json"
    if not path.exists():
        save(path, dict(result, wall=time.monotonic()-start))
    data = load(path)
    assert data == dict(result, wall=data["wall"])
    print(k, trial["ticks"], trial["build"]["bytes"], cert["ab"]["size"], cert["jumps"], result["passed"], flush=True)
    return data


def decide(tests):
    eligible = [k for k in tests if tests[k]["passed"]]
    def rank(k):
        p = tests[k]["panel"]
        return p["ticks"], p["build"]["bytes"], k
    ranked = sorted(eligible, key=rank)
    single = [k for k in ranked if sum(resume.ARMS[k]) == 1]
    transfer = list(dict.fromkeys(ranked[:1]+single[:1]))
    return dict(ranked=ranked, single=single, transfer=transfer,
                hunks={k: r["hunk"] for k, r in tests.items()},
                wins={k: {j: gates.wins(r["panel"], s["panel"]) for j, s in tests.items() if k != j}
                      for k, r in tests.items()})


def select():
    tests = {k: load(folder(PLAYER, k)/"measured.json") for k in resume.ARMS}
    choice = dict(**decide(tests), files={f: digest(HERE/f) for f in ("plan.md", "native.py", "p6_resume.py")},
                  native=digest(OUT/(PLAYER+"-native.json")),
                  measurements={k: digest(folder(PLAYER, k)/"measured.json") for k in tests})
    fixed(OUT/"choice.json", choice)
    print(choice, flush=True)


def transfer(p, k):
    lock = load(OUT/"choice.json")
    assert k in lock["transfer"]
    assert lock["native"] == digest(OUT/(PLAYER+"-native.json"))
    assert all(digest(HERE/f) == sha for f, sha in lock["files"].items())
    assert all(digest(folder(PLAYER, i)/"measured.json") == sha for i, sha in lock["measurements"].items())
    d = folder(p, k)
    rejected = OUT/(d.name+"-rejected.json")
    if rejected.exists():
        print(k, "already disqualified:", load(rejected), flush=True)
        return
    try:
        report = panel(p, k)
    except sp.CalledProcessError as error:
        if d.exists() or p != WIDE:
            raise
        fixed(rejected, dict(stage="production", failure=str(error)))
        print(k, "production failed:", error, flush=True)
        return
    assert report["hunk"] == lock["hunks"][k]
    if not report["passed"]:
        print(k, "panel rejected", flush=True)
        return
    qualify(p, k, report, installer(p, k), rejected)


def qualify(p, k, report, transform, rejected=None):
    d = folder(p, k)
    # Reprice the complete production disk with the stock interpreter too.
    # Recheck every submission and node charge, not agreement of ticks.
    if not (d/"cross.json").exists():
        ticks = {}
        with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), core="interp")) as worker:
            assert worker.tt_bytes == 2097152
            for suite, n, lines in lab.panel():
                rows = lab.bench.trace(d/"probe", n, lines)
                assert lab.hash_rows(rows) == report["panel"]["suites"][suite]["trace"]
                lab.bench.guest.REF[suite] = rows
                ticks[suite] = lab.bench.guest.drive(worker, suite, n, lines)
        save(d/"cross.json", dict(ticks=ticks, disk=digest(d/"mac.dsk")))
    assert load(d/"cross.json")["disk"] == digest(d/"mac.dsk")
    ref = base(p)[0]
    try:
        diagnostic = lab.build(p, arm(k), transform, diagnostic=True)
    except sp.CalledProcessError as error:
        if rejected is None or folder(p, k+"-mem").exists():
            raise
        fixed(rejected, dict(stage="diagnostic", failure=str(error)))
        print(k, "diagnostic failed:", error, flush=True)
        return
    with patch.object(gates, "rematched", lambda name: dict(ref, header=lab.rematched(name)["header"])):
        full = gates.full(p, arm(k), transform)
    assert full["memory"]["guest_perft"] == ref["memory"]["guest_perft"]
    assert full["passes"] == gates.beats_full(full, ref)
    assert all(v == dict(ref["jit"]["suites"][s], ticks=v["ticks"]) for s, v in full["jit"]["suites"].items())
    assert full["memory"]["diagnostic"] == diagnostic["disk"]
    runtime = checks.installed_state(d, True)
    assert runtime == ref["runtime"]
    fixed(d/"details.json", dict(runtime=runtime, sources=lab.bench.manifest(d)["source"],
                                diagnostic=dict(resource_bytes=diagnostic["bytes"], free=diagnostic["free"])))
    return full


if __name__ == "__main__":
    init()
    if sys.argv[1:] == ["select"]:
        select()
    elif sys.argv[1] == "panel":
        for k in sys.argv[2:] or resume.ARMS:
            panel(PLAYER, k)
    elif sys.argv[1:] in (["64"], ["112"]):
        for k in load(OUT/"choice.json")["transfer"]:
            transfer(PLAYER if sys.argv[1] == "64" else WIDE, k)
    else:
        raise SystemExit("usage: screen.py panel [keys...] | select | 64 | 112")
