#!/usr/bin/env python3
"""D20. Measure prospective memo traffic on the unchanged SprintAD host traces."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from census import GOLDEN, HERE, HOME, OUT, ROOT, digest, edit, late_lines, verify
from round import save
from score import load

PILOT = HERE/"pilot"
MODES = ("F","A","D")
FIELDS = ("pushes invariant captures promotions kings mirrors castles evals chained "
          "both_steps copied_views walks max_walk stale_tests stale_errors flipped new_hits").split()
FIELDS += [m+k for m in MODES for k in ("hits","0","1","2")]
FIELDS += ["standalone"]


def compile_probe(src,dst):
    eng = dst/"engine"
    shutil.copytree(src/"heracles/engine",eng)
    shutil.copyfile(HERE/"owner.h",eng/"owner.h")
    def hook(name,before,after):
        f = eng/name
        f.write_text(edit(f.read_text(),before,after))
    hook("board.c","#include <string.h>",'#include <string.h>\n#include "owner.h"')
    anchor = "    /* Fast legality check: skip king-attack scan"
    hook("board.c",anchor,"    owner_push(b);\n"+anchor)
    anchor = "    nnue_refresh_slot(b, b->acc);"
    hook("search.c",anchor,anchor+"\n    owner_root(b);")
    anchor = "    const NnueAcc *acc = nnue_sync(b);"
    hook("nnue.c",anchor,"    if (b->acc) owner_before(b->acc);\n"+anchor+
         "\n    if (b->acc) owner_after(b);\n    else { assert(acc==g_nnue_acc); ++stats.evals; ++stats.standalone; }")
    code = (HOME/"trials/probe.c").read_text()
    anchor = "        move_to_str(res.best_move, move);"
    (dst/"probe.c").write_text(edit(code,anchor,anchor+"\n        owner_report();"))
    exe = dst/"owner"
    subprocess.run(["gcc","-std=c99","-O3",*load(src/"manifest.json")["flags"],"-I",eng,
                    dst/"probe.c","-o",exe],check=True)
    return exe


def fixtures():
    ordinary = load(GOLDEN/"SprintAD.json")["suites"][0]
    late = load(GOLDEN/"late.json")
    second = load(PILOT/"package-transfer.json")
    return dict(ordinary=ordinary, late=dict(nodes=102400,host=late["SprintAD"]["host"],
                lines=late_lines([m.split() for m in late["moves"]])),transfer=second)


def replay(exe,data):
    run = subprocess.run([exe,str(data["nodes"])],input="\n".join(data["lines"])+"\n",
                         text=True,capture_output=True)
    if run.returncode:
        raise RuntimeError(run.stderr[-500:])
    assert run.stdout.splitlines()==data["host"]
    rows = [list(map(int,s.split())) for s in run.stderr.splitlines()]
    assert len(rows)==len(data["host"]) and all(len(row)==len(FIELDS) for row in rows)
    return rows


def evaluate(record):
    assert record["columns"]==FIELDS and record["lock"]==digest(PILOT/"owner.md")
    assert record["files"]=={s:digest(HERE/s) for s in ("owner.py","owner.h")}
    specimens = fixtures()
    counts = {k:sum(int(r.split()[-1]) for r in data["host"]) for k,data in specimens.items()}
    assert record["recovery"]==digest(PILOT/"standalone.md")
    assert sum(counts.values())==20695976
    prices = load(PILOT/"combined-result.json")["suites"]
    result = {}
    for suite,data in specimens.items():
        rows = record["rows"][suite]
        assert len(rows)==len(data["host"])
        special = [(i,data["host"][i]) for i,r in enumerate(rows) if r[-1]]
        assert special==([(79,"f8e7 -423 1 1")] if suite=="late" else [])
        t = {k:(max if k=="max_walk" else sum)(col)
             for k,col in zip(FIELDS,zip(*rows,strict=True),strict=True)}
        if suite=="ordinary":
            assert t["evals"]==2406719
        assert t["Ahits"]-t["Fhits"]==t["new_hits"] and t["flipped"]<=t["Ahits"]
        assert t["copied_views"]<=2*t["both_steps"]<=2*t["pushes"]
        result[suite] = dict(counts=counts[suite],totals=t)
        whole = prices[suite]["ticks"]*123728
        for m in MODES:
            reads = [t[m+str(i)] for i in range(3)]
            copies = 224*t["copied_views"]
            gross = sum(reads)/3+copies
            extra = 16*t["pushes"]+(40*t["walks"] if m!="F" else 0)
            result[suite][m] = dict(rate=t[m+"hits"]/t["evals"],best=100*(max(reads)+copies)/whole,
                                    gross=100*gross/whole,break_even=(gross-extra)/t["evals"],
                                    priced=100*(gross-extra-150*t["evals"])/whole)
    def clears(m):
        return all(result[s][m]["priced"]>=1 for s in ("ordinary","transfer")) and result["late"][m]["priced"]>=0
    def delta(s):
        return result[s]["A"]["priced"]-result[s]["F"]["priced"]
    result["clears"] = {m:clears(m) for m in MODES}
    result["prefer_owner"] = (clears("A") and delta("ordinary")>=.25 and
                              delta("transfer")>=.25 and delta("late")>=0)
    return result


def run(target):
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    verify("d03-ref","SprintAD")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        exe = compile_probe(OUT/"d03-ref",Path(tmp))
        samples = fixtures()
        start = time.monotonic()
        with ThreadPoolExecutor(3) as pool:
            rows = dict(zip(samples,pool.map(lambda d:replay(exe,d),samples.values()),strict=True))
        record = dict(rows=rows,columns=FIELDS,lock=digest(PILOT/"owner.md"),binary=digest(exe),
                      recovery=digest(PILOT/"standalone.md"),
                      seconds=round(time.monotonic()-start,3),
                      files={s:digest(HERE/s) for s in ("owner.py","owner.h")})
    record["summary"] = evaluate(record)
    save(target,record)
    return record


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    info = run(Path(sys.argv[1])) if len(sys.argv)>1 else load(PILOT/"owner.json")
    assert info["summary"]==evaluate(info)
    for key,value in info["summary"].items():
        print(key,value)
