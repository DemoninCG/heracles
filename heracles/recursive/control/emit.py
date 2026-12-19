"""One search.c per strategy, no runtime menu in a playing engine."""
import difflib
import shutil
import subprocess as sp

import numpy as np
from common import OUT, ROOT, TMP, SOURCE, digest, lab, load, pins, save
from learn import Batch, FACTS, MODEL, gate
from study import ELIGIBLE, implant

BASE=(SOURCE/"search.c").read_text()
EXP=["alpha","retry"]
TERMS={
    "depth":"depth<6 ? depth-3 : 3",
    "ply":"ply<4 ? ply-1 : 3",
    "order":"legal<4 ? legal-1 : 3",
    "source":"2*(tt_move==m)+(is_tact!=0)",
    "state":"in_chk ? 3 : improving",
    "reply":"2*(in_chk!=0)+(is_tact!=0)",
    "phase":"phase<6 ? 0 : phase<12 ? 1 : phase<18 ? 2 : 3",
    "raise":"BIN(sc-orig_alpha,8,24,64)",
    "room":"BIN(beta-sc,8,24,64)",
    "abs":"BIN(MAG(sc),32,96,256)",
    "swing":"in_chk ? 3 : (sc-static_eval>=-48)+(sc-static_eval>=48)",
    "surprise":"in_chk ? 3 : (MAG(sc-eval)>=24)+(MAG(sc-eval)>=80)",
    "ahead":"in_chk ? 3 : (sc-eval>=-24)+(sc-eval>=24)",
    "cache":"2*(tt_move==m)+improving",
}
assert TERMS.keys()==FACTS.keys()


def block(p):
    def arr(v):
        return "{"+",".join(map(str,v))+"}"
    lines=["#define MAG(x) ((x)<0 ? -(x) : (x))",
           "#define BIN(x,a,b,c) (((x)>=(a))+((x)>=(b))+((x)>=(c)))",
           "static const uint8_t lower[]="+arr(p["outer"])+";"]
    if "inner" in p:
        lines.append("static const uint8_t offset[]="+arr([4*j for j in p["inner"]])+";")
    a=[f"({TERMS[k]})" for k in p["features"]]
    addr=a[0] if len(a)==1 else f"4*{a[0]}+{a[1]}"
    if len(a)==3:
        addr=f"offset[{addr}]+{a[2]}"
    lines.extend(["int reduce=lower["+addr+"];","#undef BIN","#undef MAG"])
    return "\n".join(lines)


def search(name,program=None):
    if name=="X":
        return BASE
    if name=="alpha":
        test=ELIGIBLE.replace("depth>=3","depth>=4")
        return implant(BASE,"\n                        if ("+test+") depth--;")
    if name=="retry":
        old="""if (R > 0 && sc > alpha && !g_ctx.stopped) {
                            sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));"""
        return lab.edit(BASE,old,"""if (R > 0 && sc > alpha && !g_ctx.stopped) {
                            int nd = depth - 1 + (sc > best_score + 40) - (sc < best_score + 5);
                            if (nd > depth - 1 - R)
                                sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, nd, child_chk, 1));""")
    assert program
    s=lab.edit(BASE,"int pv_node = (beta - alpha > 1);",
               "int pv_node = (beta - alpha > 1);\n    int raised = 0;")
    content=block(program).replace("(phase<","(b->phase<").replace(": phase<",": b->phase<")
    inner="\n".join(" "*28+line for line in content.splitlines())
    return implant(s,f"""
                        if (!raised && {ELIGIBLE}) {{
{inner}
                            raised = 1;
                            depth -= reduce;
                        }}""")


def parity(menu):
    # Compare C expressions against the independent array implementation
    # on all events, including in-check and unfavorable sign cases.
    src="""#include <stdio.h>
#include <stdint.h>
int main(void) {
    int depth,ply,legal,in_chk,improving,is_tact,tt_move,phase,sc,orig_alpha,beta,eval,static_eval;
    int m=1;
    while (scanf("%d%d%d%d%d%d%d%d%d%d%d%d%d",&depth,&ply,&legal,&in_chk,&improving,&is_tact,
                 &tt_move,&phase,&sc,&orig_alpha,&beta,&eval,&static_eval)==13) {
"""
    for p in menu.values():
        src+="{\n"+block(p)+'\nprintf("%d",reduce);\n}\n'
    src+='puts("");\n}\nreturn 0;\n}\n'
    path=TMP/"codes.c"
    path.write_text(src)
    exe=lab.compile_c("control/codes",path,SOURCE)
    tests={}
    for split in ("fit","tune"):
        b=Batch(split)
        inputs=b.e[[5,6,7,9,10,11,12,13,14,15,16,17,18]].T
        cmds="".join(" ".join(map(str,line))+"\n" for line in inputs)
        got=sp.check_output([exe],input=cmds,text=True)
        want=np.array([gate(p,b.address(p["features"])) for p in menu.values()]).T
        assert got=="".join("".join(map(str,line))+"\n" for line in want)
        tests[split]=len(inputs)
    return tests


def build():
    pins()
    menu=load(MODEL)["menu"]
    record=dict(model=digest(MODEL),source=digest(ROOT/"emit.py"),host=digest(ROOT/"host.c"),
                codes=parity(menu),gcc=sp.check_output(["gcc","--version"],text=True).splitlines()[0],arms={})
    for k in ["X",*EXP,*menu]:
        text=search(k,menu.get(k))
        folder=TMP/k
        folder.mkdir(exist_ok=True)
        src=folder/"search.c"
        src.write_text(text)
        shutil.copyfile(SOURCE/"engine_unity.c",folder/"engine_unity.c")
        exe=folder/"player.so"
        sp.run(["gcc","-O3","-Wall","-Wextra","-std=c99","-fPIC","-shared","-Wl,-Bsymbolic",
                "-I",str(folder),"-I",str(SOURCE),str(ROOT/"host.c"),"-o",str(exe)],check=True)
        patch=OUT/(k+".patch")
        if k!="X":
            diff="".join(difflib.unified_diff(BASE.splitlines(True),text.splitlines(True),
                    "a/heracles/engine/search.c","b/heracles/engine/search.c"))
            if not patch.exists():
                with patch.open("x") as f:
                    f.write(diff)
            assert patch.read_text()==diff
            sp.run(["git","apply","--check",str(patch)],cwd=lab.X,check=True)
        record["arms"][k]=dict(source=digest(src),binary=digest(exe),patch=digest(patch) if k!="X" else None)
    f=OUT/"build.json"
    if f.exists():
        assert record==load(f)
    else:
        save(f,record)
    print(record["codes"],list(record["arms"]))


if __name__=="__main__":
    build()
