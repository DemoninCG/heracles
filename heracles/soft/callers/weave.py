"""Rebind separately in each caller, crossing a generated loop in P7c."""
from collections import Counter
from contextlib import closing
import hashlib
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

from restore_callers import HERE, PLAYER, WIDE, digest, inventory, load, ports, read, trio
import assemble
import compete
import lower_ports as lower
import mine
import oracle_ports as oracle
from assemble import base, checks, gates, lab, save
from player import guarded
from run_picker import hunk

OUT = assemble.OUT.parent/"callers"
CHOICES = ("make_move_search", "unmake_move", "see_ge")
CALLERS = ("ab_entry", "q_entry", "search_go")
KERNELS = (*oracle.MAKE, *oracle.SEE)
DIAGONAL = [str(i)*2 for i in range(8)]
fixed = oracle.fixed


def arm(k):
    return "p1-P9-"+k


def folder(p, k):
    return lab.directory(p, arm(k))


def init():
    guarded()
    assert digest(ports.RECORDS/"protocol.json") == read(ports, "choice")["protocol"]
    assert all(digest(ports.HERE/f) == h for f, h in read(ports, "protocol")["files"].items())
    assert read(ports, "design")["arms"]["three"] == list(CHOICES)
    for p in (PLAYER, WIDE):
        assert "trio" in read(trio, "selection")["qualified"][p]
        assert "three" in read(ports, "selection")["qualified"][p]
        assert read(ports, "selection")["increments"][p]["passed"]
    lab.OUT = lab.disks.OUT = gates.OUT = OUT
    lab.sources = lambda player, _, dest: trio.extract(player, "trio", dest)
    lab.init()
    for p in (PLAYER, WIDE):
        d = lab.directory(p, "control")
        d.mkdir(exist_ok=True)
        fixed(d/"screen.json", base(p)[1])


def enabled(key, caller, name):
    assert re.fullmatch("[0-7]{2}", key)
    mask = int((key+"7")[CALLERS.index(caller)])
    return bool(mask & (1 << CHOICES.index(name)))


def spans(text):
    """Find top-level definitions, not prototypes or recursive calls."""
    result = {}
    for s in CALLERS:
        start, = re.finditer(r"^(?:Score|void) "+s+r"\(Board \*b,[^;\n]+\)\n\{", text, re.M)
        end = text.index("\n}", start.end())
        result[s] = (text[:start.start()].count("\n")+1, text[:end].count("\n")+2)
    return result


def install(src, key):
    route, design = read(ports, "routing"), read(ports, "design")
    path = src/"engine/search.c"
    text = path.read_text()
    lines = text.splitlines()
    functions = spans(text)
    counts = {}
    for name in CHOICES:
        info = route["choices"][name]
        sites = mine.site_map(src, name)["search.c"]
        calls = Counter(lines[i-1].strip() for i in sites)
        expected = Counter(design["reports"]["three"][name]["callers"])
        if name == "see_ge":
            # P6's generated and fallback versions of the same handler.
            extra, = (v for v in expected if "(b, cand," in v)
            expected[extra] += 1
        assert calls == expected
        active = []
        by_function = Counter()
        for i in sites:
            s, = (s for s, (a, b) in functions.items() if a < i < b)
            by_function[s] += 1
            if enabled(key, s, name):
                active.append(i)
        counts[name] = dict(by_function)
        info["source"]["search.c"] = active
    report = lower.install(src, route, CHOICES)
    for name, r in report.items():
        assert r == dict(design["reports"]["three"][name], callers=r["callers"])
    # Canonical whitespace on the empty inline-asm input list.
    path.write_text(path.read_text().replace("\n        : \n        : \"cc\"", "\n        :\n        : \"cc\""))
    return counts


def reference(src, p, key, original, old_hot):
    """Independent replay: splice the sealed bodies, transform by caller span."""
    other = src/"engine/search.c"
    text = other.read_text()
    anchor = "#include <string.h>\n"
    wrappers = text[text.index(anchor)+len(anchor):text.index("\n#if defined(__GNUC__)")]
    assert wrappers.count("static __inline__") == 3
    wrappers = wrappers.replace("\n        : \n        : \"cc\"", "\n        :\n        : \"cc\"")
    lines = original.splitlines(True)
    for caller, (a, b) in spans(original).items():
        for name in CHOICES:
            if enabled(key, caller, name):
                for i in range(a, b-1):
                    lines[i] = lines[i].replace(name+"(", lower.WRAP+name+"(")
    expected = "".join(lines).replace(anchor, anchor+wrappers)
    hot = (src/"mac/m68k_hot.S").read_text()
    start, end = "\t.globl\tunmake_move\n", "\t.size\tsee_ge, .-see_ge\n"
    def group(s):
        return s[s.index(start):s.index(end)+len(end)]
    return expected, old_hot.replace(group(old_hot), group(hot))


def check_source(p, keys):
    """Compare the source union and both native expansions on a fresh restore."""
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        src, flags = trio.extract(p, "trio", root/"left")
        port, mac = ports.extract(p, "three", root/"right")
        assert mac == flags
        hot, c = src/"mac/m68k_hot.S", src/"engine/search.c"
        old_hot, text = hot.read_text(), c.read_text()
        def expand():
            return [hashlib.sha256(sp.check_output(["gcc", "-E", "-P", "-std=gnu11",
                     "-DRELEASE_PROBE", *flags, *extra, "search.c"], cwd=src/"engine")).hexdigest()
                    for extra in ([], ["-DP6_NATIVE"])]
        hashes = expand()
        assert hashes[0] != hashes[1]
        for key in keys:
            c.write_text(text)
            hot.write_text(old_hot)
            sites = install(src, key)
            assert (c.read_text(), hot.read_text()) == reference(port, p, key, text, old_hot), key
            assert expand() == hashes, key
            fixed(OUT/(p+"-"+key+"-source.json"), dict(sites=sites, expanded=hashes, source=inventory(src)))
        print(p, "verified masks", keys, "sites", sites, flush=True)


def links(d, key):
    code, _ = assemble.link.sweep.dump(d)
    calls = Counter()
    for pc, s, op in code:
        m = re.fullmatch(r"(?:jsr|bsr[swl]?|jmp) [\da-f]+ <(\w+)>", op)
        if m and s in CALLERS and (name := m[1].removeprefix(lower.PREFIX)) in CHOICES:
            private = m[1] != name
            assert enabled(key, s, name) == private, (key, s, name, op)
            calls[s+"/"+m[1]] += 1
    for s in CALLERS:
        for name in CHOICES:
            if s != "search_go" or name == "unmake_move":
                label = lower.PREFIX+name if enabled(key, s, name) else name
                assert calls[s+"/"+label] > 0, (key, s, name, calls)
    return dict(calls=dict(calls), body=assemble.link.canonical(d),
                kernels={n: checks.normalized(d, n) for n in KERNELS})


def challenge(p):
    """Run the port interpreter with P4 tables and P7c entry/loop active."""
    d = folder(p, "ports")
    def transform(src):
        with patch.multiple(oracle, OUT=ports.RECORDS, installer=lambda _: lambda tree: install(tree, "77")):
            oracle.diagnostic(src, "three")
    built = lab.build(p, arm("ports"), transform)
    with patch.object(oracle, "OUT", ports.RECORDS):
        sig = oracle.verify(p, "three", d)
    old = read(ports, p+"-three-oracle")
    assert sig == old["kernels"]
    if not (d/"oracle.json").exists():
        with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), core="interp")) as worker:
            cases = oracle.exercise(worker, KERNELS)
        assert cases == old["cases"]
        save(d/"oracle.json", dict(build=built, cases=cases, kernels=sig))
    assert load(d/"oracle.json") == dict(build=built, cases=old["cases"], kernels=sig)
    print(p, "port oracle", old["cases"]["pairs"], old["cases"]["thresholds"], flush=True)


def build(p, key):
    d = folder(p, key)
    transform = lambda src: install(src, key)
    b = lab.build(p, arm(key), transform)
    assert b["bytes"] <= 157184 and b["free"] >= 0
    source = load(OUT/(p+"-"+key+"-source.json"))
    assert lab.bench.manifest(d)["source"] == source["source"]
    linked = links(d, key)
    assert linked["kernels"] == read(ports, p+"-three-panel")["kernels"]
    assert linked["kernels"] == load(folder(p, "ports")/"oracle.json")["kernels"]
    result = dict(build=b, links=linked, hunk=hunk(d/"changes.patch"))
    if p == WIDE:
        assert result["hunk"] == load(folder(PLAYER, key)/"built.json")["hunk"]
    return fixed(d/"built.json", result)


if __name__ == "__main__":
    init()
    assert sys.argv[1] in ("64", "112")
    player = PLAYER if sys.argv[1] == "64" else WIDE
    keys = sys.argv[2:] or DIAGONAL
    if player == WIDE:
        assert all(load(folder(PLAYER, k)/"decision.json")["passed"] for k in keys)
    check_source(player, keys)
    challenge(player)
    for k in keys:
        print(player, k, build(player, k)["links"]["calls"], flush=True)
