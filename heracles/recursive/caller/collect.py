"""R20. Two-pass caller replay, retaining the census and every sampled action."""
from base64 import b64encode
from collections import Counter
import subprocess as sp
import sys

from paths import (HERE, OLD, OUT, PRIOR, SOURCE, WORK, c_of, choose, digest, edit,
                   jobs, lab, load, mix, pins, save, scope, seed)


def build():
    locks=pins()
    src=PRIOR/"depth.c"
    s=src.read_text()
    def splice(text,start,end,body):
        left=text.index(start)
        return text[:left]+body+"\n\n"+text[text.index(end,left):]
    s=splice(s,"typedef struct {\n    unsigned serial, at, work;","/* Modes 1 and 2",
             (HERE/"trial.h").read_text())
    s=splice(s,"static void probe(void)","int main(int argc",(HERE/"twice.h").read_text())
    s=edit(s,"if (!probing) write_word(","if (active!=2) write_word(")
    s=edit(s,"age_word(f,t);","if (active!=2) age_word(f,t);")
    begin="    int pv_node = (beta - alpha > 1);"
    s=edit(s,begin,"""    unsigned start=node_count();
    Result *observed=NULL;
    if (active==2 && !probing) {
        assert(start<LIMIT);
        if (callers[start].at) sweep(b,alpha,beta,ply,depth,in_chk,allow_null);
    }
"""+begin)
    s=edit(s,"Match same={0};","Result *here=NULL;")
    s=edit(s,"""if (active && eligible && !probing) {
                                    unsigned z=blank;
                                    see(row,prior,moved_pc,m,hval,R-child_chk,depth-2);
                                    if (blank==z)
                                        alternatives(&same,b,m,alpha,beta,ply,depth,child_chk,R-child_chk,hval);
                                }""","""if (eligible && (active==1 || probing)) {
                                    here=observe(b,start,row,prior,moved_pc,m,hval,R-child_chk,
                                                 depth-2,ply,legal,alpha,beta);
                                    if (here) observed=here;
                                }""")
    clamp="if (R > depth - 2) R = depth - 2;"
    s=edit(s,clamp,clamp+"""
                            if (here) {
                                if (probing) {
                                    assert(R==callers[start].action);
                                    R=trial_action;
                                } else callers[start].action=R;
                            }""")
    retry="if (R > 0 && sc > alpha && !g_ctx.stopped)"
    s=edit(s,retry,"if (here) here->first=sc;\n                        "+retry)
    s=edit(s,"if (same.serial) finish_match(same,R,sc);","""if (here && !g_ctx.stopped) {
                            here->final=sc;
                            here->child=node_count()-callers[start].at;
                        }""")
    end="    g_ctx.child_best[ply] = best_move;"
    s=edit(s,"    g_ctx.child_best[ply] = best_move;","""    if (observed) {
        observed->best=best_move;
        observed->score=best_score;
        observed->suffix=node_count()-callers[start].at;
        observed->later=legal-callers[start].legal;
    }
"""+end)
    dest=WORK/"caller.c"
    dest.write_text(s)
    exe=lab.compile_c("caller/caller",dest,SOURCE)
    return exe,locks|{p.name:digest(p) for p in (src,HERE/"trial.h",HERE/"twice.h",
                                                HERE/"collect.py",dest,exe)}


def varint(out,n):
    while n>=128:
        out.append(128|(n&127))
        n>>=7
    out.append(n)


def read_fork(exe,key,commands,prior,old,index,stats):
    i,l,j=key
    assert prior[:3]==old[:3]==list(key)
    salt=seed(i,l)
    lines=sp.check_output([exe,str(salt)],input=commands,text=True).splitlines()
    move,s,d,n,q,z,total=lines.pop().split()
    assert prior[3]==[move,int(s),int(d),int(n)] and prior[4]==int(z)
    census=bytearray()
    prev=-1
    records={}
    order=[]
    events=[]
    words=Counter()
    serial=0
    overlap={v[0]:v for v in old[-1]}
    for line in lines:
        if line[0]=="@":
            v=list(map(int,line[2:].split()))
            start,pos,num,non,h,r,cap,at,lo,hi,ply,m,beta,legal=v[:14]
            slot,full=choose(i,l,start)
            assert pos==slot and start not in records and start<at<int(n)
            assert len(v)==14+(ply+1 if full else 0)
            if non:
                assert serial==non and query[1:]==(h,r,cap)
            records[start]=[start,pos,num,non,query[0] if non else -1,h,r,cap,at,lo,hi,
                            ply,m,beta,legal,v[14:]]
            stats.update(full=int(full),selected=1,hit=int(non>0))
        elif line[0]=="^":
            a,mask=line[2:].split()
            start=int(a)
            assert start>prev
            varint(census,start-prev)
            varint(census,int("1"+mask,2))
            prev=start
            stats.update(callers=1)
            stats["max_slot"]=max(stats["max_slot"],len(mask))
            slot,_=choose(i,l,start)
            if slot<=len(mask):
                order.append(start)
                assert bool(records[start][3])==(mask[slot-1]=="1")
            else:
                assert start not in records
        elif line[0]=="!":
            v=list(map(int,line[2:].split()))
            start,depth,live=v[:3]
            x=records[start]
            _,_,_,non,idx,h,r,cap,at,lo,hi,ply,m,beta,legal=x[:15]
            end=3+7*(cap+1)
            actions=[v[a:a+7] for a in range(3,end,7)]
            dc=len({a[1]>=beta for a in actions})==2
            dp=len({a[4]>=beta for a in actions})==2
            assert len(v)==end+4*(dc+dp)
            child=v[end:end+4] if dc else []
            parent=v[-4:] if dp else []
            if non and not mix(non^salt)&7:
                ref=[non,idx,h,r,cap,at,lo,hi,ply,m,beta]
                for action in actions:
                    ref.extend(action[:3])
                for a,b in zip(child[::2],child[1::2]):
                    ref.extend((a,a,b))
                assert ref==overlap[non]
                stats.update(overlap=1)
            events.append(x+[depth,live,actions,child,parent])
            stats.update(actions=len(actions),child_vote=int(dc),parent_vote=int(dp),
                         both=int(dc and dp),child_stop=int(live==0),parent_stop=int(live<2))
        else:
            w,h,r,cap,c=line.split()
            idx,value=index[w]
            assert int(c)==value
            query=idx,int(h),int(r),int(cap)
            words[query]+=1
            serial+=1
    assert len(events)==len(records)==int(total) and order==[e[0] for e in events]
    assert serial==old[3]==int(q)-int(z)
    assert words=={tuple(v[:4]):v[4] for v in prior[5]}
    stats.update(forks=1,queries=int(q),nonempty=serial)
    return [i,l,j,b64encode(census).decode(),events]


def collect(exe,locks,split):
    path=OLD/(split+".json.gz")
    history=load(path)
    old=load(PRIOR/path.name)
    assert old["prior"]==digest(path)
    index={w:(n,c_of(w)) for n,w in enumerate(history["words"])}
    stats=Counter()
    rows=[read_fork(exe,key,cmd,h,r,index,stats) for (key,cmd),h,r in
          zip(jobs(split),history["rows"],old["rows"],strict=True)]
    assert stats["queries"]==history["total"] and stats["nonempty"]==history["nonempty"]
    print(split,dict(stats),flush=True)
    save(OUT/path.name,dict(inputs=locks,history=digest(path),prior=digest(PRIOR/path.name),
                            group=scope(),stats=stats,rows=rows))


if __name__=="__main__":
    exe,locks=build()
    for name in sys.argv[1:]:
        assert name in lab.SPLITS
        collect(exe,locks,name)
