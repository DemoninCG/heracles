"""R24. Generate the probe from the exact sealed R20 host source."""
import subprocess as sp
import sys

from local import HERE, OLD, OUT, SAMPLE, SOURCE, WORK, digest, edit, jobs, lab, load, save, scope, start


def build():
    locks=start()
    src=SAMPLE/"caller.c"
    text=src.read_text()
    def splice(left,right,replacement):
        nonlocal text
        a=text.index(left)
        text=text[:a]+replacement+text[text.index(right,a):]
    splice("/* R20. Locate","/* Modes 1 and 2",(HERE/"bridge.h").read_text()+"\n")
    splice("static void probe(void)","    char line[128];",(HERE/"probe.h").read_text()+"\nint main(void)\n{\n")
    text=edit(text,"else if (line[0]=='*') probe();",
              "else if (line[0]=='>') request(line);\n        else if (line[0]=='*') probe();")
    text=edit(text,"if (active!=2)","if (!active)",2)
    splice("    Result *observed=NULL;","    int pv_node =", """    int local=probing && start==key;
    if (active==2 && !probing) {
        assert(start<LIMIT);
        if (sites[start].move) review(b,alpha,beta,ply,depth,in_chk,allow_null);
    }
""")
    text=edit(text,"                return eval;","                if (local) visit.exit=1;\n                return eval;")
    text=edit(text,"                return nsc;","                if (local) visit.exit=2;\n                return nsc;")
    # A first move at the probe root has the identical one-point window.
    # Route it through the same hook as later moves even if order changes.
    text=edit(text,"if (legal == 1) {","if (legal == 1 && !local) {")
    text=edit(text,"                        Result *here=NULL;\n","")
    splice("                                if (eligible && (active==1 || probing))",
           "                                R -=", """                                if (local && m==sites[key].move && mode<=EXTEND) {
                                    assert(eligible && sites[key].h==hval && sites[key].r==R-child_chk);
                                }
""")
    splice("                            if (here) {","                        sc = (Score)(-via_gate", """                        }
                        if (local) R=intervene(b,m,depth,legal,R);
""")
    text=edit(text,"if (here) here->first=sc;","if (local && sites[key].move==m) visit.first=sc;")
    retry="if (R > 0 && sc > alpha && !g_ctx.stopped) {"
    text=edit(text,retry,retry+"\n                            if (local) visit.retries++;")
    splice("                        if (here && !g_ctx.stopped)","                        if (sc > alpha && sc < beta", """                        if (local && sites[key].move==m) {
                            visit.final=sc;
                            visit.cost=node_count()-key-visit.offset;
                        }
""")
    splice("    if (observed) {","    g_ctx.child_best[ply] = best_move;", """    if (local) {
        visit.depth=depth;
        visit.moves=legal;
        visit.best=best_move;
    }
""")
    dest=WORK/"referee.c"
    dest.write_text(text)
    exe=lab.compile_c("referee/probe",dest,SOURCE)
    return exe,locks|{p.name:digest(p) for p in (src,HERE/"replay.py",HERE/"bridge.h",HERE/"probe.h",dest,exe)}


def original(e):
    return min(e[7],max(0,e[6]-e[5]//2048))


def request(e):
    fields=[e[i] for i in (0,8,9,10,11,12,13,14,7,5,6)]+[original(e),e[16]]
    return "> "+" ".join(map(str,fields))+"\n"


def parse(e,line):
    assert line.startswith("! ")
    i,allow,ply,*tail=map(int,line[2:].split())
    path=tail[:ply+1]
    assert (i,ply,path[-1])==(e[0],e[11],e[12]) and (not e[15] or e[15]==path)
    data=tail[ply+1:]
    assert len(data)==21*15
    v=[data[j:j+15] for j in range(0,len(data),15)]
    q=v[0]
    assert [q[12],q[13],q[14],q[2],q[0],q[1]-q[9],q[4]-q[8]]==e[18][original(e)]
    levels=[]
    for h in range(1,5):
        t,p,f,j,u=v[h*5-4:h*5+1]
        assert t[8:11]==q[8:11] and t[11]==-h
        assert p[8:11]==j[8:11]==f[8:11]
        assert p[11]==p[10] and f[11]==0 and not u[5] and not u[11]
        if not p[8]:
            assert p==j==f
        elif j[3]==e[7]+2+h:
            assert j==f
        if not p[11]:
            assert f==p
        if h<=2:
            off=2*(h-1)
            if e[19]:
                assert t[13:15]==e[19][off:off+2]
            if e[20]:
                assert p[:2]==e[20][off:off+2]
        levels.append([t,p,f,j,u])
    return [i,allow,path,q,levels]


def replay(exe,locks,split):
    path=SAMPLE/(split+".json.gz")
    old=load(OLD/path.name)["rows"]
    sample=load(path)
    rows=[]
    for (key,cmd),prior,leg in zip(jobs(split),old,sample["rows"],strict=True):
        assert list(key)==prior[:3]==leg[:3] and cmd.endswith("*\n")
        wanted=[e for e in leg[-1] if e[19] or e[20]]
        if not wanted:
            rows.append([*key,[],[]])
            continue
        cmd=cmd[:-2]+"".join(map(request,wanted))+"*\n"
        lines=sp.check_output([exe],text=True,input=cmd).splitlines()
        m,*result=lines.pop().split()
        root=[m,*map(int,result)]
        assert root==prior[3]
        rows.append([*key,root,[parse(e,x) for e,x in zip(wanted,lines,strict=True)]])
    stats=sample["stats"]
    n=sum(len(row[-1]) for row in rows)
    assert n==stats["child_vote"]+stats["parent_vote"]-stats["both"] and stats["max_slot"]<64
    print(split,sum(bool(r[3]) for r in rows),"roots",n,"disputes",21*n,"trials",flush=True)
    save(OUT/path.name,dict(group=scope(),inputs=locks,source=digest(path),rows=rows))


if __name__=="__main__":
    exe,locks=build()
    for split in sys.argv[1:]:
        assert split in lab.SPLITS and not (OUT/(split+".json.gz")).exists()
        replay(exe,locks,split)
