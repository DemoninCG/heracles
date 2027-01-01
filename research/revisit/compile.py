"""An isolated host implementation of the 68000 .Lnm_cached branch."""

import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OUT = HERE/"build"
ROOT = HERE.parents[1]
LIVE = HERE.parent/"live"
sys.path.insert(0,str(LIVE))
from live_build import PREVIOUS, CONT, SIMPLE, ENGINE, replace

EXE = OUT / ("miss.exe" if os.name=="nt" else "miss")


def source():
    code = (SIMPLE/"search.c").read_text()
    code = replace(code, "    return eval_position(b);\n}",
                   "    source_q=true;\n    q_alpha=alpha; q_beta=beta;\n"
                   "    int value=eval_position(b);\n    source_q=false;\n    return value;\n}")
    code = replace(code, "            raw = eval_position(b);", """            int cached = cached_eval(b);
            raw = eval_position(b);
            if (cached != NO_EVAL) {
                bool use = ply && !pv && !entry && !excluded && beta>=-28870 && beta<=28871
                         && (b->phase>6 || b->pwcount[0]>=2 || b->pwcount[1]>=2);
                raw = second_opinion(b,raw,use,depth,ply,alpha,beta);
            }""")
    return code


def build(exe=EXE):
    OUT.mkdir(exist_ok=True)
    (OUT/"search.inc").write_text(source())
    if not (PREVIOUS/"sf_teacher.o").exists():
        subprocess.run([sys.executable,"-B",CONT/"build.py","--sf-only"],check=True)
    objects=[]
    for file in (HERE/"miss.c",SIMPLE/"history.c",ENGINE/"board.c",ENGINE/"nnue.c",ENGINE/"movegen.c"):
        obj = OUT/(file.stem+".o")
        subprocess.run([os.getenv("CC","gcc"),"-std=c11","-march=native","-O3","-fwrapv","-Wall",
                        "-Wextra","-I",OUT,"-I",SIMPLE,"-I",ENGINE,"-DHERACLES_V33","-DC3=3",
                        "-DQ_MARGIN=31","-c",file,"-o",obj],check=True)
        objects.append(obj)
    flags = ["-static","-Wl,--stack,33554432"] if os.name=="nt" else []
    subprocess.run([os.getenv("CXX","g++"),*flags,*objects,*sorted(PREVIOUS.glob("sf_*.o")),
                    "-o",exe,"-lpthread"],check=True)
    print(exe)


if __name__=="__main__":
    build()
