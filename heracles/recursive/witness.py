"""Two post hoc tune examples requiring opposite actions in one address."""
import json
import subprocess as sp

import chess
import chess.engine

from lab import DATA, HERE, WORK, X, compile_c, digest, edit, histories, load, save
from price import ENGINES, utility
from trace import instrument

IDS = [(683,1,15),(734,1,35)]


def path_probe():
    # Rebuild provenance with a parallel path stack. Only writes by
    # search enter it; neither a TT move nor a reconstructed PV will do.
    instrument()
    text=(HERE/"trace.c").read_text()
    text=edit(text,'#include "tsearch.c"',r"""static HMove route[MAX_GAME_HIST];
static int start;
static int follow(Board *b,HMove m,Undo *u,int chk) {
    int n=make_move_search(b,m,u,chk);
    if (n) route[b->ply]=m;
    return n;
}
static void nullstep(Board *b,Undo *u) {
    make_null_move(b,u);
    route[b->ply]=MV_NONE;
}
#define make_move_search follow
#define make_null_move nullstep
#include "tsearch.c"
#undef make_move_search
#undef make_null_move""")
    text=edit(text,"snapshot();","snapshot(); start=live.ply;")
    text=edit(text,"if (!delta) describe(b);",r"""if (!delta) {
            for (int i=start+1;i<=b->ply;i++) {
                char str[8];
                assert(route[i]);
                move_to_str(route[i],str);
                fprintf(stderr,"%s\n",str);
            }
            describe(b);
        }""")
    src=WORK/"path.c"
    src.write_text(text)
    return compile_c("path",src,WORK/"track",["-I",str(X/"heracles/engine")])


def grade(engine,board,candidate,depth):
    b=board.copy()
    b.push_uci(candidate)
    info=engine.analyse(b,chess.engine.Limit(depth=depth),game=object())
    sc=info["score"].pov(board.turn)
    return dict(depth=info["depth"],nodes=info["nodes"],score=str(sc),
                pv=[m.uci() for m in info["pv"]],san=b.variation_san(info["pv"]))


def collect():
    probe=path_probe()
    rows=load(DATA/"tune.json.gz")
    allsite=load(DATA/"tune-all.json.gz")
    prices=load(DATA/"tune-price.json.gz")["values"]
    witnesses=[]
    jobs=list(histories("tune"))
    for case in IDS:
        i,r=next((n,row) for n,row in enumerate(rows) if tuple(row[:3])==case)
        cmds,group=next(t for t in jobs if r[:4] in t[1])
        idx=group.index(r[:4])
        cmd=cmds.split("*\n")
        query="".join(cmd[:idx+1])+"*\n"
        run=sp.run([probe],input=query,capture_output=True,text=True,check=True)
        assert json.loads(run.stdout)==r[4:]
        b=chess.Board()
        for u in r[3].split():
            b.push_uci(u)
        line=run.stderr.splitlines()
        assert len(line)==r[7][3]
        info=dict(id=case,root=b.fen(),line=line,san=b.variation_san([chess.Move.from_uci(m) for m in line]))
        leaf=b.copy()
        for u in line:
            leaf.push_uci(u)
        assert leaf.fen(en_passant="fen").split()[:4]==r[8].split()[:4]
        q=bytes.fromhex(r[11])
        assert [min(7,q[k]//8) for k in [24,80,5]]==[7,5,0]
        m,n=r[4][0],r[12][0][0]
        assert n==allsite["rows"][i][1+allsite["arms"].index("raw")][0] and m!=n
        info.update(leaf=r[8],site=r[7],raw=[q[k] for k in [24,80,5]],
                    moves=[m,n],d10=[utility(prices,r[3],move) for move in (m,n)],
                    response=[v[0] for v in r[12]],review={})
        for tag,depths in (("sf",[15,19]),("pat",[12])):
            with chess.engine.SimpleEngine.popen_uci(str(ENGINES[tag])) as engine:
                engine.configure(dict(Threads=1,Hash=8))
                for d in depths:
                    info["review"][tag+str(d)]=[grade(engine,b,v,d) for v in (m,n)]
        print(case,info["san"],info["d10"],{k:[v["score"] for v in vals] for k,vals in info["review"].items()})
        witnesses.append(info)
    save(DATA/"witness.json",dict(script=digest(HERE/"witness.py"),rows=witnesses,
             engines={k:digest(ENGINES[k]) for k in ("sf","pat")}))


if __name__=="__main__":
    collect()
