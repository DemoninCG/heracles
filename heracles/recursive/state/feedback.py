"""R16. Measure off-policy versus deployed reduction disagreements and first divergences."""
from collections import Counter
import json
import subprocess as sp
import statistics

from inputs import (HERE, LEDGER, MODEL, OUT, SOURCE, WORK, c_of, digest, driver, edit,
                    install, jobs, lab, load, save, scope)
from automata import execute
from policy import compact, pins, write

PAIRS=((0,1),(0,2),(1,2))
HIST="R -= (int)(hval >> 11);"


def routed():
    s=install(None,None,"")
    s=edit(s,"} SearchCtx;","    uint8_t packed[4096];\n} SearchCtx;")
    marker="static inline void learn_reply"
    s=edit(s,marker,(OUT/"byte.h").read_text()+"\n"+(HERE/"feedback.h").read_text()+"\n"+marker)
    s=edit(s,"    update_history(&row->value[t], bonus);","""    update_history(&row->value[t], bonus);
    rc_write(&g_ctx.packed[64*(row-g_ctx.reply)+t],prior>>4,tag&15,bonus);""")
    s=edit(s,"    memset(g_ctx.reply, 0, sizeof(g_ctx.reply));","""    memset(g_ctx.reply, 0, sizeof(g_ctx.reply));
    memset(g_ctx.packed,0,sizeof g_ctx.packed);""")
    s=edit(s,"g_ctx.reply[f].value[t] /= 4;","g_ctx.reply[f].value[t] /= 4;\n        rc_age(g_ctx.packed);")
    return edit(s,HIST,"""if (strategy>=0 && eligible) {
                                    int c=reply_value(row,prior,moved_pc,m);
                                    int x=rc_read(g_ctx.packed[64*(row-g_ctx.reply)+MV_TO64(m)],prior>>4,moved_pc);
                                    R-=record_adjustment(hval,R-child_chk,depth-2,c,x,ply,m,b->hash,b->hash_hi);
                                } else """+HIST)


PROBE=r"""
static unsigned d8;
static void info(int d,Score score,uint32_t n,uint32_t t,HMove m)
{
    (void)score; (void)t; (void)m;
    if (d==8) d8=n;
}
static void go(void)
{
    SearchLimits lim={.max_nodes=98304,.info_fn=info};
    SearchResult r;
    d8=0;
    search_go(&live,&lim,&r);
    Undo undo;
    assert(r.best_move && make_move(&live,r.best_move,&undo));
    unmake_move(&live,&undo);
    char u[8];
    move_to_str(r.best_move,u);
    printf("[\"%s\",%d,%d,%u,%u]",u,r.score,r.depth,r.nodes,d8);
}
static void probe(void)
{
    snapshot();
    printf("[");
    for (strategy=0;strategy<3;strategy++) {
        restore();
        memset(&counts,0,sizeof counts);
        printf("%s[",strategy ? "," : "");
        go();
        printf(",%u",counts.queries);
        for (int k=0;k<3;k++) {
            First f=counts.first[k];
            printf(",[%u,%u,",counts.small[k],counts.large[k]);
            if (f.serial)
                printf("[%u,%u,%u,%u,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d]",
                        f.serial,f.node,f.hash,f.hi,f.ply,f.move,f.h,f.r,f.cap,
                        f.dense,f.compact,f.reductions[0],f.reductions[1],f.reductions[2]);
            else printf("null");
            printf("]");
        }
        printf("]");
    }
    puts("]");
}
"""


def builds():
    q=PROBE[:PROBE.index("static void probe(void)")]+"""
static void probe(void)
{
    snapshot();
    restore();
    started=1;
    go();
    putchar('\\n');
}
"""
    s=edit(compact(),"eligible = row &&","eligible = started && row &&")
    src={"feedback":driver(PROBE,routed()),"standalone":driver(q,"static int started;\n"+s)}
    files={p.name:digest(p) for p in (HERE/"feedback.py",HERE/"feedback.h",LEDGER,OUT/"reuse.json")}
    for k,code in src.items():
        f=WORK/(k+".c")
        f.write_text(code)
        exe=lab.compile_c("state/"+k,f,SOURCE)
        files[k]=digest(exe)
        files[f.name]=digest(f)
    return files


def analyze(rows):
    effects={}
    for k,(a,b) in enumerate(PAIRS):
        delta=Counter()
        early=[]
        late=[]
        for *_,runs in rows:
            x,y=runs[a],runs[b]
            assert x[k+2][2]==y[k+2][2]
            first=x[k+2][2]
            u,v=x[0],y[0]
            if not first:
                assert x==y
            delta["diverged"]+=bool(first)
            delta["record"]+=u[:4]!=v[:4]
            delta["move"]+=u[0]!=v[0]
            delta["score"]+=u[1]!=v[1]
            delta["depth"]+=u[2]!=v[2]
            if first:
                (early if u[0]!=v[0] else late).append(first[1])
        effects[("dense-X","byte-X","byte-dense")[k]]=dict(delta,changed=statistics.median(early) if early else None,
                                                     unchanged=statistics.median(late) if late else None)
    totals={}
    for i,arm in enumerate(("X","dense","byte")):
        data=[r[3][i] for r in rows]
        totals[arm]=dict(queries=sum(v[1] for v in data),shifts=[[sum(v[j][k] for v in data) for k in range(2)]
                                                               for j in range(2,5)])
    print(totals,effects,flush=True)
    return dict(effects=effects,totals=totals)


def predict():
    d=load(OUT/"check.json.gz")
    p=load(MODEL)["models"]["action"]
    values=[(0,c_of(w),p["decode"][execute(w,p["steps"])]) for w in d["words"]]
    for i,l,j,_,cold,obs in d["rows"]:
        if i%4:
            continue
        shifts=[[0,0] for _ in PAIRS]
        n=cold
        for idx,h,r,cap,freq in obs:
            actual=[min(cap,max(0,r-((h+4*c)>>11))) for c in values[idx]]
            n+=freq
            for s,(a,b) in zip(shifts,PAIRS,strict=True):
                if actual[b]!=actual[a]:
                    s[actual[b]>actual[a]]+=freq
        yield (i,l,j),(n,shifts)


def run():
    locks=pins()|write()|builds()
    prior=load(LEDGER)
    ledger={tuple(r[:3]):r[3][1] for r in prior["rows"]}
    expected=dict(predict())
    rows=[]
    for key,line in jobs("check"):
        if key not in ledger:
            continue
        def call(name):
            return json.loads(sp.check_output([WORK/name],input=line,text=True))
        turns=ledger.pop(key)
        packed=call("standalone")
        runs=call("feedback")
        assert (runs[0][1],[v[:2] for v in runs[0][2:]])==expected.pop(key)
        for i,k in enumerate(("X","reduce")):
            old=turns[prior["keys"].index(k)][0]
            assert old[:5]==runs[i][0]
            if i:
                assert old[8:11]==[runs[i][1],*runs[i][2][:2]]
        assert packed==runs[2][0]
        rows.append([*key,runs,packed])
    assert not ledger and not expected and len(rows)==128
    summary=analyze([r[:4] for r in rows])
    assert summary["totals"]["X"]["queries"]==load(OUT/"reuse.json")["queries"]
    save(OUT/"feedback.json.gz",dict(inputs=locks,group=scope(),rows=rows))
    save(OUT/"feedback.json",dict(source=digest(OUT/"feedback.json.gz"),**summary))


if __name__=="__main__":
    run()
