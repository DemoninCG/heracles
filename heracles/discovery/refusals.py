#!/usr/bin/env python3
"""D12. Count even impossible rescues as an early upper screen on the frozen search."""
from collections import Counter
from pathlib import Path
import shutil
import subprocess
import sys

from census import GOLDEN, HERE, HOME, OUT, ROOT, digest, edit, late_lines, union, verify
from round import save
from score import load

LABELS = ["all","other_turn","other_ply","reset_or_pass","incomplete","identical",
          "different","eligible","even_if_incomplete"]


def instrument(src,dst,extend=None):
    eng = dst/"engine"
    shutil.copytree(src/"heracles/engine",eng)
    shutil.copyfile(HOME/"trials/proofcheck.h",eng/"proofcheck.h")
    shutil.copyfile(HERE/"refusals.h",eng/"refusals.h")
    tt = (eng/"tt.c").read_text()
    tt = edit(tt,"int tt_init_buf(",'#include "refusals.h"\nint tt_init_buf(')
    tt = edit(tt,"    slot->key       = key;",
              "    remember_score(slot,board,ply);\n    slot->key       = key;")
    (eng/"tt.c").write_text(tt)
    search = (eng/"search.c").read_text()
    sig = ("static Score alphabeta(Board *b, int depth, Score alpha, Score beta, "
           "int ply, int allow_null, int in_chk)")
    inner = sig.replace("alphabeta(","ab_seen(Refusal *event, ")
    search = edit(search,sig+"\n{",f"""{inner};
{sig}
{{
    Refusal event = {{0}};
    Score result = ab_seen(&event,b,depth,alpha,beta,ply,allow_null,in_chk);
    refused_end(&event,g_ctx.nodes,g_ctx.stopped);
    return result;
}}
{inner}
{{""")
    search = edit(search,"    tt_new_age();","    tt_new_age();\n    next_epoch(b);")
    mark = "        if (!tt_usable(tte, b)) {"
    search = edit(search,mark,mark+
                  "\n            refused(event,b,tte,g_ctx.nodes,ply,depth,pv_node,alpha,beta);")
    (eng/"search.c").write_text(search)
    marker = "        search_go(&b, &lim, &res);"
    (dst/"probe.c").write_text(edit((HOME/"trials/probe.c").read_text(),marker,
                                    marker+'\n        fprintf(stderr,"R %u\\n",epoch);'))
    if extend:
        extend(eng)
    subprocess.run(["gcc","-O3","-Wall","-Wextra","-std=c99","-DTT_PROOF=2","-DFAST_PROOF",
                    "-DAUDIT_PROOF","-I",eng,dst/"probe.c","-o",dst/"observe"],check=True)


def replay(dst,name,lines,host):
    run = subprocess.run([dst/"observe","102400"],text=True,input="\n".join(lines)+"\n",
                         capture_output=True)
    raw = dst/(name+".log")
    raw.write_text(run.stderr)
    run.check_returncode()
    assert run.stdout.splitlines()==host
    events,rows,witnesses = [],[],[]
    for line in run.stderr.splitlines():
        if line.startswith("E "):
            event = [int(x,16 if i==7 else 10) for i,x in enumerate(line.split()[1:])]
            assert len(event)==11 and 1<=event[3]<=6
            events.append(event)
        elif line.startswith("R "):
            assert int(line[2:])==len(rows)+1
            nodes = int(host[len(rows)].split()[-1])
            assert all(0<e[0]<=e[1]<=nodes for e in events)
            row = dict(nodes=nodes,roots=1)
            groups = [events]+[[e for e in events if e[3]==k] for k in range(1,7)]
            eligible = groups[5]+groups[6]
            groups += [eligible,groups[4]+eligible]
            for label,group in zip(LABELS,groups,strict=True):
                row[label+"_count"] = len(group)
                row[label+"_covered"] = union(group)
            row.update(censored=sum(e[2] for e in eligible),
                       raw=sum(e[1]-e[0] for e in eligible))
            assert row["eligible_covered"]<=row["even_if_incomplete_covered"]<=row["all_covered"]<=nodes
            if eligible:
                witnesses.append((len(rows),max(eligible,key=lambda e:e[1]-e[0])))
            rows.append(row)
            events = []
        elif line.startswith("depth:"):
            break
        else:
            raise ValueError(line)
    assert len(rows)==len(host) and not events
    totals = {}
    for subset in ["all","even","odd"]:
        data = Counter()
        for i,row in enumerate(rows):
            family = i//3 if name=="late" else i if i<32 else 32+(i-32)//3
            if subset=="all" or family%2==int(subset=="odd"):
                data.update(row)
        totals[subset] = dict(data)
        print(name,subset,dict(data),round(100*data["eligible_covered"]/data["nodes"],5))
    keys = ["nodes","all_count","all_covered","eligible_count","eligible_covered",
            "identical_covered","different_covered","even_if_incomplete_covered","censored"]
    return dict(totals=totals,max_examples=witnesses,raw_sha256=digest(raw),
                columns=keys,per_root=[[r[k] for k in keys] for r in rows])


def main(name,dst,result):
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    verify(name,"SprintAD")
    dst.mkdir(parents=True,exist_ok=False)
    instrument(OUT/name,dst)
    ordinary = load(GOLDEN/"SprintAD.json")["suites"][0]
    late = load(GOLDEN/"late.json")
    save(result,dict(observer=digest(dst/"observe"),lock=digest(HERE/"pilot/refusals.md"),
                     example="root0, [start end stopped kind ply depth flag key48 score alpha beta]",
                     kinds=LABELS[1:7],
                     ordinary=replay(dst,"ordinary",ordinary["lines"],ordinary["host"]),
                     late=replay(dst,"late",late_lines([m.split() for m in late["moves"]]),
                                 late["SprintAD"]["host"])))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    main(sys.argv[1],Path(sys.argv[2]).resolve(),Path(sys.argv[3]))
