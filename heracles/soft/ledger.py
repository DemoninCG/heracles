"""Seal small records; replay from the W2 archives without a ROM, disk or emulator."""
from collections import Counter
import gzip
import json
import math
from pathlib import Path
import shutil
import subprocess as sp
import struct
import sys
import tempfile

import diagnostics
import history
import horizon
import lists
import materialize
import oracles
import partition
import policy
import push
import reuse
from player import (HERE, OUT, PLAYER, TRANSFER, V34, WIDE, W2, build_name, control,
                    digest, guarded, load, restore, save)

DEST = HERE/"evidence"
SIMPLE = ("observer.json", "visits.gz", "policy.json", "screen.json", "games.json", "pairs.jsonl", "push.json")


def canon(record):
    return json.loads(json.dumps(record))


def games(folder):
    result = load(folder/"games.json")
    pins = result["pins"]
    path = folder/"pairs.jsonl"
    assert digest(path) == result["ledger"] and digest(folder/"policy.json") == pins["policy"]
    assert pins["rule"] == load(folder/"policy.json")["rules"]["full"]["rule"]
    prior = load(V34/"evidence/Q2.json")
    obs = load(folder/"observer.json")
    assert pins["book"] == prior["book"] == obs["book"] and pins["match"] == prior["match"]
    assert obs["inputs"] == digest(V34/"evidence/warm.json.gz")
    assert (obs["searches"], obs["warm"]) == (768, 640)
    arms = load(folder/"screen.json")["arms"]
    assert pins["candidate"] == arms["q"]["build"]["uci"] and pins["opponent"] == arms["ref"]["build"]["uci"]
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert pins["lines"] == result["lines"] == [24500, 24548] and pins["nodes"] == result["nodes"] == 98304
    assert result["pairs"] == len(rows) == 48
    assert [r[0] for r in rows] == list(range(*pins["lines"]))
    legs = [leg for _, a, b in rows for leg in (a, b)]
    assert len(legs) == 96 and all(s in (0, .5, 1) and 0 <= n <= 400 for s, n, _ in legs)
    assert result["wdl"] == [sum(g[0] == z for g in legs) for z in (1, .5, 0)]
    assert result["reasons"] == Counter(g[2] for g in legs) and sum(g[1] for g in legs) == result["plies"]
    scores = [(a[0]+b[0])/2 for _, a, b in rows]
    assert result["penta"] == [scores.count(i/4) for i in range(5)]
    n = len(scores)
    m = sum(scores)/n
    se = math.sqrt(sum((v-m)**2 for v in scores))/n
    def elo(p):
        return round(400*math.log10(p/(1-p)), 2)
    assert result["score"] == round(m, 5) and result["elo"] == elo(m)
    assert result["ci95"] == [elo(m-1.96*se), elo(m+1.96*se)]
    print("H64 Q", result["wdl"], result["elo"], result["ci95"])


def panel(original, follow):
    ref = original["arms"]["ref"]["build"]
    assert ref["application"] == control()["jit"]["application"] and ref["uci"] == control()["gate"]["uci"]
    for design in (original, follow):
        trials = design["arms"]
        exact = {k: v for k, v in trials.items() if k != "q"}
        assert min(exact, key=lambda k: (exact[k]["ticks"], exact[k]["build"]["bytes"])) == design["choice"]
        for arm, record in trials.items():
            assert record["panel"] == dict(ordinary=4, late=6, second=6)
            assert record["suites"].keys() == record["panel"].keys()
            assert record["build"]["arm"] == arm and record["build"]["player"] == PLAYER
            for key in ("ticks", "nodes"):
                assert sum(s[key] for s in record["suites"].values()) == record[key]
            if arm != "q":
                assert all(v["trace"] == original["arms"]["ref"]["suites"][k]["trace"]
                           for k, v in record["suites"].items())
    assert original["choice"] == "joint"
    base = original["arms"]["joint"]
    best = follow["arms"][follow["choice"]]
    assert follow["advances"] == (best["ticks"]*1000 <= base["ticks"]*998 and
            all(best["suites"][k]["ticks"] < v["ticks"] for k, v in base["suites"].items()))


def linked(built):
    """Locate the generated MULS.W Dn,Dm; SWAP Dm signatures in the linked symbols."""
    elf = built/"heracles/build/cmake/Heracles.code.bin.gdb"
    section, = [s.split() for s in sp.check_output(["objdump", "-h", elf], text=True).splitlines()
                if " .code00002 " in s]
    offset = int(section[5], 16)-int(section[3], 16)
    buf = elf.read_bytes()
    result = {}
    for line in sp.check_output(["nm", "-Sn", elf], text=True).splitlines():
        f = line.split()
        if len(f) != 4 or f[3].split(".")[0] not in ("learn_quiets", "order_quiets", "ab_entry",
                "reward_quiet", "history_cell", "gravity", "corr_learn", "c_decay", "h_decay"):
            continue
        pc, n = int(f[0], 16), int(f[1], 16)
        sites = {}
        for i in range(pc, pc+n-2, 2):
            op, swap = struct.unpack_from(">HH", buf, offset+i)
            reg = op >> 9 & 7
            if op & 0xf1f8 == 0xc1c0 and swap == 0x4840+reg:
                assert op & 7 != reg
                sites[hex(i)] = f"{op:04x}{swap:04x}"
        result[f[3]] = dict(bytes=n, sites=sites)
    assert any(r["sites"] for r in result.values())
    return result


def player(folder, target, arm, freeze):
    path = folder/(target+".json")
    quiet = arm.startswith("quiet-")
    if freeze:
        record = load(OUT/(("quiet-" if quiet else "")+path.name))
        jit = record["jit"]
        built = OUT/build_name(jit["player"], arm)
        man = load(built/"manifest.json")
        parent = load(W2/"evidence"/(jit["player"]+".json"))["sources"]
        assert man["source"].keys() == parent.keys() and man["disk"] == digest(built/"mac.dsk") == jit["disk"]
        record["changed"] = {k: v for k, v in man["source"].items() if v != parent[k]}
        record["symbols"] = linked(built)
        if quiet:
            record["partition"] = lists.routine(built)
        save(path, record)
        shutil.copyfile(built/"changes.patch", folder/(target+".patch"))
    record = load(path)
    jit, interp, memory = (record[k] for k in ("jit", "interp", "memory"))
    ref = control(jit["player"])
    assert target == jit["player"]
    for key in ("application", "flags", "host", "rom", "maxplus", "tt_bytes", "free"):
        assert jit[key] == interp[key]
    for key in ("flags", "rom", "maxplus", "tt_bytes"):
        assert jit[key] == ref["jit"][key]
    assert arm == jit["arm"] and record["reference"] == ref["jit"]["disk"]
    assert jit["disk"] == interp["disk"] == memory["disk"]
    assert record["guest_tables"] == ref["guest_tables"] and record["screen"] == ref["screen"]
    assert jit["bytes"] == record["installed"]["resource_bytes"] <= 157184
    assert jit["tt_bytes"] == memory["tt"] == 2**21 and memory["free_heap"] > 120*1024
    assert memory["accelerator_mask"] == ref["memory"]["accelerator_mask"]
    assert min(jit["remaining"].values()) > 0 and memory["guest_perft"] == ref["memory"]["guest_perft"]
    for mode, observed, count in (("jit", jit, 299), ("interp", interp, 51)):
        assert sum(r["searches"] for r in observed["suites"].values()) == count
        assert observed["suites"].keys() == ref[mode]["suites"].keys()
        for suite, row in observed["suites"].items():
            assert row == dict(ref[mode]["suites"][suite], ticks=row["ticks"])
    suites = ("ordinary", "late", "second")
    for key in ("ticks", "nodes"):
        assert record["total"][key] == sum(jit["suites"][s][key] for s in suites)
    assert record["baseline"] == ref["total"] and record["total"]["nodes"] == ref["total"]["nodes"]
    speed = 100*(ref["total"]["ticks"]/record["total"]["ticks"]-1)
    assert round(speed, 5) == record["speed_pct"]
    assert record["faster"] == all(jit["suites"][s]["ticks"] < ref["jit"]["suites"][s]["ticks"] for s in suites)
    assert record["faster"]
    sites = {name: len(r["sites"]) for name, r in record["symbols"].items() if r["sites"]}
    if ref["net"]["H"] == 128:
        assert sites == dict(history_cell=1, ab_entry=2)
    else:
        assert sites == dict(learn_quiets=10, ab_entry=5)
    if quiet:
        assert set(record["startup"]) == {"jit", "interp"} and max(record["startup"].values()) <= 2400
        assert jit["decoder"] == dict(quiet=20480, packed=0, transpose=True, prefixes=1024)
        checks = load(folder/"lists.json")
        assert checks["disks"][build_name(target, arm)] == jit["disk"]
        bank = load(W2/"evidence"/path.name)["bank"]
        assert checks["banks"][build_name(target, arm)] == dict(bank, disk=jit["disk"])
        assert checks["kernel"] == record["partition"]
        if target == PLAYER:
            build = load(folder/"quiet.json")["arms"][arm]["build"]
            assert all(jit[k] == v for k, v in build.items())
        if target not in TRANSFER:
            prior = load(DEST/path.name)["jit"]["suites"]
            assert record["beats_joint"] and all(jit["suites"][s]["ticks"] < prior[s]["ticks"] for s in suites)
    # A second reconstruction without the optimizer must produce the same files.
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as temp:
        tmp = Path(temp)
        materialize.apply(folder, target, tmp/"patch")
        src = restore(tmp/"generator", jit["player"])
        history.install(src, "lift", share=True, zero=True)
        if quiet:
            partition.install(src, arm, load(folder/"quiet.json"))
        assert all(p.read_bytes() == (tmp/"patch"/p.relative_to(tmp/"generator")).read_bytes()
                   for p in src.rglob("*") if p.is_file())
    print(target, record["total"]["ticks"], record["speed_pct"], "percent, bytes", jit["bytes"])


def check(folder, freeze):
    if freeze:
        for key in SIMPLE:
            shutil.copyfile(OUT/key, folder/key)
        history.verify()
        shutil.copyfile(OUT/"history.json", folder/"history.json")
    for key, fn in (("oracles", oracles.run), ("reuse", reuse.run)):
        path = folder/(key+".json.gz")
        data = fn()
        if freeze:
            path.write_bytes(gzip.compress(json.dumps(data, separators=(",", ":")).encode(), mtime=0))
        else:
            assert canon(data) == json.loads(gzip.decompress(path.read_bytes()))
        if key == "reuse":
            print("Coverage", data["1"]["summary"], data["2"]["summary"], data["nested"])
            print("Keep all cost ties at k=1:", reuse.audit_ties(data))
    if not freeze:
        history.verify()
        assert load(OUT/"history.json") == load(folder/"history.json")
    assert canon(policy.fit(folder)) == load(folder/"policy.json")
    diagnostic = canon(diagnostics.analyze(folder))
    if freeze:
        save(folder/"loss.json", diagnostic)
    assert load(folder/"loss.json") == diagnostic
    games(folder)
    follow = load(folder/"push.json")
    proposal = canon(push.propose())
    for name, row in follow["results"].items():
        proposal["results"][name]["measured"] = row["measured"]
    assert all(follow[k] == v for k, v in proposal.items())
    panel(load(folder/"screen.json"), follow)
    assert not follow["advances"]
    for name in (PLAYER, WIDE):
        player(folder, name, "joint", freeze)


def check_quiet(folder, freeze):
    if freeze:
        for file in ("quiet.json", "lists.json", "horizon.json"):
            shutil.copyfile(OUT/file, folder/file)
    else:
        assert canon(horizon.run()) == load(folder/"horizon.json")
    report = load(folder/"quiet.json")
    panel(load(DEST/"screen.json"), report)
    assert report["choice"] == "quiet-joint" and report["advances"]
    assert report["address"] == partition.encoding()
    partition.verify_keys(report["address"])
    names = [sign+("_last" if last else "") for sign, last in partition.STATES]
    weights = [sum(r[k] for r in report["traffic"].values()) for k in names]
    assert report["branch"] == canon(partition.choose(weights))
    tests = load(folder/"lists.json")
    assert digest(HERE/"lists.c") == tests["source"]
    assert tests["installed"] == tests["fallback"] == 24576//128 + 7*218
    for name in (PLAYER, WIDE, *TRANSFER):
        player(folder, name, report["choice"], freeze)


def verify_hashes(folder):
    assert all(digest(folder/k) == v for k, v in load(folder/"hashes.json").items())


if __name__ == "__main__":
    guarded()
    if sys.argv[1:] in (["freeze"], ["freeze-quiet"]):
        quiet = sys.argv[1] == "freeze-quiet"
        dest = DEST/"quiet" if quiet else DEST
        if quiet:
            verify_hashes(DEST)
        if dest.exists():
            raise FileExistsError(dest)
        with tempfile.TemporaryDirectory(dir=OUT) as stage:
            root = Path(stage)/"records"
            root.mkdir()
            (check_quiet if quiet else check)(root, True)
            save(root/"hashes.json", {p.name: digest(p) for p in sorted(root.iterdir())})
            root.rename(dest)
    elif not sys.argv[1:]:
        verify_hashes(DEST)
        check(DEST, False)
        verify_hashes(DEST/"quiet")
        check_quiet(DEST/"quiet", False)
    else:
        raise SystemExit("usage: ledger.py [freeze|freeze-quiet]")
