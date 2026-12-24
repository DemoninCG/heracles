"""N1: private S3 players. Never transform the working tree or a shared disk."""
from contextlib import closing
import difflib
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from restore_next import ARCHIVE, HERE, reference, rematched, sources
import disks
from disks import PANEL, bench, hash_rows, installed
from player import LAB, PLAYER, WIDE, control, digest, edit, load, save
from v34.package import verify_rebuild

# The historical build helpers prepend their own experiment directories,
# several of which also contain a census.py or a sweep.py.
sys.path.insert(0, str(HERE))
OUT = LAB/"build/soft/next"
TICK = 123728


def init():
    disks.inputs()
    OUT.mkdir(exist_ok=True)
    bench.OUT = OUT


def directory(name, arm):
    return OUT/(name+"-"+arm)


def binary(folder, symbol):
    elf = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    sec, = [s.split() for s in sp.check_output(["objdump", "-h", elf], text=True).splitlines()
            if " .code00002 " in s]
    addr, size, _, _ = next(f for line in sp.check_output(["nm", "-Sn", elf], text=True).splitlines()
                            if len(f := line.split()) == 4 and f[-1] == symbol)
    start = int(addr, 16)+int(sec[5], 16)-int(sec[3], 16)
    return int(addr, 16), elf.read_bytes()[start:start+int(size, 16)]


def build(name, arm, transform=None, diagnostic=False):
    folder = directory(name, arm+("-mem" if diagnostic else ""))
    ref = rematched(name) if arm.startswith("p1-") else reference(name)
    jit = ref["jit"]
    extra = ["-DMEMDIAG"] if diagnostic else []
    flags = jit["flags"] + extra
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)/"source"
        src, mac = sources(name, arm, root)
        initial = {p: p.read_bytes() for p in src.rglob("*") if p.is_file()}
        if transform:
            transform(src)
        current = {str(p.relative_to(root)): digest(p) for p in initial}
        delta = []
        for p, before in sorted(initial.items()):
            if before != p.read_bytes():
                path = str(p.relative_to(root))
                delta.extend(difflib.unified_diff(before.decode().splitlines(True),
                             p.read_text().splitlines(True), "a/"+path, "b/"+path))
        if not folder.exists():
            disks.compile_disk(src, folder, flags, mac+extra)
        man = bench.manifest(folder)
        assert man["source"] == current and man["flags"] == flags
        assert man["disk"] == digest(folder/"mac.dsk") and man["uci"] == digest(folder/"uci")
        assert all(digest(folder/p) == v for p, v in current.items())
        assert "verified before compilation: 0::/" in (folder/"build.log").read_text()
        (folder/"changes.patch").write_text("".join(delta))
    if arm in ("control", "p1-control"):
        assert not delta and man["free"] == jit["free"]
        verify_rebuild(folder, {**jit, **ref["installed"]})
    return dict(player=name, arm=arm, flags=flags, mac_flags=mac+extra,
                application=bench.application(folder), disk=man["disk"], free=man["free"],
                bytes=installed(folder)["resource_bytes"], patch=digest(folder/"changes.patch"),
                uci=man["uci"])


def panel():
    for key, n, lines, _ in bench.guest.check.suites():
        if key in PANEL:
            yield key, n, disks.subset(lines, PANEL[key])


def screen(name, arm, transform=None):
    data = build(name, arm, transform)
    folder = directory(name, arm)
    path = folder/"screen.json"
    matched = arm.startswith("p1-")
    ref = (rematched(name) if matched else reference(name))["jit"]
    if path.exists():
        r = load(path)
        assert data == r["build"] and digest(folder/"probe") == r["host"]
        assert r["inputs"] == {key: [n, hash_rows(lines)] for key, n, lines in panel()}
        return r
    probe = bench.probe(folder, ref["flags"])
    base = None if arm == "control" else load(directory(name, "control")/"screen.json")
    if arm in ("control", "p1-control"):
        assert digest(probe) == ref["host"]
    r = dict(build=data, inputs={}, suites={}, host=digest(probe),
             maxplus=ref["maxplus"], rom=ref["rom"], s3=reference(name)["jit"]["disk"],
             gcc=sp.check_output(["gcc", "-dumpfullversion"], text=True).strip(),
             retro68=sp.check_output(["podman", "image", "inspect", "--format", "{{.Digest}}",
                                      "ghcr.io/autc04/retro68"], text=True).strip())
    if matched:
        r["p1"] = ref["disk"]
    with closing(bench.guest.HeraclesMacWorker(str(folder/"mac.dsk"))) as w:
        assert w.tt_bytes == 2097152
        for key, n, lines in panel():
            rows = bench.trace(probe, n, lines)
            r["inputs"][key] = [n, hash_rows(lines)]
            if base:
                assert r["inputs"][key] == base["inputs"][key]
                assert hash_rows(rows) == base["suites"][key]["trace"]
            bench.guest.REF[key] = rows
            ticks = bench.guest.drive(w, key, n, lines)
            r["suites"][key] = dict(trace=hash_rows(rows), ticks=ticks,
                                    nodes=sum(int(row.split()[-1]) for row in rows))
    r["ticks"] = sum(s["ticks"] for s in r["suites"].values())
    if name == PLAYER and arm == "control":
        assert r["suites"] == load(ARCHIVE/"quiet.json")["arms"]["quiet-joint"]["suites"]
    print(name, arm, r["ticks"], [s["ticks"] for s in r["suites"].values()], data["free"], flush=True)
    save(path, r)
    return r


if __name__ == "__main__":
    init()
    for name in (PLAYER, WIDE):
        screen(name, "control")
