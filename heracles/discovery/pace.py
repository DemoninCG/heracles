#!/usr/bin/env python3
"""D51. Repeat the common-opponent protocol on 32 disjoint development starts."""
import argparse
from pathlib import Path
from unittest.mock import patch

import footprint_panel as fp
from footprint_panel import HERE, PILOT, digest, load, old, save, tempo

LOCK = PILOT/"pace.md"
DATA = PILOT/"pace"
PANEL = DATA/"panel.json"
PREVIOUS = tempo.PANEL
ARCHIVE = "afe944c0c31e728ce2dc79ff90717f46b9ec3bdf15c7fb1dd017e99c47eb954f"
DRAW = 321251
SIZE = 32
ARMS = dict(Y="d49-Y",R=old.REFERENCE)
RECORD = dict(Y=PILOT/"balance/Y.json",R=old.RECORD["R"])
BUILD = "efce4d7c712e2e04ed23191cef7b47ba9eb31f29d312a0de6fa85377327e95d1"


def pins():
    assert digest(LOCK)=="e9e56296e9d76bf113bdafec9ffed177b8e54183533b7dea0e816516e4574d1a"
    assert digest(PILOT/"balance/result.json")=="402586243fc1012515162db8e2c8c334e29f67bb0077c68fd9146ec1b07e9dab"
    assert digest(PILOT/"stairs.json")=="9efddf8ece014aaa8de5906f623f78d01fbed89ae866daff60418029b258edc0"
    assert digest(fp.PANEL)=="858c7d7a95853e1d29f9370207054dc1f8ff3d077201d60cb41f8720a1fb47d6"
    files = [LOCK,Path(__file__),HERE/"benchmark.py",HERE/"tempo.py",HERE/"footprint_panel.py",
             old.PANEL,PREVIOUS,fp.PANEL,PILOT/"split/panel.json",PILOT/"stairs.json",
             PILOT/"balance/result.json",PILOT/"balance/Y-audit.json",PILOT/"clock-control.json",
             *RECORD.values(),*old.sources()]
    return {str(f.relative_to(old.HOME)):digest(f) for f in files}


def recent():
    used = fp.recent()
    for name in ("design","transfer"):
        for row in fp.panel(name):
            used.update(row["keys"])
    return used


def exclusions():
    return load(tempo.PANEL)["excluded"]|{"D43":digest(tempo.PANEL),
                                        "D45":digest(PILOT/"split/panel.json"),"D46":digest(fp.PANEL)}


def sample(archive):
    used,hashes = old.exclude()
    assert hashes|{"D29":digest(old.PANEL)}==load(tempo.PANEL)["excluded"]
    used.update(recent())
    hashes = exclusions()
    assert len(used)==load(fp.PANEL)["excluded"]+10*fp.SIZE
    with patch.multiple(old,ARCHIVE=ARCHIVE,DRAW=DRAW,LOCK=LOCK,SIZE=SIZE,exclude=lambda:(used,hashes)):
        d = old.sample(archive)
    return dict(d,inputs=pins())


def panel():
    d = load(PANEL)
    assert d["inputs"]==pins() and d["excluded"]==exclusions()
    assert d["excluded_keys"]==load(fp.PANEL)["excluded"]+10*fp.SIZE
    used = recent()
    with patch.multiple(old,ARCHIVE=ARCHIVE,DRAW=DRAW,LOCK=LOCK,SIZE=SIZE,PANEL=PANEL):
        rows = old.panel()
    assert all(0<=r["game"]<d["games"] and not used.intersection(old.prefix(r["moves"])[1]) for r in rows)
    return rows


def order():
    with patch.object(old,"SIZE",SIZE):
        return old.order()


def settings(arm):
    return dict(old.settings("R"),run="d51-"+arm,engines=[ARMS[arm],"S"])


def preflight():
    from balance_build import checked
    from balance_result import result
    old.check_inputs()
    decision = result()
    assert decision==load(PILOT/"balance/result.json") and decision["retain"]
    assert decision["development"]==ARMS["Y"]
    src,b = checked("Y")
    assert src==old.OUT/ARMS["Y"] and b==load(RECORD["Y"])
    assert digest(src/"manifest.json")==BUILD
    for arm,name in ARMS.items():
        rec = load(RECORD[arm])
        assert digest(old.OUT/name/"uci")==rec["uci"]
        assert digest(old.OUT/name/"mac.dsk")==rec["disk"]
    assert old.pairs.PERIOD==432000 and not old.pairs.WORKERS


def run(arm):
    # fp.recent() reads the original D43 panel through tempo.panel;
    # finish sampling and validation before binding the D43 runner.
    starts = panel()
    with patch.multiple(tempo,panel=lambda:starts,preflight=preflight,settings=settings,
                        order=order,PANEL=PANEL,pins=pins,DATA=DATA,SIZE=SIZE):
        tempo.run(arm)


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["sample",*ARMS])
    p.add_argument("archive",nargs="?",type=Path)
    a = p.parse_args()
    if a.action=="sample":
        d = sample(a.archive)
        if PANEL.exists():
            assert d==load(PANEL)
        else:
            DATA.mkdir(exist_ok=False)
            save(PANEL,d)
        print(len(panel()),"of",d["games"],d["skips"],d["excluded_keys"],digest(PANEL))
    else:
        run(a.action)
