"""Intervene at a live reduction, resume unchanged and match every R15 query."""
from collections import Counter
import subprocess as sp
import sys

from depth_io import (HERE, OLD, OUT, SOURCE, WORK, c_of, digest, edit, jobs, lab,
                      load, mix, pins, save, scope, seed)


def build():
    locks=pins()
    s=(OLD/"words.c").read_text()
    ev=(SOURCE/"eval.c").read_text()
    tt=(SOURCE/"tt.c").read_text()
    ev=edit(ev,"        ee->key16 = k16;","        if (probing) log_eval(ee);\n        ee->key16 = k16;")
    marker="    b = &g_tt[hash & g_mask];\n\n    /* 1."
    tt=edit(tt,marker,marker.replace("\n\n","\n    if (probing) log_tt(b);\n\n"))
    s=edit(s,'#include "eval.c"\n#include "tt.c"',"""
static int probing;
static void log_eval(void *);
static void log_tt(void *);
"""+ev+"\n"+tt)
    marker="/* Modes 1 and 2 are make_move_search"
    s=edit(s,marker,(HERE/"branch.h").read_text()+"\n"+marker)
    s=edit(s,"    write_word(row,t,tag,bonus);","    if (!probing) write_word(row,t,tag,bonus);")
    s=edit(s,"                        int R = 0;","                        Match same={0};\n                        int R = 0;")
    s=edit(s,"if (active && eligible) see(row,prior,moved_pc,m,hval,R-child_chk,depth-2);",
        """if (active && eligible && !probing) {
                                    unsigned z=blank;
                                    see(row,prior,moved_pc,m,hval,R-child_chk,depth-2);
                                    if (blank==z)
                                        alternatives(&same,b,m,alpha,beta,ply,depth,child_chk,R-child_chk,hval);
                                }""")
    marker="                        if (sc > alpha && sc < beta && !g_ctx.stopped) {"
    s=edit(s,marker,"                        if (same.serial) finish_match(same,R,sc);\n"+marker)
    s=edit(s,"int main(void)\n{","int main(int argc,char **argv)\n{\n    assert(argc==2);\n    salt=strtoul(argv[1],0,10);")
    s=edit(s,r'printf("%s %d %d %u %u %u\n",u,r.score,r.depth,r.nodes,queries,blank);',
           r'printf("%s %d %d %u %u %u %u %u\n",u,r.score,r.depth,r.nodes,queries,blank,completed,interrupted);')
    src=WORK/"depth.c"
    src.write_text(s)
    exe=lab.compile_c("depth/depth",src,SOURCE)
    return exe,locks|{p.name:digest(p) for p in (HERE/"capture.py",HERE/"branch.h",OLD/"words.c",
                                                SOURCE/"tt.c",SOURCE/"eval.c",src,exe)}


def run(exe,key,commands,prior,index):
    i,l,j=key
    assert tuple(prior[:3])==key
    salt=seed(i,l)
    lines=sp.check_output([exe,str(salt)],input=commands,text=True).splitlines()
    u,s,d,n,q,z,ok,stop=lines.pop().split()
    assert prior[3]==[u,int(s),int(d),int(n)] and prior[4]==int(z)
    observed=Counter()
    cases=[]
    censored=[]
    serial=0
    for line in lines:
        if line.startswith("~"):
            censored.append(int(line[2:]))
        elif line.startswith("!"):
            v=list(map(int,line[2:].split()))
            assert v[0]==serial and not mix(salt^serial)&7
            rec=[serial,*query,*v[1:]]
            cap=query[-1]
            vals=rec[11:]
            assert len(vals) in (3*(cap+1),3*(cap+3))
            assert min(vals[2::3])>0
            cut=[x>=rec[10] for x in vals[1:3*(cap+1):3]]
            assert (len(set(cut))==2)==(len(vals)==3*(cap+3))
            cases.append(rec)
        else:
            serial+=1
            w,h,r,cap,c=line.split()
            idx,value=index[w]
            assert int(c)==value
            query=idx,int(h),int(r),int(cap)
            observed[query]+=1
    assert int(q)==int(z)+serial and serial<1<<20
    assert observed=={tuple(v[:4]):v[-1] for v in prior[5]}
    want=[s for s in range(1,serial+1) if not mix(s^salt)&7]
    assert want==[case[0] for case in cases] and set(censored)<=set(want)
    assert len(censored)==int(stop) and int(ok)+int(stop)==len(cases)
    return [i,l,j,serial,censored,cases]


def collect(exe,locks,split):
    f=OLD/(split+".json.gz")
    d=load(f)
    index={w:(n,c_of(w)) for n,w in enumerate(d["words"])}
    rows=[]
    for (key,commands),row in zip(jobs(split),d["rows"],strict=True):
        rows.append(run(exe,key,commands,row,index))
    stats=Counter()
    for i,l,_,n,censored,cases in rows:
        stats.update(forks=1,words=n,selected=len(cases),interrupted=len(censored))
        for v in cases:
            stats.update(calls=v[4]+1,disputed=int(len(v)>11+3*(v[4]+1)),full=int(not mix(seed(i,l)^v[0])&511))
    assert stats["words"]==d["nonempty"]
    print(split,dict(stats),flush=True)
    save(OUT/f.name,dict(inputs=locks,prior=digest(f),group=scope(),stats=stats,rows=rows))


if __name__=="__main__":
    exe,locks=build()
    for split in sys.argv[1:]:
        assert split in lab.SPLITS
        collect(exe,locks,split)
