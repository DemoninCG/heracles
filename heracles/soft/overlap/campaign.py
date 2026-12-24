"""P16: generate shared expression edits, infer function scopes and price their projections."""
from contextlib import closing
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"groups"))
import discover as d
from discover import (INITIAL, KEYS, KNOBS, PLAYER, digest, grid, lab, load, o, p, read, seal_relink)
import restore_product as base
from grid import bundle, c, relink

OUT = d.OUT.parent/"overlap"
PARENT = bundle.OUT/(PLAYER+"-"+bundle.ARM)
PREFIX = o.weave.lower.WRAP
SEARCH = "heracles/engine/search.c"


def options(text):
    """One policy per final operand, regardless of which function issued the call."""
    pattern = re.compile(r"\b"+PREFIX+r"(\w+)\(([^()]+)\)")
    groups = {}
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("static __inline__"):
            continue
        for call in pattern.finditer(line):
            operand = call[2].split(",")[-1].strip()
            assert re.fullmatch(r"&?\w+(?:\[\w+\])?", operand)
            kind = "[]" if "[" in operand else operand
            groups.setdefault(call[1]+":"+kind, []).append(n)
    assert len(groups) == len(KNOBS)
    rows = {k: groups[k] for k in sorted(groups)}
    sites = [j for v in rows.values() for j in v]
    assert len(sites) == len(set(sites)) and text.count(PREFIX) == len(sites)+6
    return rows


def variant(text, groups, k):
    lines = text.splitlines(True)
    for bit, (name, edits) in zip(KNOBS, groups.items(), strict=True):
        if not int(k, 8) & bit:
            continue
        for n in edits:
            assert lines[n-1].count(PREFIX+name.split(":")[0]+"(") == 1
            lines[n-1] = lines[n-1].replace(PREFIX, "")
    return "".join(lines)


def protocol():
    old = read(base, PLAYER+"-checked")
    panel = old["panel"]
    ref = p.baseline("77")
    checks = ("inputs", "host", "maxplus", "rom")
    assert all(panel[f] == ref[f] for f in checks)
    assert {s: dict(v, ticks=ref["suites"][s]["ticks"]) for s, v in panel["suites"].items()} == ref["suites"]
    common = {str(f): digest(PARENT/relink.CM/f) for f in relink.COMMON}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, flags = base.extract(PLAYER, Path(tmp)/"base")
        assert flags == o.FLAGS.split()[6:-1]
        text = (src/"engine/search.c").read_text()
        groups = options(text)
        sources = {k: o.sha(variant(text, groups, k).encode()) for k in KEYS}
        assert len(set(sources.values())) == len(KEYS) and sources["00"] == old["sources"][SEARCH]
    return dict(parent=base.HASH, compiler=o.FLAGS, common=common,
                sys6=read(seal_relink, "protocol")["sys6"], inputs={f: panel[f] for f in checks},
                groups=groups, sources=sources, files={f.name: digest(f) for f in (
                    HERE/"plan.md", HERE/"campaign.py", d.HERE/"discover.py", d.HERE/"compare.py",
                    p.HERE/"portfolio.py", o.HERE/"objects.py", o.HERE/"relink.py")})


def infer(objects):
    data = d.learn({k: d.images(objects[k]) for k in INITIAL})
    result = {}
    for feature, table in data["features"].items():
        scopes = {}
        for bit in KNOBS:
            for name in table["changes"][KEYS[bit]]:
                scopes[name] = scopes.get(name, 0) | bit
        masks = set(scopes.values())
        maximal = sorted(a for a in masks if not any(a != b and a & b == a for b in masks))
        result[feature] = dict(owners=scopes, maximal=maximal, training=d.design(maximal),
                               connected=table["groups"], connected_runs=len(table["training"]))
    return result


def compile_set(keys, lock, dest):
    assert keys and all(k in KEYS for k in keys) and not dest.exists()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tmp = Path(tmp)
        src, flags = base.extract(PLAYER, tmp/"src")
        src.rename(tmp/"heracles")
        folder = tmp/"heracles/engine"
        path = folder/"search.c"
        original = path.read_text()
        expected = read(bundle.callers, PLAYER+"-77-source")["expanded"]
        for k in keys:
            path.write_text(variant(original, lock["groups"], k))
            assert digest(path) == lock["sources"][k]
            actual = [o.sha(sp.check_output(["gcc", "-E", "-P", "-std=gnu11", "-DRELEASE_PROBE",
                                            *flags, *extra, "search.c"], cwd=folder))
                      for extra in ([], ["-DP6_NATIVE"])]
            assert actual == expected
            shutil.copyfile(path, tmp/(k+".c"))
        command = f"""set -eu
test "$(cat /proc/self/cgroup)" = {lab.disks.scope()}
cd /work
TIMEFORMAT='%3U %3S %3R'
for k in {' '.join(keys)}
do
  cp "$k.c" heracles/engine/search.c
  {{ time /Retro68-build/toolchain/bin/m68k-apple-macos-gcc {o.FLAGS} -o "$k.obj" -c /work/heracles/engine/engine_unity.c; }} 2>"$k.time"
done
"""
        try:
            sp.run(["podman", "run", "--rm", "--network=none", "--pull=never", "--cgroupns=host",
                    "--cgroups=disabled", "-v", f"{tmp}:/work:Z", "ghcr.io/autc04/retro68",
                    "bash", "-c", command], check=True)
        except sp.CalledProcessError:
            for k in keys:
                if (tmp/(k+".time")).exists() and not (tmp/(k+".obj")).exists():
                    print((tmp/(k+".time")).read_text()[-1200:])
            raise
        target = tmp/"results"
        target.mkdir()
        rows = {}
        for k in keys:
            obj = tmp/(k+".obj")
            times = list(map(float, (tmp/(k+".time")).read_text().split()[-3:]))
            assert times[0] > 0
            if k == "00":
                assert obj.read_bytes() == (PARENT/o.OBJECT).read_bytes()
            rows[k] = dict(source=lock["sources"][k], object=digest(obj), times=times)
            obj.rename(target/obj.name)
        o.save(target/"builds.json", rows)
        target.rename(dest)


def compile_batch(keys, lock, label):
    root = OUT/label
    if not root.exists():
        compile_set(keys, lock, root)
    rows = load(root/"builds.json")
    assert list(rows) == keys
    files = {}
    for k in keys:
        raw = (root/(k+".obj")).read_bytes()
        assert o.sha(raw) == rows[k]["object"] and rows[k]["source"] == lock["sources"][k]
        files[k] = raw
    print(label, len(files), "compiler CPU", round(sum(sum(v["times"][:2]) for v in rows.values()), 3), flush=True)
    return files


def link(files, lock, dest):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tmp = Path(tmp)
        build = tmp/relink.CM
        (build/relink.ENGINE).parent.mkdir(parents=True)
        for f in relink.COMMON:
            shutil.copyfile(PARENT/relink.CM/f, build/f)
            assert digest(build/f) == lock["common"][str(f)]
        shutil.copyfile(lab.disks.macbuild.SYS6, tmp/"base.img")
        assert digest(tmp/"base.img") == lock["sys6"]
        for k, raw in files.items():
            (tmp/k/"heracles/build").mkdir(parents=True)
            (tmp/k/"unity.obj").write_bytes(raw)
        relink.install(tmp, list(files))
        rows = {}
        target = tmp/"linked"
        target.mkdir()
        for k, raw in files.items():
            r = relink.record(tmp/k)
            assert r["object"] == o.sha(raw) and r["resource_bytes"] <= 157184
            rows[k] = dict(record=r, parts=c.parts(tmp/k))
            (tmp/k).rename(target/k)
        o.save(target/"images.json", rows)
        target.rename(dest)


def screen(k, path, v, plan, tasks):
    disk = path/"mac.dsk"
    record = v["record"]
    raw = seal_relink.check_disk(path, record)
    if k == "00":
        parent = read(base, PLAYER+"-checked")["panel"]
        assert record["application"] == parent["build"]["application"]
        assert record["resource_bytes"] == parent["build"]["bytes"]
        truth = (PARENT/"mac.dsk").read_bytes()
        assert o.sha(truth) == parent["build"]["disk"]
        seal_relink.match(raw, truth)
        return dict(protocol=plan, key=k, disk=record["disk"], reused=parent["build"]["disk"],
                    prices={s: t["ticks"] for s, t in parent["suites"].items()})
    target = path/"panel.json"
    if not target.exists():
        start = time.monotonic()
        prices = {}
        with closing(lab.bench.guest.HeraclesMacWorker(str(disk), core="jit")) as w:
            assert w.tt_bytes == 2097152
            for s, (limit, lines, rows) in tasks.items():
                lab.bench.guest.REF[s] = rows
                prices[s] = lab.bench.guest.drive(w, s, limit, lines)
        assert digest(disk) == record["disk"]
        o.save(target, dict(protocol=plan, key=k, disk=record["disk"], tt=w.tt_bytes, prices=prices,
                            wall=time.monotonic()-start))
    row = load(target)
    assert row["protocol"] == plan and row["disk"] == record["disk"] and row["key"] == k
    return row


def trial(files, lock, label):
    root = OUT/label
    if not root.exists():
        link(files, lock, root)
    rows = load(root/"images.json")
    assert list(rows) == list(files)
    tasks = p.references()
    plan = digest(OUT/"design.json")
    for k, v in rows.items():
        assert v["record"]["object"] == o.sha(files[k])
        assert c.parts(root/k) == v["parts"]
        v["panel"] = screen(k, root/k, v, plan, tasks)
        print(k, v["parts"]["total"], sum(v["panel"]["prices"].values()), flush=True)
    o.fixed(root/"observations.json", rows)
    return rows


def train():
    lock = o.fixed(OUT/"protocol.json", protocol())
    print("Protocol", digest(OUT/"protocol.json"), lock["groups"], flush=True)
    files = compile_batch(INITIAL, lock, "single")
    design = infer({k: o.decode(v) for k, v in files.items()})
    o.fixed(OUT/"design.json", dict(protocol=digest(OUT/"protocol.json"), **design))
    print("Design", digest(OUT/"design.json"), design, flush=True)
    keys = design["normalized"]["training"]
    more = [k for k in keys if k not in files]
    assert set(INITIAL) <= set(keys) and more and len(keys) < len(KEYS)
    files.update(compile_batch(more, lock, "projections"))
    trial(files, lock, "learn")


if __name__ == "__main__":
    assert not sys.argv[1:]
    o.weave.init()
    OUT.mkdir(exist_ok=True)
    train()
