"""Compile learned programs to C; validate every local prediction; replay all new writes."""
import json
import multiprocessing as mp
import subprocess as sp
import sys

import numpy as np

from lab import DATA, HERE, WORK, X, compile_c, digest, edit, histories, load, pins, save
from price import label, read
from signals import Batch, GRID, PARAM, lut
from fit import predict

MODELS = DATA/"models.json"
assert digest(MODELS)=="cc73b903fb6c06d8271c4bffd600cfbe20935c3baa2fad7b3466b4d3efef4102"
ARMS = load(MODELS)["programs"]
UNIQUE = {k:v for k,v in ARMS.items() if not k.startswith("mixed")}
assert ARMS["mixed"]==UNIQUE["raw"] and ARMS["mixed-pair"]==UNIQUE["raw-pair"]


def values(a):
    return "{"+",".join(map(str,a))+"}"


def expr(name):
    if name.startswith("q"):
        j=int(name[1:])
        acc="(b->side ? a->b : a->w)" if j<48 else "(b->side ? a->w : a->b)"
        pair=f"((uint32_t){acc}[{(j%48)//2}])"
        word=f"((int16_t)(({pair}+32768u)>>16))" if j%2 else f"((int16_t){pair})"
        return f"bin8({word}>>5)"
    return dict(phase="NNUE_PHASE_BKT[b->phase>24 ? 24 : b->phase]",
                eval="bin8(4+(score>>6))",abs="bin8((score<0 ? -score : score)>>5)",
                mat="bin8(4+(mat>>6))",pos="bin8(4+((score-mat)>>5))",
                theirsRank="REL_RANK((b->side^1),b->nplist[b->side^1][0])")[name]


def function(name,p,scope="static"):
    if "constant" in p:
        return f"static int {name}(const Board *b, const NnueAcc *a, int score) {{return score+({p['constant']});}}"
    if "w1" in p:
        # Host only. Deployed head would instead replace weights at boot.
        t=lut(dict(PARAM,NNUE_W1=np.array(p["w1"]),NNUE_B1=np.array(p["b1"])))
        return f"""static int {name}(const Board *b,const NnueAcc *a,int score) {{
    static const int16_t table[]={values(t.ravel())}, bias[]={values(p["b1"])};
    int h=NNUE_PHASE_BKT[b->phase>24 ? 24 : b->phase];
    int s=bias[h];
    for(int i=0;i<96;i+=2) {{
        uint32_t v=((b->side ^ (i>=48)) ? a->b : a->w)[(i%48)/2];
        int lo=(int16_t)v, hi=(int16_t)((v+32768)>>16);
        s+=table[(h*96+i)*128+(lo<=0 ? 0 : lo>508 ? 127 : lo/4)];
        s+=table[(h*96+i+1)*128+(hi<=0 ? 0 : hi>508 ? 127 : hi/4)];
    }}
    return (s>>4)+(b->side ? -b->mat : b->mat);
}}"""
    f=p["features"]
    parts=[f"{scope} int {name}(const Board *b, const NnueAcc *a, int score) {{"]
    if set(f)&{"mat","pos"}:
        parts.append("    int mat=b->side ? -b->mat : b->mat;")
    parts.append("    static const int8_t out[]="+values(GRID[p["outer"]])+";")
    idx=expr(f[0])
    if len(f)>=2:
        idx=f"8*{idx}+{expr(f[1])}"
    if len(f)==3:
        parts.append("    static const uint8_t inner[]="+values(np.array(p["inner"])*8)+";")
        idx=f"inner[{idx}]+{expr(f[2])}"
    parts.extend([f"    return score+out[{idx}];","}"])
    return "\n".join(parts)


BIN = "static inline int bin8(int x) {return x<0 ? 0 : x>7 ? 7 : x;}\n"


def build():
    pins()
    src = X/"heracles/engine"
    # Reuse the exact same snapshot/restore path and history reader as R01.
    code=(HERE/"trace.c").read_text()
    code=code[:code.index("static void describe")] + code[code.index("/* This driver"):]
    code=code[:code.index("static void site")] + (HERE/"all.h").read_text() + code[code.index("int main(void)"):]
    code=edit(code,"#include \"teval.c\"","#include \"new_eval.c\"")
    code=edit(code,"#include \"ttable.c\"","#include \"tt.c\"")
    code=edit(code,"#include \"tsearch.c\"","#include \"search.c\"")
    code=edit(code,"else if (line[0]=='*') probe();","else if (line[0]=='*') probe();\n        else if (line[0]=='#') check_fen(line+1);")
    ev=edit((src/"eval.c").read_text(),"sc = nnue_eval_board(b);",
            "sc = nnue_eval_board(b); if (b->phase > 6) sc = intercept(b,sc);")
    (WORK/"new_eval.c").write_text(ev)
    impl=BIN+"\n".join(function(f"r{i}",p) for i,p in enumerate(UNIQUE.values()))
    impl+="\nstatic int (*arms[])(const Board *, const NnueAcc *,int)="+values(f"r{i}" for i in range(len(UNIQUE)))+";\n"
    path=WORK/"all.c"
    path.write_text(edit(code,"/* PROGRAMS */",impl))
    return compile_c("all",path,src,["-Wno-unused-function","-Wno-unused-variable","-Wno-unused-parameter"])


def run(job):
    cmds,rows=job
    ans=sp.check_output([WORK/"all"],input=cmds,text=True).splitlines()
    assert len(ans)==len(rows)
    return [json.loads(v) for v in ans]


def moves(split):
    exe=build()
    raw=read(split)
    jobs=list(histories(split))
    assert [r for _,rows in jobs for r in rows]==[r[:4] for r in raw]
    with mp.Pool(7) as pool:
        data=[row for group in pool.map(run,jobs,chunksize=4) for row in group]
    for a,r in zip(data,raw,strict=True):
        assert a[0]==r[4] and len(a)==1+len(UNIQUE)
    save(DATA/(split+"-all.json.gz"),dict(arms=list(UNIQUE),rows=data,models=digest(MODELS),exe=digest(exe),
        sources={p.name:digest(p) for p in (HERE/"all.h",HERE/"replay.py",HERE/"trace.c",WORK/"all.c")}))


def verify(split):
    b=Batch(split)
    cmd="".join("#"+r[8]+"\n" for r in b.rows)
    got=sp.check_output([WORK/"all"],input=cmd,text=True)
    actual=np.array([list(map(int,line.split())) for line in got.splitlines()])
    np.testing.assert_array_equal(actual[:,0],[r[7][7] for r in b.rows])
    for i,(k,p) in enumerate(UNIQUE.items()):
        np.testing.assert_array_equal(actual[:,i+1]-actual[:,0],predict(b,p),err_msg=k)
    print("verified",len(b.rows),"static outputs x",len(UNIQUE),"programs")


def prices(split):
    a=load(DATA/(split+"-all.json.gz"))
    assert a["arms"]==list(UNIQUE) and a["models"]==digest(MODELS)
    prev=load(DATA/(split+"-price.json.gz"))["values"]
    jobs=set()
    for row,choices in zip(read(split),a["rows"],strict=True):
        opts={v[0] for v in choices}
        if len(opts)>1:
            jobs.update("moves "+row[3]+" "+m for m in opts)
    label(split+"-more",jobs-prev.keys())


if __name__=="__main__":
    action,split=sys.argv[1:]
    if action=="all":
        moves(split)
        verify(split)
        prices(split)
    else:
        {"moves":moves,"verify":verify,"prices":prices}[action](split)
