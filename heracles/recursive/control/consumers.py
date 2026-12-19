"""Post hoc on the reused R05/R06 pairs: which consumers of quiet history matter?

Assign X01 or challenger history independently for ordering (bit 0),
history pruning (1) and the LMR adjustment (2). Bit 3 chooses the entire
rest of the search including the policy. Both shadow histories receive
the actual updates on each trajectory. Ordinary quiet moves save their
scores at generation, not when later picked. No games or value labels.
"""
import json
import shutil
import subprocess as sp
import sys

from common import OUT, ROOT, SOURCE, TMP, digest, lab, load, pins, save
from carry import histories
from state_swap import PANELS

SHADOW="""
static int route = -1;
static int16_t quiet[2][2][64][64],at_gen[2][MAX_PLY][64][64];

static int16_t read_quiet(int use, int us, int ply, HMove m, int saved, int16_t original)
{
    if (route<0) return original;
    int from=MV_FROM64(m),to=MV_TO64(m),x=(route>>use)&1;
    int16_t v[2];
    for (int i=0;i<2;i++)
        v[i]=saved ? at_gen[i][ply][from][to] : quiet[i][us][from][to];
    assert(v[route&1]==original);
    return v[x];
}
"""

RESTORE="""
static void fork_quiet(int mask)
{
    mix((mask&8) ? 15 : 0);
    route=mask;
    memcpy(g_ctx.history,before[mask&1].ctx.history,sizeof g_ctx.history);
    for (int i=0;i<2;i++) {
        memcpy(quiet[i],before[i].ctx.history,sizeof quiet[i]);
        for (int c=0;c<2;c++) for (int f=0;f<64;f++) for (int t=0;t<64;t++)
            quiet[i][c][f][t] >>= 2;
    }
}
"""


def instrument(src):
    edit=lab.edit
    s=edit(src,"if (!raised &&","if (gate_now && !raised &&")
    s=edit(s,"static SearchCtx g_ctx;","static SearchCtx g_ctx;\n"+SHADOW)
    s=edit(s,"uint32_t part = score_quiets_part", """if (route>=0) {
                                for (int j=q_spec_end;j<cnt;j++) {
                                    int f=MV_FROM64(moves[j]),t=MV_TO64(moves[j]);
                                    for (int i=0;i<2;i++) at_gen[i][ply][f][t]=quiet[i][us][f][t];
                                }
                            }
                            uint32_t part = score_quiets_part""")
    for use,side in enumerate(("b->side","b->side ^ 1u"),1):
        old="have_hist ? m_hist : g_ctx.history["+side+"][MV_FROM64(m)][MV_TO64(m)]"
        s=edit(s,old,f"read_quiet({use},{side},ply,m,have_hist,{old})")
    for move,bonus in (("m","bonus"),("qm","(int16_t)(-bonus)")):
        old=f"update_history(&g_ctx.history[b->side][MV_FROM64({move})][MV_TO64({move})], {bonus});"
        s=edit(s,old,old+"\n if (route>=0) for (int i=0;i<2;i++) "+old.replace("g_ctx.history","quiet[i]"))
    return s


def collect(key):
    stage,k,cap=PANELS[key]
    path=TMP/k/"search.c"
    build=load(OUT/"build.json")
    assert digest(path)==build["arms"][k]["source"] and digest(ROOT/"host.c")==build["host"]
    folder=TMP/("reads-"+key)
    folder.mkdir(exist_ok=True)
    shutil.copyfile(SOURCE/"engine_unity.c",folder/"engine_unity.c")
    (folder/"search.c").write_text(instrument(path.read_text()))
    c=lab.edit((ROOT/"carry.c").read_text(),"int main(void)",RESTORE+"\nint main(void)")
    c=lab.edit(c,"cap==1536",f"cap=={cap}")
    c=lab.edit(c,"start_player();","route=-1; start_player();")
    src=folder/"reads.c"
    src.write_text(lab.edit(c,"mix(j);","fork_quiet(j);"))
    exe=lab.compile_c("control/reads-"+key+"/reads",src,folder,["-I",str(ROOT),"-I",str(SOURCE)])
    ledger=OUT/f"{stage}-{k}.jsonl.gz"
    prior=OUT/f"history-{key}.json.gz"
    old=load(prior)
    assert digest(ledger)==old["inputs"][ledger.name] and cap==old["cap"]
    jobs=list(histories(ledger))
    commands="".join((f"! {line.split()[1]} {cap}" if line.startswith("!") else line)+"\n"
                     for cmds,_,_ in jobs for line in cmds)
    lines=sp.check_output([exe],input=commands,text=True)
    records=[]
    for v,(_,key,want),(i,j,prev) in zip(map(json.loads,lines.splitlines()),jobs,old["rows"],strict=True):
        assert key==[i,j] and len(v)==16 and want==[v[0],v[15]]
        for mask,other in ((0,0),(7,8),(8,119),(15,127)):
            assert v[mask]==prev[old["masks"].index(other)]
        records.append([i,j,v])
    files=[ROOT/f for f in ("consumers.py","host.c","carry.py","carry.c","state_swap.py")]
    return dict(inputs={f.name:digest(f) for f in files+[path,src,exe,ledger,prior]},rows=records)


def stats(rows):
    by_use={}
    for mask in (1,2,4,6,7):
        def take(i):
            return sum(v[i][0]==v[-1][0] for _,_,v in rows)
        by_use[mask]=dict(new=take(mask),old=sum(v[15^mask][0]==v[0][0] for _,_,v in rows),
                          affects=sum(any(v[j][0]!=v[j^mask][0] for j in range(16)) for _,_,v in rows))
    return dict(by_use=by_use,order_only=sum(all(v[j][0]==v[j&9][0] for j in range(16)) for _,_,v in rows))


if __name__=="__main__":
    pins()
    for k in [v for v in sys.argv[1:] if v!="collect"] or list(PANELS):
        path=OUT/f"reads-{k}.json.gz"
        if "collect" in sys.argv:
            save(path,collect(k))
        d=load(path)
        source=ROOT/"consumers.py" if "state_swap.py" in d["inputs"] else OUT/"consumers.py.orig"
        assert d["inputs"]["consumers.py"]==digest(source)
        print(k,len(d["rows"]),stats(d["rows"]))
