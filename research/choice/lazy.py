"""Build the deferred Q reader and check it against eager acquisition."""

import argparse
from pathlib import Path
import sys
from router import (HERE,LIVE,OUT,NET,NET_HASH,SIMPLE,ENGINE,PREVIOUS,PRICES,SEED,
                    np,os,json,struct,subprocess,file_hash,read,write,replace)
from run import prefix
from match import MATCH,block

BIN=OUT/"lazy"
EXE=BIN/("lazy.exe"if os.name=="nt"else "lazy")
ARCHIVE=HERE/"deferred.jsonl.gz"
TABLES=HERE/"bands.npz"


def build():
    BIN.mkdir(exist_ok=True,parents=True)
    source=(HERE/"choose.c").read_text()
    source=(source[:source.index("static void setup(")]+
            source[source.index("static int stronger("):source.index("static unsigned chance(")]
            +'#include "lazy.inc"\n'+source[source.index("#define choose_move search_core"):])
    source=replace(source,"    bill=(Bill){0};","    bill=(Bill){0};\n    reset_observer();")
    source=replace(source,"    b->acc=NULL;","    b->acc=NULL;\n    diagnostic();")
    source=replace(source,"static uint8_t table[CELLS*GAPS];","")
    (BIN/"lazy.c").write_text(source)
    src=(SIMPLE/"search.c").read_text()
    src=replace(src,"turn.nodes % 64 == 0 && turn.nodes >= turn.limit",
                "32u*turn.nodes + bill.extra >= 32u*turn.limit")
    src=replace(src,"if (cached != NO_EVAL) return cached;",
                "if (cached != NO_EVAL) return old_read(b,cached,alpha,beta);")
    src=replace(src,"    return eval_position(b);\n}","    return new_read(b,alpha,beta);\n}")
    (BIN/"search.inc").write_text(src)
    objs=[]
    for path in (BIN/"lazy.c",SIMPLE/"history.c",ENGINE/"movegen.c",ENGINE/"board.c",ENGINE/"nnue.c"):
        obj=BIN/(path.stem+".o")
        subprocess.run([os.getenv("CC","gcc"),"-O3","-march=native","-fwrapv","-std=c11",
                        "-Wall","-Wextra","-DHERACLES_V33","-DC3=3","-DQ_MARGIN=31","-I",BIN,
                        "-I",HERE,"-I",SIMPLE,"-I",ENGINE,"-c",path,"-o",obj],check=True)
        objs.append(obj)
    opts=["-static","-Wl,--stack,33554432"]if os.name=="nt"else[]
    subprocess.run([os.getenv("CXX","g++"),*opts,*objs,*sorted(PREVIOUS.glob("sf_*.o")),
                    "-o",EXE,"-lpthread"],check=True)
    print(EXE,file_hash(EXE),flush=True)


def band(name):
    model,task,*rest=name.split("-")
    if task.isdigit():
        width=int(task)
        assert not rest and 0<=width<=127
        return np.tile(np.array([-width,width],dtype="i1"),(256,1)),width
    assert task in ("A","H")
    kind,price=rest
    with np.load(TABLES,allow_pickle=False)as f:
        values=f[f"policy-{model}-{task}-state-{kind}-{price}"]
    assert values.shape==(256,2)and values.dtype==np.int8
    return values,0 if kind=="cheap"else 64


def blob(name,eager=False,free=False,cost=None):
    model=name[0]
    table,late=band(name)
    price=PRICES[model] if cost is None else cost
    gate=1
    if free:
        gate=price=0
    g=b""
    if model in ("G","R"):
        g=(HERE.parent/"revisit/models"/("Guard.bin"if model=="G"else "Risk.bin")).read_bytes()
    return struct.pack("<8I",0x20261228,"HRGS".index(model),int(eager),price,gate,late,512,SEED)+table.tobytes()+g


def config(name,eager=False,free=False,cost=None):
    filename=name+("-now"if eager else "-wait")+("-free"if free else "")+("-"+str(cost)if cost else"")
    path=BIN/(filename+".choice")
    data=blob(name,eager,free,cost)
    if path.exists():
        assert path.read_bytes()==data
    else:
        with path.open("xb")as f:
            f.write(data)
    return path


def audit_actions(name,eager):
    source=config(name,eager)
    header=struct.unpack("<8I",source.read_bytes()[:32])
    a,late=band(name)
    args=[EXE,NET,"16384","play",source,BIN/"audit.dat"]
    starts=read(MATCH/"smoke.jsonl.gz")[:3]
    commands="".join("new\n"+r["fen"]+"\t\n"for r in starts)
    run=subprocess.run(args,input=commands+"quit\n",stdout=subprocess.PIPE,text=True,check=True)
    result=[json.loads(t)for t in run.stdout.splitlines()if t!="ready"]
    assert len(result)==3
    items=np.fromfile(args[-1],dtype="<i4").reshape(-1,14)
    assert len(items)==sum(r[7]for r in result)
    phase,mat,h,alpha,beta,fresh,old,l,u,raw,end,response,lo,hi=items.T
    unknown=old==-128
    wide=alpha+1!=beta
    g=(phase>=10).astype(int)+(phase>=13)+(phase>=19)
    bin8=lambda x:np.clip(x//128+4,0,7)
    idx=64*g+8*bin8(h)+bin8(mat-h)
    low,high=np.where((phase>6)[:,None],a[idx],np.array([-late,late])).T
    assert np.array_equal(l[unknown],low[unknown])and np.array_equal(u[unknown],high[unknown])
    obtain=unknown&(wide|eager|((beta>h+l)&(beta<=h+u)))
    paid=obtain&(l!=u)
    assert np.array_equal(paid,raw!=32767)
    assert np.all(~fresh.astype(bool)|unknown)
    new=np.where(obtain,np.clip(raw-h,low,high),old)
    assert np.array_equal(new,end)
    # Arbitrary values over the uncertain interval give the same response
    # in an unpurchased scout. Test *both* extremes.
    for extreme in (l,u):
        score=h+np.where(end==-128,extreme,end)
        pred=np.where(wide,score,np.where(score>=beta,np.maximum(h,beta),np.minimum(h,alpha)))
        assert np.array_equal(response,pred)
    assert sum(r[4]for r in result)==paid.sum()
    assert all(r[5]==32*r[3]+r[4]*header[3]+r[6]*header[4]for r in result)
    return dict(name=name,eager=eager,rows=len(items),paid=int(paid.sum()),turns=result,sha=file_hash(args[-1]))


def compare(name,starts,mode,note):
    cfg=config(name,mode=="eager",True)
    args=[EXE,NET,"16384","play",cfg]
    commands="".join("new\n"+prefix(r)for r in starts)
    env=dict(os.environ,CHECK_LAZY="2" if mode=="repair" else "1")
    run=subprocess.run(args,input=commands+"quit\n",capture_output=True,text=True,env=env)
    if run.returncode:
        raise RuntimeError((name,mode,run.stderr[-400:]))
    turns=[json.loads(t)for t in run.stdout.splitlines()if t!="ready"]
    stats=[list(map(int,t.split()))for t in run.stderr.splitlines()]
    assert len(turns)==len(stats)==len(starts)
    for r,s in zip(turns,stats,strict=True):
        assert r[5]==32*r[3]and r[10]==r[4]and 0<=s[1]<=r[4]<=s[0]<=r[7]
        if mode=="eager":
            assert s[1]==s[5]==s[6]==0
    print(name,mode,"paid",sum(t[4]for t in turns),"Q reads",sum(t[7]for t in turns),
          "new/paid late/known/aliases/clock/bad/repaired",np.sum(stats,axis=0).tolist(),flush=True)
    for i,(v,s)in enumerate(zip(turns,stats,strict=True)):
        note[i][name+"-"+mode]=[v,s]
    return turns,np.sum(stats,axis=0)


def verify():
    assert file_hash(NET)==NET_HASH
    cases=read(LIVE/"dev.jsonl.gz")
    ref=read(LIVE/"dev-trace-16384.jsonl.gz")
    records=[dict(id=r["id"])for r in cases]
    tests=[]
    for name in ("G-0","G-64","G-A-free-5","S-64","S-H-free-10"):
        for eager in (False,True):
            tests.append(audit_actions(name,eager))
        fast,counts=compare(name,cases,"lazy",records)
        if name=="G-0":
            assert all(t[:4]==r["H"][:4]and t[4]==0 for t,r in zip(fast,ref,strict=True))
            continue
        slow,_=compare(name,cases,"eager",records)
        duplicate=[s[:4]==f[:4]for f,s in zip(fast,slow,strict=True)]
        print(name,"decisions equal",sum(duplicate),flush=True)
        if counts[5]:
            fast,stats=compare(name,cases,"repair",records)
            assert stats[5]==stats[6]
        for r,s in zip(fast,slow,strict=True):
            assert s[:4]==r[:4]and s[5:10]==r[5:8]+[s[8],r[9]]
            assert r[4]<=s[4]and r[11:]==s[11:]
    return [dict(exe=file_hash(EXE),tables=file_hash(TABLES),checks=tests),*records]


def report():
    meta,*rows=read(ARCHIVE)
    print("Verified",sum(t["rows"]for t in meta["checks"]),"decisions on",len(meta["checks"])*3,"test turns")
    for k in rows[0]:
        if k=="id":continue
        y=np.array([r[k][0][2:]for r in rows])
        z=np.array([r[k][1]for r in rows])
        print(k,"paid",round(y[:,2].mean(),2),"per turn, coverage",round(100*y[:,2].sum()/z[:,0].sum(),3),
              "stats",z.sum(0).tolist())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",action="store_true")
    p.add_argument("--run",action="store_true")
    a=p.parse_args()
    if a.build:build()
    if a.run:
        if ARCHIVE.exists():p.error("Evidence exists")
        write(ARCHIVE,verify())
    if ARCHIVE.exists():report()
