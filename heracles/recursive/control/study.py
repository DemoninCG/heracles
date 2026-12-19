"""R05: matched continuations of a live principal-variation node in X01."""
import json
import multiprocessing as mp
import subprocess as sp
import sys
import time

from common import ROOT, OUT, SOURCE, TMP, digest, lab, pins, save
from lab import edit
from price import read

EXE=TMP/"study"
AFTER="""                            break;
                        }
                    }
                }

                if (!is_tact)"""
ELIGIBLE="""ply>0 && depth>=3 && depth<12 && sc<SCORE_MATE_IN_MAX && sc>-SCORE_MATE_IN_MAX"""
HOOK="""
                        if (study && !event.id && ELIGIBLE) {
                            event.id=++serial; event.start=node_count();
                            event.rank=rank_event(b->hash ^ (event.id * 2654435761u) ^ event.start);
                            event.hash=b->hash; event.hi=b->hash_hi;
                            event.depth=depth; event.ply=ply; event.order=legal;
                            event.iteration=g_ctx.root_depth; event.check=in_chk;
                            event.improving=improving; event.tactical=is_tact!=0;
                            event.tt=tt_move==m; event.phase=b->phase;
                            event.score=sc; event.alpha=orig_alpha; event.beta=beta;
                            event.eval=eval; event.stat=static_eval; event.move=m;
                            assert(pv_node && sc<beta && sc>orig_alpha);
                            if (selected(&event)) {
                                assert(!memcmp(&event,&chosen,sizeof event));
                                g_ctx.lim.max_nodes=0; /* finish even if slower */
                                if (study==3) depth--;
                            }
                        }"""

DRIVER=r"""
static Tail branch(int mode)
{
    serial=caught=0;
    study=mode;
    fork_search();
    assert(caught);
    return answer;
}

static void probe(void)
{
    snapshot();
    study=1;
    serial=complete=0;
    SearchResult r=fork_search();
    printf("["); show(r); printf(",%u,%u",serial,complete);
    if (complete) {
        Raise e=chosen;
        int parity=!(e.hash & 15);
        if (parity) {
            Tail z=branch(2);
            assert(z.work==normal.work && z.score==normal.score && z.move==normal.move);
        }
        Tail v=branch(3);
        printf(",[%u,%u,%u,%u,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d]",
               e.id,e.rank,e.start,e.hash,e.hi,e.depth,e.ply,e.order,e.iteration,
               e.check,e.improving,e.tactical,e.tt,e.phase,e.score,e.alpha,e.beta,e.eval,e.stat,e.move);
        printf(",[%d,%d,%u],[%d,%d,%u],%d",normal.move,normal.score,normal.work,
               v.move,v.score,v.work,parity);
    }
    puts("]");
    study=0;
    restore();
}
"""


def implant(s,hook):
    return edit(s,AFTER,AFTER.replace("break;\n                        }","break;\n                        }"+hook))


def driver(probe,inc):
    # Identical warm restore, historical turn reader and result serialization.
    src=(lab.HERE/"trace.c").read_text()
    return (src[:src.index("enum { LIMIT")] + """enum { BYTES=2097152 };
#include "eval.c"
#include "tt.c"
#include "book.c"
""" + inc + "\n" + src[src.index("/* This driver"):src.index("static SearchResult fork_search")] +
        probe + "\n" + src[src.index("int main(void)"):])


def build():
    locks=pins()
    s=implant((SOURCE/"search.c").read_text(),HOOK.replace("ELIGIBLE",ELIGIBLE))
    s=edit(s,"int pv_node = (beta - alpha > 1);","Raise event={0}; int pv_node = (beta - alpha > 1);")
    s=edit(s,"g_ctx.child_best[ply] = best_move;","""g_ctx.child_best[ply] = best_move;
    if (event.id) {
        finish(&event,best_move,best_score,node_count());
        if (selected(&event)) g_ctx.stopped=1;
    }""")
    x=(lab.HERE/"trace.c").read_text()
    probe="""static SearchResult fork_search(void)
{
    SearchLimits l={.max_nodes=16384};
    SearchResult r;
    restore();
    search_go(&live,&l,&r);
    return r;
}
""" + x[x.index("static void show"):x.index("static void site")]+DRIVER
    f=TMP/"study.c"
    f.write_text(driver(probe,(ROOT/"tail.h").read_text()+"\n"+s))
    lab.compile_c("control/study",f,SOURCE)
    return locks | {p.name:digest(p) for p in [ROOT/"R05.md",ROOT/"tail.h",ROOT/"study.py",f,EXE]}


def collect(job):
    cmds,rows=job
    ans=sp.check_output([EXE],input=cmds,text=True).splitlines()
    return [r[:3]+json.loads(v) for r,v in zip(rows,ans,strict=True)]


def verify(rows,split):
    for v,r in zip(rows,read(split),strict=True):
        assert r[:3]==v[:3] and r[5]==v[3] and v[4]>=v[5]
        if v[5]:
            e,a,b=v[6:9]
            assert len(e)==20 and 0<e[0]<=v[4] and 3<=e[5]<=11 and e[6]>0
            assert e[2]+a[2]<=v[3][-1] and e[15]<e[14]<e[16]
            for m,s,w in (a,b):
                assert s>=e[14] and (m==e[19])==(s==e[14]) and w>=0
        else:
            assert len(v)==6
    active=[r for r in rows if r[5]]
    return dict(forks=len(rows),calls=sum(r[4] for r in rows),complete=sum(r[5] for r in rows),
                samples=len(active),zeros=sum(r[9] for r in active),
                changed=sum(r[7][:2]!=r[8][:2] for r in active),
                normal=sum(r[7][2] for r in active),reduced=sum(r[8][2] for r in active))


if __name__=="__main__":
    locks=build()
    workers=int(sys.argv[1])
    for split in sys.argv[2:]:
        start=time.monotonic()
        todo=list(lab.histories(split))
        with mp.Pool(workers) as pool:
            rows=[r for part in pool.map(collect,todo,chunksize=2) for r in part]
        meta=verify(rows,split)
        print(split,meta)
        save(OUT/(split+"-tail.json.gz"),dict(inputs=locks,meta=meta,workers=workers,
             seconds=round(time.monotonic()-start,3),warm=sum(t[0].count("?") for t in todo),rows=rows))
