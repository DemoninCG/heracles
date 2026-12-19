#!/usr/bin/env python3
"""D12b: audit every refusal in the predeclared epoch/ply scope, never act on one."""
from collections import Counter
from pathlib import Path
import hashlib
import shutil
import subprocess
import sys

from refusals import (GOLDEN, HERE, OUT, ROOT, digest, edit, instrument, late_lines,
                      load, save, union, verify)


def extend(eng):
    shutil.copyfile(HERE/"evidence.h",eng/"evidence.h")
    path = eng/"refusals.h"
    text = edit(path.read_text(),"} Refusal;","""    unsigned opaque, queries, positive, imports, lost, added, external, intersects, alias, resident;
} Refusal;""")
    text = edit(text,"r->kind=6;\n    }","r->kind=6;\n    }\n    recheck(r,b,e);")
    text = edit(text,"static void refused(",'#include "evidence.h"\nstatic void refused(')
    text = edit(text,"r->score,r->alpha,r->beta);","r->score,r->alpha,r->beta);\n    report_tree(r,now);")
    path.write_text(edit(text,",s,alpha,beta};",",s,alpha,beta,0,0,0,0,0,0,0,0,0,0};"))
    path = eng/"tt.c"
    anchor = "    remember_score(slot,board,ply);"
    path.write_text(edit(path.read_text(),anchor,anchor+"\n    publish(slot,board,ply);"))
    path = eng/"search.c"
    text = edit(path.read_text(),"    next_epoch(b);","    next_epoch(b);\n    new_dag();")
    for mark,n,extra in [
        ("PROOF_START(ply);",3,"current[ply]=(Tree){0};"),
        ("PROOF_TT(ply, tte);",3,"import_tree(ply,b,tte);"),
        ("tt_proof_draw(b, ply);",1,"current[ply].draw=1;"),
        ("audit_null(ply);",1,"current[ply]=(Tree){.opaque=PASS_PATH};"),
    ]:
        assert text.count(mark)==n
        text = text.replace(mark,mark+" "+extra)
    for cond in ["if (q_in_chk) ",""]:
        mark = f"PROOF({cond}tt_proof_edge(b, ply, sc >= beta);)"
        text = edit(text,mark,mark+f"\n                {cond}retain(b,m,ply,sc>=beta);")
    path.write_text(text)
    path = eng.parent/"probe.c"
    mark = '        fprintf(stderr,"R %u\\n",epoch);'
    path.write_text(edit(path.read_text(),mark,
        '        fprintf(stderr,"W %u %u %u %u\\n",merges,real_writes,publications,grafts);\n'+mark))


def summarize(events,counts,nodes,examples,root):
    groups = {}
    row = Counter(nodes=nodes,roots=1)
    row.update(dict(zip(["merges","writes","publications","grafts"],counts,strict=True)))
    for e,t in events:
        a,b,opaque,q,pos,imports,lost,added,external,intersects,alias,resident = t
        assert e[:2]==[a,b] and 0<a<=b<=nodes
        row.update(reads=q,positives=pos,insertions=added,removals=lost)
        exact = not (opaque or lost or added)
        strict = not (opaque or external or intersects)
        hashed = not (opaque or external or alias)
        assert not strict or exact
        assert not hashed or strict
        for key,condition in [
            ("eligible",True),("pass",opaque&1),("clock",opaque&2),("import",opaque&4),
            ("changed_import",opaque&8),("opaque",opaque),("replayed",not opaque),
            ("grafted",imports),("inserted",added),("lost",lost),("external",external),
            ("identical",exact and e[3]==5),("different",exact and e[3]==6),
            ("exact",exact),("sets",strict),("hashed",hashed),("compact",hashed and resident)
        ]:
            g = groups.setdefault(key,[])
            if condition:
                g.append(e)
                if key not in examples or b-a>examples[key][1][1]-examples[key][1][0]:
                    examples[key]=(root,e,t)
    for label,group in groups.items():
        row[label+"_covered"] = union(group)
        row[label+"_count"] = len(group)
        row[label+"_censored"] = sum(e[2] for e in group)
    return row


def replay(dst,name,lines,host):
    base = load(HERE/"pilot/refusals.json")[name]
    run = subprocess.run([dst/"observe","102400"],input="\n".join(lines)+"\n",
                         text=True,capture_output=True)
    raw = dst/(name+".log")
    raw.write_text(run.stderr)
    run.check_returncode()
    assert run.stdout.splitlines()==host
    previous = hashlib.sha256()
    events,rows,examples = [],[],{}
    counts = awaiting = None
    for line in run.stderr.splitlines(keepends=True):
        if not line.startswith(("T ","W ")):
            previous.update(line.encode())
        if line.startswith("E "):
            assert awaiting is None
            e = [int(x,16 if i==7 else 10) for i,x in enumerate(line.split()[1:])]
            if e[3]>=5:
                awaiting=e
        elif line.startswith("T "):
            assert awaiting
            events.append((awaiting,list(map(int,line.split()[1:]))))
            awaiting=None
        elif line.startswith("W "):
            counts = list(map(int,line.split()[1:]))
        elif line.startswith("R "):
            assert awaiting is None and counts is not None
            nodes = int(host[len(rows)].split()[-1])
            row = summarize(events,counts,nodes,examples,len(rows))
            assert [row[k] for k in ("eligible_count","eligible_covered")]==base["per_root"][len(rows)][3:5]
            rows.append(row)
            events,counts = [],None
    assert not events and len(rows)==len(host)
    assert previous.hexdigest()==base["raw_sha256"]
    totals = {}
    for subset in ["all","even","odd"]:
        data = Counter()
        for i,row in enumerate(rows):
            family = i//3 if name=="late" else i if i<32 else 32+(i-32)//3
            if subset=="all" or family%2==int(subset=="odd"):
                data.update(row)
        totals[subset] = dict(data)
        print(name,subset,{k:round(100*data[k+"_covered"]/data["nodes"],4)
                           for k in ["eligible","exact","identical","sets","hashed","compact"]})
    keys = ["nodes"]+[k+"_covered" for k in ("eligible","opaque","identical","different",
                                            "exact","sets","hashed","compact")]
    return dict(totals=totals,examples=examples,raw_sha256=digest(raw),
                replay=previous.hexdigest(),columns=keys,per_root=[[r[k] for k in keys] for r in rows])


def main(name,dst,target):
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    verify(name,"SprintAD")
    dst.mkdir(parents=True,exist_ok=False)
    instrument(OUT/name,dst,extend)
    ordinary = load(GOLDEN/"SprintAD.json")["suites"][0]
    late = load(GOLDEN/"late.json")
    save(target,dict(observer=digest(dst/"observe"),lock=digest(HERE/"pilot/evidence.md"),
                     example="root0, D12 event, [start end opaque_bits queries positive imports lost added external intersects alias resident]",
                     ordinary=replay(dst,"ordinary",ordinary["lines"],ordinary["host"]),
                     late=replay(dst,"late",late_lines([m.split() for m in late["moves"]]),
                                 late["SprintAD"]["host"])))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    main(sys.argv[1],Path(sys.argv[2]).resolve(),Path(sys.argv[3]))
