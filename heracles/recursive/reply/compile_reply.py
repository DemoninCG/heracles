"""R10: compact fixed-rule patches, C-vs-array gate checks, routed host engine."""
import difflib
import shutil
import subprocess as sp
import sys

import numpy as np
from base import BASE, ELIGIBLE, OUT, ROOT, SOURCE, TMP, digest, edit, install, lab, load, pins, save
from synthesize import MODEL, Data

CORE=["X","always","reduce","both","joint","joint_both"]
TERMS={
    "push":"BIN(cb,0,1,64)",
    "pull":"BIN(-ca,0,1,64)",
    "gain":"BIN(cb-ca,8,32,128)",
    "near":"BIN(hb-ha,-127,-15,0)",
    "edge":"BIN(4L*(cb-ca)-(ha-hb),16,64,256)",
    "weight":"((cb-ca)>2L*(ha-hb))+((cb-ca)>(ha-hb))+(2L*(cb-ca)>(ha-hb))",
    "old":"BIN(ha,0,16,128)",
    "new":"BIN(hb,0,16,128)",
    "depth":"depth<4 ? depth-1 : 3",
    "tried":"legal<3 ? legal : 3",
    "lack":"BIN((int32_t)beta-static_eval,-24,24,96)",
    "trend":"2*improving+(tt_move!=MV_NONE)",
    "pawns":"2*(PC_TYPE(b->sq[MV_FROM88(a)])==PT_PAWN)+(PC_TYPE(b->sq[MV_FROM88(alt)])==PT_PAWN)",
    "phase":"BIN(b->phase,6,12,18)",
}


def arms(menu):
    return CORE+["scale","pair","general","grow","refit"]+[k for k in ("S","L") if k in menu]


def code(p):
    if "constant" in p:
        return "(void)cb; exchange = 1;"
    src=["#define BIN(x,a,b,c) (((x)>=(a))+((x)>=(b))+((x)>=(c)))"]
    def arr(key):
        values=", ".join(map(str,p[key]))
        src.append(f"static const uint8_t {key}[] = {{{values}}};")
    def addr(names):
        return " + ".join(str(4**i)+"*("+TERMS[k]+")" for i,k in enumerate(reversed(names)))
    f=p["features"]
    if "rank" in p:
        arr("rank")
        arr("threshold")
        n=2 if len(p["rank"])==16 else 1
        src.append(f"exchange = rank[{addr(f[:n])}] > threshold[{addr(f[n:])}];")
    else:
        arr("outer")
        if "inner" in p:
            arr("inner")
            src.append(f"exchange = outer[4*inner[{addr(f[:2])}] + {addr(f[2:])}];")
        else:
            src.append(f"exchange = outer[{addr(f)}];")
    src+=["#undef BIN","(void)cb;"]
    return ("\n"+" "*28).join(src)


def fixed(k,menu):
    if k=="X":
        return BASE
    if k=="scale":
        test=ELIGIBLE.replace("row &&","ply>0 && g_ctx.move_stack[ply-1]!=MV_NONE &&")
        return edit(BASE,"R -= (int)(hval >> 11);",
                    f"R -= (int)(({test}) ? ((2L*hval) >> 11) : (hval >> 11));")
    policy={"both":"always","joint_both":"joint"}.get(k,k)
    change=k in ("reduce","both","joint_both")
    return install("1" if policy!="reduce" else None,"1" if change else None,
                   code(menu[policy]) if policy!="reduce" else "")


def parity(menu,split):
    """All model outputs, even if the same function has several names."""
    src="""#include <stdio.h>
#include "board.h"
int main(void) {
    Board board={0}, *b=&board;
    int ha,hb,ca,cb,depth,legal,beta,static_eval,improving,tt_move,pca,pcb,phase;
    const int a=1, alt=2;
    while (scanf("%d%d%d%d%d%d%d%d%d%d%d%d%d",&ha,&hb,&ca,&cb,&depth,&legal,
                &beta,&static_eval,&improving,&tt_move,&pca,&pcb,&phase)==13) {
        b->sq[1]=pca; b->sq[2]=pcb; b->phase=phase;
        (void)a; (void)alt;
"""
    for p in menu.values():
        src+="{ int exchange;\n"+code(p)+"\nputchar('0'+exchange); }\n"
    src+="putchar('\\n'); }\nreturn 0; }\n"
    path=TMP/"gates.c"
    path.write_text(src)
    exe=lab.compile_c("reply/gates",path,SOURCE)
    d=Data(split)
    fields=d.e[[19,20,21,22,7,13,8,9,12,15,23,24,11]].T
    cmds="".join(" ".join(map(str,row))+"\n" for row in fields)
    result=sp.check_output([exe],input=cmds,text=True)
    want=np.array([d.action(p) for p in menu.values()]).T
    assert result=="".join("".join(map(str,row))+"\n" for row in want)
    return len(fields)


def build():
    inputs=pins()
    menu=load(MODEL)["menu"]
    inputs.update({p.name:digest(p) for p in (ROOT/"compile_reply.py",MODEL,ROOT/"deploy.md")})
    record=dict(inputs=inputs,gates={s:parity(menu,s) for s in ("fit","tune")},arms={})
    for k in arms(menu):
        s=fixed(k,menu)
        work=TMP/k
        work.mkdir(exist_ok=True)
        path=work/"search.c"
        path.write_text(s)
        shutil.copyfile(SOURCE/"engine_unity.c",work/"engine_unity.c")
        patch=None
        if k!="X":
            text="".join(difflib.unified_diff(BASE.splitlines(True),s.splitlines(True),
                         "a/heracles/engine/search.c","b/heracles/engine/search.c"))
            out=OUT/(k+".patch")
            if not out.exists():
                with out.open("x") as f:
                    f.write(text)
            assert out.read_text()==text
            sp.run(["git","apply","--check",str(out)],cwd=lab.X,check=True)
            patch=digest(out)
        record["arms"][k]=dict(source=digest(path),patch=patch)
    dest=OUT/"build.json"
    if dest.exists():
        assert record==load(dest)
    else:
        save(dest,record)
    print(record["gates"],list(record["arms"]))


if __name__=="__main__":
    if sys.argv[1:]==["check"]:
        print(parity(load(MODEL)["menu"],"check"))
    else:
        build()
