"""Compare teaching targets on identical legal questions from different candidates."""

import argparse
import os
import subprocess
import sys

import chess

from sample import HERE, read, write, cases, path, key, np
from results import fmt

sys.path.insert(0,str(HERE.parent/"revisit"))
from contact import Graph, saved, MODELS, DTYPE

READOUT=HERE.parent/"readout"
READER=READOUT/"build"/("readout.exe" if os.name=="nt" else "readout")
STUDENTS=HERE/"students.jsonl.gz"


def alternatives():
    seen={}
    for root,_,_,a,b in cases():
        for e in (a,b):
            k=key(root["past"]+path(e))
            seen.setdefault(k,e)
            assert seen[k]["h"]==e["h"] and seen[k]["s"]==e["s"]
    n=len(seen)
    d=np.zeros(n,dtype=DTYPE)
    side=np.ones(n,dtype=int)
    fens=[]
    for i,e in enumerate(seen.values()):
        b=chess.Board(e["fen"])
        b.halfmove_clock=e["clock"]
        side[i]=1-2*(len(path(e))%2)
        fens.append(b.fen(en_passant="fen"))
        for sq,pc in b.piece_map().items():
            d["pc"][i,sq]=pc.piece_type + 8*(not pc.color)
        d["x"][i,[7,8,10,12]]=[e["phase"],int(not b.turn),side[i]*e["mat"],side[i]*e["h"]]
    change=Graph().predict(d,saved())
    h=side*d["x"][:,12]
    estimated={k:h+side*diff for k,diff in zip(MODELS,change.T,strict=True)}
    text="".join(f"ucinewgame\nposition fen {fen}\neval\n"for fen in fens)+"quit\n"
    for name in ("original","raw","U","R","D","A"):
        env=dict(os.environ,HERACLES_READOUT=str(READOUT/"build"/f"{name}.lut"))
        result=subprocess.run([READER],input=text,text=True,capture_output=True,env=env,check=True)
        scores=np.array([int(s.split()[1]) for s in result.stdout.splitlines() if s.startswith("eval ")])
        assert len(scores)==n
        if name=="original":
            assert np.array_equal(h,scores*side)
        else:
            estimated[name]=scores*side
    return [dict(key=k,values={name:int(a[j]) for name,a in estimated.items()})for j,k in enumerate(seen)]


def calibration(z,clusters):
    result=np.empty(z.shape,dtype=float)
    for fold in range(5):
        use=clusters%5==fold
        rows=np.sort(abs(z[~use]).ravel())
        x=z[use]
        u=abs(x)
        middle=np.searchsorted(rows,u,side="left")+np.searchsorted(rows,u,side="right")
        result[use]=np.sign(x)*middle/(2*len(rows))
    return result


def estimates():
    pairs=list(cases())
    clusters=np.array([r["cluster"]for r,*_ in pairs])
    group=np.array([g for _,g,*_ in pairs])
    roots=np.array([1 if len(r["past"])%2==0 else -1 for r,*_ in pairs])[:,None]
    endpoints=[[a,b]for r,g,n,a,b in pairs]
    keys=[[key(r["past"]+path(e))for e in (a,b)]for r,g,n,a,b in pairs]
    x={name:np.array([[e[name]for e in pair] for pair in endpoints])for name in
       ("h","s","hp","sp","value","phase","k")}
    z={"H":x["h"],"returned":x["value"],"staticS":x["s"]}
    z["board"]=x["h"]+(x["s"]-x["h"]-x["sp"]+x["hp"])*.5
    z["tempo"]=x["h"]+(x["s"]-x["h"]+x["sp"]-x["hp"])*.5
    students={r["key"]:r["values"]for r in read(STUDENTS)}
    for name in next(iter(students.values())):
        z[name]=np.array([[students[k][name]for k in pair]for pair in keys])
    for engine in "SPRV":
        grades={r["key"]:r["scores"]for r in read(HERE/f"{engine}.jsonl.gz")}
        assert set(grades)==set(students)
        for d in (("4","8") if engine in "SP" else ("12",)):
            z[engine+d]=roots*np.array([[grades[k][d][0]for k in row]for row in keys])
    vals={k:calibration(z[k],clusters)for k in ("S8","P4","P8")}
    for p in ("P4","P8"):
        z["S8+"+p]=.5*(vals["S8"]+vals[p])
        frac=np.where(x["phase"].mean(1)>6,.75,.5)[:,None]
        z["phase"+p]=frac*vals["S8"]+(1-frac)*vals[p]
    same=np.all(x["h"]==x["value"],axis=1)
    return {k:v[:,0]-v[:,1]for k,v in z.items()},clusters,group,same


def report():
    diff,groups,cell,unchanged=estimates()
    print("Pairs, clusters",len(cell),len(set(groups)))
    pred={k:np.sign(v)for k,v in diff.items() if k not in ("V12","R12")}
    judges={k:np.where(abs(diff[k])>=20,np.sign(diff[k]),0)for k in ("V12","R12")}
    consensus=np.where(judges["V12"]==judges["R12"],judges["V12"],0)
    known=consensus!=0
    sel=[np.ones_like(known),cell<2,cell>=2,unchanged,~unchanged,*[cell==j for j in range(4)]]
    print("All, same mover, opposite, unchanged H, changed H, cells 0-3")
    print("sizes       ",[int(m.sum())for m in sel])
    print("both decide ",[int((m&known).sum())for m in sel])
    print("disagree    ",[int(((judges['V12']*judges['R12']<0)&m).sum())for m in sel])
    result={k:50*(1+v*consensus) for k,v in pred.items()}
    print("Consensus: correct / tied prediction / wrong; %, clustered interval and subset means")
    for k,v in result.items():
        part=[round(float(v[m&known].mean()),2) for m in sel[1:]]
        print(f"{k:10}",*[int(sum(v[known]==j))for j in (100,50,0)],fmt(v[known],groups[known]),part)
    print("Contrasts on decisions")
    for a,b in (("staticS","H"),("returned","H"),("board","staticS"),("Guard","H"),("Edges","Guard"),
                ("raw","H"),("R","U"),("S8","staticS"),("P8","P4"),("S8","P8"),("S8+P4","S8"),
                ("S8+P8","S8"),("phaseP4","S8"),("phaseP8","S8")):
        print(a,b,fmt((result[a]-result[b])[known],groups[known]))
    print("Referee-specific agreement; third voter changes to avoid the referee")
    for k in (*pred,"majority"):
        total=np.zeros(len(cell))
        count=np.zeros(len(cell))
        for voter,ref in (("R12","V12"),("V12","R12")):
            answer=judges[ref]
            if k=="majority":
                # Vote on strict rankings. If ties leave no majority, abstain.
                v=np.stack((pred["S8"],pred["P8"],np.sign(diff[voter])))
                p=((v>0).sum(0)>=2).astype(int)-((v<0).sum(0)>=2)
            else:
                p=pred[k]
            total+=50*(1+p*answer)*(answer!=0)
            count+=answer!=0
        use=count>0
        print(k,int(use.sum()),fmt((total[use]/count[use]),groups[use]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--students",action="store_true")
    p.add_argument("--report",action="store_true")
    a=p.parse_args()
    if a.students:
        if STUDENTS.exists():
            p.error("Student labels exist")
        write(STUDENTS,alternatives())
    if a.report:
        report()
