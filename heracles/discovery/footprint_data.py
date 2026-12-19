#!/usr/bin/env python3
"""D46. Capture counterfactual and repeated policies on private copies of G."""
from concurrent.futures import ThreadPoolExecutor
import gzip
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from footprint_panel import CAPS, DATA, HERE, LOCK, PANEL, PILOT, SIZE, digest, load, panel, save
from measure import START
from threshold_build import HOME, checked, edit
from threshold_trace import CC

ACTIVE = "HPBJ"
ARMS = "G"+ACTIVE
RUNS = ["plain","G",*ACTIVE,*("fast"+a for a in ACTIVE)]
FIELDS = "clear writes deep tries scan keys done denied direct compare grants".split()
AUDIT = ("writes linked_writes protected imports linked_imports denied direct "
         "events different old regrants special visits").split()
EVENT = ("at mask slot serial age linked ply writer depth stored flag raw score beta "
         "key game barrier clock word known").split()
PROBE = HOME/"trials/probe.c"


def pins():
    assert digest(PANEL)=="858c7d7a95853e1d29f9370207054dc1f8ff3d077201d60cb41f8720a1fb47d6"
    assert digest(PILOT/"threshold/result.json")=="7c768ce6259f2e11d945350fc516e1946ca525c28aeca25d84847afb27f7e514"
    files = [PANEL,LOCK,Path(__file__),PROBE,HOME/"trials/proofcheck.h",PILOT/"threshold/G.json",
             PILOT/"threshold/result.json",HERE/"footprint_panel.py",HERE/"threshold_trace.py",
             HERE/"threshold_build.py",HERE/"orbit_tree.h",HERE/"footprint_cases.c",
             HERE/"footprint.h",HERE/"footprint_check.h",HERE/"footprint_tree.h"]
    return {str(f.relative_to(HOME)):digest(f) for f in files}


def shadow(eng):
    for n in ("footprint_tree.h","footprint_check.h","orbit_tree.h"):
        shutil.copyfile(HERE/n,eng/n)
    s = (HOME/"trials/proofcheck.h").read_text()
    s = edit(s,"static void audit_clear(",'#include "footprint_tree.h"\nstatic void audit_clear(')
    for line,extra in (
        ("memset(audit_stack+p, 0, sizeof *audit_stack);","branch[p]=inherited[p]=0;"),
        ("audit_stack[p] = *audit_slot(e);","fp_import(p,e);"),
        ("audit_stack[p] = audit_stack[p+1];","branch[p]=0; inherited[p]=inherited[p+1];"),
        ("if (cut) audit_clear(p);","fp_grow(b,p);")
    ):
        s = edit(s,line,line+"\n    "+extra)
    (eng/"proofcheck.h").write_text(s)


def prepare(src,dst,audited):
    eng = dst/"engine"
    shutil.copytree(src/"heracles/engine",eng)
    shutil.copyfile(HERE/"footprint.h",eng/"footprint.h")
    tt = eng/"tt.c"
    t = edit(tt.read_text(),"void tt_store(",'#include "footprint.h"\nvoid tt_store(')
    t = edit(t,"| (flag & 3u));","| (flag & 3u));\n    foot_store(board,slot,ply);")
    s = (eng/"search.c").read_text()
    s = edit(s,"    tt_new_age();","    tt_new_age();\n    foot_begin();")
    code = PROBE.read_text()
    action = "            unsigned yes=foot_probe(b,tte,ply,depth,pv_node,alpha,beta);"
    if audited:
        shadow(eng)
        t = edit(t,"            slot->move = move;","""            assert(fp_owner(slot)->key==fp_key(board));
            ++facts[F_PROTECTED];
            slot->move = move;""")
        sig = "Score ab_entry(Board * b, Score alpha, Score beta, int ply, int16_t depth, int16_t in_chk, int allow_null)"
        inner = sig.replace("ab_entry(","fp_ab(FootOffer *offer, ")
        s = edit(s,sig+"\n{",f"""#include "footprint_check.h"
static {inner};
{sig}
{{
    FootOffer record={{0}};
    Score score=fp_ab(&record,b,alpha,beta,ply,depth,in_chk,allow_null);
    fp_end(record,score);
    return score;
}}
static {inner}
{{""")
        action += """
            unsigned ref=fp_reference(offer,b,tte,ply,depth,pv_node,alpha,beta);
            assert(yes==ref);
            if (FP_MODE>=0 && ref) {
                PROOF_TT(ply,tte);
                inherited[ply]=1;
                return offer->score;
            }"""
        code = edit(code,"            tt_clear();","            tt_clear();\n            allocated=0;")
        code = edit(code,"    (void)t;","    (void)t;\n    fp_snapshot(d,n);")
        code = edit(code,"        search_go(&b, &lim, &res);",
                    "        search_go(&b, &lim, &res);\n        fp_snapshot(0,res.nodes);")
    else:
        action += """
            if (yes) {
                PROOF_TT(ply,tte);
                return tt_score_to_search(tte->score,ply);
            }"""
    mark = "        if (!tt_usable(tte, b)) {"
    (eng/"search.c").write_text(edit(s,mark,mark+"\n"+action))
    tt.write_text(t)
    (dst/"probe.c").write_text(code)


def flags(arm):
    if arm=="plain":
        return CC
    mode = ARMS.index(arm[-1])-1
    return [*CC,f"-DFP_MODE={mode}"]+([] if arm.startswith("fast") else ["-DAUDIT_PROOF"])


def build(root,arm):
    folder = root/("stock" if arm=="plain" else "audit" if arm in ARMS else "compact")
    main = PROBE if arm=="plain" else folder/"probe.c"
    eng = folder/"engine"
    inc = ["-I",eng]
    args = flags(arm)
    dest = root/arm
    subprocess.run([*args,*inc,main,"-o",dest],check=True)
    files = [main,eng/"search.c",eng/"tt.c"]
    if arm in ARMS:
        files.append(eng/"proofcheck.h")
    r = dict(binary=digest(dest),flags=args,sources={p.name:digest(p) for p in files})
    if arm.startswith("fast"):
        test = root/(arm+"-cases")
        subprocess.run([*args,*inc,HERE/"footprint_cases.c","-o",test],check=True)
        r["preflight"] = list(map(int,subprocess.check_output([test],text=True).split()))
        assert r["preflight"][0]==ACTIVE.index(arm[-1]) and r["preflight"][1]>=25
    return r


def compile_all(root,jobs):
    src,b = checked("G")
    assert b["application"]=="9f52b06320ce5abe1970e70fdf64538041fe93fd51300bb8f2fc0c43d7456e21"
    (root/"stock").symlink_to(src/"heracles",target_is_directory=True)
    for k in ("audit","compact"):
        prepare(src,root/k,k=="audit")
    with ThreadPoolExecutor(5) as pool:
        return dict(zip(jobs,pool.map(lambda a:build(root,a),jobs),strict=True))


def stream(rows):
    commands = []
    for r in rows:
        line = ["+"+m for m in r["moves"]]
        commands.extend(["!"+START,*line[:-2],f"? {CAPS[0]} 0",*line[-2:],"?"])
    return ("\n".join(commands)+"\n").encode()


def observe(root,block,arm,commands):
    t = time.monotonic()
    proc = subprocess.run([root/arm,str(CAPS[1])],input=commands,capture_output=True)
    seconds = round(time.monotonic()-t,3)
    answers = proc.stdout.decode().splitlines()
    event = None
    if proc.stderr:
        f = DATA/f"{block}-{arm}.gz"
        with f.open("xb") as out:
            out.write(gzip.compress(proc.stderr,compresslevel=4,mtime=0))
        event = digest(f)
    work = sum(int(l.split()[-1]) for l in answers if l and len(l.split())>=4 and l.split()[-1].isdecimal())
    print(block,arm,proc.returncode,len(answers),work,seconds,flush=True)
    return dict(code=proc.returncode,lines=answers,events=event,work=work,seconds=seconds)


def collect(block):
    out = DATA/f"{block}.json"
    assert not out.exists() and not any(DATA.glob(block+"-*.gz"))
    if block=="transfer":
        import footprint_route
        footprint_route.audit()
    start = time.monotonic()
    commands = stream(panel(block))
    rec = dict(inputs=pins(),fields=FIELDS,checks=AUDIT,event=EVENT,caps=list(CAPS))
    if block=="transfer":
        rec["seal"] = digest(DATA/"seal.json")
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        root = Path(tmp)
        rec["builds"] = compile_all(root,RUNS)
        if block=="transfer":
            assert rec["builds"]==load(DATA/"design.json")["builds"]
        with ThreadPoolExecutor(5) as pool:
            runs = dict(zip(RUNS,pool.map(lambda a:observe(root,block,a,commands),RUNS),strict=True))
    rec.update(runs=runs,work=sum(v["work"] for v in runs.values()),seconds=round(time.monotonic()-start,3))
    save(out,rec)
    for arm,v in runs.items():
        assert not v["code"] and len(v["lines"])==2*SIZE and bool(v["events"])==(arm in ARMS),arm
        if arm in ARMS:
            assert v["lines"]==runs["plain" if arm=="G" else "fast"+arm]["lines"],arm
    assert rec["work"]<=SIZE*len(RUNS)*sum(CAPS)
    print(block,rec["work"],rec["seconds"],digest(out))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in (["design"],["transfer"]):
        raise SystemExit("footprint_data.py design|transfer with assertions")
    collect(sys.argv[1])
