"""Recompute P2 decisions offline, verify the evidence and rebuild from patches."""
import difflib
import json
from pathlib import Path
import shutil
from statistics import median
import sys
import tempfile

from workshop import (HERE, OUT, PLAYER, WIDE, PARENT, arm, base, checks, digest,
                      extract, folder, gates, init, lab, load, save)
from player import control, guarded
from restore_paths import HASH, RECORDS, TARGETS, extract as restore, inventory
import check_picker
import cover
import demand
import dispatch
import forks
import ordered
import packing
import picker
import run_picker
import staging

MEASURED = ("demand", "plans", "choice", "forks1", "forks2", "cover", "dispatch", "ordered", "packing", "stage")
FILES = ("plan.md", "probe_picker.c", "front.py", "forks.py", "cover.py", "dispatch.py",
         "demand.py", "scatter.py", "picker.py", "run_picker.py", "check_picker.py",
         "staging.py", "packing.py", "workshop.py", "ordered.py")


def hashes(root):
    return {p.name: digest(p) for p in sorted(root.iterdir()) if p.name != "hashes.json"}


def collect(dest):
    for k in MEASURED:
        shutil.copyfile(OUT/(k+".json"), dest/(k+".json"))
    save(dest/"inputs.json", {f: digest(HERE/f) for f in FILES})
    controls = {}
    for player in (PLAYER, WIDE):
        d = folder(player, "base")
        screen = load(d/"screen.json")
        assert screen["build"]["disk"] == digest(d/"mac.dsk")
        controls[player] = dict(panel=screen, restored=digest(d/"tournament.dsk"))
        rows = {}
        for key in picker.ARMS if player == PLAYER else TARGETS:
            d = folder(player, key)
            test = folder(player, key+"-test")
            trial, oracle = load(d/"screen.json"), load(test/"oracle.json")
            b = trial["build"]
            assert digest(d/"mac.dsk") == b["disk"] and digest(d/"changes.patch") == b["patch"]
            assert digest(d/"uci") == b["uci"] and digest(d/"probe") == trial["host"]
            assert lab.bench.application(d) == b["application"]
            assert digest(test/"mac.dsk") == oracle["build"]["disk"]
            assert oracle["signatures"] == check_picker.signatures(d, key) == check_picker.signatures(test, key)
            rows[key] = dict(panel=trial, oracle=oracle, time=load(d/"time.json"))
            if key not in TARGETS:
                continue
            r = dict(load(d/"result.json"), **load(d/"details.json"))
            assert lab.installed(d) == r["installed"]
            mem = folder(player, key+"-mem")
            diag = lab.bench.manifest(mem)
            assert diag["source"] == r["sources"] and diag["flags"] == b["flags"]+["-DMEMDIAG"]
            assert diag["disk"] == digest(mem/"mac.dsk") == r["memory"]["diagnostic"]
            r["diagnostic"] = dict(resource_bytes=lab.installed(mem)["resource_bytes"], free=diag["free"])
            r["sites"] = oracle["signatures"]
            name = player+"-"+key
            shutil.copyfile(d/"changes.patch", dest/(name+".patch"))
            save(dest/(name+".json"), r)
        save(dest/(player+"-panels.json"), rows)
    save(dest/"baselines.json", controls)
    save(dest/"hashes.json", hashes(dest))


def stable(data):
    """Exclude only measured durations; JSON normalizes tuple and integer keys."""
    return json.loads(json.dumps(data), object_hook=lambda x: {k: v for k, v in x.items() if k != "cpu_ns"})


def replay_lab(root):
    data = {k: load(root/(k+".json")) for k in MEASURED}
    census = data["demand"]
    assert census["panel"] == base(PLAYER)[1]
    assert demand.price(census["stats"], census["panel"]["ticks"]) == census["price"]
    assert len(census["linked"]["windows"]["pick_best_move_m68k"]) == 4
    assert data["choice"]["plans"] == digest(root/"plans.json")
    assert stable(data["plans"]) == stable({k: picker.design(k, census["price"]["counts"]) for k in picker.ARMS})
    stage = data["stage"]
    assert stage["price"] == staging.price(stage["data"], base(WIDE)[0]["total"]["ticks"])
    for player in (PLAYER, WIDE):
        r = data["packing"][player]
        assert r["scores"] == packing.comparison(r["rows"])
        assert r["median_ns"] == median(v["cpu_ns"] for v in r["rows"].values())
        assert r["rows"][PARENT]["disk"] == base(player)[0]["jit"]["disk"]
        ls = load(packing.RECORDS/(player+"-panels.json"))
        assert set(r["rows"]) == {"base", *ls}
        for k, row in ls.items():
            assert r["rows"][k]["disk"] == row["panel"]["build"]["disk"]
    for k in (1, 2):
        assert stable(forks.experiment(k)) == stable(data[f"forks{k}"])
    assert stable(cover.experiment()) == stable(data["cover"])
    completed = data["dispatch"]["scale"][:-1]
    timeout = data["dispatch"]["scale"][-1]
    assert timeout["front"] is None and timeout["m"] == 32 and timeout["cpu_ns"] >= 20_000_000_000
    assert stable(dispatch.experiment(data["cover"]["scale"], through=28)) == stable(
        dict(data["dispatch"], scale=completed))
    assert stable(ordered.experiment(completed, timed=False)) == stable(data["ordered"])
    return data["choice"], data["plans"]


def full(player, key, report, row):
    parent, _ = base(player)
    jit, interp, mem = (report[s] for s in ("jit", "interp", "memory"))
    assert report["reference"] == parent["jit"]["disk"] and report["baseline"] == parent["total"]
    assert report["sites"] == row["oracle"]["signatures"]
    assert all(jit[k] == v for k, v in row["panel"]["build"].items())
    assert jit["host"] == row["panel"]["host"] and jit["disk"] == interp["disk"] == mem["disk"]
    assert jit["bytes"] == report["installed"]["resource_bytes"] <= 157184 and jit["free"] >= 0
    assert report["diagnostic"]["resource_bytes"] <= 157184 and report["diagnostic"]["free"] >= 0
    assert set(report["startup"]) == {"jit", "interp"} and max(report["startup"].values()) <= 2400
    assert mem["tt"] == jit["tt_bytes"] == interp["tt_bytes"] == 2097152
    assert report["runtime"]["eval_bytes"] == 262144 and mem["free_heap"] > 120*1024
    assert min(jit["remaining"].values()) > 0 and mem["guest_perft"] == parent["memory"]["guest_perft"]
    assert mem["accelerator_mask"] == parent["memory"]["accelerator_mask"]
    assert report["bank"] == dict(parent["bank"], disk=jit["disk"])
    assert jit["decoder"] == parent["jit"]["decoder"]
    assert all(report[k] == parent[k] for k in ("runtime", "screen", "guest_tables"))
    for field in ("application", "rom", "maxplus", "host", "flags", "free"):
        assert jit[field] == interp[field]
    for mode, count in (("jit", 299), ("interp", 51)):
        suites = report[mode]["suites"]
        assert set(suites) == set(parent[mode]["suites"])
        assert sum(v["searches"] for v in suites.values()) == count
        assert all(v == dict(parent[mode]["suites"][k], ticks=v["ticks"]) for k, v in suites.items())
    total = report["total"]
    assert total == {k: sum(jit["suites"][s][k] for s in lab.PANEL) for k in ("ticks", "nodes")}
    assert total["nodes"] == parent["total"]["nodes"] == control(player)["total"]["nodes"]
    assert report["speed_pct"] == round(100*(parent["total"]["ticks"]/total["ticks"]-1), 5)
    assert report["passes"] and gates.beats_full(report, parent)
    print(player, key, [jit["suites"][s]["ticks"] for s in lab.PANEL], total["ticks"],
          report["speed_pct"], "resource/diag", jit["bytes"], report["diagnostic"],
          "free heap/stack", mem["free_heap"], min(jit["remaining"].values()), report["startup"], flush=True)


def replay_player(root, player, choice, plans):
    parent, panel = base(player)
    ctrl = load(root/"baselines.json")[player]
    assert ctrl["restored"] == parent["jit"]["disk"]
    b = ctrl["panel"]["build"]
    assert ctrl["panel"] == dict(panel, build=b)
    assert b == dict(panel["build"], disk=b["disk"], arm=arm("base"), patch=b["patch"])
    rows = load(root/(player+"-panels.json"))
    assert set(rows) == set(picker.ARMS if player == PLAYER else TARGETS)
    if player == PLAYER:
        lock = run_picker.decide({k: rows[k]["panel"] for k in picker.ARMS}, panel)
        assert choice == dict(lock, plans=choice["plans"], hunks=choice["hunks"])
        assert choice["transfer"] == ["local", "dual"]
    reports = {}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, _ = extract(player, PARENT, Path(tmp)/"input")
        original = {p: p.read_text() for p in (src/"engine/search.c", src/"mac/m68k_hot.S")}
        for k, r in rows.items():
            s, oracle = r["panel"], r["oracle"]
            assert gates.wins(s, panel) and s["suites"].keys() == panel["suites"].keys()
            assert s["ticks"] == sum(v["ticks"] for v in s["suites"].values())
            assert all(t == dict(panel["suites"][name], ticks=t["ticks"]) for name, t in s["suites"].items())
            assert s == dict(panel, suites=s["suites"], ticks=s["ticks"], build=s["build"])
            assert s["build"]["arm"] == arm(k) and s["build"]["player"] == player
            assert all(s["build"][f] == panel["build"][f] for f in ("uci", "flags", "mac_flags"))
            assert oracle["source"] == digest(HERE/"probe_picker.c") and oracle["counts"] == [765]*7
            assert oracle["seconds"] > 0 and r["time"]["screen"] > 0
            assert set(oracle["signatures"]) == {"ab_entry", "q_entry"}
            for function, n in (("ab_entry", 3), ("q_entry", 1)):
                sites = oracle["signatures"][function]
                if k in picker.ENTRIES:
                    assert sites["calls"] == n and sites["kernel"]
                else:
                    assert len(sites) == n
                    for site in sites:
                        assert site["code"] == check_picker.expected(k, *site["regs"]).hex()
            for p, text in original.items():
                p.write_text(text)
            picker.install(src, plans[k])
            delta = Path(tmp)/"trial.patch"
            with delta.open("w") as out:
                for p, before in original.items():
                    path = str(p.relative_to(src.parent))
                    out.writelines(difflib.unified_diff(before.splitlines(True), p.read_text().splitlines(True),
                                                        "a/"+path, "b/"+path))
            assert digest(delta) == s["build"]["patch"] and run_picker.hunk(delta) == choice["hunks"][k]
            if k in TARGETS:
                report = reports[k] = load(root/(player+"-"+k+".json"))
                assert report["hunks"] == choice["hunks"][k] and inventory(src) == report["sources"]
                restore(player, k, Path(tmp)/k, root)
                full(player, k, report, r)
    a, b = (reports[k]["total"]["ticks"] for k in ("local", "dual"))
    gain = gates.wins(rows["local"]["panel"], rows["dual"]["panel"]) and gates.beats_full(
        reports["local"], reports["dual"])
    print(player, "local v dual passes", gain, "tick reduction %.5f%%" % (100*(1-a/b)),
          "vs original +%.5f%%" % ((control(player)["total"]["ticks"]/a-1)*100), flush=True)


def replay(root):
    if root == RECORDS:
        assert digest(root/"hashes.json") == HASH
    assert hashes(root) == load(root/"hashes.json")
    assert load(root/"inputs.json") == {f: digest(HERE/f) for f in FILES}
    choice, plans = replay_lab(root)
    for player in (PLAYER, WIDE):
        replay_player(root, player, choice, plans)


def rebuild(player, key):
    report = load(RECORDS/(player+"-"+key+".json"))
    jit = report["jit"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, mac = restore(player, key, Path(tmp)/"input")
        d = Path(tmp)/(player+"-"+key)
        lab.disks.compile_disk(src, d, jit["flags"], mac)
        lab.verify_rebuild(d, {**jit, **report["installed"]})
        assert check_picker.signatures(d, key) == report["sites"]
        out = OUT/"restored"/(d.name+".dsk")
        out.parent.mkdir(exist_ok=True)
        if not out.exists():
            (d/"tournament.dsk").rename(out)
        assert digest(out) == jit["disk"]
        print(out, digest(out), flush=True)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] == ["freeze"]:
        init()
        if RECORDS.exists():
            raise FileExistsError(RECORDS)
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            collect(root)
            replay(root)
            root.rename(RECORDS)
            print("Manifest:", digest(RECORDS/"hashes.json"))
    elif sys.argv[1:] == ["rebuild"]:
        init()
        for player in (PLAYER, WIDE):
            for key in TARGETS:
                rebuild(player, key)
    elif not sys.argv[1:]:
        replay(RECORDS)
    else:
        raise SystemExit("usage: seal.py [freeze|rebuild]")
