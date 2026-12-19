"""Count-matched R10 local experiments. Output one group per warm fork."""
import json
import subprocess as sp
import sys
import time

from base import ROOT, OUT, SOURCE, TMP, digest, driver, edit, install, lab, load, pins, save
from price import read

LOCAL="""    Event event = {0};
    int full_tail = 0, pos_a = 0, pos_b = 0;
"""
DECIDE="""assert(!event.id && ha >= hb && ca < cb && beta == alpha+1);
                            event = (Event){++serial,0,node_count(),b->hash,b->hash_hi,
                                g_ctx.root_depth,ply,depth,beta,static_eval,eval,b->phase,
                                improving,legal,n_quiets,tt_move,g_ctx.move_stack[ply-1],a,alt,
                                ha,hb,ca,cb,b->sq[MV_FROM88(a)],b->sq[MV_FROM88(alt)],prior,cnt-idx};
                            event.rank = mix32(event.hash ^ event.id*2654435761U ^ event.at);
                            if (mode != CENSUS && event.id == target.id) {
                                assert(!memcmp(&event,&target,sizeof event));
                                g_ctx.lim.max_nodes = 0;
                                exchange = mode == EXCHANGE;
                                full_tail = mode == FULL;
                            }"""
FINISH="""    if (event.id) {
        Return r = {best_move,legal ? best_score : 0,(int)(node_count()-event.at),
                    legal-event.legal,pos_a,pos_b};
        finish(event,r);
        if (caught) { g_ctx.stopped=1; return 0; }
    }
"""


def build():
    locks=pins()
    s=install("mode",None,DECIDE,LOCAL)
    for test in ("!pv_node && !in_chk && !mate_threat && legal > 0 && best_score",
                 "depth >= 3 && legal >= 3 && !is_tact"):
        s=edit(s,"if ("+test,"if (!full_tail && "+test)
    s=edit(s,"legal++;\n                g_ctx.move_stack", """legal++;
                if (event.id) {
                    if (m == event.a) pos_a = legal-event.legal;
                    if (m == event.alt) pos_b = legal-event.legal;
                }
                g_ctx.move_stack""")
    marker="    if (legal == 0) {"
    s=edit(s,marker,FINISH+marker)
    src=TMP/"collect.c"
    src.write_text(driver((ROOT/"probe.c").read_text(),(ROOT/"sample.h").read_text()+"\n"+s))
    exe=lab.compile_c("reply/collect",src,SOURCE)
    return locks | {p.name:digest(p) for p in (ROOT/"collect.py",ROOT/"sample.h",ROOT/"probe.c",src,exe)}


def jobs(split):
    for cmds,rows in lab.histories(split):
        pieces=cmds.split("*\n")
        selected=[i for i,r in enumerate(rows) if r[2]//2 in (2,8,15,23)]
        if not selected:
            continue
        # No need to replay the rest of the game after the last fork.
        yield "".join(pieces[i]+("*\n" if i in selected else "") for i in range(selected[-1]+1)),[
            rows[i][:3] for i in selected]


def validate(rows,split):
    wanted=[r[:3]+[r[5]] for r in read(split) if r[2]//2 in (2,8,15,23)]
    assert [r[:4] for r in rows]==wanted
    cases=[v for r in rows for v in r[6]]
    for r in rows:
        assert r[4]>=r[5] and len(r[6])==min(8,r[5])
        for e,z,a,b,*ref in r[6]:
            assert 1<=e[0]<=r[4] and e[2]+a[2]<=r[3][3]
            assert 1<=e[7]<=6 and e[19]>=e[20] and e[19]+4*e[21]<e[20]+4*e[22]
            assert len(ref)==int((a[1]>=e[8])!=(b[1]>=e[8]))
            assert z==(e[3]%16==0)
    return dict(forks=len(rows),eligible=sum(r[4] for r in rows),complete=sum(r[5] for r in rows),
                cases=len(cases),zero=sum(v[1] for v in cases),referee=sum(len(v)==5 for v in cases))


def collect(split,locks):
    tic=time.monotonic()
    rows=[]
    warm=0
    for commands,keys in jobs(split):
        answers=sp.check_output([TMP/"collect"],input=commands,text=True).splitlines()
        warm+=commands.count("?")
        rows.extend(k+json.loads(line) for k,line in zip(keys,answers,strict=True))
    meta=validate(rows,split)
    print(split,meta,flush=True)
    save(OUT/f"{split}.json.gz",dict(inputs=locks,meta=meta,warm=warm,rows=rows,
                                    seconds=round(time.monotonic()-tic,3)))


if __name__=="__main__":
    locks=build()
    for split in sys.argv[1:]:
        if split=="smoke":
            cmds,keys=next(jobs("fit"))
            out=sp.check_output([TMP/"collect"],input=cmds,text=True)
            print([(k,json.loads(v)[:3]) for k,v in zip(keys,out.splitlines(),strict=True)])
        else:
            collect(split,locks)
