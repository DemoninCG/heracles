"""Trained H112 and conditional H128 trials. See extension.md."""
import math
import sys

from wide import OUT, digest, guarded, lab, load, prepare, save
from archive import DEST, archive, ledger, models, rebuild
from matches import DECKS, players, run
from plus import boot, measure
from tournament import EXTENSION, play
from v34 import games

BASE = "W64_s2-unroll"


def evidence(name):
    return load(DEST/(name+".json"))


def require_112():
    row = evidence("decision112")["estimates"]["112"]
    assert row["qualified"], "H112 did not qualify for another step"


def host(width):
    """Use the same two controls, assignment and referee as the previous round."""
    assert guarded() == "mguard.py"
    stage = f"w{width}"
    assert evidence("panels")["decks"][stage]["lines"] == list(DECKS[stage][1:])
    prior = evidence("confirm-H96-H64")
    assert prior["pair"] == digest(games.__file__) and prior["match"] == digest(games.match.__file__)
    assert prior["book"] == digest(lab.BOOK)
    pair = players(width)
    models({width: pair}, f"models{width}")
    for opponent in (width-16, 64):
        controls = players(opponent)
        frozen = evidence("models112" if opponent == 112 else "models")["players"]
        for exe in controls:
            assert digest(exe) == frozen[exe.parent.name]["gate"]["uci"]
        run(stage, f"H{width}", f"H{opponent}", pair, controls, 12)
        ledger(f"{stage}-H{width}-H{opponent}")


def guest(width):
    """Qualify the prespecified seed, including an independent disk rebuild."""
    net = f"W{width}_s2"
    host_name = prepare(net, "host")
    name = prepare(net, "loop")
    folder = OUT/name
    assert digest(OUT/host_name/"uci") == digest(folder/"uci")
    boot.budget([name])
    report = measure(name)
    archive(name)
    copy = OUT/(name+"-rebuild")/"tournament.dsk"
    if not copy.exists():
        rebuild(name)
    assert digest(copy) == report["jit"]["disk"]


def player(name):
    """Pin both the live disk/host and archived qualification used in a decision."""
    report = evidence(name)["plus"]
    folder = OUT/name
    assert report == load(folder/"plus.json")
    assert report["jit"]["disk"] == digest(folder/"mac.dsk")
    assert report["gate"]["uci"] == digest(folder/"uci")
    if report["net"]["H"] >= 112:
        assert digest(OUT/(name+"-rebuild")/"tournament.dsk") == report["jit"]["disk"]
    return report


def price(a, b):
    x, y = a["total"], b["total"]
    ratio = x["ticks"]*y["nodes"]/(y["ticks"]*x["nodes"])
    return 141*math.log2(ratio)


def comparison(width, opponent, a, b):
    stage = f"w{width}"
    tag = f"{stage}-H{width}-H{opponent}"
    result = evidence(tag)
    path = OUT/tag/"pairs.jsonl"
    assert result["ledger"] == digest(path) and result["book"] == digest(lab.BOOK)
    design = [f"H{width}", f"H{opponent}", *DECKS[stage]]
    assert result["design"] == design
    assert all(result[k] == v for k, v in games.analyze(path, design).items())
    for side, p in zip(result["seats"], (a, b), strict=True):
        assert result["engines"][side[1]] == p["gate"]["uci"]
    return result


def select(last):
    """One eligibility decision per completed step, then one held-out clock test."""
    base, previous = player(BASE), player("W96_s2-loop")
    estimates, eligible = {}, {}
    for width in range(112, last+1, 16):
        new = player(f"W{width}_s2-loop")
        step = comparison(width, width-16, new, previous)
        direct = comparison(width, 64, new, base)
        incremental, full = price(new, previous), price(new, base)
        cutoff = max(12, incremental)
        net = direct["elo"]-full
        passed = step["elo"] > cutoff and direct["ci95"][0] > 0 and net > 0
        estimates[str(width)] = dict(step_gain=step["elo"], step_price=round(incremental, 2),
                                     established=step["ci95"][0] > cutoff, direct=direct["elo"],
                                     price=round(full, 2), net=round(net, 2), qualified=passed)
        if passed:
            eligible[new["name"]] = net
        elif width < last:
            raise ValueError("Widening after a failed step")
        previous = new
    choice = max(eligible, key=eligible.get, default=None)
    record = dict(estimates=estimates, selected=choice)
    path = DEST/f"decision{last}.json"
    if path.exists():
        assert load(path) == record
    else:
        save(path, record)
    print(record, flush=True)
    return record


def clock(last):
    assert guarded() == "mguard.py"
    decision = evidence(f"decision{last}")
    assert select(last) == decision
    if not decision["selected"]:
        print("No new player qualified for a clock comparison.")
        return
    if last == 112:
        assert not (DEST/"decision128.json").exists()
    report = player(decision["selected"])
    h = report["net"]["H"]
    host_result = evidence(f"w{h}-H{h}-H64")
    play(report, host_result, OUT/BASE, "extension-clock", *EXTENSION)


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 3 or sys.argv[2] not in ("112", "128"):
        raise SystemExit("usage: extension.py host|guest|select|clock 112|128")
    guarded()
    width = int(sys.argv[2])
    if width == 128:
        require_112()
    {"host": host, "guest": guest, "select": select, "clock": clock}[sys.argv[1]](width)
