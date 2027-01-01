"""Can one pair of root readings restore comparability between evaluators?"""

import argparse
import itertools
import chess

from router import (HERE,OUT,LIVE,NET,NET_HASH,SIMPLE,ENGINE,PREVIOUS,read,write,np,
                    subprocess,os,json,file_hash)
from compatibility import (RESULT,TYPES,facts,preferences,decomposition,gates,cases,
                           key,path,fmt,estimates)

EXE=OUT/("anchor.exe"if os.name=="nt"else"anchor")
ROOTS=HERE/"anchors.jsonl.gz"
MODELS=("H","staticS","Risk","Guard")
REV=HERE.parent/"revisit/models"


def build():
    OUT.mkdir(exist_ok=True)
    obj=OUT/"anchor.o"
    subprocess.run([os.getenv("CC","gcc"),"-std=c11","-O3","-march=native","-fwrapv","-Wall","-Wextra",
                    "-I",SIMPLE,"-I",ENGINE,"-DHERACLES_V33","-DC3=3","-DQ_MARGIN=31",
                    "-c",HERE/"anchor.c","-o",obj],check=True)
    opts=["-static","-Wl,--stack,33554432"]if os.name=="nt"else[]
    subprocess.run([os.getenv("CXX","g++"),*opts,obj,*[OUT/(k+".o")for k in ("board","nnue","movegen")],
                    *sorted(PREVIOUS.glob("sf_*.o")),"-o",EXE,"-lpthread"],check=True)


def observe(lines):
    assert file_hash(NET)==NET_HASH
    text="".join(" ".join(moves)+"\n"for moves in lines)
    run=subprocess.run([EXE,NET,REV/"Risk.bin",REV/"Guard.bin"],input=text,
                       text=True,stdout=subprocess.PIPE,check=True)
    return list(map(json.loads,run.stdout.splitlines()))


def collect():
    from sample import histories
    known=histories()
    answers=dict(zip(known,observe(known.values()),strict=True))
    before={r["key"]:np.array(r["values"][0])for r in read(RESULT)}
    for k,v in answers.items():
        assert np.array_equal(v[0],before[k][[TYPES.index(name)for name in MODELS]])
    for r,_,_,a,b in cases():
        for e in (a,b):
            v=answers[key(r["past"]+path(e))]
            flip=1-2*(len(path(e))%2)
            assert np.array_equal(flip*np.array(v[1][:2]),[e["hp"],e["sp"]])
    rows=read(LIVE/"dev.jsonl.gz")
    roots=observe(r["past"]for r in rows)
    result=[dict(exe=file_hash(EXE),net=NET_HASH,verified=len(answers),models=MODELS)]
    for r,v in zip(rows,roots,strict=True):
        assert (v is None)==chess.Board(r["fen"]).is_check()
        result.append(dict(id=r["id"],anchor=v))
    return result


def algebra():
    for ha,hb,sa,sb,z in itertools.product(range(-3,4),repeat=5):
        m=.5*(ha-hb+sa-sb)
        t=.5*(sa-ha+sb-hb)
        left,right=sa-z-hb,ha-sb+z
        assert left==m+(t-z) and right==m-(t-z)
        if (ha-hb)*(sa-sb)>0:
            assert ((left*m>0 and right*m>0)==(abs(t-z)<abs(m)))


def landmarks():
    header,*raw=read(ROOTS)
    data=np.zeros((len(raw),4))
    for i,r in enumerate(raw):
        assert i==r["id"]
        if r["anchor"]is not None:
            v=np.asarray(r["anchor"])
            data[i]=((v[0]-v[1])-(v[0,0]-v[1,0]))/2.
    diff,*_=estimates()
    a,b=diff["R12"],diff["V12"]
    use=(np.sign(a)==np.sign(b))&(abs(a)>=20)&(abs(b)>=20)
    values={x["key"]:np.asarray(x["values"][9])[[TYPES.index(name)for name in MODELS]]
            for x in read(RESULT)}
    per_root={}
    pairs=[]
    for r,_,_,a,b in cases():
        idx=r["id"]
        keys=[key(r["past"]+path(e))for e in (a,b)]
        for k,e in zip(keys,(a,b)):
            per_root.setdefault(idx,{})[k]=(values[k]-values[k][0])*(1-2*(len(path(e))%2))
        pairs.append((idx,keys))
    ids=[i for i,_ in pairs]
    prior=[]
    for i,keys in pairs:
        extra=[v for k,v in per_root[i].items()if k not in keys]
        prior.append(np.mean(extra,axis=0)if extra else np.zeros(4))
    return data[ids][use],np.array(prior)[use]


def analyze(detail):
    v,f,t,groups,_=facts()
    anchor,prior=landmarks()
    h=v[:,:,4,0]
    for i,k in enumerate(MODELS[1:],start=1):
        s=v[:,:,4,TYPES.index(k)]
        target=(s-h).mean(1)
        original=preferences(h,s,t)
        print(k,"copied independent expectation",original.mean(),"common",original[[0,3]].mean())
        for label,z in (("unaligned",np.zeros(len(h))),("root",anchor[:,i]),("half",anchor[:,i]/2),
                        ("others",prior[:,i]),("ideal",target)):
            u=preferences(h,s-z[:,None],t)
            assert np.array_equal(u[[0,3]],original[[0,3]])
            hh,sh,hs,ss=u
            if label=="ideal":
                assert np.array_equal(sh,hs)
                assert np.array_equal(sh,preferences(h,(h+s)/2,t)[3])
            spoiled=((hh==100)&(ss==100)&((sh==0)|(hs==0))).sum()
            rescued=((hh==0)&(ss==0)&((sh==100)|(hs==100))).sum()
            print(label,"MAE,MSE",round(np.mean(abs(z-target)),2),round(np.mean((z-target)**2),1),
                  "correct",round(u.mean(),3),"change",fmt((u-original).mean(0),groups),
                  "spoil/rescue",spoiled,rescued)
            if label=="root"and detail:
                for name,policy in gates(f):
                    new=decomposition(u,policy)[2]
                    old=decomposition(original,policy)[2]
                    print(" ",name,"root",round(new.mean(),3),"gain",fmt(new-old,groups))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    p.add_argument("--detail",action="store_true")
    a=p.parse_args()
    algebra()
    if a.run:
        if ROOTS.exists():
            p.error("Anchors exist")
        build()
        write(ROOTS,collect())
    analyze(a.detail)
