"""Qualify only frozen layouts and their matched controls."""
import sys
import time
from unittest.mock import patch

from check_tiles import (OUT, PLAYER, WIDE, arm, base, choice, digest, folder, gates,
                         init, installer, lab, load, match, save)


def advance(player, key):
    start = time.monotonic()
    d = folder(player, key)
    ref, original = base(player)
    report = load(d/"report.json")
    p, cap, data = (report[k] for k in ("panel", "capacity", "data"))
    match(p, original)
    assert report["passes"] == gates.wins(p, original)
    assert cap["production"]["disk"] == p["build"]["disk"] == digest(d/"mac.dsk")
    assert data["normalized"] == ref["guest_tables"] and data["runtime"] == ref["runtime"]
    assert data["screen"] == ref["screen"]
    assert data["bank"] == dict(ref["bank"], disk=p["build"]["disk"], deltas=data["bank"]["deltas"])
    # The initialized table and bank hashes are allowed to change only
    # *after* full inversion to the original and per-vector validation.
    expected = dict(ref, header=lab.rematched(player)["header"], bank=data["bank"],
                    guest_tables=data["tables"])
    with patch.object(gates, "rematched", lambda name: expected):
        r = gates.full(player, arm(key), installer(player, key))
    assert r["startup"] == cap["boot"] and r["memory"]["allocations"] == cap["allocations"]
    assert r["memory"]["guest_perft"] == ref["memory"]["guest_perft"]
    assert r["memory"]["diagnostic"] == cap["diagnostic"]["disk"]
    assert r["passes"] == gates.beats_full(r, ref)
    assert r["jit"]["host"] == ref["jit"]["host"] == p["host"]
    for mode in ("jit", "interp"):
        assert all(row == dict(ref[mode]["suites"][k], ticks=row["ticks"])
                   for k, row in r[mode]["suites"].items())
    details = dict(sources=lab.bench.manifest(d)["source"], diagnostic=dict(
        resource_bytes=cap["diagnostic"]["installed"], free=cap["diagnostic"]["free"]),
        runtime=data["runtime"], normalized=data["normalized"])
    path = d/"details.json"
    if not path.exists():
        save(path, dict(details, wall=time.monotonic()-start))
    assert load(path) == dict(details, wall=load(path)["wall"])
    return r


if __name__ == "__main__":
    init()
    c = choice()
    if sys.argv[1:] == ["64"]:
        for k in dict.fromkeys([c["winner"], "late"]):
            advance(PLAYER, k)
    elif sys.argv[1:] in (["lean"], ["packed1"]):
        prefix = sys.argv[1]+"-"
        assert load(folder(PLAYER, c["winner"])/"result.json")["passes"]
        for mode in dict.fromkeys([c["winner"], "flat", "late"] if prefix == "lean-" else [c["winner"]]):
            advance(WIDE, prefix+mode)
    else:
        raise SystemExit("usage: advance_tiles.py 64|lean|packed1")
