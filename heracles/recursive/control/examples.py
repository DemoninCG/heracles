"""Post hoc: show two local reduction disagreements in ordinary chess notation.

On tune where pair reduces, synth does not and depth <=5, take the largest
beta-capped suppressed improvement and the largest invented improvement.
Grade both submitted sibling moves at d15, d19, Patricia d12. No selection.
"""
import json
import subprocess as sp
import chess
import chess.engine
import chess.pgn

from common import OUT, ROOT, SOURCE, TMP, digest, lab, load, pins, save
from learn import Batch, MODEL, gate
from price import ENGINES
from witness import grade

DISPLAY=r"""
    if (study==3 && selected(&event)) {
        char fen[128],s[8];
        board_to_fen(b,fen,sizeof fen);
        fprintf(stderr,"%s\n",fen);
        for(int i=0;i<ply;i++) {
            assert(g_ctx.move_stack[i]);
            move_to_str(g_ctx.move_stack[i],s);
            fprintf(stderr,"%s ",s);
        }
        move_to_str(normal.move,s); fprintf(stderr,"%s ",s);
        move_to_str(best_move,s); fprintf(stderr,"%s\n",s);
    }
"""


def collect():
    pins()
    src=TMP/"study.c"
    info=load(OUT/"tune-tail.json.gz")
    assert digest(src)==info["inputs"]["study.c"]
    f=TMP/"examples.c"
    target="if (event.id) {"
    f.write_text(lab.edit(src.read_text(),target,DISPLAY+target))
    exe=lab.compile_c("control/examples",f,SOURCE)
    b=Batch("tune")
    menu=load(MODEL)["menu"]
    p,q=[gate(menu[k],b.address(menu[k]["features"])) for k in ("pair","synth")]
    rows=[r for r in info["rows"] if r[5]]
    jobs=list(lab.histories("tune"))
    witnesses=[]
    for category,mask in (("suppressed",b.miss),("introduced",b.false)):
        indexes=[i for i in range(len(rows)) if p[i]>q[i] and b.e[5,i]<=5 and mask[i]]
        i=max(indexes,key=lambda j:b.delta[j])
        r=rows[i]
        cmds,group=next((c,g) for c,g in jobs if any(v[:3]==r[:3] for v in g))
        idx=next(j for j,v in enumerate(group) if v[:3]==r[:3])
        query="".join(cmds.split("*\n")[:idx+1])+"*\n"
        test=sp.run([exe],input=query,text=True,capture_output=True,check=True)
        assert json.loads(test.stdout)==r[3:]
        fen,reply=test.stderr.splitlines()
        *line,normal,cut=reply.split()
        board=chess.Board()
        for move in group[idx][3].split():
            board.push_uci(move)
        path=board.variation_san([chess.Move.from_uci(m) for m in line])
        assert len(line)==r[6][6]
        for move in line:
            board.push_uci(move)
        assert board.fen(en_passant="fen").split()[:4]==fen.split()[:4]
        opts=[normal,cut]
        names=[board.san(chess.Move.from_uci(m)) for m in opts]
        reviews={}
        for key,ds in (("sf",[15,19]),("pat",[12])):
            with chess.engine.SimpleEngine.popen_uci(str(ENGINES[key])) as engine:
                engine.configure(dict(Threads=1,Hash=8))
                for d in ds:
                    reviews[key+str(d)]=[grade(engine,board,m,d) for m in opts]
        witnesses.append(dict(category=category,candidates=len(indexes),record=r,history=group[idx][3],
                              line=line,path=path,fen=board.fen(),moves=opts,san=names,reviews=reviews))
        print(category,r[:3],path,names,{k:[v["score"] for v in a] for k,a in reviews.items()})
    save(OUT/"examples.json",dict(script=digest(ROOT/"examples.py"),grade=digest(lab.HERE/"witness.py"),
        engines={k:digest(ENGINES[k]) for k in ("sf","pat")},rows=witnesses))


if __name__=="__main__":
    collect()
