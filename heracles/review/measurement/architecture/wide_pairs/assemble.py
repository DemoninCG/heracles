"""P1 isolated builds. Use S3's five HFS dates so even the disk IDs are reproducible."""
import hashlib
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from layout import ARMS, DATA, HEADER, HERE, LAB, OUT, PINS, digest, load, materialize, reference
import disks
from disks import bench, installed
from player import save
from v34.package import HFS_DATES, verify_rebuild


def candidates(name):
    pred = load(DATA/(name+"-predict.json"))
    fit = DATA/(name+"-fit.json")
    assert digest(fit) == pred["fit"] and load(fit)["plan"] == digest(HERE/"plan.md")
    assert load(fit)["disk"] == PINS[name]
    return [arm for arm in ARMS if pred["estimates"][arm]["build"]]


def linked(folder, width):
    """Compare linked .text and the actual installed bytes, including relocated updates."""
    elf = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    sec, = [s.split() for s in sp.check_output(["objdump", "-h", elf], text=True).splitlines()
            if " .code00002 " in s]
    size, base, _, start = [int(x, 16) for x in sec[2:6]]
    code = elf.read_bytes()[start:start+size]
    ranges = {f[-1]: (int(f[0], 16)-base, int(f[1], 16))
              for line in sp.check_output(["nm", "-Sn", elf], text=True).splitlines()
              if len(f := line.split()) == 4 and f[-1].startswith("nnue_") and f[-1].endswith("_m68k")}
    assert len(ranges) == 5
    offset, length = ranges["nnue_eval_m68k"]
    routine = code[offset:offset+length]
    audit = LAB/"discovery/pilot/joint/J-audit.json"
    assert digest(audit) == "22a415f6a58e56d247bd96cb2be96ca6a72db3d3b9f06c01ba5fc469a3219db9"
    body = bytes.fromhex(load(audit)["body"]["programs"]["2:84"])
    copies = 32 if width == 64 else 4
    assert len(body) == 70 and routine.count(body) == copies and body*copies in routine
    image = (folder/"mac.dsk").read_bytes()
    assert image.count(routine) == 1 and image.count(body) == copies
    origin = image.index(routine)-offset
    symbols = {}
    for key, (pc, n) in ranges.items():
        loc = origin+pc
        assert 660992 <= loc < loc+n <= len(image)
        symbols[key] = dict(pc=base+pc, disk_offset=loc, bytes=n,
                            sha256=hashlib.sha256(image[loc:loc+n]).hexdigest())
    return dict(code=hashlib.sha256(code).hexdigest(), symbols=symbols, pair_body=body.hex(), copies=copies)


def compile_raw(name, arm, destination, diagnostic=False):
    ref = reference(name)
    extra = ["-DMEMDIAG"] if diagnostic else []
    flags = ref["jit"]["flags"]+extra
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        src, mac = materialize(name, arm, root)
        if not destination.exists():
            disks.compile_disk(src, destination, flags, mac+extra)
        man = bench.manifest(destination)
        assert man["source"] == {str(p.relative_to(root)): digest(p) for p in src.rglob("*") if p.is_file()}
    assert "verified before compilation: 0::/" in (destination/"build.log").read_text()
    assert man["disk"] == digest(destination/"mac.dsk") and man["flags"] == flags
    return man


def build(name, arm, diagnostic):
    tag = name+"-"+arm+("-mem" if diagnostic else "")
    folder, raw = OUT/tag, OUT/"raw"/tag
    ref = reference(name)
    man = compile_raw(name, arm, raw, diagnostic)
    size = installed(raw)["resource_bytes"]
    fork = bench.application(raw)
    image = bytearray((raw/"mac.dsk").read_bytes())
    dates = ref["installed"]["hfs_dates"]
    for pos, stamp in zip(HFS_DATES, dates, strict=True):
        image[pos:pos+4] = bytes.fromhex(stamp)
    man["disk"] = hashlib.sha256(image).hexdigest()
    if not folder.exists():
        folder.mkdir()
        for path in ("uci", "heracles"):
            (folder/path).symlink_to(Path("../raw")/tag/path)
        (folder/"mac.dsk").write_bytes(image)
        save(folder/"manifest.json", man)
    assert digest(folder/"mac.dsk") == man["disk"] and bench.manifest(folder) == man
    if diagnostic:
        assert man["source"] == bench.manifest(OUT/(name+"-"+arm))["source"]
        return
    assert man["free"] >= ref["jit"]["free"] and size == ref["installed"]["resource_bytes"]
    if arm == "identity":
        assert man["disk"] == PINS[name] and fork == ref["jit"]["application"] and man["uci"] == ref["jit"]["uci"]
    else:
        original = bench.manifest(OUT/(name+"-identity"))
        assert [p for p, sha in man["source"].items() if sha != original["source"][p]] == [HEADER]
    print(tag, man["disk"], size, "resource bytes", flush=True)


def rebuild():
    """Rebuild each selected player from the archive in a fresh, private tree."""
    for name, choice in load(DATA/"decision.json").items():
        arm = choice["arm"]
        path = DATA/(name+"-"+arm+".json")
        assert digest(path) == choice["report"]
        report = load(path)
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            fresh = Path(tmp)/name
            man = compile_raw(name, arm, fresh)
            assert man["source"] == report["sources"] and man["source"][HEADER] == choice["header"]
            verify_rebuild(fresh, {**report["jit"], **report["installed"]})
            target = OUT/(name+".dsk")
            if not target.exists():
                (fresh/"tournament.dsk").rename(target)
            assert digest(target) == choice["disk"]
            print(name, arm, target, choice["disk"], flush=True)


if __name__ == "__main__":
    disks.inputs()
    (OUT/"raw").mkdir(parents=True, exist_ok=True)
    disks.OUT = OUT
    if sys.argv[1:] == ["rebuild"]:
        rebuild()
    elif not sys.argv[1:]:
        for name in PINS:
            for arm in candidates(name):
                for diagnostic in (False, True):
                    build(name, arm, diagnostic)
    else:
        raise SystemExit("usage: assemble.py [rebuild]")
