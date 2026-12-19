"""R11: stability of R10 disagreements and consequences for the root."""
from collections import Counter
import json
import subprocess as sp
import sys

from base import OUT, ROOT, SOURCE, TMP, digest, edit, lab, load, pins, save
from collect import DECIDE, jobs
from compile_reply import MODEL, code


def build():
    pins()
    src=TMP/"collect.c"
    assert digest(src)==load(OUT/"check.json.gz")["inputs"]["collect.c"]
    body=src.read_text()
    body=edit(body,"static int mode, caught, kept;","""static int mode, caught, kept, landed;
static HMove path_to_event[MAX_PLY];
static char where[128];""")
    old=DECIDE[DECIDE.index("if (mode != CENSUS"):]
    body=edit(body,old,"""if (mode==11) exchange=1;
                            else if (mode==12) {
                                """+code(load(MODEL)["menu"]["joint"])+"""
                            } else if (mode>=4 && event.id==target.id) {
                                assert(!memcmp(&event,&target,sizeof event));
                                assert(!landed++);
                                if (mode==10) {
                                    exchange=1;
                                    memcpy(path_to_event,g_ctx.move_stack,sizeof path_to_event);
                                    board_to_fen(b,where,sizeof where);
                                } else {
                                    full_tail=1;
                                    g_ctx.lim.max_nodes=0;
                                    depth+=(mode-4)/2;
                                    exchange=mode&1;
                                }
                            }""")
    body=edit(body,"if (caught) { g_ctx.stopped","if (caught && mode<10) { g_ctx.stopped")
    body=edit(body,"serial=caught=0;","serial=caught=landed=0;")
    body=edit(body,"assert(caught==(mode!=CENSUS));","""if (mode>=4 && mode<=10) {
        assert(landed==1 && (mode==10 || caught));
    } else assert(!caught && !landed);""")
    body=body[:body.index("static void probe(void)")]+(ROOT/"follow.c").read_text()+"\n"+body[body.index("int main(void)"):]
    path=TMP/"follow.c"
    path.write_text(body)
    exe=lab.compile_c("reply/follow",path,SOURCE)
    return dict(collector=digest(src),generated=digest(path),binary=digest(exe),
                inputs={p.name:digest(p) for p in [ROOT/"R11.md",ROOT/"follow.py",ROOT/"follow.c",MODEL]})


def matches(samples):
    pool={i for i,s in enumerate(samples) if len(s)==4}
    pairs=[]
    for i,s in enumerate(samples):
        if len(s)==5:
            x=s[0]
            same=[j for j in pool if samples[j][0][7]==x[7]]
            j=min(same,key=lambda j:(abs(samples[j][0][2]-x[2]),j),default=None)
            if j is not None:
                pool.remove(j)
            pairs.append([i,j])
    return pairs


def tasks(split):
    old=load(OUT/f"{split}.json.gz")["rows"]
    seen={tuple(r[:3]):r for r in old}
    for line,ids in jobs(split):
        parts=line.split("*\n")
        selected=[]
        commands=[]
        for i,key in enumerate(ids):
            commands.append(parts[i])
            row=seen.pop(tuple(key))
            pairs=matches(row[6])
            if pairs:
                mask=sum(1<<j for p in pairs for j in p if j is not None)
                commands.append(f"*\n{mask}\n")
                selected.append((row,pairs))
        if selected:
            yield "".join(commands),selected
    assert not seen


def validate(row,pairs,new):
    assert new[:3]==row[3:6]
    assert [v[0] for v in new[5:]]==sorted(j for p in pairs for j in p if j is not None)
    for v in new[5:]:
        e,z,a,b,*ref=row[6][v[0]]
        assert v[1:4]==[e[0],e[1],a] and len(v[13])==e[6]
        if ref:
            assert ref==[v[4]]
        if v[11] is None:
            assert e[2]+b[2]>=16384
        else:
            assert v[11]==b
        assert len(v)==14 and all(len(t)==6 for t in v[4:10])


def run(split,locks,smoke):
    data=[]
    for cmd,items in tasks(split):
        rows=sp.check_output([TMP/"follow"],input=cmd,text=True).splitlines()
        for (row,pairs),line in zip(items,rows,strict=True):
            v=json.loads(line)
            validate(row,pairs,v)
            data.append([*row[:3],pairs,v])
        if smoke:
            print(data[0])
            return
    save(OUT/f"follow-{split}.json.gz",dict(**locks,source=digest(OUT/f"{split}.json.gz"),rows=data))


def stats(split):
    d=load(OUT/f"follow-{split}.json.gz")
    old={tuple(r[:3]):r for r in load(OUT/f"{split}.json.gz")["rows"]}
    out={k:Counter() for k in ("forks","targets","controls","paired","add","lose")}
    for i,leg,ply,pairs,new in d["rows"]:
        row=old[i,leg,ply]
        validate(row,pairs,new)
        base,simple,joint=new[0],new[3],new[4]
        values={v[0]:v for v in new[5:]}
        def describe(idx,c):
            e,_,a,b,*ref=row[6][idx]
            v=values[idx]
            cut=[s[1]>=e[8] for s in v[4:10]]
            c["n"]+=1
            c["shallow"]+=e[7]<=2
            c["base_cut"]+=a[1]>=e[8]
            c["swap_cut"]+=b[1]>=e[8]
            c["first_ref_cut"]+=cut[0]
            c["all_cut"]+=all(cut)
            c["none_cut"]+=not any(cut)
            c["stable"]+=len(set(cut))==1
            c["order"]+=any(x!=y for x,y in zip(cut[::2],cut[1::2]))
            for h in range(3):
                c[f"order{h}"]+=cut[h*2]!=cut[h*2+1]
                c[f"cut{h}"]+=cut[h*2]
                c[f"swap_ref{h}"]+=(b[1]>=e[8])==cut[h*2]
                c[f"both_ref{h}"]+=cut[h*2] and cut[h*2+1]
            c["interrupted"]+=v[11] is None
            c["returned"]+=v[10]!=base
            c["changed"]+=v[10][0]!=base[0]
            c["also_simple"]+=v[10][0]!=base[0] and v[10][0]==simple[0]
            c["also_joint"]+=v[10][0]!=base[0] and v[10][0]==joint[0]
        for x,y in pairs:
            describe(x,out["targets"])
            e,_,a,b,ref=row[6][x]
            describe(x,out["add" if b[1]>=e[8] else "lose"])
            if y is not None:
                describe(x,out["paired"])
                describe(y,out["controls"])
        c=out["forks"]
        c["n"]+=1
        c["simple"]+=simple[0]!=base[0]
        c["joint"]+=joint[0]!=base[0]
        c["any_single"]+=any(values[x][10][0]!=base[0] for x,y in pairs)
    print(split,{k:dict(v) for k,v in out.items() if k in ("forks","targets","controls")})
    return out


if __name__=="__main__":
    locks=build()
    if sys.argv[1:]==["smoke"]:
        run("tune",locks,True)
    else:
        records={}
        for s in ("tune","check"):
            run(s,locks,False)
            records[s]=stats(s)
        save(OUT/"survival.json",records)
