#!/usr/bin/env python3
"""D42. Replay active KD2:1 with a full proof observer and a separate compact build."""
from concurrent.futures import ThreadPoolExecutor
import gzip
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import orbit_keys
import short_roots
from bridge import HERE, PILOT, SETS, digest, edit, fixtures, load, save
from threshold_build import HOME, checked
from threshold_trace import CC

LOCK = PILOT/"wake.md"
DATA = PILOT/"wake"
PRIOR = PILOT/"orbit"
STATS = ("denied direct eligible tested lookups D grants coarse stores imports old_imports "
         "linked_stores linked_imports regrants old_grants protected edges visited").split()
GRANT = ("at slot serial age linked ply depth stored_depth flag raw score alpha beta key side rights "
         "root game barrier clock source word span coarse known").split()
BASE = "at end stopped slot serial beta score returned".split()


def pins():
    assert digest(LOCK)=="7fd85ea44ff1d7a677df33a09d49df922e345e46d476217a5fe6ab959ecd676e"
    assert digest(PRIOR/"result.json")=="a6679925349457b9aaede5b022783ca6d1113a9ec07c1715665aa5444f27567d"
    assert digest(PILOT/"threshold/result.json")=="7c768ce6259f2e11d945350fc516e1946ca525c28aeca25d84847afb27f7e514"
    prev = load(PRIOR/"result.json")
    assert prev["advance"] and prev["picks"]["primary"]=="KD2:1" and prev["seal"]==digest(PRIOR/"seal.json")
    paths = [LOCK,PILOT/"wake-launch.md",Path(__file__),HERE/"wake.h",HERE/"wake_tree.h",HERE/"wake_check.h",HERE/"wake_cases.c",
             HERE/"orbit_tree.h",HERE/"orbit_keys.h",HERE/"orbit_keys.py",HERE/"short_roots.py",
             HERE/"threshold_build.py",HERE/"threshold_trace.py",HOME/"trials/probe.c",
             HOME/"trials/proofcheck.h",PRIOR/"result.json",PRIOR/"seal.json",PILOT/"threshold/result.json",
             PILOT/"threshold/G.json",PILOT/"threshold/G-jit.json"]
    return {str(f.relative_to(HOME)):digest(f) for f in paths}


def shadow(eng):
    for name in ("orbit_tree.h","wake_tree.h","wake_check.h"):
        shutil.copyfile(HERE/name,eng/name)
    s = (HOME/"trials/proofcheck.h").read_text()
    s = edit(s,"static void audit_clear(",'#include "wake_tree.h"\nstatic void audit_clear(')
    for line,extra in (
        ("memset(audit_stack+p, 0, sizeof *audit_stack);","branch[p]=inherited[p]=0;"),
        ("audit_stack[p] = *audit_slot(e);","import_tree(p,e);"),
        ("audit_stack[p] = audit_stack[p+1];","branch[p]=inherited[p]=0;"),
        ("if (cut) audit_clear(p);","grow(b,p);")
    ):
        s = edit(s,line,line+"\n    "+extra)
    (eng/"proofcheck.h").write_text(s)
    path = eng/"tt.c"
    line = "| (flag & 3u));"
    s = edit(path.read_text(),line,line+"\n    publish_tree(board,slot,ply);")
    path.write_text(edit(s,"            slot->move = move;","""            ownership(slot);
            ++stats[PROTECTED];
            slot->move = move;"""))


def policy(engine,observed):
    s = (engine/"search.c").read_text()
    # KD2 only. There is no T lookup, so omit construction of its table.
    tables = (HERE/"orbit_keys.h").read_text().split("    for (unsigned mask=")[0]+"}\n"
    tables = edit(tables,"static uint16_t orbit_pair[4096];","")
    s = edit(s,"/* Logical requests start here. */",tables+(HERE/"wake.h").read_text())
    s = edit(s,"    tt_new_age();","    wake_root_rights=b->castle;\n    tt_new_age();")
    if observed:
        shadow(engine)
        signature = "Score ab_entry(Board * b, Score alpha, Score beta, int ply, int16_t depth, int16_t in_chk, int allow_null)"
        inner = signature.replace("ab_entry(","wake_ab(Offer *offer, ")
        s = edit(s,signature+"\n{",f"""#include "wake_check.h"
static {inner};
{signature}
{{
    Offer record={{0}};
    Score s=wake_ab(&record,b,alpha,beta,ply,depth,in_chk,allow_null);
    finish_offer(record,s);
    return s;
}}
static {inner}
{{""")
        action = """            int yes=examine(offer,b,tte,ply,depth,pv_node,alpha,beta);
            assert(yes==wake_cut(b,tte,ply,depth,pv_node,alpha,beta));
            if (WAKE_LIVE && yes) {
                PROOF_TT(ply,tte);
                inherited[ply]=1;
                assert(tt_proof[ply]==tte->context);
                return (Score)offer->score;
            }"""
    else:
        action = """            if (wake_cut(b,tte,ply,depth,pv_node,alpha,beta)) {
                PROOF_TT(ply,tte);
                return tt_score_to_search(tte->score,ply);
            }"""
    mark = "        if (!tt_usable(tte, b)) {"
    (engine/"search.c").write_text(edit(s,mark,mark+"\n"+action))


def prepare(src,dst,observed):
    eng = dst/"engine"
    shutil.copytree(src/"heracles/engine",eng)
    policy(eng,observed)
    code = (HOME/"trials/probe.c").read_text()
    marker = "    board_init_tables();"
    code = edit(code,marker,marker+"\n    orbit_tables();")
    if observed:
        code = edit(code,"    orbit_tables();","""    orbit_tables();
    assert(argc==3);
    FILE *expected=fopen(argv[2],"rb");
    assert(expected && fread(reach,1,sizeof reach,expected)==sizeof reach);
    assert(fgetc(expected)==EOF && !fclose(expected));""")
        code = edit(code,"    (void)t;","    (void)t;\n    snapshot(d,n);")
        code = edit(code,"        search_go(&b, &lim, &res);","""        ++turn;
        memset(stats,0,sizeof stats);
        search_go(&b, &lim, &res);
        snapshot(0,res.nodes);""")
    main = dst/"probe.c"
    main.write_text(code)
    files = [main,eng/"search.c",eng/"tt.c"]
    if observed:
        files.append(eng/"proofcheck.h")
    return {f.name:digest(f) for f in files}


def compile_exe(src,dst,arm):
    dst.mkdir()
    meta = prepare(src,dst,arm!="compact")
    inc = ["-I",dst/"engine"]
    flags = [] if arm=="compact" else ["-DAUDIT_PROOF","-DWAKE_LIVE="+str(int(arm=="live"))]
    path = dst/"run"
    subprocess.run([*CC,*flags,*inc,dst/"probe.c","-o",path],check=True)
    return dict(sources=meta,flags=CC+flags,binary=digest(path))


def boundary(src,tmp):
    dst = tmp/"test"
    dst.mkdir()
    prepare(src,dst,False)
    subprocess.run([*CC,"-I",dst/"engine",HERE/"wake_cases.c","-o",dst/"cases"],check=True)
    return subprocess.check_output([dst/"cases"],text=True).strip()


def observe(dst,name,arm):
    case = fixtures()[name]
    args = [dst/"run",str(case["nodes"])]
    if arm!="compact":
        args.append(dst.parent/"reach")
    begin = time.monotonic()
    run = subprocess.run(args,input=("\n".join(case["lines"])+"\n").encode(),capture_output=True)
    seconds = round(time.monotonic()-begin,3)
    if run.returncode:
        raise RuntimeError((arm,name,run.stderr[-600:]))
    lines = run.stdout.decode().splitlines()
    assert len(lines)==len(case["host"])
    if arm=="baseline":
        assert lines==case["host"]
    events = None
    if arm=="compact":
        assert not run.stderr
    else:
        path = DATA/f"{arm}-{name}.gz"
        with path.open("xb") as f:
            f.write(gzip.compress(run.stderr,compresslevel=5,mtime=0))
        events = digest(path)
    work = sum(int(l.split()[-1]) for l in lines)
    print(arm,name,work,"counts",seconds,"s",flush=True)
    return dict(lines=lines,work=work,seconds=seconds,events=events)


def collect(baseline):
    if not baseline:
        from wake_score import audit
        audit()
    start = time.monotonic()
    inp = pins()
    short_roots.check(fixtures())
    index,_,_ = orbit_keys.read()
    src,_ = checked("G")
    if baseline:
        DATA.mkdir(exist_ok=False)
    dest = DATA/("baseline.json" if baseline else "active.json")
    assert not dest.exists()
    arms = ("baseline",) if baseline else ("live","compact")
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        root = Path(tmp)
        (root/"reach").write_bytes(index.tobytes())
        record = dict(inputs=inp,stats=STATS,base=BASE,grant=GRANT,reach=digest(root/"reach"))
        if baseline:
            record["boundary"] = boundary(src,root)
        else:
            record["seal"] = digest(DATA/"seal.json")
        with ThreadPoolExecutor(4) as pool:
            results = pool.map(lambda a:compile_exe(src,root/a,a),arms)
            builds = dict(zip(arms,results,strict=True))
            if not baseline:
                assert builds["live"]["sources"]==load(DATA/"baseline.json")["builds"]["baseline"]["sources"]
            jobs = [(arm,s) for arm in arms for s in SETS]
            futures = [pool.submit(observe,root/a,s,a) for a,s in jobs]
            for (a,s),f in zip(jobs,futures,strict=True):
                builds[a][s]=f.result()
        record["builds"] = builds
        if not baseline:
            for k in SETS:
                assert builds["live"][k]["lines"]==builds["compact"][k]["lines"]
        record["seconds"] = round(time.monotonic()-start,3)
    save(dest,record)
    print(dest,digest(dest),record["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in (["baseline"],["active"]):
        raise SystemExit("use wake_data.py baseline|active with assertions")
    collect(sys.argv[1]=="baseline")
