"""R15. Independently replay packed updates; reuse the same machine for ordering."""
from collections import Counter
import subprocess as sp

from inputs import (HERE, MODEL, OUT, REPLY, SOURCE, WORK, c_of, digest, edit, guard,
                    jobs, lab, load, overlap, save, scope)
from automata import execute


def build(p,joint):
    assert joint["features"]==["pull","near","tried","phase"]
    def table(name,data):
        return "static const int "+name+"[]={"+",".join(map(str,data))+"};\n"
    header=(OUT/"byte.h").read_text()+"\n"
    header+=table("ranks",joint["rank"])+table("thresholds",joint["threshold"])
    header+=table("logical",sum(p["steps"],[]))+table("decoding",p["decode"])
    header+="""
static uint8_t packed[4096];
static HMove winner[64][64];
static unsigned offers;

static int accept(int ca,int gap,int legal,int phase)
{
    int i=4*((ca<=0)+(ca<0)+(ca<=-64))+(gap<=127)+(gap<=15)+(gap==0);
    int j=4*(legal<3 ? legal : 3)+(phase>=6)+(phase>=12)+(phase>=18);
    return ranks[i]>thresholds[j];
}

static int compressed(ReplyRow *row,uint8_t prior,uint8_t pc,HMove m)
{
    int f=row-g_ctx.reply,t=MV_TO64(m);
    int x=rc_read(packed[64*f+t],prior>>4,pc);
    int state=1;
    if (row->tag[t]==(prior|pc)) {
        Word *w=&words[f][t];
        for (unsigned i=0;i<w->n;i++) {
            int a=w->text[i];
            int op=a=='.' ? 4 : a>='a' ? 2+(a>='c') : (a>='C');
            state=logical[4*op+state];
        }
    }
    assert(x==decoding[state]);
    return x;
}
"""
    src=WORK/"words.c"
    assert digest(src)==load(OUT/"check.json.gz")["inputs"]["words.c"]
    s=src.read_text()
    s=edit(s,"static void see(",header+"\nstatic void see(")
    s=edit(s,"    queries++;","""    int x=compressed(row,prior,pc,m);
    queries++;""")
    s=edit(s,"assert(!c);","assert(!c && !x);")
    s=edit(s,r'printf("%s %d %d %d %d\n",w->text,h,r,max,c);',
           r'printf("Q %s %d %d %d %d %d\n",w->text,h,r,max,c,x);')
    marker="write_word(row,t,tag,bonus);"
    s=edit(s,marker,marker+"""
    assert((prior>>7)!=(PC_COLOR(tag&15)) && PC_TYPE(prior>>4) && PC_TYPE(tag&15));
    rc_write(&packed[(row-g_ctx.reply)*64+t],prior>>4,tag&15,bonus);
    if (bonus>0) winner[row-g_ctx.reply][t]=m;""")
    marker="age_word(f,t); }"
    s=edit(s,marker,marker+"\n        rc_age(packed);")
    s=edit(s,"    int eligible;","    int eligible, asked=0;")
    marker="if (cand == tt_move || cand == k0 || cand == k1 || cand == cm) continue;"
    s=edit(s,marker,marker+"\n"+(HERE/"order.h").read_text())
    s=edit(s,"    printf(\"%s %d %d %u %u %u\\n\",u,r.score,r.depth,r.nodes,queries,blank);",
           "    printf(\"%s %d %d %u %u %u %u\\n\",u,r.score,r.depth,r.nodes,queries,blank,offers);")
    src=WORK/"reuse.c"
    src.write_text(s)
    exe=lab.compile_c("state/reuse",src,SOURCE)
    return exe,{f.name:digest(f) for f in (src,exe,MODEL,OUT/"byte.h",HERE/"reuse.py",HERE/"order.h",
                                            REPLY/"evidence/programs.json",OUT/"check.json.gz")}


def summarize(offers):
    counts={name:Counter() for name in ("always","joint")}
    for v in offers:
        a,b=v[6:13],v[13:]
        for name,c in counts.items():
            x=a[0] if name=="always" or a[6] else 0
            y=b[0] if name=="always" or b[6] else 0
            c["dense"]+=bool(x)
            c["compact"]+=bool(y)
            c["miss"]+=bool(x and not y)
            c["new"]+=bool(y and not x)
            c["rival"]+=bool(y and x and x!=y)
            c["same"]+=bool(x and x==y)
            if x and a[3]>0:
                alias=x!=a[5]
                c["positive"]+=1
                c["same_positive"]+=x==y
                c["shared"]+=alias
                c["same_shared"]+=alias and x==y
    return counts


def run():
    guard()
    p=load(MODEL)["models"]["action"]
    joint=load(REPLY/"evidence/programs.json")["menu"]["joint"]
    exe,inputs=build(p,joint)
    expected=overlap()
    d=load(OUT/"check.json.gz")
    prior={tuple(r[:3]):r[3:] for r in d["rows"]}
    numbers={w:(i,c_of(w),p["decode"][execute(w,p["steps"])]) for i,w in enumerate(d["words"])}
    rows=[]
    total=queries=empty=0
    for key,line in jobs("check"):
        if key not in expected:
            continue
        observations=sp.check_output([exe],input=line,text=True).splitlines()
        u,s,h,n,q,z,num=observations.pop().split()
        old,cold,values=prior[key]
        assert old==[u,int(s),int(h),int(n)]==expected.pop(key)
        assert cold==int(z)
        counts=Counter()
        offers=[]
        for obs in observations:
            tag,*rest=obs.split()
            if tag=="O":
                assert len(rest)==20
                offers.append(list(map(int,rest)))
            else:
                assert tag=="Q"
                w,h,r,cap,c,x=rest
                i,v,compact=numbers[w]
                assert (int(c),int(x))==(v,compact)
                counts[i,int(h),int(r),int(cap)]+=1
        assert counts=={tuple(k[:4]):k[-1] for k in values} and sum(counts.values())+cold==int(q)
        assert len(offers)<=int(num)
        rows.append([*key,int(num),offers])
        total+=int(num)
        queries+=int(q)
        empty+=cold
    assert not expected and len(rows)==128
    summary=summarize(v for r in rows for v in r[4])
    print(total,queries,empty,summary,flush=True)
    save(OUT/"reuse.json.gz",dict(inputs=inputs,group=scope(),rows=rows))
    save(OUT/"reuse.json",dict(source=digest(OUT/"reuse.json.gz"),offers=total,
                                queries=queries,blank=empty,counts=summary))


if __name__=="__main__":
    run()
