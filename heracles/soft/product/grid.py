"""P13b. Price 14 new planes of 64 applications each, without a new unity compile."""
import gzip
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time

import bundle
sys.path.insert(0, str(bundle.HERE))
import capacity as c
from capacity import HERE, KEYS, MAKE, PAIRS, PLAYER, SEE, WORK, digest, lab, load, o, read, relink, seal_relink

GRID = WORK/"grid"


def predictions(root):
    assert digest(root/"lock.json") == bundle.FORECAST
    lock = load(root/"lock.json")
    assert c.protocol() == lock["protocol"]
    assert digest(root/"training.json") == lock["data"] and digest(root/"forecast.json") == lock["forecast"]
    train, pred = load(root/"training.json"), load(root/"forecast.json")
    assert c.forecast(train) == pred
    return train, pred


def assembly(tmp):
    src, flags = bundle.callers.extract(PLAYER, "77", tmp/"src")
    assert flags == o.FLAGS.split()[6:-1]
    hot = src/"mac/m68k_hot.S"
    initial = hot.read_bytes()
    inputs = {}
    for pair in PAIRS:
        hot.write_bytes(initial)
        bundle.install(src, MAKE[pair[0]], SEE[pair[1]])
        inputs[pair] = digest(hot)
        shutil.copyfile(hot, tmp/(pair+".S"))
    assert len(set(inputs.values())) == len(PAIRS)
    return inputs


def compile_hot():
    with tempfile.TemporaryDirectory(dir=WORK) as work:
        tmp = Path(work)
        inputs = assembly(tmp)
        folder = tmp/"heracles"
        (folder/"engine").mkdir(parents=True)
        (folder/"mac").mkdir()
        header = "engine/nnue_config.h"
        shutil.copyfile(tmp/"src/heracles"/header, folder/header)
        shutil.rmtree(tmp/"src")
        command = f"""set -eu
test "$(cat /proc/self/cgroup)" = {lab.disks.scope()}
cd /work
TIMEFORMAT='%3U %3S %3R'
for s in {' '.join(PAIRS)}
do
  cp "$s.S" heracles/mac/m68k_hot.S
  {{ time /Retro68-build/toolchain/bin/m68k-apple-macos-gcc {o.FLAGS.removesuffix(' -std=gnu99')} -o "$s.obj" -c /work/heracles/mac/m68k_hot.S; }} 2>"$s.time"
done
"""
        sp.run(["podman", "run", "--rm", "--network=none", "--pull=never", "--cgroupns=host",
                "--cgroups=disabled", "-v", f"{tmp}:/work:Z", "ghcr.io/autc04/retro68",
                "bash", "-c", command], check=True)
        target = tmp/"assembly"
        target.mkdir()
        common = read(seal_relink, "protocol")["common"]
        assert digest(tmp/"00.obj") == common[str(relink.COMMON[1])]
        rows = {}
        for pair in PAIRS:
            path = tmp/(pair+".obj")
            times = list(map(float, (tmp/(pair+".time")).read_text().split()))
            assert len(times) == 3 and sum(times[:2]) > 0
            rows[pair] = dict(source=inputs[pair], object=digest(path), times=times)
            path.rename(target/path.name)
        o.save(target/"build.json", rows)
        target.rename(GRID/"assembly")
        print("Assembly CPU", round(sum(sum(r["times"][:2]) for r in rows.values()), 3), flush=True)


def plane(pair, files, meta):
    asm = GRID/"assembly"/(pair+".obj")
    assert digest(asm) == meta["object"]
    with tempfile.TemporaryDirectory(dir=WORK) as work:
        tmp = Path(work)
        build = relink.prepare(tmp)
        common = read(seal_relink, "protocol")
        assert digest(tmp/"base.img") == common["sys6"]
        assert common["common"] == {str(f): digest(build/f) for f in relink.COMMON}
        shutil.copyfile(asm, build/relink.COMMON[1])
        for k in KEYS:
            dest = tmp/k
            (dest/"heracles/build").mkdir(parents=True)
            (dest/"unity.obj").write_bytes(files[k])
        relink.install(tmp, KEYS)
        rows = {}
        for k in KEYS:
            d = tmp/k
            row = relink.record(d)
            parts = c.parts(d)
            assert row["object"] == common["emitted"][k] and parts["total"] == row["resource_bytes"]
            rows[k+pair] = dict(record=row, parts=parts)
        o.save(tmp/"rows.json", rows)
        # Never retain the copied System 6 template or a shared build.
        (tmp/"base.img").unlink()
        shutil.rmtree(tmp/"heracles")
        tmp.rename(GRID/pair)


def protocol():
    return dict(locked=bundle.FORECAST, runner=digest(HERE/"grid.py"), pipeline=digest(o.HERE/"relink.py"),
                generator=digest(HERE/"bundle.py"))


def run():
    o.weave.init()
    GRID.mkdir(exist_ok=True)
    train, pred = predictions(WORK)
    assert c.training() == train
    o.fixed(WORK/"grid-lock.json", protocol())
    print("Grid", digest(WORK/"grid-lock.json"), flush=True)
    capsule = seal_relink.RECORDS/"template.gz"
    assert digest(capsule) == load(seal_relink.RECORDS/"hashes.json")[capsule.name]
    files, _ = relink.products(gzip.decompress(capsule.read_bytes()), KEYS)
    if not (GRID/"assembly").exists():
        compile_hot()
    compiled = load(GRID/"assembly/build.json")
    rows = {}
    start = time.monotonic()
    for pair in PAIRS[1:]:
        path = GRID/pair/"rows.json"
        if not path.exists():
            plane(pair, files, compiled[pair])
        current = load(path)
        assert set(current) == {k+pair for k in KEYS}
        rows.update(current)
        misses = {field: sum(r["parts"][field] != pred["cells"][key][
            "aligned" if field == "total" else field] for key, r in current.items()) for field in (
                "total", "code", "data", "reloc")}
        print(pair, "mismatches", misses, flush=True)
    assert len(rows) == 896
    cpu = round(sum(sum(r["record"]["times"][:2]) for r in rows.values()), 3)
    o.fixed(WORK/"cells.json", dict(rows=rows, cpu=cpu, builds=compiled, protocol=protocol()))
    print("Link/package CPU", cpu, "loop wall", round(time.monotonic()-start, 2), flush=True)


if __name__ == "__main__":
    assert not sys.argv[1:]
    run()
