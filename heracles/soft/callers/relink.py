"""P9d: realize P9c products in a fresh ELF and compare complete linked resources."""
from collections import Counter
import gzip
import json
from pathlib import Path
import shutil
import struct
import subprocess as sp
import sys
import tempfile
import time

import objects as o
import seal_objects as evidence
from objects import DIAGONAL, HERE, KEYS, LINKED, OUT, PLAYER, digest, fixed, folder, lab, load, save
from v34.package import HFS_DATES

ROOT = OUT/"relink"
CM = Path("heracles/build/cmake")
OBJS = Path("CMakeFiles/Heracles.dir")
ENGINE = o.OBJECT.relative_to(CM)
COMMON = [OBJS/"main_mac.c.obj", OBJS/"m68k_hot.S.obj", Path("heracles.r.rsrc.bin")]
SECTIONS = ["", ".text", ".rela.text", ".data", ".bss", ".rodata.str1.1", ".rodata",
            ".rela.rodata", ".comment", ".symtab", ".strtab", ".shstrtab"]


def encode(template, obj):
    """ELF32 big-endian RELA. Regenerate both tables, including section indices."""
    first, = struct.unpack_from(">I", template, 32)
    assert struct.unpack_from(">HHH", template, 46) == (40, len(SECTIONS), 11)
    headers = [list(struct.unpack_from(">10I", template, first+40*i)) for i in range(len(SECTIONS))]
    blobs = [template[h[4]:h[4]+h[5]] if h[1] != 8 else b"" for h in headers]
    names = [blobs[11][h[0]:].split(b"\0", 1)[0].decode() for h in headers]
    assert names == SECTIONS
    assert headers[2][6:10] == [9, 1, 4, 12] and headers[7][6:10] == [9, 6, 4, 12]
    assert headers[9][6] == 10 and headers[9][9] == 16
    assert obj["data"]["sections"][".bss"][2] == headers[4][5]
    text = bytes.fromhex(obj["text"])
    strings, table = bytearray(1), bytearray(16)
    index = {}
    def symbol(key, sec, value, size, info, visibility):
        assert key and key not in index
        index[key] = len(table)//16
        name = 0
        if info != 3:
            name = len(strings)
            strings.extend(key.encode()+b"\0")
        table.extend(struct.pack(">IIIBBH", name, value, size, info, visibility, sec))
    for i, h in enumerate(headers):
        if h[2] & 2:
            symbol(names[i], i, 0, 0, 3, 0)
    records = {s: [".text", *v] for s, v in obj["functions"].items()}
    records.update(obj["data"]["symbols"])
    for binding in (0, 1):
        if binding:
            headers[9][7] = len(table)//16
        for s, (section, value, size, info, other) in sorted(records.items()):
            assert info >> 4 in (0, 1)
            if info >> 4 == binding:
                symbol(s, names.index(section), value, size, info, other)
    def rela(items):
        return b"".join(struct.pack(">IIi", pos, index[name] << 8 | 1, add)
                        for pos, name, add in items)
    blobs[1], blobs[2] = text, rela(obj["relocs"])
    assert all(sec == ".rodata" for sec, *_ in obj["data"]["relocs"])
    blobs[7] = rela(row[1:] for row in obj["data"]["relocs"])
    blobs[9], blobs[10] = table, strings
    result = bytearray(template[:52])
    for h, b in zip(headers[1:], blobs[1:], strict=True):
        result.extend(bytes(-len(result) % h[8]))
        h[4] = len(result)
        if h[1] != 8:
            h[5] = len(b)
            result.extend(b)
    result.extend(bytes(-len(result) % 4))
    struct.pack_into(">I", result, 32, len(result))
    for h in headers:
        result.extend(struct.pack(">10I", *h))
    return bytes(result)


def products(template, keys):
    root = evidence.RECORDS
    assert digest(root/"hashes.json") == evidence.HASH and evidence.hashes(root) == load(root/"hashes.json")
    assert o.sha(template) == load(root/"protocol.json")["objects"]["00"]
    assert digest(HERE/"objects.py") == load(root/"protocol.json")["files"]["objects.py"]
    start = time.process_time_ns()
    donors = json.loads(gzip.decompress((root/"donors.json.gz").read_bytes()))
    parts = {k: o.partition(v) for k, v in donors.items()}
    imports = {s: v for donor in donors.values() for s, v in donor["data"]["symbols"].items() if not v[0]}
    ready = time.process_time_ns()
    joined = {k: o.join(parts, donors["00"]["data"], imports, k, True) for k in keys}
    built = time.process_time_ns()
    files = {k: encode(template, v) for k, v in joined.items()}
    done = time.process_time_ns()
    forecast = load(root/"forecast.json")["rebased"]
    for k, raw in files.items():
        assert o.decode(raw) == joined[k] and o.describe(joined[k]) == forecast[k]
    return files, dict(setup=ready-start, join=built-ready, encode=done-built,
                       validate=time.process_time_ns()-done)


def prepare(tmp):
    """Provide the two unchanged objects, resources and an isolated System 6 image."""
    source = folder(PLAYER, "00")/CM
    build = tmp/CM
    (build/ENGINE).parent.mkdir(parents=True)
    for path in COMMON:
        shutil.copyfile(source/path, build/path)
    shutil.copyfile(lab.disks.macbuild.SYS6, tmp/"base.img")
    return build


def install(tmp, keys):
    assert all(k in KEYS for k in keys)
    # Use the original object order and resource command. No Makefile,
    # engine sources, assembler source or pre-existing linked files mounted.
    command = f"""set -euo pipefail
test "$(cat /proc/self/cgroup)" = {lab.disks.scope()}
cd /work/{CM}
tool=/Retro68-build/toolchain
inc=$tool/m68k-apple-macos/RIncludes
TIMEFORMAT='%3U %3S %3R'
for k in {' '.join(keys)}
do
  dest=/work/$k
  cp "$dest/unity.obj" {ENGINE}
  {{ time {{
    "$tool/bin/m68k-apple-macos-gcc" {COMMON[0]} {ENGINE} {COMMON[1]} -o Heracles.code.bin
    "$tool/bin/Rez" "$inc/Retro68APPL.r" -I"$inc" --copy Heracles.code.bin -o Heracles.bin -t APPL -c HRCL --cc Heracles.dsk --cc Heracles.APPL --cc %Heracles.ad /work/{CM}/{COMMON[2]}
    cp /work/base.img "$dest/mac.dsk"
    hmount "$dest/mac.dsk"
    hcd 'System Folder'
    hcopy -m Heracles.bin :Heracles
    humount
  }} >"$dest/log" 2>&1; }} 2>"$dest/time"
  mv Heracles.bin "$dest/heracles/build/Heracles.bin"
  rm Heracles.code.bin Heracles.code.bin.gdb Heracles.dsk Heracles.APPL Heracles.ad %Heracles.ad
done
"""
    try:
        sp.run(["podman", "run", "--rm", "--network=none", "--pull=never", "--cgroupns=host",
                "--cgroups=disabled", "-v", f"{tmp}:/work:Z", "ghcr.io/autc04/retro68",
                "bash", "-c", command], check=True)
    except sp.CalledProcessError:
        for key in keys:
            if (tmp/key/"log").exists() and not (tmp/key/"heracles/build/Heracles.bin").exists():
                print((tmp/key/"log").read_text()[-1200:])
        raise


def normalized(disk):
    buf = bytearray(disk)
    for offset in HFS_DATES:
        buf[offset:offset+4] = bytes(4)
    return o.sha(buf)


def record(d):
    disk = d/"mac.dsk"
    raw = bytearray(disk.read_bytes())
    assert len(raw) == 819200 and raw[:2] == b"LK"
    raw[0x5a:0x6a] = b"\x08Heracles"+b" "*7
    disk.write_bytes(raw)
    times = list(map(float, (d/"time").read_text().split()))
    assert len(times) == 3 and sum(times[:2]) > 0
    return dict(application=lab.bench.application(d), **lab.installed(d), disk=o.sha(raw),
                normalized=normalized(raw), object=digest(d/"unity.obj"), times=times)


def package(keys, files, directory, check):
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        tmp = Path(temp)
        prepare(tmp)
        start = time.process_time_ns()
        for k in keys:
            d = tmp/k
            (d/"heracles/build").mkdir(parents=True)
            target = d/"unity.obj"
            target.write_bytes(files[k])
            if check:
                evidence.actual(target, o.decode(files[k]))
        audit_ns = time.process_time_ns()-start
        install(tmp, keys)
        rows = {k: record(tmp/k) for k in keys}
        directory.mkdir()
        for k in keys:
            (tmp/k).rename(directory/k)
        print(directory.name, "CPU s", round(sum(sum(r["times"][:2]) for r in rows.values()), 3),
              "I/O and audit ns", audit_ns, flush=True)
        return dict(rows=rows, audit_ns=audit_ns)


def limits(sizes, prediction):
    pred = {k: prediction[k]["bytes"] for k in sizes}
    errors = {k: v-pred[k] for k, v in sizes.items()}
    both = [*pred.values(), *sizes.values()]
    lo, hi = min(both), max(both)
    counts = Counter()
    changes = {}
    prior = ()
    for cap in range(lo, hi+1):
        def order(table):
            return sorted((k for k in sizes if table[k] <= cap),
                          key=lambda k: (prediction[k]["clocks"], table[k], k))
        a, b = order(pred), order(sizes)
        counts["false_fit"] += len(set(a)-set(b))
        counts["false_reject"] += len(set(b)-set(a))
        pair = [a[0] if a else None, b[0] if b else None]
        if pair != prior:
            changes[str(cap)] = pair
            prior = pair
        if pair[0] == pair[1]:
            counts["same"] += 1
        elif not a:
            counts["missed"] += 1
        elif a[0] not in b:
            counts["infeasible"] += 1
        else:
            counts["different"] += 1
    return dict(errors=errors, lo=lo, hi=hi, counts=dict(counts), changes=changes)


def compare(keys, joined, reference):
    mismatches = {}
    for k in keys:
        a, b = joined["rows"][k], reference["rows"][k]
        bad = [f for f in ("application", "resource_bytes", "normalized") if a[f] != b[f]]
        if k in LINKED:
            d = folder(PLAYER, k)
            old = load(d/"built.json")["build"]
            raw = (d/"mac.dsk").read_bytes()
            assert o.sha(raw) == old["disk"] and old["application"] == lab.bench.application(d)
            for label, actual in (("joined", a), ("reference", b)):
                if old["application"] != actual["application"] or normalized(raw) != actual["normalized"]:
                    bad.append(label+"-old")
        if bad:
            mismatches[k] = bad
    print("Mismatches", mismatches, flush=True)
    return mismatches


def main(dry):
    o.weave.init()
    ROOT.mkdir(exist_ok=True)
    keys = DIAGONAL if dry else KEYS
    template = o.existing("00").read_bytes()
    files, ns = products(template, keys)
    print("Synthesis ns", ns, flush=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as work:
        run = Path(work)
        if not dry:
            lock = dict(files={f: digest(HERE/f) for f in ("relink.py", "relink.md")},
                        common={str(f): digest(folder(PLAYER, "00")/CM/f) for f in COMMON},
                        sys6=digest(lab.disks.macbuild.SYS6), objects=evidence.HASH,
                        prediction=digest(OUT/"prediction.json"), emitted={k: o.sha(v) for k, v in files.items()})
            fixed(ROOT/"protocol.json", lock)
            print("Protocol", digest(ROOT/"protocol.json"), flush=True)
            assert not (ROOT/"result").exists()
        joined = package(keys, files, run/"joined", True)
        real = {}
        inputs = load(evidence.RECORDS/"report.json")["inputs"]
        for k in keys:
            f = o.existing(k) if k in LINKED else o.WORK/(k+".obj")
            assert digest(f) == inputs[k]
            real[k] = f.read_bytes()
        reference = package(keys, real, run/"reference", False)
        bad = compare(keys, joined, reference)
        if dry:
            assert not bad
            return
        sizes = {k: r["resource_bytes"] for k, r in reference["rows"].items()}
        caps = limits(sizes, load(OUT/"prediction.json")["predicted"])
        print("Byte errors", min(caps["errors"].values()), max(caps["errors"].values()),
              "caps", caps["lo"], caps["hi"], caps["counts"], caps["changes"], flush=True)
        save(run/"report.json", dict(ns=ns, joined=joined, reference=reference, mismatches=bad, caps=caps))
        (run/"template.gz").write_bytes(gzip.compress(template, mtime=0))
        run.rename(ROOT/"result")


if __name__ == "__main__":
    assert sys.argv[1:] in ([], ["dry"])
    main(bool(sys.argv[1:]))
