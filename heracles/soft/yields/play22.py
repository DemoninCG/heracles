"""Frozen P22 comparison. No other permission or player selection on transfer."""
from contextlib import redirect_stdout
import difflib
from io import StringIO
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
from unittest.mock import patch

from lower22 import (ARMS, HERE, KEY, OUT, PLAYER, REPORT, b, control, digest, install, lab, load,
                     native, parent, proof, t)
from linked22 import arm, comparable, folder, links, oracle
from traffic21 import WIDE, fixed, gates, read, save
sys.path.insert(0, str(HERE.parent/"streams"))
import play20 as campaign

FILES = ("machine.md", "lower22.py", "linked22.py", "guest22.c", "play22.py")
score = campaign.score


def init():
    with patch.object(t, "OUT", OUT):
        t.init()


def protocol():
    proof()
    checks = ("contracts/probe.c", "contracts/link.py", "paths/check_picker.py", "preserve/demand.py",
              "callers/weave.py", "compose/assemble.py", "stencil/check19.py", "streams/play20.py",
              "next/gates.py", "next/lab_next.py")
    return dict(parent=parent.HASH, key=KEY, report=REPORT, files={n: digest(HERE/n) for n in FILES},
                checks={n: digest(HERE.parent/n) for n in checks})


def source(p, k, delta):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, _ = parent.extract(p, KEY, Path(tmp)/"src")
        name = "heracles/engine/search.c"
        path = src.parent/name
        original = path.read_text()
        install(k)(src)
        diff = difflib.unified_diff(original.splitlines(True), path.read_text().splitlines(True),
                                    "a/"+name, "b/"+name)
        text = "".join(diff)
        if not delta.exists():
            delta.write_text(text)
        assert delta.read_text() == text
        manifest = t.inventory(src)
        assert manifest == dict(control(p)["sources"], **{name: digest(path)})
        return dict(sources=manifest, hunk=b.hunk(delta), patch=digest(delta))


def build(p, k, diagnostic):
    d = folder(p, k+("-mem" if diagnostic else ""))
    log = StringIO()
    try:
        with redirect_stdout(log):
            result = lab.build(p, arm(k), install(k), diagnostic)
    except sp.CalledProcessError:
        print(log.getvalue(), flush=True)
        if d.exists() or "volume full (No space left on device)" not in log.getvalue():
            raise
        return dict(refused=log.getvalue().splitlines()[-12:])
    assert result["bytes"] <= 157184 and result["free"] >= 0
    return result


def prepare(p, k):
    baseline = source(p, k, OUT/(p+"-"+k+".patch"))
    if p == WIDE:
        choice = load(OUT/"choice.json")
        assert k in choice["advance"] and load(folder(PLAYER, k)/"decision.json")["passed"]
        assert baseline["hunk"] == choice["hunks"][k]
    witness = oracle(p, k)
    production = build(p, k, False)
    row = dict(**baseline, oracle=witness, build=production)
    if "refused" not in production:
        assert production["patch"] == baseline["patch"]
        row["links"] = links(folder(p, k), p)
        assert comparable(row["links"]) == comparable(witness["links"])
        diag = build(p, k, True)
        if "refused" not in diag:
            assert diag["patch"] == baseline["patch"]
            row["diagnostic_links"] = links(folder(p, k+"-mem"), p)
        row["diagnostic"] = diag
        with patch.multiple(t.prev, OUT=OUT, folder=folder):
            row["live"] = t.prev.live(folder(p, k), p, k)
        print(p, k, "production/diagnostic", production["bytes"], diag.get("bytes", "refused"), flush=True)
    return fixed(OUT/(p+"-"+k+"-ready.json"), row)


def preflight(p, keys):
    if not keys:
        return
    path = OUT/(p+"-native.json")
    if not path.exists():
        save(path, native(p, keys))
    assert list(load(path)["probes"]) == ["parent", *keys]
    for k in keys:
        if not (OUT/(p+"-"+k+"-ready.json")).exists():
            prepare(p, k)
    fixed(OUT/(p+"-preflight.json"), protocol())


def panel(p, k):
    assert load(OUT/(p+"-preflight.json")) == protocol() == load(OUT/"protocol.json")
    path = OUT/(p+"-"+k+"-panel.json")
    if path.exists():
        return load(path)
    row = load(OUT/(p+"-"+k+"-ready.json"))
    if "refused" in row["build"]:
        return fixed(path, dict(row, passed=False, stop="production"))
    start = time.monotonic()
    trial = lab.screen(p, arm(k), install(k))
    ref = control(p)["panel"]
    b.assemble.match(trial, ref)
    assert row["build"] == trial["build"] and trial["host"] == ref["host"]
    fit = "refused" not in row["diagnostic"]
    wins = gates.wins(trial, ref)
    measured = dict(row, panel=trial, wins=wins, passed=fit and wins, seconds=time.monotonic()-start)
    fixed(folder(p, k)/"measured.json", measured)
    return fixed(path, measured)


def decide(rows, lock):
    passing = sorted((k for k in ARMS if rows[k]["passed"]), key=lambda k:
                     (rows[k]["panel"]["ticks"], rows[k]["build"]["bytes"], k))
    advance = passing[:2 if passing[:1] == ["joint"] else 1]
    base = control(PLAYER)["panel"]["ticks"]
    savings = {k: base-r["panel"]["ticks"] for k, r in rows.items() if "panel" in r}
    incremental = {k: gates.wins(rows["joint"]["panel"], rows[k]["panel"])
                   for k in savings if k != "joint" and "joint" in savings}
    return dict(protocol=lock, passed=passing, advance=advance, saved=savings, joint_over=incremental,
                hunks={k: r["hunk"] for k, r in rows.items()})


def qualify(p, k, row):
    if not row["passed"]:
        return dict(passed=False)
    d = folder(p, k)
    if (d/"decision.json").exists():
        return load(d/"decision.json")
    start = time.monotonic()
    with patch.multiple(campaign, folder=folder, arm=arm, transform=lambda plan, key: install(key)):
        result = campaign.qualify(p, k, None)
    save(d/"full-time.json", dict(seconds=time.monotonic()-start))
    return result


def run():
    preflight(PLAYER, ARMS)
    fixed(OUT/"protocol.json", protocol())
    lock = digest(OUT/"protocol.json")
    print("Protocol", lock, flush=True)
    rows = {k: panel(PLAYER, k) for k in ARMS}
    choice = fixed(OUT/"choice.json", decide(rows, lock))
    print("Frozen", choice, flush=True)
    transfer = [k for k in choice["advance"] if qualify(PLAYER, k, rows[k])["passed"]]
    preflight(WIDE, transfer)
    for k in transfer:
        qualify(WIDE, k, panel(WIDE, k))


if __name__ == "__main__":
    init()
    if sys.argv[1:] == ["preflight"]:
        preflight(PLAYER, ARMS)
    else:
        assert not sys.argv[1:]
        run()
