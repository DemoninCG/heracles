"""R18. Sweep the actual joint trajectory and cross-check a standalone byte build."""
from collections import Counter
import subprocess as sp

from depth_io import (HERE, OLD, OUT, SOURCE, WORK, c_of, digest, edit, jobs, lab,
                      load, mix, reduction, save, scope, seed)
from inputs import driver
from automata import execute
from budget import score
from compile_depth import engine, prepare, program, tagged

INFO=r"""
static void report(int d,Score s,uint32_t n,uint32_t t,HMove m)
{
    (void)t;
    printf("@ %d %d %u %u\n",d,s,n,m);
}
"""
PLAIN=INFO+r"""
static void probe(void)
{
    SearchLimits lim={.max_nodes=98304,.info_fn=report};
    SearchResult r;
    started=1;
    search_go(&live,&lim,&r);
    char u[8];
    move_to_str(r.best_move,u);
    Undo undo;
    assert(r.best_move && make_move(&live,r.best_move,&undo));
    unmake_move(&live,&undo);
    printf("%s %d %d %u\n",u,r.score,r.depth,r.nodes);
}
"""


def build(p):
    locks=prepare()
    assert locks.items()<=load(OUT/"compiled.json").items()
    src=WORK/"depth.c"
    assert digest(src)==load(OUT/"check.json.gz")["inputs"][src.name]
    s=src.read_text()
    marker="#define MV_STRIDE 256"
    s=edit(s,marker,marker+"\n"+tagged(p)+"\nstatic int judging;\n")
    s=edit(s,"} SearchCtx;","    Cell learned[4096];\n} SearchCtx;")
    marker="memset(g_ctx.reply, 0, sizeof(g_ctx.reply));"
    s=edit(s,marker,marker+"\n    memset(g_ctx.learned,0,sizeof g_ctx.learned);")
    s=edit(s,"age_word(f,t); }","age_word(f,t); }\n        rc_age(g_ctx.learned);")
    marker="update_history(&row->value[t], bonus);"
    s=edit(s,marker,marker+"""
    assert((prior>>7)!=PC_COLOR(tag&15) && PC_TYPE(tag&15) && PC_TYPE(prior>>4));
    rc_write(&g_ctx.learned[64*(row-g_ctx.reply)+t],prior>>4,tag&15,bonus);""")
    s=edit(s,"        g_ctx.lim.max_nodes=0;","        judging=extra;\n        g_ctx.lim.max_nodes=0;")
    s=edit(s,"        reset_branch(b);","        reset_branch(b);\n        judging=0;")
    s=edit(s,"static void see(ReplyRow *row","static void see(int state,ReplyRow *row")
    s=edit(s,"assert(!c);","assert(!c && state==1);")
    s=edit(s,r'printf("%s %d %d %d %d\n",w->text,h,r,max,c);',
           r'printf("%s %d %d %d %d %d\n",w->text,h,r,max,c,state);')
    s=edit(s,"if (active && eligible && !probing) {","""int value=0, state=1;
                                if (active && eligible && !judging) {
                                    Cell cell=g_ctx.learned[64*(row-g_ctx.reply)+MV_TO64(m)];
                                    state=cell.tag==(prior|moved_pc) ? cell.state : 1;
                                    value=rc_read(cell,prior>>4,moved_pc,depth);
                                }
                                if (active && eligible && !probing) {""")
    s=edit(s,"see(row,prior,moved_pc","see(state,row,prior,moved_pc")
    s=edit(s,"child_chk,R-child_chk,hval);","child_chk,R-child_chk,hval+4*value);")
    s=edit(s,"R -= (int)(hval >> 11);","R -= (hval+4*value) >> 11;")
    s=edit(s,"static void probe(void)",INFO+"\nstatic void probe(void)")
    s=edit(s,"SearchLimits lim={.max_nodes=98304};","SearchLimits lim={.max_nodes=98304,.info_fn=report};")
    standalone=edit(engine(p,False),"eligible = row &&","eligible = started && row &&")
    plain=driver(PLAIN,"static int started;\n"+standalone)
    for name,text in (("on-policy",s),("byte-player",plain)):
        f=WORK/(name+".c")
        f.write_text(text)
        exe=lab.compile_c("depth/"+name,f,SOURCE)
        locks.update({f.name:digest(f),name:digest(exe)})
    return locks|{p.name:digest(p) for p in (src,HERE/"deploy_depth.py",OLD/"check.json.gz")}


def play():
    p=program()
    locks=build(p)
    ref=load(OLD/"check.json.gz")["rows"]
    words={}
    rows=[]
    outputs=[]
    totals=Counter()
    changes=Counter()
    for (key,commands),old in zip(jobs("check"),ref,strict=True):
        i,l,j=key
        assert tuple(old[:3])==key
        salt=seed(i,l)
        shot=sp.check_output([WORK/"on-policy",str(salt)],input=commands,text=True).splitlines()
        plain=sp.check_output([WORK/"byte-player"],input=commands,text=True).splitlines()
        end=shot.pop().split()
        assert end[:4]==plain.pop().split()
        it=[v for v in shot if v.startswith("@")]
        assert it==plain
        result=[end[0],*map(int,end[1:4])]
        q,z,ok,stop=map(int,end[4:])
        samples=[]
        censored=[]
        serial=less=more=0
        for v in shot:
            if v.startswith("@"):
                continue
            if v.startswith("~"):
                censored.append(int(v[2:]))
            elif v.startswith("!"):
                fields=list(map(int,v[2:].split()))
                assert fields[0]==serial
                samples.append([serial,*query,*fields[1:]])
            else:
                w,*values=v.split()
                h,r,cap,c,s=map(int,values)
                if w not in words:
                    words[w]=len(words),c_of(w),execute(w,p["steps"])
                idx,value,state=words[w]
                assert (c,s)==(value,state)
                query=idx,h,r,cap
                serial+=1
                a=reduction(h,r,cap,0)
                b=reduction(h,r,cap,p["readout"][s][cap-1])
                less+=b<a
                more+=b>a
        assert q==serial+z and ok+stop==len(samples) and stop==len(censored)
        assert [e[0] for e in samples]==[k for k in range(1,serial+1) if not mix(k^salt)&7]
        totals.update(forks=1,words=serial,selected=len(samples),interrupted=stop)
        for e in samples:
            totals.update(calls=e[4]+1,disputed=int(len(e)>11+3*(e[4]+1)),full=int(not mix(salt^e[0])&511))
        prev=old[3]
        changes.update(queries=q,smaller=less,larger=more,record=prev!=result,move=prev[0]!=result[0],
                       score=prev[1]!=result[1],depth=prev[2]!=result[2])
        rows.append([*key,serial,censored,samples])
        outputs.append([result,q,z,less,more,[[*map(int,line[2:].split())] for line in it]])
    assert len(rows)==512
    print("deployed",totals,changes,flush=True)
    save(OUT/"deployed.json.gz",dict(inputs=locks,group=scope(),stats=totals,rows=rows,words=list(words),
                                    outputs=outputs,changes=changes))
    score("deployed")


if __name__=="__main__":
    play()
