"""Private functional check of the frozen 96-byte rule in two actual searches.

No new games. The shared search37 source and builds are never written to.
"""
import json
import re
import subprocess
from frozen import HERE, OUT, R, SRC, FLAGS, archive, sha, snapshot, sub, block
from host import base_source

WORK=OUT/"transfer"
LIVE=WORK/"live"


def verify_header():
    header=HERE/"transfer_rule.h"
    coefficients=WORK/"multipliers.h"
    assert sha(coefficients).startswith("d2da6d8ca9ff1784")
    body=header.read_text().split("transfer_factor[16][6]={")[1].split("};")[0]
    actual=list(map(int,re.findall(r"\d+",body)))
    models=json.loads(coefficients.read_text().split(" = ")[1].split(";")[0].replace("{","[").replace("}","]"))
    assert actual==[m for row in models[2] for m in row] and len(actual)==96
    print("Checked 96 multipliers",sha(header),flush=True)


def original():
    """Apply the fitted rule directly to the original player's live cells."""
    c=base_source()
    h=(SRC/"pr_history.inc").read_text()
    h=block(h,"void learn_error(", "int history(",r'''
#include "multipliers.h"
#include "observe.h"
static void active(const Board *b,int ply,int depth,int error,int change) {
    int id[6],side=b->side;
    cells(b,ply,id);
    int ctx=8*(depth>=3)+4*(abs(error)>=64)+2*!!MV_IS_TACTICAL(path[ply-1].move)+(change*error>0);
    int q=clamp(error*(depth+1)/8,-256,256);
    int bonuses[6]={q,q*150/128,q*186/128,q*186/128,q*140/128,q*140/128};
    for (int j=0;j<6;j++) if (id[j]>=0) {
        int k=id[j]&16383, v=observed_cell(b,j,id[j]), bonus=bonuses[j];
        int index=j==2 || j==3 ? j^side : j;
        int m=factor[2][ctx][index];
        int x=clamp(v+bonus*m/8-((v*abs(bonus))>>10),-1024,1024);
        if (j==0) ram_mem.corr_pawn[side][k]=x;
        else if (j==1) ram_mem.corr_minor[side][k]=x;
        else if (j<4) ram_mem.corr_nonpawn[side][j-2][k]=x;
        else ram_mem.corr_cont[j-4][k]=x;
    }
}
''')
    c=sub(c,'#include "pr_history.inc"',h)
    c=sub(c,'#include "cr_eval.inc"',(SRC/"cr_eval.inc").read_text())
    return sub(c,'learn_error(b, ply, n.depth, n.best - ref);',
               'active(b, ply, n.depth, n.best - ref, eval-raw);')


def switched(c):
    """Add one default-off switch to an in-memory copy of Opus's player."""
    c=sub(c,'#include "policy.h"','#include "policy.h"\n#include "transfer_rule.h"')
    c=sub(c,"P(slot4, 1)","P(transfer, 0) P(slot4, 1)")
    c=sub(c,"static void learn(const Board *b, int ply, int depth, int error)",
          "static void learn(const Board *b, int ply, int depth, int error, int saved_change)")
    c=sub(c,"learn(b, ply, n.depth, n.best - from);","learn(b, ply, n.depth, n.best - from, eval - raw);")
    return sub(c,"    gravity(&mem.pawn[us][fold(k[0])], bonus, 1024, 10);",r"""    if (p.transfer) {
        const uint8_t *m=transfer_row(depth,error,saved_change,MV_IS_TACTICAL(path[ply-1].move));
        transfer_update(&mem.pawn[us][fold(k[0])],bonus,m[0]);
        transfer_update(&mem.minor[us][fold(k[1])],bonus*150/128,m[1]);
        transfer_update(&mem.nonpawn[us][0][fold(k[2])],bonus*186/128,m[2+us]);
        transfer_update(&mem.nonpawn[us][1][fold(k[3])],bonus*186/128,m[3-us]);
        if (last && p2) transfer_update(&mem.pair[0][us][((p2<<4)^last)&16383],bonus*140/128,m[4]);
        if (last && p4) transfer_update(&mem.pair[1][us][((p4<<4)^last)&16383],bonus*140/128,m[5]);
        return;
    }
    gravity(&mem.pawn[us][fold(k[0])], bonus, 1024, 10);""")


def build():
    snapshot()
    LIVE.mkdir(parents=True,exist_ok=True)
    verify_header()
    source=R/"search37/engine.c"
    assert sha(source).startswith("444065fb5f7f0815")
    base=(SRC/"engine/eval.c").read_text()
    base=sub(base,"#define EVAL_TT_MASK (EVAL_TT_SIZE - 1u)","static uint32_t g_eval_mask=65535u;\n#define EVAL_TT_MASK g_eval_mask")
    base=sub(base,"        Score sc = nnue_eval_board(b);","        ++g_misses;\n        Score sc = network(b);")
    (LIVE/"eval_masked.inc").write_text("static unsigned g_misses;\n"+base)
    for name,body,extra in (
        ("direct",original(),["-DTRANSFER",*(SRC/"engine"/(p+".c") for p in ("board","movegen","nnue"))]),
        ("switch",switched(source.read_text(encoding="utf8")),['-DNETWORK="nnue.c"'])):
        code=LIVE/(name+".c")
        code.write_text(body,encoding="utf8")
        subprocess.run(["gcc","-std=gnu11",*FLAGS,"-I",WORK,"-I",HERE,"-I",SRC/"simple",
                        "-I",SRC/"engine",code,*extra,"-static","-Wl,--stack,33554432",
                        "-o",LIVE/(name+".exe")],check=True)


def run():
    build()
    cap,cmd,exp=archive(65,0,2)
    batch,expected=[],[]
    for x,r in zip(cmd,exp):
        if r is None:
            batch.append("new")
            past=0
        elif past<3:
            batch.append(x)
            expected.append(r[:5])
            past+=1
    assert len(expected)==12
    def invoke(name,*settings):
        args=[LIVE/(name+".exe"),str(cap)]
        if name=="direct": args.append("H+RC32+E")
        result=subprocess.run(args,text=True,capture_output=True,
                              input="\n".join([*settings,*batch,"quit",""]),check=True)
        lines=result.stdout.splitlines()
        assert lines[:1+len(settings)]==["ready"]+["ok"]*len(settings)
        return [json.loads(line)[:5] for line in lines[1+len(settings):] if line!="ready"]
    off=invoke("switch")
    assert off==expected
    direct=invoke("direct")
    on=invoke("switch","set transfer 1")
    assert len(on)==len(direct)==len(expected)
    for i,(a,b) in enumerate(zip(on,direct)):
        assert a==b,(i,a,b)
    changed=[sum(a[k]!=b[k] for a,b in zip(on,off)) for k in range(5)]
    assert any(changed)
    print("Off matched archive, on matched independent reference:",len(on),"each. Changed fields",changed)
    (LIVE/"queries.json").write_text(json.dumps(dict(off=off,on=on),indent=1))


if __name__=="__main__":
    run()
