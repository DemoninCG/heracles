"""Seal the requests, decisions and implementation deltas. Replay offline."""
import difflib
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

from pilot import (HERE, OUT, PARENT, PLAYER, WIDE, arm, base, checks, digest,
                   extract, folder, gates, init, inventory, lab, load, save)
from player import control, guarded
from restore_lasso import HASH, RECORDS, TARGETS, extract as restore
import allocate
import ask
import cascade
import combine
import decide
import guest_lasso
import join
import region
import scan_lasso
import tables
import traffic

KEYS = ("traffic", "allocation", "decision", "witness-M", "witness-F", "safe", "rollback", "joint", "scan")
REQUESTS = (*ask.RULES, "F-reissue", "cold", "directed", "repair", "assigned", "open", "compact")
FULL = (*TARGETS, "cold-opt")
DEVELOPMENT = (*decide.FIRST, *decide.SECOND, *combine.ROLLBACK, "F", "alloc-shared", "joint-compact")
FILES = ("count.c", "compare.c", "abi.S", "scan.c", "plan.md")


def hashes(root):
    return {str(p.relative_to(root)): digest(p) for p in sorted(root.rglob("*"))
            if p.is_file() and p != root/"hashes.json"}


def collect(dest):
    for k in KEYS:
        shutil.copyfile(OUT/(k+".json"), dest/(k+".json"))
    shutil.copytree(OUT/"requests", dest/"requests")
    save(dest/"inputs.json", {f: digest(HERE/f) for f in FILES})
    for key in ("M", "F"):
        path = dest/("witness-"+key+".json")
        witness = load(path)
        test = folder(PLAYER, key+"-witness")
        assert witness["build"]["disk"] == digest(test/"mac.dsk")
        witness["signatures"] = guest_lasso.check_copies(PLAYER, key, test)
        witness["patch"] = digest(folder(PLAYER, key)/"changes.patch")
        save(path, witness)
    scanner = scan_lasso.identity(folder(PLAYER, "scan"))
    assert load(dest/"scan.json")["build"]["disk"] == digest(folder(PLAYER, "scan")/"mac.dsk")
    save(dest/"scanner.json", scanner)
    baselines = {}
    for player in (PLAYER, WIDE):
        d = folder(player, "base")
        panel = load(d/"screen.json")
        assert digest(d/"mac.dsk") == panel["build"]["disk"]
        baselines[player] = dict(panel=panel, restored=digest(d/"tournament.dsk"))
        rows = {}
        for key in DEVELOPMENT if player == PLAYER else FULL:
            d = folder(player, key)
            row = rows[key] = load(d/"measured.json")
            assert row["panel"] == load(d/"screen.json")
            assert digest(d/"changes.patch") == row["panel"]["build"]["patch"]
            assert digest(d/"mac.dsk") == row["panel"]["build"]["disk"]
            assert digest(d/"uci") == row["panel"]["build"]["uci"]
            for name in ("regression", "abi", "cascade", "cost"):
                if (d/(name+".json")).exists():
                    row[name] = load(d/(name+".json"))
            if "cascade" in row:
                test = folder(player, key+"-cascade")
                assert row["cascade"]["build"]["disk"] == digest(test/"mac.dsk")
                assert guest_lasso.check_copies(player, key, test) == row["check"]["signatures"]
            if key not in FULL:
                continue
            report = dict(load(d/"result.json"), **load(d/"details.json"))
            if key in ("repair", "joint-compact"):
                report["scanner"] = scan_lasso.identity(d)
                assert report["scanner"] == scanner
            assert lab.installed(d) == report["installed"]
            assert lab.bench.application(d) == report["jit"]["application"]
            assert digest(d/"probe") == report["jit"]["host"]
            diag = folder(player, key+"-mem")
            manifest = lab.bench.manifest(diag)
            assert manifest["disk"] == digest(diag/"mac.dsk") == report["memory"]["diagnostic"]
            assert report["sources"] == manifest["source"]
            assert manifest["flags"] == report["jit"]["flags"] + ["-DMEMDIAG"]
            report["diagnostic"] = dict(resource_bytes=lab.installed(diag)["resource_bytes"], free=manifest["free"])
            assert report["kernels"] == {s: checks.normalized(d, s) for s in report["kernels"]}
            name = player+"-"+key
            if key in TARGETS:
                shutil.copyfile(d/"changes.patch", dest/(name+".patch"))
            else:
                report["excluded"] = "cascade"
            save(dest/(name+".json"), report)
        save(dest/(player+"-panels.json"), rows)
    save(dest/"baselines.json", baselines)
    save(dest/"hashes.json", hashes(dest))


def summary(root):
    """Keep the throughput denominators separate from the decision statistic."""
    for player in (PLAYER, WIDE):
        n1 = base(player)[0]
        original = control(player)
        assert original["total"]["nodes"] == n1["total"]["nodes"]
        for s, row in n1["jit"]["suites"].items():
            assert row == dict(original["jit"]["suites"][s], ticks=row["ticks"])
        reports = {k: load(root/(player+"-"+k+".json")) for k in TARGETS}
        controls = {"repair": reports["alloc"], "joint-compact": reports["alloc-shared"]}
        for key, r in reports.items():
            jit, total = r["jit"], r["total"]["ticks"]
            prev = controls.get(key, n1)["total"]["ticks"]
            print(player, key, [jit["suites"][s]["ticks"] for s in lab.PANEL],
                  "ticks", total, "vs N1 +%.5f%%" % r["speed_pct"],
                  "vs control +%.5f%%" % ((prev/total-1)*100),
                  "resource/free", jit["bytes"], jit["free"],
                  "diagnostic", r["diagnostic"],
                  "heap/stack", r["memory"]["free_heap"], min(jit["remaining"].values()),
                  "boot", r["startup"], flush=True)
        joint = reports["joint-compact"]["total"]["ticks"]
        print(player, "vs original +%.5f%%" % ((original["total"]["ticks"]/joint-1)*100),
              "vs scanner +%.5f%%" % ((reports["repair"]["total"]["ticks"]/joint-1)*100))


def requests(root, text, costs):
    path = root/"requests"
    assert set(path.iterdir()) == {path/(k+suffix) for k in REQUESTS for suffix in (".json", ".txt")}
    records = {key: load(path/(key+".json")) for key in REQUESTS}
    for k, row in records.items():
        if k in ("cold", "directed"):
            prompt = ask.residual(text, costs, k == "directed", records["M"]["text"])
        elif k == "repair":
            prompt = ask.repair(text, costs, records["M"]["text"])
        elif k == "compact":
            prompt = region.compact(text, costs["all"], records["open"]["text"])
        elif k in ("assigned", "open"):
            prompt = region.packet(text, costs["all"], k)
        else:
            prompt = ask.packet(text, costs["all"], ask.RULES[k.split("-")[0]])
        assert prompt.encode() == (path/(k+".txt")).read_bytes()
        assert row["request_sha"] == hashlib.sha256(ask.request(prompt).encode()).hexdigest()
        assert row["model"] == ask.MODEL and row["seconds"] > 0
        if k == "F":
            assert "ModelNotFoundError" in row["error"] and row["request_sha"] == records["F-reissue"]["request_sha"]
        else:
            assert row["text"] and "error" not in row
    print("Recreated nine stateless packets and identical transport retry.", flush=True)


def panels(player, rows, development, baseline):
    parent, ref = base(player)
    build = baseline["panel"]["build"]
    assert baseline["restored"] == parent["jit"]["disk"]
    assert build == dict(ref["build"], arm=arm("base"), disk=build["disk"], patch=hashlib.sha256(b"").hexdigest())
    assert baseline["panel"] == dict(ref, build=build)
    assert set(rows) == set(DEVELOPMENT if player == PLAYER else FULL)
    for k, r in rows.items():
        s, check = r["panel"], r["check"]
        assert s["inputs"] == ref["inputs"] and s["suites"].keys() == ref["suites"].keys()
        assert all(s[f] == ref[f] for f in ("rom", "maxplus", "gcc", "retro68", "s3", "p1", "host"))
        assert all(t == dict(ref["suites"][name], ticks=t["ticks"]) for name, t in s["suites"].items())
        assert s["ticks"] == sum(v["ticks"] for v in s["suites"].values())
        assert r["saved"] == ref["ticks"]-s["ticks"] and r["advances"] == gates.wins(s, ref)
        assert s["build"]["player"] == player and s["build"]["arm"] == arm(k)
        assert all(s["build"][f] == ref["build"][f] for f in ("uci", "mac_flags", "flags"))
        assert check["source"] == digest(HERE/"compare.c")
        assert set(check["signatures"]) == set(guest_lasso.SYMBOLS)
        assert check["tests"] == development["reg"]["check"]["tests"]
        assert [(fen, d) for fen, d, n, f in check["tests"] if n > 0] == guest_lasso.CASES
        assert sum(t[2] for t in check["tests"]) == 5100
        if k != "F":
            assert r["regression"] == development["reg"]["regression"]
            assert list(r["regression"]) == decide.EXTRA
            assert sum(n & 0xffffff for n in r["regression"].values()) == 513
        if "abi" in r:
            abi = r["abi"]
            assert abi["wrapper"] == digest(HERE/"abi.S") and abi["signatures"] == check["signatures"]
            assert abi["tests"] == development["repair"]["abi"]["tests"]
            assert abi["extras"] == development["repair"]["abi"]["extras"]
            assert abi["pairs"] == sum(t[2] for t in abi["tests"])+sum(n & 0xffffff for n in abi["extras"].values())
        if k in TARGETS:
            assert "abi" in r and r["cascade"]["rows"] == [[1, 1, 0, 0]]*2
            assert r["abi"]["pairs"] == 10041
            assert r["cascade"]["fen"] == cascade.FEN
        if k in ("repair", "joint-compact"):
            assert r["cost"]["disk"] == s["build"]["disk"]
            assert min(r["cost"]["test_seconds"], r["cost"]["gate_seconds"]) > 0
    assert gates.wins(rows["repair"]["panel"], rows["alloc"]["panel"])
    assert gates.wins(rows["joint-compact"]["panel"], rows["repair"]["panel"])


def decisions(root, rows):
    info = load(root/"traffic.json")
    assert info["panel"] == base(PLAYER)[1] and info["source"] == digest(HERE/"count.c")
    assert info["price"] == traffic.price(info["stats"], info["panel"])
    original = info["linked"]["routines"]
    plan = load(root/"allocation.json")
    scan = load(root/"scan.json")
    assert scan["counts"] == scan_lasso.expected() and scan["source"] == digest(HERE/"scan.c")
    assert plan == dict(allocate.solve(info["price"]["all"]), cpu_ns=plan["cpu_ns"])
    assert plan["attempts"] == sum(v for k, v in plan["histogram"]) == 1632
    assert rows["cold-opt"]["cascade"]["rows"] == [[1, 1, 1, 0], [1, 1, 0, 0]]
    for name in ("M", "F"):
        witness = load(root/("witness-"+name+".json"))
        cases = witness["cases"]
        assert [x[:2] for x in cases] == [[f, c] for f in decide.FENS for c in (0, 1)]
        assert [(x[-2], x[-1]) for x in cases] == [(1, 1)]*4+[(1, 0)]*2+[(0, 1)]*2
        if name == "F":
            assert witness["signatures"] == rows["F"]["check"]["signatures"]
            assert witness["patch"] == rows["F"]["panel"]["build"]["patch"]
    early = load(root/"decision.json")
    assert early == dict(decide.choice(rows), hunks=early["hunks"], tables=tables.audit())
    safe = load(root/"safe.json")
    assert safe == dict(combine.fallback(rows, original), hunks=safe["hunks"])
    assert early["chosen"] == "cold-opt" and safe["chosen"] == "repair"
    l2 = combine.select(rows, original)
    assert l2 == load(root/"rollback.json") and l2["compact_choice"] == "compact"
    joint = load(root/"joint.json")
    trial = rows["joint-compact"]["panel"]
    assert gates.wins(trial, rows["alloc-shared"]["panel"])
    assert joint == dict(chosen="joint-compact", hunks=joint["hunks"], patch=trial["build"]["patch"],
                         parent=safe["patch"], increment=rows["repair"]["panel"]["ticks"]-trial["ticks"])
    return {d["chosen"]: d["hunks"] for d in (early, safe, joint)}


def full(player, key, report, row):
    ref, _ = base(player)
    jit, interp, mem = (report[k] for k in ("jit", "interp", "memory"))
    panel = row["panel"]
    assert report["reference"] == ref["jit"]["disk"] and report["baseline"] == ref["total"]
    assert all(jit[k] == v for k, v in panel["build"].items())
    assert jit["host"] == panel["host"] and jit["disk"] == interp["disk"] == mem["disk"]
    assert jit["bytes"] == report["installed"]["resource_bytes"] <= 157184 and jit["free"] >= 0
    assert report["diagnostic"]["resource_bytes"] <= 157184 and report["diagnostic"]["free"] >= 0
    assert max(report["startup"].values()) <= 2400 and set(report["startup"]) == {"jit", "interp"}
    assert mem["tt"] == jit["tt_bytes"] == interp["tt_bytes"] == 2097152
    assert 120*1024 < mem["free_heap"] and min(jit["remaining"].values()) > 0
    assert mem["guest_perft"] == ref["memory"]["guest_perft"]
    assert mem["accelerator_mask"] == ref["memory"]["accelerator_mask"]
    assert report["bank"] == dict(ref["bank"], disk=jit["disk"])
    assert jit["decoder"] == ref["jit"]["decoder"]
    assert all(report[k] == ref[k] for k in ("runtime", "screen", "guest_tables"))
    assert report["kernels"] == {**ref["kernels"], **row["check"]["signatures"]}
    for field in ("application", "rom", "maxplus", "host", "flags", "free"):
        assert jit[field] == interp[field]
    for mode, count in (("jit", 299), ("interp", 51)):
        suites = report[mode]["suites"]
        assert set(suites) == set(ref[mode]["suites"])
        assert sum(v["searches"] for v in suites.values()) == count
        for s, r in suites.items():
            assert r == dict(ref[mode]["suites"][s], ticks=r["ticks"])
    total = report["total"]
    assert total == {k: sum(jit["suites"][s][k] for s in lab.PANEL) for k in ("ticks", "nodes")}
    assert total["nodes"] == ref["total"]["nodes"]
    assert report["speed_pct"] == round(100*(ref["total"]["ticks"]/total["ticks"]-1), 5)
    assert report["passes"] and gates.beats_full(report, ref)
    assert ("excluded" in report) == (key == "cold-opt")
    print(player, key, total["ticks"], report["speed_pct"], report.get("excluded", "OK"), flush=True)


def regenerate(player, rows, root, hunks):
    # All arms differ from N1 only in m68k_hot.S. Regenerate even M,
    # which failed before timing, without executing any model text.
    with tempfile.TemporaryDirectory(dir=OUT) as tmp, patch.object(join, "OUT", root):
        src, _ = extract(player, PARENT, Path(tmp)/"input")
        hot = src/"mac/m68k_hot.S"
        old = hot.read_text()
        patches = {k: r["panel"]["build"]["patch"] for k, r in rows.items()}
        if player == PLAYER:
            requests(root, old, load(root/"traffic.json")["price"])
            patches["M"] = load(root/"witness-M.json")["patch"]
        reports = {}
        for k, sha in patches.items():
            hot.write_text(old)
            join.installer(k)(src)
            path = "heracles/mac/m68k_hot.S"
            raw = "".join(difflib.unified_diff(old.splitlines(True), hot.read_text().splitlines(True),
                                               "a/"+path, "b/"+path)).encode()
            assert hashlib.sha256(raw).hexdigest() == sha, k
            if k in hunks:
                assert decide.hunk_hash(raw) == hunks[k]
            if k not in FULL:
                continue
            report = reports[k] = load(root/(player+"-"+k+".json"))
            if k in ("repair", "joint-compact"):
                assert report["scanner"] == load(root/"scanner.json")
            assert inventory(src) == report["sources"]
            if k in TARGETS:
                h64 = (root/(PLAYER+"-"+k+".patch")).read_bytes()
                assert decide.hunk_hash(raw) == decide.hunk_hash(h64)
                restore(player, k, Path(tmp)/k, root)
            full(player, k, report, rows[k])
        assert gates.beats_full(reports["repair"], reports["alloc"])
        assert gates.beats_full(reports["joint-compact"], reports["repair"])
        print(player, "joint beats both controls:", gates.beats_full(reports["joint-compact"], reports["alloc-shared"]))


def replay(root):
    if root == RECORDS:
        assert digest(root/"hashes.json") == HASH
    assert hashes(root) == load(root/"hashes.json")
    assert load(root/"inputs.json") == {f: digest(HERE/f) for f in FILES}
    development = load(root/(PLAYER+"-panels.json"))
    baselines = load(root/"baselines.json")
    hunks = decisions(root, development)
    for player in (PLAYER, WIDE):
        rows = load(root/(player+"-panels.json"))
        panels(player, rows, development, baselines[player])
        regenerate(player, rows, root, hunks)
    summary(root)


def rebuild(root, player, key):
    report = load(root/(player+"-"+key+".json"))
    jit = report["jit"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, mac = restore(player, key, Path(tmp)/"input", root)
        d = Path(tmp)/(player+"-"+key)
        lab.disks.compile_disk(src, d, jit["flags"], mac)
        lab.verify_rebuild(d, {**jit, **report["installed"]})
        assert report["kernels"] == {s: checks.normalized(d, s) for s in report["kernels"]}
        if "scanner" in report:
            assert scan_lasso.identity(d) == report["scanner"]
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
                rebuild(RECORDS, player, key)
    elif not sys.argv[1:]:
        replay(RECORDS)
    else:
        raise SystemExit("usage: archive.py [freeze|rebuild]")
