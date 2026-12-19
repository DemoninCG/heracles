"""R14 restore R10 check selections; save their visible positive replies and winner recency."""
from collections import Counter
import json
import subprocess as sp

from disks import HERE, OUT, FROZEN, WORK, digest, edit, lab, load, pins, save, scope
from collect import jobs


def observer():
    src=FROZEN/"collect.c"
    body=src.read_text()
    body=edit(body,"} ReplyRow;","} ReplyRow;\n"+(HERE/"recency.h").read_text())
    body=edit(body,"} SearchCtx;","""    Recent latest[64][16];
    HMove origin[64][64];
} SearchCtx;""")
    clear="memset(g_ctx.reply, 0, sizeof(g_ctx.reply));"
    body=edit(body,clear,clear+"""
    memset(g_ctx.latest,0,sizeof(g_ctx.latest));
    memset(g_ctx.origin,0,sizeof(g_ctx.origin));""")
    body=edit(body,"if (row) learn_reply(row, prior, b, m, bonus);","""if (row) {
                                    int f=(int)(row-g_ctx.reply);
                                    remember(&g_ctx.latest[f][prior>>4],m,b->sq[MV_FROM88(m)]);
                                    g_ctx.origin[f][MV_TO64(m)]=m;
                                    learn_reply(row,prior,b,m,bonus);
                                }""")
    start=body.index("if (mode != CENSUS && event.id == target.id)")
    end=body.index("\n                            }",start)
    body=body[:start]+"""for (int s=0;s<requested;s++) if (view[s].id==event.id) {
                                int f=(int)(row-g_ctx.reply);
                                assert(!view[s].seen);
                                view[s].seen=1;
                                view[s].cm=cm;
                                view[s].last=g_ctx.latest[f][prior>>4];
                                view[s].row=*row;
                                memcpy(view[s].origin,g_ctx.origin[f],sizeof view[s].origin);"""+body[end:]
    body=edit(body,"    kept=completed=0;","""    kept=completed=0;
    char buf[160],*at;
    assert(fgets(buf,sizeof buf,stdin));
    at=buf;
    requested=strtol(at,&at,10);
    assert(0<=requested && requested<=KEEP);
    for (int s=0;s<requested;s++) {
        view[s].seen=0;
        view[s].id=strtoul(at,&at,10);
    }""")
    body=edit(body,"    for (int i=0;i<kept;i++) {","""    assert(kept==requested);
    for (int i=0;i<kept;i++) {""")
    start=body.index("        int zero=!(e.hash&15);")
    end=body.index("    mode=0;",start)
    body=body[:start]+"""        assert(e.id==view[i].id && view[i].seen);
        show_return(normal);
        show_view(&view[i],e.prior);
    }
    puts("]]");
"""+body[end:]
    path=WORK/"reach.c"
    path.write_text(body)
    exe=lab.compile_c("cost/reach",path,lab.X/"heracles/engine")
    return exe,{f.name:digest(f) for f in (src,HERE/"R14.md",HERE/"reach.py",HERE/"recency.h",path,exe)}


def gather():
    pins()
    exe,locks=observer()
    source=FROZEN/"check.json.gz"
    original=load(source)
    assert locks["collect.c"]==original["inputs"]["collect.c"]
    old={tuple(r[:3]):r for r in original["rows"]}
    rows=[]
    for line,ids in jobs("check"):
        selected=[old.pop(tuple(key)) for key in ids]
        cmd=[]
        for part,r in zip(line.split("*\n")[:-1],selected,strict=True):
            cmd.append(part+"*\n")
            cmd.append(" ".join(map(str,[len(r[6]),*(v[0][0] for v in r[6])]))+"\n")
        lines=sp.check_output([exe],input="".join(cmd),text=True).splitlines()
        for s,r in zip(lines,selected,strict=True):
            current=json.loads(s)
            assert current[:3]==r[3:6]
            for (e,a,cm,recent,pos),v in zip(current[3],r[6],strict=True):
                assert (e,a)==(v[0],v[2])
            rows.append([*r[:3],*current])
    assert not old and len(rows)==2037
    save(OUT/"reach.json.gz",dict(inputs=locks,group=scope(),source=digest(source),rows=rows))


def sq(m):
    return ((m>>9)&56)+((m>>8)&7)


def rates():
    old=load(FROZEN/"check.json.gz")["rows"]
    views=load(OUT/"reach.json.gz")["rows"]
    totals=Counter()
    cells={}
    for r,s in zip(old,views,strict=True):
        assert r[:6]==s[:6]
        for row,view in zip(r[6],s[6],strict=True):
            e,_,a,b,*ref=row
            _,_,cm,recent,pos=view
            assert (e,a)==(view[0],view[1]) and cm not in e[17:19]
            target=(e[24],sq(e[18]))
            live={(pc,t):(x,m) for pc,t,x,m in pos}
            last=[(pc,sq(m)) for pc,m in recent]
            assert len(last)==len(set(last))<=8 and len(pos)==len(live)
            assert (target in live)==(e[22]>0)
            totals["n"]+=1
            totals["has_recent"]+=bool(recent)
            totals["same_cm"]+=bool(recent and recent[0][1]==cm)
            if e[22]>0:
                x,m=live[target]
                assert x==e[22] and m and sq(m)==target[1]
                if target in last:
                    assert recent[last.index(target)][1]==m
                totals["positive"]+=1
                totals["alias"]+=m!=e[18]
            by_c=sorted(live,key=lambda item:(-live[item][0],item[1]))
            def add(name):
                c=cells.setdefault(name,Counter())
                c["seen"]+=1
                if ref and ref[0][1]>=e[8]:
                    c["recovered" if b[1]>=e[8] else "suppressed"]+=1
                if min(a[1],b[1])>=e[8]:
                    c["earlier"]+=b[3]<a[3]
                    c["later"]+=b[3]>a[3]
            add("all")
            if target not in live:
                continue
            for key,ordered in (("top",by_c),("recent",last)):
                for k in (1,2,4,8):
                    if target in ordered[:k]:
                        name=f"{key}{k}"
                        add(name)
                        if m==e[18]:
                            add(name+"-move")
                        if e[20]+4*e[22]>e[19]+4*max(e[21],0):
                            add(name+"-nonnegative")
                            if m==e[18]:
                                add(name+"-both")
            add("positive")
    assert cells["all"]==dict(seen=16102,recovered=280,suppressed=144,earlier=601,later=424)
    assert cells["positive"]==dict(seen=12514,recovered=273,suppressed=137,earlier=516,later=334)
    print(totals)
    for k,v in cells.items():
        if "-" not in k:
            print(k,dict(v))
    save(OUT/"availability.json",dict(source=digest(OUT/"reach.json.gz"),totals=totals,cells=cells))


if __name__=="__main__":
    gather()
    rates()
