"""Collect causal writer features or evaluate fixed shadows. See TRANSFER.md."""
import argparse
import gzip
import json
import subprocess
from frozen import HERE, OUT, SRC, R, FLAGS, archive, sha, snapshot, sub
from host import base_source

WORK=OUT/"transfer"


def split():
    with gzip.open(R/"referee/starts.jsonl.gz","rt") as f:
        fam={r["id"]:r["cluster"] for r in map(json.loads,f) if r["id"]<256}
    used={fam[i] for i in range(32)}
    test=[]
    for i in range(32,256):
        if fam[i] not in used:
            test.append(i)
            used.add(fam[i])
        if len(test)==16: break
    assert test==[32,33,34,35,36,37,39,40,42,43,44,45,46,47,50,51]
    return fam,list(range(8)),test


def source():
    c=base_source()
    c=sub(c,'#include "pr_history.inc"',(SRC/"pr_history.inc").read_text()+'\n#include "transfer.h"\n')
    c=sub(c,'#include "cr_eval.inc"',(SRC/"cr_eval.inc").read_text())
    c=sub(c,"    Board b; board_set_startpos",
          '    trace=fopen(argv[3],"w"); assert(trace);\n    Board b; board_set_startpos')
    c=sub(c,'if (!strncmp(input, "quit", 4)) break;',
          'if (!strncmp(input, "quit", 4)) { end_trace(); break; }')
    c=sub(c,'if (!strncmp(input, "new", 3)) { forget();',
          'if (!strncmp(input, "new", 3)) { reset_trace(); forget();')
    c=sub(c,"    return g_ram_mode ? corrected(b, ply, vq) : vq;",
          "    sample_reader(b,ply,vq,beta,0,0,0,NULL);\n    return g_ram_mode ? corrected(b, ply, vq) : vq;")
    c=sub(c,"    int raw = SCORE_NONE, eval = SCORE_NONE;",
          "    Snapshot before;\n    int raw = SCORE_NONE, eval = SCORE_NONE;")
    c=sub(c,"            improving = eval > path[ply-2].eval;",
          "            capture_view(&before,b,ply,raw,eval);\n            improving = eval > path[ply-2].eval;")
    c=sub(c,"        if (depth <= 6 && abs(beta)", """
        if (raw!=SCORE_NONE && depth<=2 && abs(beta)<SCORE_MATE_IN_MAX &&
            !(entry && proves_bound(entry,stored,eval-1,eval+1)))
            sample_reader(b,ply,raw,beta,depth,entry ? TT_FLAG(entry):0,stored,&before);
        if (depth <= 6 && abs(beta)""")
    c=sub(c,"        int ref = g_ram_mode ? eval : raw;",
          "        note_result(&before,b,ply,n.depth,flag,raw,n.best);\n        int ref = g_ram_mode ? eval : raw;")
    return c


def compile_trace(tag):
    snapshot()
    WORK.mkdir(exist_ok=True)
    code=WORK/(tag+".c")
    exe=WORK/(tag+".exe")
    text=source()
    flags=["-DFIT_TRACE"] if tag=="dev" else []
    if tag=="check":
        flags=["-Dmain=player_main","-DSYNTHETIC"]
        text+='\n#undef main\n#include "transfer_check.h"\n'
    code.write_text(text)
    subprocess.run(["gcc","-std=gnu11",*FLAGS,"-DTRANSFER",*flags,"-I",WORK,"-I",HERE,
                    "-I",SRC/"simple","-I",SRC/"engine",code,
                    *(SRC/"engine"/(v+".c") for v in ("board","movegen","nnue")),
                    "-static","-Wl,--stack,33554432","-o",exe],check=True)
    return exe


def collect(train):
    fam,dev,test=split()
    ids=dev if train else test
    tag="dev" if train else "test"
    print(tag,ids,"families",[fam[i] for i in ids],flush=True)
    exe=compile_trace(tag)
    commands,expected=[],[]
    for i in ids:
        cap,cmd,exp=archive(65,i,1)
        assert cap==64000
        commands+=cmd
        expected+=exp
    pending=WORK/(tag+".pending")
    output=WORK/(tag+".tsv")
    run=subprocess.run([exe,str(cap),"H+RC32+E",pending],text=True,capture_output=True,
                       input="\n".join([*commands,"quit",""]))
    if run.returncode: raise RuntimeError((run.returncode,run.stderr))
    actual=run.stdout.splitlines()
    assert actual[0]=="ready" and len(actual)==len(expected)+1
    for j,(a,e) in enumerate(zip(actual[1:],expected)):
        if e is not None and json.loads(a)!=e: raise ValueError((j,a,e))
    pending.replace(output)
    summary={"ids":ids,"cap":cap,"turns":len(expected)-2*len(ids),
             "counts":sum(e[3] for e in expected if e),"trace":sha(output),"stats":run.stderr}
    if not train:
        summary["table"]=sha(WORK/"multipliers.h")
    (WORK/(tag+".json")).write_text(json.dumps(summary,indent=2))
    print(summary,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("phase",choices=("dev","test","check"))
    phase=p.parse_args().phase
    if phase=="check":
        subprocess.run([compile_trace("check")],check=True)
    else:
        collect(phase=="dev")
