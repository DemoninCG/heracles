"""Realize only the three permissions proved on the P19 continuation machine."""
import hashlib
from pathlib import Path
import subprocess as sp
import tempfile

import numpy as np

from observe22 import (HERE, OUT, KEY, PLAYER, b, control, digest, lab, load, parent, reference, region,
                       resume, t)
import contracts22

REPORT = "c8158748a299bde95754961e5db204c98873e59da2ea971b45d1995a66682e18"
ARMS = ("flags", "payload", "joint")
DECL = """        sint is_bad_cap = 0;
        int16_t m_hist = 0;
        sint have_hist = 0;
"""
QUIET = "#define P6_IN_QUIET (stage == &&P6_STG_QUIET)\n"
PORTABLE = "#define P6_IN_QUIET (stage == STG_QUIET)\n"


def proof():
    path = HERE/"report.json"
    assert digest(path) == REPORT
    r = load(path)
    assert r["observations"]["parent"] == parent.HASH
    assert all(digest(HERE/f) == h for f, h in r["inputs"].items())
    return r


def unique(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def transform(text, k):
    assert k in ARMS
    solution = proof()["contracts"]["original"]
    rules = solution["results"]
    assert rules["m_hist"]["written_on_every_read"]
    decl = DECL.replace("m_hist = 0;", "m_hist;") if k != "flags" else DECL
    if k != "payload":
        history, = rules["have_hist"]["used"]["next_true"]
        bad, = rules["is_bad_cap"]["all"]["next_true"]
        assert rules["have_hist"]["all"]["conflict"] and solution["reads"]["have_hist"] == [["Q"], ["Q"]]
        assert QUIET == f"#define P6_IN_QUIET (stage == &&{history})\n"
        decl = decl.splitlines(True)[1]
        for write in ("                    have_hist = 1;\n", "                is_bad_cap = 1;\n"):
            assert text.count(write) == 2
            text = text.replace(write, "", 1)
        text = unique(text, QUIET, QUIET+"#define P22_HISTORY P6_IN_QUIET\n"
                      +f"#define P22_DEFERRED (stage == &&{bad})\n")
        text = unique(text, PORTABLE, PORTABLE+"#define P22_HISTORY have_hist\n#define P22_DEFERRED is_bad_cap\n")
        head, tail = text.split(resume.AFTER)
        assert tail.count("have_hist") == tail.count("have_hist ? m_hist :") == 2
        assert tail.count("is_bad_cap") == tail.count("is_bad_cap &&") == 1
        tail = tail.replace("have_hist", "P22_HISTORY").replace("is_bad_cap", "P22_DEFERRED")
        text = head+resume.AFTER+unique(tail, "#undef P6_IN_QUIET",
                                      "#undef P22_HISTORY\n#undef P22_DEFERRED\n#undef P6_IN_QUIET")
    return unique(text, DECL, resume.NATIVE+decl+"#else\n"+DECL+"#endif\n")


def install(k):
    def apply(src):
        path = src/"engine/search.c"
        path.write_text(transform(path.read_text(), k))
    return apply


def tokens(k):
    return ("have_hist", "is_bad_cap") if k in ("parent", "payload") else ("P22_HISTORY", "P22_DEFERRED")


WATCH = r"""
#include <stdio.h>
#include <stdlib.h>
static unsigned p22_index;
static int p22_use(unsigned site, int flag, int score) {
    uint16_t event[] = {p22_index >> 16, p22_index, site, flag, score};
    if (fwrite(event, sizeof event, 1, stderr) != 1) abort();
    return flag;
}
"""


def instrument(text, k, labels):
    log = resume.LOG.replace("uint16_t record[]", "++p22_index; uint16_t record[]")
    if k != "parent":
        log = unique(log, "m_hist, have_hist, is_bad_cap,", "0, 0, 0,")
    for i, s in enumerate(labels[:-1]):
        marker = f"        P6_{s}: {{\n"
        text = unique(text, marker, marker+resume.event(i, labels, True))
    head, tail = text.split(resume.AFTER)
    history, bad = tokens(k)
    rows = tail.splitlines(True)
    n = 0
    for i, row in enumerate(rows):
        if f"hval = {history} ? m_hist :" in row:
            n += 1
            rows[i] += f"                            p22_use({n}, {history}, hval);\n"
    assert n == 2
    tail = unique("".join(rows), bad+" &&", f"p22_use(3, {bad}, 0) &&")
    return WATCH+log+head+resume.event(99, labels, True)+resume.AFTER+tail


def native(p, keys):
    ref = t.read(region, p+"-native")
    labels = ref["graph"]["states"]
    assert labels == reference()["graph"]["states"]
    probes, records = {}, {}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        src, flags = parent.extract(p, KEY, root/"input")
        path = src/"engine/search.c"
        original = path.read_text()
        assert contracts22.solve(contracts22.parse(src, flags)) == proof()["contracts"]["original"]
        for k in ("parent", *keys):
            text = original if k == "parent" else transform(original, k)
            path.write_text(text)
            expanded = sp.check_output(["gcc", "-E", "-P", "-std=gnu11", "-DRELEASE_PROBE", *flags,
                                        "search.c"], cwd=src/"engine")
            if k == "parent":
                portable = expanded
            assert expanded == portable
            path.write_text(instrument(text, k, labels))
            exe = root/"probe"
            sp.run(["gcc", "-O3", "-std=gnu11", "-DRELEASE_PROBE", "-DP6_NATIVE", *flags,
                    "-I", src/"engine", lab.LAB/"trials/probe.c", "-o", exe], check=True)
            probes[k] = digest(exe)
            for suite, n, lines in lab.panel():
                run = sp.run([exe, str(n)], input=("\n".join(lines)+"\n").encode(), cwd=root,
                             capture_output=True, check=True)
                trace = lab.hash_rows(run.stdout.decode().splitlines())
                assert trace == control(p)["panel"]["suites"][suite]["trace"]
                log = root/"transitions.bin"
                old = ref["traces"][suite]
                if k == "parent":
                    assert digest(log) == old["sha"]
                rows = np.memmap(log, dtype=np.uint16, mode="c").reshape(-1, 15)
                assert len(rows) == old["inner"]+old["outer"]
                events = np.frombuffer(run.stderr, dtype=np.uint16).reshape(-1, 5)
                counts = np.bincount(events[:, 2], minlength=4).tolist()
                assert not counts[0] and len(counts) == 4
                if p == PLAYER:
                    assert counts[1:] == proof()["observations"]["suites"][suite]["consumers"]
                rows[:, 4:7] = 0
                record = dict(trace=trace, entries=old["inner"], exits=old["outer"], reads=counts[1:],
                              projected=hashlib.sha256(rows).hexdigest(), uses=hashlib.sha256(run.stderr).hexdigest())
                assert records.setdefault(suite, record) == record
                del rows
                log.unlink()
            print(p, k, "native matches", probes[k][:12], flush=True)
    return dict(portable=hashlib.sha256(portable).hexdigest(), probes=probes, suites=records)
