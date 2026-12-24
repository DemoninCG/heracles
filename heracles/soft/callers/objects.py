"""P9c: word-preserving joins in the unlinked Retro68 unity object."""
from bisect import bisect_right
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess as sp
import sys
import tempfile
import time

import weave
from weave import DIAGONAL, HERE, OUT, PLAYER, digest, fixed, folder, guarded, lab, load, save, trio

WORK = OUT/"objects"
OBJECT = Path("heracles/build/cmake/CMakeFiles/Heracles.dir/work/heracles/engine/engine_unity.c.obj")
KEYS = [f"{i}{j}" for i in range(8) for j in range(8)]
LINKED = [*DIAGONAL, "73", "15", "25", "52"]
FLAGS = "-m68000 -O3 -fomit-frame-pointer -fno-ipa-cp-clone -Wall -Wextra -DHERACLES_V33 -DC3=3 -DQ_MARGIN=32 -std=gnu99"
PROTOCOL = "c925d4edca5ddf59561c2560a2556d60274380745a7f2968ae88261f9bdafb59"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def fingerprint(v):
    return sha(json.dumps(v, sort_keys=True, separators=(",", ":")).encode())


def decode(raw):
    """ELF32 BE RELA. Retain bytes and symbolic references, not ELF numbering."""
    assert raw[:7] == b"\x7fELF\x01\x02\x01" and raw[16:20] == b"\0\1\0\4"
    first, = struct.unpack_from(">I", raw, 32)
    size, count, strings = struct.unpack_from(">HHH", raw, 46)
    assert size == 40
    headers = [struct.unpack_from(">10I", raw, first+i*size) for i in range(count)]
    def payload(i):
        off, n = headers[i][4:6]
        return raw[off:off+n]
    def string(pool, start):
        return pool[start:pool.index(b"\0", start)].decode()
    names = [string(payload(strings), h[0]) for h in headers]
    assert len(set(names)) == count
    text = names.index(".text")
    tables = {}
    for i, h in enumerate(headers):
        if h[2] & 2 and i != text:
            tables[names[i]] = [h[1], h[2], h[5], h[8], sha(payload(i)) if h[1] != 8 else None]
    tab = names.index(".symtab")
    strings = payload(headers[tab][6])
    symbols, functions, objects = [], {}, {}
    for name, start, n, info, other, sec in struct.iter_unpack(">IIIBBH", payload(tab)):
        symbol = string(strings, name) or names[sec]
        symbols.append(symbol)
        if sec == text and n:
            assert info & 15 == 2 and symbol not in functions
            functions[symbol] = [start, n, info, other]
        elif sec < count and sec != text and (info >> 4 or n):
            objects[symbol] = [names[sec], start, n, info, other]
    reloc, data = [], []
    for i, h in enumerate(headers):
        if h[1] != 4:
            continue
        assert h[6] == tab and h[9] == 12
        for place, info, add in struct.iter_unpack(">IIi", payload(i)):
            assert info & 255 == 1
            target = symbols[info >> 8]
            assert target and not target.startswith(".P")
            if h[7] == text:
                reloc.append([place, target, add])
            else:
                assert target != ".text"
                data.append([names[h[7]], place, target, add])
    reloc.sort()
    assert all(a[0]+4 <= b[0] for a, b in zip(reloc, reloc[1:]))
    assert headers[text][1:4] == (1, 6, 0) and headers[text][8] == 4
    return dict(text=payload(text).hex(), relocs=reloc, functions=functions,
                data=dict(sections=tables, relocs=data, symbols=objects))


def partition(obj):
    funcs = obj["functions"]
    image = bytes.fromhex(obj["text"])
    cuts = [0, *(funcs[f][0] for f in ("q_entry", "ab_entry", "search_go")), len(image)]
    assert sorted(cuts) == cuts
    parts = []
    for lo, hi in zip(cuts, cuts[1:]):
        refs = [v for v in obj["relocs"] if lo <= v[0] < hi]
        calls = []
        starts = {r[0] for r in funcs.values()}
        # Candidate JSR d16(PC) to an exact sized function. Verify by
        # comparison with the complete compiler result, never execute a join.
        for i in range(lo, hi-2, 2):
            if image[i:i+2] == b"\x4e\xba":
                addr = i+2+int.from_bytes(image[i+2:i+4], "big", signed=True)
                assert addr in starts, (i, addr)
                calls.append((i+2, addr))
        syms = {f: r for f, r in funcs.items() if lo <= r[0] < hi}
        assert all(v[0]+v[1] <= hi for v in syms.values())
        parts.append((cuts, lo, image[lo:hi], refs, calls, syms))
    return parts


def join(parts, data, imports, key, fix):
    sources = ["00", key[1]*2, key[0]*2, "00"]
    chunks = [parts[k][i] for i, k in enumerate(sources)]
    offsets = [0]
    for _, _, body, *_ in chunks:
        offsets.append(offsets[-1]+len(body))
    raw = bytearray()
    functions, relocs = {}, []
    for cuts, start, body, refs, calls, syms in chunks:
        delta = len(raw)-start
        def rebase(addr):
            assert 0 <= addr < cuts[-1]
            i = bisect_right(cuts, addr)-1
            return offsets[i]+addr-cuts[i]
        raw.extend(body)
        for name, (pos, *rest) in syms.items():
            functions[name] = [pos+delta, *rest]
        for pc, name, add in refs:
            relocs.append([pc+delta, name, rebase(add) if fix and name == ".text" else add])
        if fix:
            for pos, target in calls:
                at = pos+delta
                raw[at:at+2] = (rebase(target)-at).to_bytes(2, "big", signed=True)
    symbols = {s: v for s, v in data["symbols"].items() if v[0]}
    for _, symbol, _ in relocs:
        if symbol in imports:
            symbols[symbol] = imports[symbol]
    for _, _, symbol, _ in data["relocs"]:
        if symbol in imports:
            symbols[symbol] = imports[symbol]
    return dict(text=raw.hex(), relocs=relocs, functions=functions, data=dict(data, symbols=symbols))


def prices(donors):
    start = time.process_time_ns()
    parts = {k: partition(v) for k, v in donors.items()}
    imports = {}
    for v in donors.values():
        for name, sym in v["data"]["symbols"].items():
            if not sym[0]:
                assert imports.setdefault(name, sym) == sym
    setup = time.process_time_ns()-start
    times, result = {}, {}
    for fix in (False, True):
        label = "rebased" if fix else "plain"
        start = time.process_time_ns()
        objects = {k: join(parts, donors["00"]["data"], imports, k, fix) for k in KEYS}
        times[label] = time.process_time_ns()-start
        result[label] = {k: describe(v) for k, v in objects.items()}
    return result, dict(setup=setup, **times)


def describe(obj):
    return {k: fingerprint(v) for k, v in obj.items()} | dict(size=len(obj["text"])//2)


def existing(k):
    assert k in LINKED
    return folder(PLAYER, k)/OBJECT


def compile_missing(keys):
    """Serial compiler runs with unchanged production input path and flags."""
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        tmp = Path(tmp)
        src, _ = trio.extract(PLAYER, "trio", tmp/"source")
        src.rename(tmp/"heracles")
        src = tmp/"heracles"
        c, asm = src/"engine/search.c", src/"mac/m68k_hot.S"
        a, b = c.read_bytes(), asm.read_bytes()
        source = {}
        for k in keys:
            c.write_bytes(a)
            asm.write_bytes(b)
            weave.install(src, k)
            source[k] = digest(c)
            shutil.copy(c, tmp/(k+".c"))
        command = f"""set -eu
test "$(cat /proc/self/cgroup)" = {lab.disks.scope()}
cd /work
TIMEFORMAT='%3U %3S %3R'
for k in {" ".join(keys)}
do
  cp "$k.c" heracles/engine/search.c
  {{ time /Retro68-build/toolchain/bin/m68k-apple-macos-gcc {FLAGS} -o "$k.obj" -c /work/heracles/engine/engine_unity.c 2>"$k.log"; }} 2>"$k.time"
done
"""
        try:
            sp.run(["podman", "run", "--rm", "--network=none", "--pull=never", "--cgroupns=host",
                    "--cgroups=disabled", "-v", f"{tmp}:/work:Z", "ghcr.io/autc04/retro68",
                    "bash", "-c", command], check=True)
        except sp.CalledProcessError:
            for log in tmp.glob("*.log"):
                if not log.with_suffix(".obj").exists():
                    print(log.read_text()[-1000:])
            raise
        assert digest(tmp/"00.obj") == digest(existing("00"))
        rows = {}
        for k in keys:
            f = tmp/(k+".obj")
            times = list(map(float, (tmp/(k+".time")).read_text().split()))
            assert len(times) == 3 and times[0] > 0
            rows[k] = dict(source=source[k], times=times, object=digest(f))
            f.rename(WORK/f.name)
        save(WORK/"compiles.json", rows)


def summarize(predicted, actual):
    result = {}
    for label, predictions in predicted.items():
        off = sorted(set(KEYS)-set(DIAGONAL))
        fields = {f: [k for k in off if predictions[k][f] != actual[k][f]] for f in actual["00"]}
        correct = [k for k in off if predictions[k] == actual[k]]
        result[label] = dict(exact=len(correct), misses=fields)
        print(label, len(correct), "of 56", {k: len(v) for k, v in fields.items()}, flush=True)
    return result


def protocol():
    return dict(p9=PROTOCOL, files={n: digest(HERE/n) for n in ("objects.md", "objects.py")},
                objects={k: digest(existing(k)) for k in DIAGONAL}, flags=FLAGS)


def run(dry):
    weave.init()
    assert digest(OUT/"protocol.json") == PROTOCOL
    assert load(OUT/"prediction.json")["tests"] == LINKED[8:]
    flags = (folder(PLAYER, "00")/"heracles/build/cmake/CMakeFiles/Heracles.dir/flags.make").read_text()
    assert "C_FLAGS = "+FLAGS+"\n" in flags
    WORK.mkdir(exist_ok=True)
    donors = {k: decode(existing(k).read_bytes()) for k in DIAGONAL}
    prediction, ns = prices(donors)
    print("CPU ns", ns, flush=True)
    for k in DIAGONAL:
        want = describe(donors[k])
        print(k, [f for f in want if want[f] != prediction["rebased"][k][f]], flush=True)
    if dry:
        return
    assert all(prediction["rebased"][k] == describe(donors[k]) for k in DIAGONAL)
    fixed(WORK/"protocol.json", protocol())
    fixed(WORK/"forecast.json", prediction)
    print("Locked", digest(WORK/"protocol.json"), digest(WORK/"forecast.json"), flush=True)
    keys = ["00", *(k for k in KEYS if k not in LINKED)]
    if not (WORK/"compiles.json").exists():
        compile_missing(keys)
    builds = load(WORK/"compiles.json")
    assert set(builds) == set(keys) and builds["00"]["object"] == digest(existing("00"))
    actual, files = {}, {}
    for k in KEYS:
        path = existing(k) if k in LINKED else WORK/(k+".obj")
        files[k] = digest(path)
        if k in builds:
            assert files[k] == builds[k]["object"]
        actual[k] = describe(decode(path.read_bytes()))
    result = summarize(prediction, actual)
    cpu = round(sum(sum(builds[k]["times"][:2]) for k in keys[1:]), 3)
    print("Unseen compiler CPU", cpu, flush=True)
    save(WORK/"report.json", dict(protocol=protocol(), inputs=files, compile=builds, cpu=cpu,
                                 ns=ns, actual=actual, predicted=prediction, result=result))
    data = json.dumps(donors, separators=(",", ":")).encode()
    (WORK/"donors.json.gz").write_bytes(gzip.compress(data, mtime=0))


if __name__ == "__main__":
    guarded()
    assert sys.argv[1:] in ([], ["dry"])
    run(bool(sys.argv[1:]))
