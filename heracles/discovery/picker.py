#!/usr/bin/env python3
"""D09. Measure the scan targeted by D07; compare two matched guest loops."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from visibility import CONTROL, REVS
from history import HERE, ROOT, LIMIT, HeraclesMacWorker, digest, guest_check, snapshot, workload
from build import OUT
from census import edit
from handoff import manifest, verify
from layouts import application, build_tree
from reference import GOLDEN

ANCHOR = "static inline HMove pick_best_move("
LOOP = """    for (i = start + 1; i < n; i++) {
        if (scores[i] > best_s) {
            best_s = scores[i];
            best_i = i;
        }
    }"""
COUNTERS = """static unsigned long long calls, single, scans, records, eligible, reuse_scans, ties;
static int longest;
"""
REPORT = r"""    fprintf(stderr, "%llu %llu %llu %llu %llu %llu %llu %d\n",
            calls,single,scans,records,eligible,reuse_scans,ties,longest);
"""


def count(text):
    text = edit(text, ANCHOR, COUNTERS+ANCHOR)
    return edit(text, LOOP, """    calls++;
    single += n-start==1;
    if (n-start>longest) longest = n-start;
    if (start>=2 && n-start>=48 && n<=256) {
        eligible++;
        reuse_scans += n-start-1;
    }
"""+LOOP.replace("        if (scores[i] > best_s) {",
                 """        scans++;
        ties += scores[i] == best_s;
        if (scores[i] > best_s) {
            records++;"""))


def variant(text, dblt):
    if dblt:
        body = """2: cmp.w (%[ptr])+, %[value]
        dblt %[left], 2b
        bge.s 4f
        move.w -2(%[ptr]), %[value]
        movea.l %[ptr], %[past]
        dbra %[left], 2b
4:"""
    else:
        body = """2: cmp.w (%[ptr])+, %[value]
        bge.s 3f
        move.w -2(%[ptr]), %[value]
        movea.l %[ptr], %[past]
3:      dbra %[left], 2b"""
    inner = "\\n\\t".join(s.strip() for s in body.splitlines())
    asm = r"""#ifdef __m68k__
    if (n-start > 1) {
        const int16_t *ptr = scores+start, *past;
        int16_t left = n-start-2, value;
        __asm__ volatile (
            "move.w (%[ptr])+, %[value]\n\t"
            "movea.l %[ptr], %[past]\n\t"
            "BODY\n\t"
            "subq.l #2, %[past]"
            : [ptr] "+&a"(ptr), [past] "=&a"(past), [left] "+&d"(left),
              [value] "=&d"(value) : : "cc", "memory");
        best_i = past-scores;
    }
#else
""".replace("BODY", inner)
    return edit(text,LOOP,asm+LOOP+"\n#endif")


def check_scan():
    """All lengths, each possible improving slot, and dense ties at both limits."""
    tested = 0
    for n in range(1,257):
        cases = [[32767]*n, [-32768]*n, list(range(n)), list(range(n,0,-1))]
        for peak in range(n):
            a = [-32768]*n
            a[peak] = a[-1] = 32767
            cases.append(a)
        for a in cases:
            left = n-2
            i = past = 1
            value = a[0]
            while left>=0:
                # DBLT exits on strict improvement, preserving count and
                # flags. Otherwise it takes care of the loop decrement.
                better = value < a[i]
                i += 1
                if not better:
                    left -= 1
                    if left >= 0:
                        continue
                    break
                past = i
                value = a[i-1]
                left -= 1
            assert i==n and past-1==a.index(max(a))
            tested += 1
    return tested


def suites(case, eng):
    fixture = json.loads((GOLDEN/"SprintAD.json").read_text())["suites"][0]
    bench = workload(eng) if case!="AD" else json.loads((CONTROL/"F.json").read_text())["lines"]
    return [("bench",bench,LIMIT), ("ordinary",fixture["lines"],fixture["nodes"])]


def host(exe, lines, nodes):
    result = subprocess.run([exe,str(nodes)],input="\n".join(lines)+"\n",
                            text=True,capture_output=True,check=True)
    return result.stdout.splitlines(),result.stderr


def census(case, reference):
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp)
        eng = dst/"heracles/engine"
        probe = (ROOT/"heracles/trials/probe.c").read_text()
        if case=="AD":
            verify(reference, "SprintAD")
            flags = manifest(OUT/reference)["flags"]
            shutil.copytree(OUT/reference/"heracles/engine",eng)
        else:
            flags = ["-DRELEASE_PROBE"]
            snapshot(case,dst)
            if case=="E":
                probe = edit(probe,"memset(g_eval_tt, 0, sizeof g_eval_tt);","eval_init_tables();")
        def compile(name):
            subprocess.run(["gcc","-O3","-std=c99",*flags,"-I",eng,dst/"probe.c","-o",dst/name],check=True)
        (dst/"probe.c").write_text(probe)
        compile("old")
        (eng/"search.c").write_text(count((eng/"search.c").read_text()))
        (dst/"probe.c").write_text(edit(probe,"    tt_free();", REPORT+"    tt_free();"))
        compile("count")
        report = {}
        for name,lines,nodes in suites(case,eng):
            expected,_ = host(dst/"old",lines,nodes)
            if case=="AD" and name=="ordinary":
                assert expected == json.loads((GOLDEN/"SprintAD.json").read_text())["suites"][0]["host"]
            if case!="AD" and name=="bench":
                assert expected == json.loads((CONTROL/f"{case}.json").read_text())["host"]
            actual,counts = host(dst/"count",lines,nodes)
            assert actual == expected and len(actual)==(9 if name=="bench" else 56)
            fields = "calls singleton comparisons updates block_calls block_comparisons ties longest".split()
            report[name] = dict(zip(fields,map(int,counts.split()),strict=True))
        return report


def measure(dst, kind):
    dst.mkdir(parents=True,exist_ok=False)
    snapshot("F",dst)
    src = dst/"heracles"
    path = src/"engine/search.c"
    if kind!="stock":
        path.write_text(variant(path.read_text(),kind=="dblt"))
    build_tree(dst)
    stock = json.loads((CONTROL/"F.json").read_text())
    # The conditional asm must leave the host search executable identical.
    assert digest(dst/"probe")==stock["probe"]
    disk = src/"build/heracles_boot_800k.dsk"
    raw = disk.read_bytes()
    assert len(raw)==819200 and raw[1024:1026]==b"BD"
    report = dict(variant=kind,revision=REVS["F"],host_probe=stock["probe"],search=digest(path),
                  application=application(dst),disk=digest(disk),cases=check_scan(),
                  free=int.from_bytes(raw[1044:1048],"big")*int.from_bytes(raw[1058:1060],"big"))
    for name,lines,nodes in suites("F",src/"engine"):
        expected,_ = host(dst/"probe",lines,nodes)
        if name=="bench":
            assert expected==stock["host"]
        got = guest_check("S",lines,nodes,expected,HeraclesMacWorker(str(disk)))
        report[name] = dict(host=expected,ticks=got["ticks"])
    assert digest(disk)==report["disk"]
    return report


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind", choices=["count","stock","scalar","dblt"])
    p.add_argument("destination",type=Path,help="fresh directory for build, file for count")
    p.add_argument("result",nargs="?",type=Path)
    p.add_argument("--reference",default="d03-ref")
    a = p.parse_args()
    if not __debug__:
        raise RuntimeError("enable assertions")
    if a.kind=="count":
        result = {c:census(c,a.reference) for c in ["E","F","AD"]}
        print(result)
        target = a.destination
    else:
        if not a.result:
            p.error("need a result file")
        result = measure(a.destination.resolve(),a.kind)
        target = a.result
    with target.open("x") as stream:
        json.dump(result,stream,indent=2)
        stream.write("\n")
