"""S3: measure on the chosen history player, stop before transfer on any screen failure."""
from pathlib import Path
import sys
import tempfile

import history
import partition
from disks import ARM, PANEL, inputs, panel_counts, screen
from player import OUT, PLAYER, WIDE, TRANSFER, edit, load, restore, save
from qualify import qualify


def counts(reference):
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        src = restore(Path(tmp))
        history.install(src, **ARM["joint"])
        cont = src/"engine/continuation.h"
        edit(cont, "static S_NOINLINE uint32_t order_quiets",
             "static unsigned traffic[6];\nstatic S_NOINLINE uint32_t order_quiets")
        edit(cont, "        value >>= 2;", """        value >>= 2;
        ++traffic[(value > 0 ? 2 : value < 0 ? 4 : 0) + (i+1 == neg)];""")
        variables = {sign+("_last" if last else ""): f"traffic[{i}]"
                     for i, (sign, last) in enumerate(partition.STATES)}
        return panel_counts(src/"engine", reference, variables)


def run():
    base = load(OUT/"screen.json")["arms"]["joint"]
    traffic = counts(base["suites"])
    weights = [sum(r[k] for r in traffic.values()) for k in traffic["ordinary"]]
    plan = partition.encoding()
    partition.verify_keys(plan)
    report = dict(traffic=traffic, address=plan, branch=partition.choose(weights))
    save(OUT/"quiet.json", report)
    print(report, flush=True)
    arms = {arm: screen(arm) for arm in ("quiet-loop", "quiet-keys", "quiet-joint")}
    choice = min(arms, key=lambda k: (arms[k]["ticks"], arms[k]["build"]["bytes"]))
    winner = arms[choice]
    advances = (winner["ticks"]*1000 <= base["ticks"]*998 and
                all(winner["suites"][s]["ticks"] < base["suites"][s]["ticks"] for s in PANEL))
    print({k: v["ticks"] for k, v in arms.items()}, choice, advances, flush=True)
    save(OUT/"quiet.json", dict(**report, arms=arms, choice=choice, advances=advances))


def confirm():
    report = load(OUT/"quiet.json")
    if report["advances"]:
        for player in (PLAYER, WIDE, *TRANSFER):
            result = qualify(player, report["choice"])
            assert result["faster"]
            if player not in TRANSFER:
                assert result["beats_joint"]


if __name__ == "__main__":
    inputs()
    if not sys.argv[1:]:
        run()
    elif sys.argv[1:] != ["confirm"]:
        raise SystemExit("usage: quiets.py [confirm]")
    confirm()
