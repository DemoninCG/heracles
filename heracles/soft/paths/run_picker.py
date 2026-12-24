"""Panel screens and source lock for P2a. Never select on transfer."""
import hashlib
import re
import sys
import time
from unittest.mock import patch

from workshop import OUT, PLAYER, WIDE, arm, base, checks, digest, folder, gates, init, lab, load, save
import picker


def installer(key):
    data = load(OUT/"plans.json")[key]
    return lambda src: picker.install(src, data)


def hunk(path):
    data = re.sub(rb"^@@ -\d+(,\d+)? \+\d+(,\d+)? @@", rb"@@ -\1 +\2 @@", path.read_bytes(), flags=re.M)
    assert data.startswith(b"--- a/heracles/")
    return hashlib.sha256(data).hexdigest()


def screen(player, key):
    if player == WIDE:
        assert key in load(OUT/"choice.json")["transfer"]
    start = time.monotonic()
    trial = lab.screen(player, arm(key), installer(key))
    root = folder(player, key)
    delta = root/"changes.patch"
    assert digest(delta) == trial["build"]["patch"]
    assert trial["host"] == base(player)[1]["host"]
    if player == WIDE:
        assert hunk(delta) == load(OUT/"choice.json")["hunks"][key]
    print(key, trial["ticks"], trial["build"]["bytes"], round(time.monotonic()-start, 2), flush=True)
    if not (root/"time.json").exists():
        save(root/"time.json", dict(screen=time.monotonic()-start))
    return trial


def decide(trials, panel):
    eligible = [k for k in trials if gates.wins(trials[k], panel)]
    order = sorted(eligible, key=lambda k: (trials[k]["ticks"], trials[k]["build"]["bytes"]))
    general = [k for k in order if k in ("stack", "dual")]
    transfer = list(dict.fromkeys(order[:2]+general[:1]))
    return dict(transfer=transfer, order=order, general=general,
                wins={k: {a: gates.wins(r, s) for a, s in trials.items()} for k, r in trials.items()})


def select():
    import check_picker
    trials = {key: screen(PLAYER, key) for key in picker.ARMS}
    for key in trials:
        check_picker.verify(PLAYER, key)
    decision = decide(trials, base(PLAYER)[1])
    decision.update(hunks={k: hunk(folder(PLAYER, k)/"changes.patch") for k in trials},
                    plans=digest(OUT/"plans.json"))
    lock = OUT/"choice.json"
    if not lock.exists():
        save(lock, decision)
    assert load(lock) == decision
    print(decision, flush=True)


def qualify(player, key):
    import check_picker
    t = time.monotonic()
    choice = load(OUT/"choice.json")
    assert key in choice["transfer"] and choice["plans"] == digest(OUT/"plans.json")
    trial = screen(player, key)
    root = folder(player, key)
    assert choice["hunks"][key] == hunk(root/"changes.patch")
    ref, panel = base(player)
    assert gates.wins(trial, panel)
    check_picker.verify(player, key)
    header = lab.rematched(player)["header"]
    with patch.object(gates, "rematched", lambda p: dict(ref, header=header)):
        result = gates.full(player, arm(key), installer(key))
    assert result["reference"] == ref["jit"]["disk"] and result["baseline"] == ref["total"]
    assert result["memory"]["guest_perft"] == ref["memory"]["guest_perft"]
    assert result["passes"] and gates.beats_full(result, ref)
    runtime = checks.installed_state(root, True)
    assert runtime == ref["runtime"]
    path = root/"details.json"
    details = dict(runtime=runtime, sources=lab.bench.manifest(root)["source"],
                   hunks=hunk(root/"changes.patch"))
    if not path.exists():
        save(path, details)
    assert load(path) == details
    print("Qualified", player, key, result["total"], result["speed_pct"], round(time.monotonic()-t, 2))


if __name__ == "__main__":
    init()
    args = sys.argv[1:]
    if args == ["select"]:
        select()
    elif args[0] in ("screen", "transfer"):
        for k in args[1:] or picker.ARMS:
            screen(PLAYER if args[0] == "screen" else WIDE, k)
    else:
        for k in args[1:] or load(OUT/"choice.json")["transfer"]:
            qualify({"64": PLAYER, "112": WIDE}[args[0]], k)
