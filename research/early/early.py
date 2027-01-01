"""Transport a parent's evaluation through an actual legal move."""

import argparse
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
OUT=HERE/"build"
sys.path.insert(0,str(HERE.parent/"choice"))
from router import (SRC,SIMPLE,ENGINE,TYPE,fields,replace,read,write,np,subprocess,os,
                    file_hash,json)

EXE=OUT/("early.exe"if os.name=="nt"else"early")
COLUMNS=("id node ply phase side clock beta h previous mat gain mode moved from to capture "
         "promoted recap pawn dirty back answer work interrupted").split()
DTYPE=np.dtype([(k,"<i2")for k in COLUMNS])
assert DTYPE.itemsize==48


def source():
    src=(SIMPLE/"search.c").read_text()
    src=replace(src,"    return eval_position(b);\n}",
                "    return reading(b,alpha,beta,ply,turn.nodes);\n}")
    sig="static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier)\n{"
    src=replace(src,sig,sig.replace("quiescence","body_q"))
    src=replace(src,"    int score = -quiescence(b,", """    prior[ply+1]=arrival(b,move,
        stand==-SCORE_INF?NO_EVAL:stand,undo.mat,stand==-SCORE_INF?FROM_CHECK:FROM_Q);
    int score = -quiescence(b,""")
    src=replace(src,"    path[ply].move = move;", """    prior[ply+1]=arrival(b,move,path[ply].eval,undo.mat,FROM_MAIN);
    path[ply].move = move;""")
    src=replace(src,"            make_null_move(b, &undo);","""            make_null_move(b, &undo);
            prior[ply+1]=arrival(b,MV_NONE,path[ply].eval,b->mat,FROM_MAIN);""")
    src=replace(src,"    if (depth <= 0) return quiescence(b, alpha, beta, ply, check, !check);",
                """    if (depth <= 0) {
        prior[ply].mode=FROM_MAIN;
        return quiescence(b,alpha,beta,ply,check,!check);
    }""")
    src=replace(src,"            int score = quiescence(b, alpha, beta, ply, false, false);",
                """            prior[ply].mode=FROM_RAZOR;
            int score = quiescence(b, alpha, beta, ply, false, false);""")
    return src


def build():
    OUT.mkdir(exist_ok=True)
    (OUT/"search.inc").write_text(source())
    subprocess.run([os.getenv("CC","gcc"),"-O3","-march=native","-std=c11","-Wall","-Wextra","-fwrapv",
                    "-DHERACLES_V33","-DC3=3","-DQ_MARGIN=31","-I",ENGINE,"-I",SIMPLE,"-I",OUT,
                    HERE/"probe.c",SIMPLE/"history.c",ENGINE/"board.c",ENGINE/"movegen.c",ENGINE/"nnue.c",
                    "-o",EXE],check=True)


def generate(rows,path):
    text="".join(f"{r['id']}\t{' '.join(r['past'])}\n"for r in rows)
    run=subprocess.run([EXE,path],input=text,text=True,stdout=subprocess.PIPE,check=True)
    result=list(map(json.loads,run.stdout.splitlines()))
    assert len(result)==len(rows)and path.stat().st_size==DTYPE.itemsize*sum(z[3]for z in result)
    return result


def verify(split,d,logs):
    prev=read(SRC/"data"/f"{split}-searches.jsonl.gz")[:len(logs)]
    assert all(v[0:2]==old[0:2] and v[4:6]==old[4:6]for v,old in zip(logs,prev,strict=True))
    assert np.array_equal(np.bincount(d["id"],minlength=len(logs)),[v[3]for v in logs])
    path=SRC/"build"/(split+".dat")
    assert file_hash(path)==json.loads((SRC/f"data/{split}-labels.json").read_text())["sha256"]
    sample=np.memmap(path,mode="r",dtype=TYPE)
    x=fields(sample)
    overlap=complete=0
    value=np.array([0,94,338,353,518,981,0])
    for i in range(0,len(logs),64):
        end=min(i+64,len(logs))
        limits=np.array([i,end],dtype="<i2")
        a=d[slice(*np.searchsorted(d["id"],limits))]
        b=sample[slice(*np.searchsorted(x["id"],limits))]
        y=fields(b)
        z=fields(b[(y["writerQ"]==1)&(y["alpha"]+1==y["beta"])])
        ids=lambda r:r["id"].astype(np.int32)*32768+r["node"]
        keys=ids(a)
        assert np.all(keys[1:]>keys[:-1])
        indices=np.searchsorted(keys,ids(z))
        for k in ("id","node","ply","phase","side","h","beta","mat"):
            assert np.array_equal(a[k][indices],z["material"if k=="mat"else k]),k
        overlap+=len(indices)
        gain=value[a["capture"]]+np.where(a["promoted"],value[a["promoted"]]-94,0)
        assert np.array_equal(a["gain"],gain)
        assert not np.any((a["mode"]==3)&(a["previous"]!=32767))
        assert not np.any((a["h"]>=a["beta"])&(a["answer"]!=a["h"]))
        complete+=int((a["interrupted"]==0).sum())
    return dict(overlap=overlap,answered=complete)


def collect(split,trial=False,recreate=False):
    cases=read(SRC/"data"/f"{split}.jsonl.gz")
    archive=HERE/f"{split}.jsonl.gz"
    if archive.exists()and not recreate and not trial:
        raise FileExistsError(archive)
    if trial:cases=cases[:32]
    name="trial"if trial else split
    folder=OUT/name
    folder.mkdir(exist_ok=True)
    dest=OUT/(name+".bin")
    logs=[]
    pin={"engine":file_hash(EXE),"inputs":file_hash(SRC/f"data/{split}.jsonl.gz"),"split":split}
    marker=folder/"spec.json"
    if not trial:
        if marker.exists():assert json.loads(marker.read_text())==pin
        else:marker.write_text(json.dumps(pin))
    with dest.with_suffix(".tmp").open("wb")as f:
        for first in range(0,len(cases),128):
            block=folder/f"{first}.part"
            entry=block.with_suffix(".json")
            if trial or not entry.exists():
                rows=generate(cases[first:first+128],block)
                if not trial:
                    tmp=entry.with_suffix(".tmp")
                    tmp.write_text(json.dumps([file_hash(block),rows]))
                    tmp.replace(entry)
            else:
                h,rows=json.loads(entry.read_text())
                assert file_hash(block)==h
            f.write(block.read_bytes())
            logs.extend(rows)
    dest.with_suffix(".tmp").replace(dest)
    d=np.memmap(dest,dtype=DTYPE,mode="r")
    result=verify(split,d,logs)
    print(split,len(d),"writes",sum(v[2]for v in logs),result,flush=True)
    if not trial:
        data=[dict(records=len(d),sha=file_hash(dest),**result),*logs]
        if recreate:assert data==read(archive)
        else:write(archive,data)
    return d


def load(split):
    path=OUT/f"{split}.bin"
    assert file_hash(path)==read(HERE/f"{split}.jsonl.gz")[0]["sha"]
    return np.memmap(path,dtype=DTYPE,mode="r")


def report(d):
    print("mode counts, parent score, H cut, final cut, pending >1 step; last four in %")
    totals=np.zeros((4,6),dtype=np.int64)
    for i in range(0,len(d),131072):
        a=d[i:i+131072]
        ok=a["interrupted"]==0
        for j,x in enumerate((np.ones(len(a)),a["previous"]!=32767,a["h"]>=a["beta"],
                              (a["answer"]>=a["beta"])&ok,a["back"]>1,ok)):
            totals[:,j]+=np.bincount(a["mode"],x,minlength=4).astype(np.int64)
    for label,row in zip(("main","razor","after Q","evasion","all"),[*totals,totals.sum(0)]):
        n,a,b,c,z,m=row
        if n:print(label,n,*np.round(100*np.array([a/n,b/n,c/m,z/n]),3),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("splits",nargs="+",choices=("fit","valid","measure"))
    p.add_argument("--build",action="store_true")
    p.add_argument("--trial",action="store_true")
    p.add_argument("--run",action="store_true")
    p.add_argument("--recreate",action="store_true")
    a=p.parse_args()
    if a.build:build()
    for split in a.splits:
        if a.trial or a.run or a.recreate:
            d=collect(split,a.trial,a.recreate)
        else:
            d=load(split)
        report(d)
        del d
