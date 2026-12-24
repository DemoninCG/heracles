"""Check regenerated callers, unchanged callees, and the emitted quiet/deferred pair."""
from collections import Counter
from contextlib import closing
import re
import subprocess as sp
import sys

from lower22 import HERE, KEY, b, control, install, lab, load, parent, resume, t, tokens, unique
from preserve import demand
sys.path.insert(0, str(HERE.parent/"paths"))
import check_picker

COUNTS = [7065]*4+[180]*2


def arm(k):
    return "p1-P22-"+k


def folder(p, k):
    return lab.directory(p, arm(k))


def callers(d, calls):
    """P12 forward/backward agreement on *this* image. Never change a save."""
    elf = d/"heracles/build/cmake/Heracles.code.bin.gdb"
    symbols = {f[-1]: int(f[0], 16) for line in sp.check_output(["nm", "-n", elf], text=True).splitlines()
               if len(f := line.split()) == 3 and f[-1].startswith("p8_regs_")}
    code, _ = b.assemble.link.sweep.dump(d)
    sites, entries = [], []
    for name in b.weave.CALLERS:
        start, image = lab.binary(d, name)
        ops = [(pc, text) for pc, s, text in code if s == name]
        assert ops[0][0] == start
        block = []
        for (pc, text), (end, _) in zip(ops, ops[1:]+[(start+len(image), "")]):
            assert start <= pc < end <= start+len(image)
            block.append((pc, text, image[pc-start:end-start].hex()))
            if name == "ab_entry" and text.startswith(("jmp ", "linkw ", "unlk ")):
                entries.append([pc-start, text])
        needs, rules = demand.flow(block)
        for pc, text, raw in block:
            if not (m := demand.PRIVATE.fullmatch(text)):
                continue
            target = "p8_regs_"+m[2]
            assert raw == "4eb9"+format(symbols[target], "08x") and int(m[1], 16) == symbols[target]
            mask = needs[pc+6]
            for r in demand.REGS:
                assert demand.confirm(rules, pc+6, r) == (not (mask & demand.bits(r)))
            sites.append(dict(edge=name+"/"+target, offset=pc-start, demand=mask))
    assert Counter(s["edge"] for s in sites) == calls
    assert any(text.startswith("jmp ") for _, text in entries)
    return dict(sites=sites, frame=entries)


def links(d, p):
    before = t.read(t.prev.parent, p+"-checked")
    current = b.weave.links(d, "77")
    prior = before["links"]
    assert current["calls"] == prior["calls"]
    assert current["kernels"] == prior["kernels"] == b.expected(p)
    entry = current["body"]
    assert entry == dict(prior["body"], ab_entry=entry["ab_entry"])
    cert = b.assemble.certificates(p, "rv", d)
    prior_cert = before["certificates"]
    assert cert == dict(prior_cert, entry=entry, hits=dict(prior_cert["hits"], ab_entry=cert["hits"]["ab_entry"]))
    assert t.prev.linked(d, t.read(parent, "plans"), KEY) == control(p)["oracle"]["kernels"]
    return dict(ab=entry["ab_entry"], callers=callers(d, current["calls"]),
                picks=check_picker.signatures(d, "local"), inherited=control(p)["parent_contracts"])


def comparable(proof):
    # The no-book root has a different path to its unmake. Keep its
    # edge and recomputed demand, and compare the exact AB/Q sites.
    sites = [dict(s, offset=None) if s["edge"].startswith("search_go/") else s
             for s in proof["callers"]["sites"]]
    # link.canonical has already verified and resolved these relocations.
    frame = [[i, re.sub(r"^jmp [0-9a-f]+ <(q_entry|eval_position)>$", r"jmp <\1>", text)]
             for i, text in proof["callers"]["frame"]]
    return dict(proof, callers=dict(sites=sites, frame=frame))


def challenge(src, k):
    install(k)(src)
    path = src/"engine/search.c"
    text = path.read_text()
    loop = text.split("    /* Staged move loop */\n")[1]
    decl = loop.split("    for (;;) {\n", 1)[1].split("        /* Pick next move", 1)[0]
    start = loop.index("        P6_STG_QUIET: {")
    handlers = loop[start:loop.index("\n#else", start)]
    assert "P6_STG_DONE:" in handlers and handlers.count("pick_best_move(") == 2
    macros = loop[loop.index("#define P6_IN_QUIET"):].split("#else", 1)[0]
    history, bad = tokens(k)
    test = (HERE/"guest22.c").read_text()
    for label, snippet in (("DECL", decl), ("HANDLERS", handlers), ("MACROS", macros),
                           ("BAD", bad), ("HISTORY", history)):
        assert "@"+label+"@" in test
        test = test.replace("@"+label+"@", snippet)
    probe = (HERE.parent/"contracts/probe.c").read_text()
    probe = unique(probe, "uint64_t check_entries(", "static uint64_t p22_entry_checks(")
    b.checks.test_disk(src, "entries")
    lab.edit(path, (b.checks.HERE/"entries.c").read_text(), "#define P3_REP\n#define P3_WINDOW\n"+probe+test)


def oracle(p, k):
    d = folder(p, k+"-test")
    build = lab.build(p, arm(k+"-test"), lambda src: challenge(src, k))
    proof = links(d, p)
    cache = d/"oracle.json"
    if not cache.exists():
        counts = []
        with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), core="interp")) as w:
            for mode, want in enumerate(COUNTS, 1):
                n, _, _ = w.perft(mode)
                assert n == want, (p, k, mode, n)
                counts.append(n)
        t.save(cache, dict(build=build, links=proof, counts=counts))
    result = load(cache)
    assert result == dict(build=build, links=proof, counts=COUNTS)
    print(p, k, "guest", result["counts"], "AB bytes", proof["ab"]["size"], flush=True)
    return result
