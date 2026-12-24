"""W2: pre-qualified H64 disk vs the actual R3 candidate, cyclic 40/2."""
from collections import Counter
import json
import math
import multiprocessing as mp
import sys
from unittest.mock import patch

from wide import I1, OUT, V34, digest, guarded, lab, load, save
from archive import DEST, ledger
from v34 import clock, games, stops

LO, HI = 28256, 28512
WIDE_LO, WIDE_HI = HI, HI+256
EXTENSION = (33000, 34200)


def pick():
    variants = [load(OUT/f"W64_s2-{mode}/plus.json") for mode in ("loop", "unroll")]
    for r in variants:
        spec = r["jit"]
        folder = OUT/r["name"]
        assert spec["disk"] == digest(folder/"mac.dsk") == r["memory"]["disk"] == r["stack"]["disk"]
        assert spec["tt_bytes"] == 2097152 and r["memory"]["accelerator_mask"] == 3
        assert r["memory"]["free_heap"] > 120*1024 and min(r["stack"]["remaining"].values()) > 0
        assert r["gate"]["uci"] == digest(folder/"uci") == variants[0]["gate"]["uci"]
        assert r["guest_tables"] == variants[0]["guest_tables"]
        assert sum(v["searches"] for v in spec["suites"].values()) == 299
        assert sum(v["searches"] for v in r["interp"]["suites"].values()) == 51
        for k, v in spec["suites"].items():
            assert variants[0]["jit"]["suites"][k]["trace"] == v["trace"]
    return min(variants, key=lambda r: r["total"]["ticks"]/r["total"]["nodes"])


def qualify():
    r = pick()
    host = OUT/"transfer-H64-I1"
    result = load(host/"result.json")
    assert result["engines"] == {"W64_s2-loop": r["gate"]["uci"], "integrated": I1["uci"]}
    assert result["ledger"] == digest(host/"pairs.jsonl") and result["book"] == digest(lab.BOOK)
    replay = games.analyze(host/"pairs.jsonl", ("H64", "I1", 98304, 20000, 20768))
    assert all(result[k] == v for k, v in replay.items())
    assert r["overhead_pct"] <= 19 and result["ci95"][0] > 0 and result["elo"] > r["cost"]
    return r, result


def select_wide():
    """Price against H64 and the actual preceding width, then check direct evidence."""
    h64 = pick()
    candidates = []
    estimates = {}
    previous = 0
    for width in (80, 96):
        name = f"W{width}_s2-loop"
        p = load(OUT/name/"plus.json")
        bank = load(OUT/name/"bank.json")
        assert p["jit"]["disk"] == digest(OUT/name/"mac.dsk") == bank["disk"]
        assert p["memory"]["accelerator_mask"] == 3 and p["memory"]["free_heap"] > 120*1024
        assert p["gate"]["uci"] == digest(OUT/name/"uci")
        assert min(p["stack"]["remaining"].values()) > 0
        a, b = p["total"], h64["total"]
        price = 141*math.log2(a["ticks"]*b["nodes"]/(a["nodes"]*b["ticks"]))
        row = estimates[str(width)] = dict(price=round(price, 2), step_price=round(price-previous, 2))
        eligible = True
        for base in dict.fromkeys([width-16, 64]):
            folder = OUT/f"confirm-H{width}-H{base}"
            if not (folder/"result.json").exists():
                eligible = False
                break
            r = load(folder/"result.json")
            replay = games.analyze(folder/"pairs.jsonl", (f"H{width}", f"H{base}", 98304, 22000, 23024))
            assert all(r[k] == v for k, v in replay.items())
            assert digest(folder/"pairs.jsonl") == r["ledger"] and r["book"] == digest(lab.BOOK)
            assert r["engines"][r["seats"][0][1]] == p["gate"]["uci"]
            if base == width-16:
                row["step_gain"] = r["elo"]
                if r["elo"] < 12 or r["elo"] <= price-previous:
                    eligible = False
                    break
            if base == 64:
                assert r["engines"][r["seats"][1][1]] == h64["gate"]["uci"]
                row.update(direct=r["elo"], ci95=r["ci95"], net=round(r["elo"]-price, 2))
                if r["ci95"][0] > 0 and r["elo"] > price:
                    candidates.append((r["elo"]-price, p, r))
        if not eligible:
            break
        previous = price
    winner = max(candidates, key=lambda x: x[0]) if candidates else None
    selection = dict(estimates=estimates, selected=winner[1]["name"] if winner else None)
    save(OUT/"selection.json", selection)
    save(DEST/"selection.json", selection)
    print(estimates, flush=True)
    return (winner[1], winner[2], h64["name"]) if winner else None


def run(wider=False):
    assert guarded() == "mguard.py"
    if wider:
        winner = select_wide()
        if not winner:
            print("No wider player qualified for the clock test.", flush=True)
            return
        report, host, base = winner
        reference, stage, lo, hi = OUT/base, "wide-clock", WIDE_LO, WIDE_HI
        assert digest(reference/"mac.dsk") == pick()["jit"]["disk"]
    else:
        report, host = qualify()
        ledger("transfer-H64-I1")
        reference, stage, lo, hi = lab.OUT/"integrated", "clock", LO, HI
        assert digest(reference/"mac.dsk") == I1["disk"]
    play(report, host, reference, stage, lo, hi)


def play(report, host, reference, stage, lo, hi):
    assert guarded() == "mguard.py"
    folder = OUT/report["name"]
    disks = [d/"mac.dsk" for d in (folder, reference)]
    assert digest(disks[0]) == report["jit"]["disk"]
    path = OUT/(stage+".jsonl")
    rt = clock.rt_match
    pins = dict(rom=digest(clock.mac_driver.ROM_DEFAULT), maxplus=digest(clock.mac_driver.MAXPLUS_DEFAULT),
                harness=digest(rt.__file__), driver=digest(clock.mac_driver.__file__),
                clock=digest(clock.__file__), period_rules=digest(clock.pairs.__file__))
    old = load(V34/"R3.json")
    assert all(old[k] == v for k, v in pins.items())
    pins.update(context_offsets=[clock.context_offset(d) for d in disks], lines=[lo, hi],
                disks=list(map(digest, disks)), book=digest(lab.BOOK), host_ledger=host["ledger"])
    config = OUT/(stage+".pins.json")
    if not config.exists():
        assert not path.exists()
        save(config, pins)
    assert load(config) == pins
    if path.exists():
        with path.open() as f:
            cfg = json.loads(next(f))
        assert cfg["sha256"] == pins["disks"] and cfg["lines"] == [lo, hi]
        assert cfg["period"] == 432000 and cfg["sprt"] is None
    with patch.object(rt, "pair", clock.recorded_pair):
        prefix = "W3-" if stage == "extension-clock" else "W2-"
        rt.run(prefix+report["name"], *disks, lo, hi, path)
    rows = rt.rows_of(path)
    assert sorted(rows) == list(range(lo, hi)) and len(path.read_text().splitlines()) == 1+hi-lo
    assert [rows[i]["fen"] for i in range(lo, hi)] == lab.book(lo, hi)
    assert all([g["a_white"] for g in r["games"]] == [True, False] for r in rows.values())
    scores = Counter(g["a_score"] for r in rows.values() for g in r["games"])
    result = rt.score(path)
    result.update(wdl=[scores[x] for x in (1, .5, 0)], ledger=digest(path),
                  test=report["name"], base=reference.name, audit=clock.review(rows.values()), **pins)
    result["passed"] = result["ci95"][0] > 0 and not ({"ILLEGAL", "FLAG"} & result["ends"].keys())
    save(OUT/(stage+".json"), result)
    print(result, flush=True)

    tasks, probes = [], []
    for i, disk in enumerate(disks):
        exe = disk.parent/"probe"
        assert digest(exe) == load(disk.parent/"jit.json")["host"]
        probes.append(digest(exe))
        tasks.extend((line, row["fen"], g, i, exe) for line, row in rows.items() for g in row["games"])
    turns = [0, 0]
    with mp.Pool(12) as pool:
        for who, n in pool.imap_unordered(stops.play, tasks):
            turns[who] += n
    assert turns == [a["turns"] for a in result["audit"]]
    save(OUT/(stage+"-stops.json"), dict(turns=turns, ledger=digest(path), disks=pins["disks"], probes=probes))
    ledger(stage)
    print("Host stops matched:", turns, flush=True)


if __name__ == "__main__":
    assert sys.argv[1:] in ([], ["wider"])
    run(bool(sys.argv[1:]))
