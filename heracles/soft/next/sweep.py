"""Measure unguided coverage on the *linked* engine. Never patch object bytes.

Scan sized engine symbols only. A candidate cannot span a known branch
target, a non-modelled instruction or a second memory access. Alpha-rename
data registers and the single advancing store before searching. Require
all lanes, all four flags, the store and the postincrement to agree.
"""
from collections import Counter
from functools import lru_cache
from itertools import product
import re
import subprocess as sp

from lab_next import OUT, PLAYER, WIDE, directory, disks, init, save
from flow import Contract, atoms, cost, execute


def dump(folder, *, metadata=None):
    elf = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    syms = {}
    for line in sp.check_output(["nm", "-Sn", elf], text=True).splitlines():
        f = line.split()
        if len(f) == 4 and f[2] in ("t", "T"):
            syms[f[3]] = int(f[0], 16), int(f[1], 16)
    # rng32 is inlined on H64. The late memory hooks precede engine
    # code on both widths; exclude them and all earlier application UI.
    lo = sum(syms.get("edge_memory", syms["quiet_memory"]))
    hi = sum(syms["partition_ch"])
    names = {p: s for s, (a, n) in syms.items() if lo <= a < hi for p in range(a, a+n, 2)}
    debug = {}
    if metadata is not None:
        # Retro68 emits a MacsBug string *outside* the sized function.
        # Only discard an edge whose source lies in a verified string:
        # in particular, ASCII "fr" disassembles as BNE.S +114.
        sec, = [s.split() for s in sp.check_output(["objdump", "-h", elf], text=True).splitlines()
                if " .code00002 " in s]
        shift = int(sec[5], 16)-int(sec[3], 16)
        image = elf.read_bytes()
        for sym, (a, n) in syms.items():
            if not lo <= a < hi or len(sym) >= 128:
                continue
            end = a+n
            marker = b"\x4e\x75"+bytes([128+len(sym)])+sym.encode("ascii")
            if image.startswith(marker, end+shift):
                for p in range(end+3, end+len(marker)-1):
                    if p not in names:
                        debug[p] = (sym, p-end-3)
    args = ["podman", "run", "--rm", "--network=none", "--pull=never", "--cgroupns=host",
            "--cgroups=disabled", "-v", f"{elf}:/tmp/engine:ro,Z", "ghcr.io/autc04/retro68",
            "bash", "-c", f'test "$(cat /proc/self/cgroup)" = {disks.scope()} || exit 98\n'
            f'm68k-apple-macos-objdump -d -z -j .code00002 --no-show-raw-insn --start-address={lo} '
            f'--stop-address={hi} /tmp/engine']
    buf = sp.check_output(args, text=True)
    data = []
    entries = set()
    for line in buf.splitlines():
        if m := re.match(r"^\s*([0-9a-f]+):\s+(\S.*)", line):
            pc = int(m[1], 16)
            text = m[2].strip()
            if pc in names:
                data.append((pc, names[pc], text))
            if target := re.search(r"\b([0-9a-f]+) <", text):
                if pc in debug:
                    sym, offset = debug[pc]
                    metadata.append([pc, sym, offset, text])
                else:
                    entries.add(int(target[1], 16))
        elif m := re.match(r"^([0-9a-f]+) <", line):
            entries.add(int(m[1], 16))
    assert len(data) > 10000 and len(set(names.values())) > 50
    return data, entries


def lift(text):
    if m := re.fullmatch(r"(move|cmp)([wl]) %d([0-7]),%d([0-7])", text):
        return m[1], 2 if m[2] == "w" else 4, int(m[3]), int(m[4])
    if m := re.fullmatch(r"move([wl]) %d([0-7]),%a[0-6]@\+", text):
        return "store", 2 if m[1] == "w" else 4, int(m[2]), -1
    if m := re.fullmatch(r"tst([wl]) %d([0-7])", text):
        return "test", 2 if m[1] == "w" else 4, int(m[2]), -1
    if m := re.fullmatch(r"swap %d([0-7])", text):
        return "swap", 4, int(m[1]), int(m[1])
    return None


def canonical(seq):
    roles = {}
    def role(r):
        return -1 if r < 0 else roles.setdefault(r, len(roles))
    code = tuple((op, role(a), role(b), w) for op, w, a, b in seq)
    return len(roles), code


@lru_cache(None)
def menu(n, width, depth):
    t = Contract(width or 2, n, 0, 0, "")
    # Do not invent a new memory read. A register move to itself and
    # CMP against itself are legal and can be useful flag producers.
    isa = [x for x in atoms(t) if x[0] != "reload" and (width or x[0] != "store")]
    isa += [(op, r, r, w) for op, r, w in product(("move", "cmp"), range(n), (2, 4))]
    results = {}
    for k in range(1, depth+1):
        for code in product(isa, repeat=k):
            value = execute(t.start, code)
            if value is not None and bool(value[1]) == bool(width):
                pair = (cost(code), code)
                results[value] = min(results.get(value, pair), pair)
    return results


@lru_cache(None)
def synth(n, code):
    width = next((w for op, _, _, w in code if op == "store"), 0)
    start = Contract(width or 2, n, 0, 0, "").start
    ref = execute(start, code)
    assert ref is not None
    # Strictly shorter sequences only. No silent approximation if a
    # different flag, extra store, or scratch clobber would be cheaper.
    best = menu(n, width, len(code)-1).get(ref)
    if best is None or best[0] >= cost(code):
        return None
    assert execute(start, best[1]) == ref
    return best[1]


def inspect(folder):
    data, entries = dump(folder)
    before = synth.cache_info()
    counts, barriers, found, stack = Counter(), Counter(), [], []
    functions, supported, sites, families = set(), set(), set(), set()
    for pc, func, text in data:
        functions.add(func)
        if pc in entries or (stack and (pc != stack[-1][0]+2 or func != stack[-1][1])):
            stack.clear()
        op = lift(text)
        if op is None:
            stack.clear()
            barriers[text.split()[0]] += 1
            continue
        supported.add(func)
        counts["instructions"] += 1
        stack = (stack+[(pc, func, text, op)])[-3:]
        for n in range(2, len(stack)+1):
            span = stack[-n:]
            roles, code = canonical([v[-1] for v in span])
            if sum(x[0] == "store" for x in code) > 1:
                continue
            sites.add(func)
            families.add((roles, code))
            counts[f"length{n}"] += 1
            best = synth(roles, code)
            if best is not None:
                found.append(dict(symbol=func, pc=hex(span[0][0]), text=[v[2] for v in span],
                                  roles=roles, code=code, replacement=best,
                                  before=cost(code), after=cost(best)))
    return dict(application=disks.bench.application(folder), disassembled=len(data), symbols=len(functions),
                covered=len(supported), window_symbols=len(sites), counts=counts, barriers=sum(barriers.values()),
                frequent_barriers=barriers.most_common(10), families=len(families),
                hits=synth.cache_info().hits-before.hits, new=synth.cache_info().misses-before.misses,
                shorter=found)


if __name__ == "__main__":
    init()
    result = {}
    for name in (WIDE, PLAYER):
        r = result[name] = inspect(directory(name, "control"))
        print(name, {k: v for k, v in r.items() if k not in ("shorter", "frequent_barriers")},
              len(r["shorter"]), flush=True)
    save(OUT/"sweep.json", result)
