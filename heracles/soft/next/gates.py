"""Freeze on the short panel; evaluate unchanged against that player's S3."""
from contextlib import closing
import hashlib
import sys
from unittest.mock import patch

from lab_next import (OUT, PANEL, PLAYER, WIDE, build, control, directory,
                      init, installed, load, reference, rematched, save, screen)
from player import W2
import qualify
from disks import plus
from v34 import verify


def wins(trial, base):
    return trial["ticks"]*500 <= base["ticks"]*499 and all(
        trial["suites"][k]["ticks"] < base["suites"][k]["ticks"] for k in PANEL)


def beats_full(trial, base):
    return wins(dict(**trial["total"], suites=trial["jit"]["suites"]),
                dict(**base["total"], suites=base["jit"]["suites"]))


def select(player, arms, key):
    base = load(directory(player, "control")/"screen.json")
    trials = {a: load(directory(player, a)/"screen.json") for a in arms}
    for r in trials.values():
        assert r["inputs"] == base["inputs"] and r["s3"] == base["s3"]
        assert all(v["trace"] == base["suites"][k]["trace"] for k, v in r["suites"].items())
    choice = min(arms, key=lambda a: (trials[a]["ticks"], trials[a]["build"]["bytes"]))
    data = dict(arms=trials, choice=choice, advances=wins(trials[choice], base))
    path = OUT/(key+".json")
    if not path.exists():
        import os
        scratch = path.with_suffix(f".{os.getpid()}.tmp")
        save(scratch, data)
        scratch.replace(path)
    assert load(path) == data
    return choice if data["advances"] else None


def full(player, arm, transform):
    matched = arm.startswith("p1-")
    ref = rematched(player) if matched else reference(player)
    folder = directory(player, arm)
    entry = build(player, arm, transform)
    if (folder/"screen.json").exists():
        assert load(folder/"screen.json")["build"] == entry
    diag = build(player, arm, transform, True)
    assert diag["patch"] == entry["patch"]
    net = control(player)["net"]
    if matched:
        net["header"] = ref["header"]
    edge = net["bank"]["bytes"]
    observed, window = plus.guest_tables(folder, edge_bank=bool(edge))
    assert hashlib.sha256(observed).hexdigest() == ref["guest_tables"] and window == ref["screen"]
    save(folder/"net.json", net)
    with patch.object(plus.bank, "OUT", OUT):
        plus.bank.inspect(folder.name)
    bank = load(folder/"bank.json")
    expected = ref["bank"] if matched else load(W2/"evidence"/(player+".json"))["bank"]
    assert bank == dict(expected, disk=entry["disk"])
    # The layout and the installed decoder must still be S3's.
    table = qualify.table
    info = {k: v for k, v in entry.items() if k != "flags"}
    with patch.object(qualify, "table", lambda w, d, a: table(w, d, "quiet-joint")):
        jit = qualify.price(folder, ref, info)
    assert jit["decoder"] == ref["jit"]["decoder"]
    mask = ref["memory"]["accelerator_mask"]
    if not (folder/"verify.json").exists():
        with patch.multiple(verify, OUT=OUT, HeraclesMacWorker=plus.DrawnWindow):
            verify.verify(folder.name, accelerator_mask=mask)
    memory, interp = (load(folder/(s+".json")) for s in ("verify", "interp"))
    assert memory["disk"] == jit["disk"] == interp["disk"]
    assert memory["diagnostic"] == diag["disk"] and memory["tt"] == 2097152
    assert memory["free_heap"] > 120*1024 and memory["accelerator_mask"] == mask
    assert memory["allocations"][4]-memory["allocations"][6] == (edge+8 if edge else 0)
    assert sum(s["searches"] for s in interp["suites"].values()) == 51
    assert all(s["trace"] == jit["suites"][k]["trace"] for k, s in interp["suites"].items())
    startup = {}
    for core in ("jit", "interp"):
        with closing(plus.boot.Publication(str(folder/"mac.dsk"), core=core)) as w:
            assert w.tt_bytes == 2097152 and w.chunks <= 20
            startup[core] = w.chunks*120
    total = plus.totals(jit)
    assert total["nodes"] == ref["total"]["nodes"]
    result = dict(jit=jit, interp=interp, bank=bank, installed=installed(folder), startup=startup,
                  memory=memory, screen=window, guest_tables=ref["guest_tables"], total=total,
                  baseline=ref["total"], reference=ref["jit"]["disk"],
                  speed_pct=round(100*(ref["total"]["ticks"]/total["ticks"]-1), 5))
    result["passes"] = beats_full(result, ref)
    if player == WIDE and arm.endswith("joined"):
        alone = load(directory(player, arm.removesuffix("joined")+"batch")/"result.json")
        assert alone["reference"] == result["reference"]
        result["passes"] &= alone["passes"] and beats_full(result, alone)
    save(folder/"result.json", result)
    print(player, arm, total, "speed %", result["speed_pct"], "passes", result["passes"], flush=True)
    return result


def main_gate():
    import generate
    import tactics
    winner = select(PLAYER, ("hand", "grown"), "main")
    if winner:
        plan = load(OUT/"reduce.json")
        transform = tactics.install if winner == "hand" else lambda src: generate.install(src, plan, prototype=True)
        full(PLAYER, winner, transform)


def transfer():
    import generate
    import tactics
    assert select(PLAYER, ("hand", "grown"), "main") == "grown"
    plan = load(OUT/"reduce.json")
    t = load(directory(PLAYER, "grown")/"screen.json")
    screen(PLAYER, "hand-q", lambda src: tactics.install(src, sites=("main", "q")))
    screen(PLAYER, "grown-q", lambda src: generate.install(src, plan, q=True, prototype=True))
    winner = select(PLAYER, ("hand-q", "grown-q"), "transfer")
    if winner and wins(load(directory(PLAYER, winner)/"screen.json"), t):
        assert winner == "grown-q"
        full(PLAYER, winner, lambda src: generate.install(src, plan, q=True, prototype=True))


def combined():
    import generate
    import neural
    assert load(OUT/"neural.json")["choice"] == "batch"
    assert load(OUT/"main.json")["choice"] == "grown"
    q = load(OUT/"transfer.json")
    assert q["choice"] == "grown-q"
    main = load(directory(PLAYER, "grown")/"screen.json")
    keep_q = wins(q["arms"][q["choice"]], main)
    blocks = load(OUT/"blocks.json")
    plan = load(OUT/"reduce.json")

    def install(src):
        neural.install(src, blocks["menu"][blocks["choice"]])
        generate.install(src, plan, q=keep_q, prototype=True)

    baseline = load(directory(WIDE, "batch")/"screen.json")
    trial = screen(WIDE, "combined", install)
    if wins(trial, baseline):
        full(WIDE, "combined", install)


def finalist(player, arm, folder=OUT):
    import generate
    import neural
    plan = load(folder/"reduce.json")
    blocks = load(folder/"blocks.json")
    assert not wins(load(folder/"transfer.json")["arms"]["grown-q"],
                    load(folder/"main.json")["arms"]["grown"])

    def install(src):
        if player == WIDE:
            neural.install(src, blocks["menu"][blocks["choice"]])
        if arm.endswith("joined"):
            generate.install(src, plan)
    return install


def corrected(player):
    install = finalist(player, "joined")
    baseline = load(directory(player, "batch" if player == WIDE else "control")/"screen.json")
    if wins(screen(player, "joined", install), baseline):
        full(player, "joined", install)


def pair_test(player):
    baseline = screen(player, "p1-control")
    for key in (("batch", "joined") if player == WIDE else ("joined",)):
        arm = "p1-"+key
        install = finalist(player, arm)
        trial = screen(player, arm, install)
        assert trial["build"]["patch"] == load(directory(player, key)/"screen.json")["build"]["patch"]
        if not wins(trial, baseline):
            return
        result = full(player, arm, install)
        if not result["passes"]:
            return
        baseline = trial


if __name__ == "__main__":
    init()
    if sys.argv[1:] == ["neural"]:
        import neural
        winner = select(WIDE, ("scalar", "batch"), "neural")
        if winner:
            blocks = load(OUT/"blocks.json")
            trial = blocks["menu"][blocks["choice"]] if winner == "batch" else neural.schedule(112, 1, 4, False)
            full(WIDE, winner, lambda src: neural.install(src, trial))
    elif sys.argv[1:] == ["main"]:
        main_gate()
    elif sys.argv[1:] == ["transfer"]:
        transfer()
    elif sys.argv[1:] == ["combined"]:
        combined()
    elif sys.argv[1:] in (["64"], ["112"]):
        corrected(PLAYER if sys.argv[1] == "64" else WIDE)
    elif sys.argv[1:] in (["p1-64"], ["p1-112"]):
        pair_test(PLAYER if sys.argv[1] == "p1-64" else WIDE)
    else:
        raise SystemExit("usage: gates.py neural | main | transfer | combined | 64 | 112 | p1-64 | p1-112")
