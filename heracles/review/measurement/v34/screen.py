"""Run the independent development screens inside a single guarded P12 scope."""
import json
import sys

from lab import OUT, digest, guarded
from games import run as games
from evidence import DEST, snapshot


def score(name):
    return json.loads((OUT/name/"result.json").read_text())["score"]


def run(name):
    games(name)
    snapshot(name)


def confirmations():
    from v34.clock import price
    import math

    def passed(test):
        return json.loads((OUT/test/"result.json").read_text())["ci95"][0] > 0

    picks = []
    for name, selected in [
        ("refresh", score("N1a") > .5 and score("N1c") > .5),
        ("taper", score("N2a") > .5 and score("N2b") > .5),
        ("older", passed("N1b")),
        ("pst", score("N3a") > .5),
        ("blend", score("N3b") > .5 and score("N3d") > .5),
        ("scale", passed("N3c")),
        ("big10", score("N4") > .5),
    ]:
        if selected:
            picks.append("D-"+name)
    for name, test, ref, control in [
        ("exactq", "C3b", "base", "C3a"),
        ("main", "C3d", "base", "C3c"),
        ("np", "C4", "fast", None),
    ]:
        cost = round(141*math.log2(price(name)/price(ref)), 2)
        elo = json.loads((OUT/test/"result.json").read_text())["elo"]
        if (elo >= cost if not control else elo > cost and score(control) > .5):
            picks.append("D-"+name)
    return picks


def screen(stage):
    if stage == "data":
        from collect import collect
        from labels import labels
        from train import train
        from v34.audit import audit
        collect()
        labels()
        train()
        audit()
        snapshot(stage)
    elif stage == "N":
        training = json.loads((DEST/"data.json").read_text())["training"]
        for arm in ("refresh", "taper", "older"):
            assert digest(OUT/arm/"heracles/engine/nnue_data_v33.h") == training[arm]["header"]
        assert digest(OUT/"taper/heracles/engine/table.h") == training["taper"]["table"]
        for name in ("N1a", "N1b", "N2a"):
            run(name)
        if score("N1a") > .5:
            run("N1c")
        if score("N2a") > .5:
            run("N2b")
    elif stage in ("N3", "C3"):
        if stage == "N3":
            pins = json.loads((OUT/"blends.json").read_text())
            for name in ("pst", "blend", "scale"):
                assert pins[name]["n"] == 8192 and pins[name]["uci"] == digest(OUT/name/"uci")
        for letter in "abcd":
            run(stage+letter)
    elif stage == "F3":
        import search
        search.run()
        snapshot(stage)
    elif stage == "N4":
        from big import big
        big()
        run(stage)
    elif stage == "deep":
        for name in confirmations():
            run(name)
    elif stage == "T1":
        from v34 import calibrate
        calibrate.run()
        snapshot(stage)
        if json.loads((OUT/"T1/result.json").read_text())["eligible"]:
            from freeze import freeze
            freeze()
            run("D-tuned")
    elif stage == "I1":
        from v34.select_player import nominate
        if nominate(confirmations()):
            run(stage)
    elif stage == "final":
        from v34.select_player import ready
        if ready():
            screen("R3")
    elif stage in ("R2", "R3"):
        from v34.clock import clock
        from v34.stops import check
        clock(stage)
        snapshot(stage)
        check(stage)
        snapshot(stage+"-stops")
    else:
        run(stage)


if __name__ == "__main__":
    guarded()
    DEST.mkdir(exist_ok=True)
    for stage in sys.argv[1:]:
        screen(stage)
