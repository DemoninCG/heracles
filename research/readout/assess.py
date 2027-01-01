"""Evaluate the frozen readouts on new labels and earlier live decisions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from learn import (HERE, OUT, PLAYERS, calibration, fields, file_hash, groups, load,
                   loss, np, reduce_by, target, weight)
from collect import score
from compile import EXE
from model import read as read_lut
from train import restore
from positions import read, write
from results import ci, fmt, compare
from match import player
from run import prefix
from grade import board_after

LIVE = HERE.parent/"live"
MOVES = HERE/"dev-models-16384.jsonl.gz"
GRADES = HERE/"dev-models-16384-grades.jsonl.gz"
MEASURE = HERE/"data/measure-errors.jsonl.gz"
NAMES = ("H","C","raw","U","W","R","P","D","A")


def errors(x, change, d, w, rho):
    # Numerators per root. The same denominator applies to all models.
    r = x["id"]
    e = (change.astype(float)-d)*(1-2*x["side"])
    mass = np.bincount(r,w,minlength=512)
    sums = np.bincount(r,w*e,minlength=512)
    sq = np.bincount(r,w*e**2,minlength=512)
    numerator = sq-rho*(sums**2)/np.where(mass>0,mass,1)
    return mass,numerator


def generate_measure():
    data = load("measure")
    x = fields(data)
    d = target(x,"U")
    base = weight(x,"U")
    rng = weight(x,"R")
    subset = base*(x["rangeQ"]<=24)
    chosen = [("anchor",d,rng,.9),("uniform",d,base,0),("near",d,subset,0),
              ("pair",d,subset,1),("uncapped",x["s"].astype(float)-x["h"],rng,.9)]
    b,w,z = calibration(x)
    records = []
    numerators = {name:[] for name,_,_,_ in chosen}
    for name in NAMES:
        if name=="H":
            pred,pred_flip = x["h"],x["hflip"]
        else:
            model = read_lut(restore(name))
            pred,pred_flip = (score(data,*model,flip) for flip in (False,True))
        change = pred.astype(float)-x["h"]
        reverse = pred_flip.astype(float)-x["hflip"]
        tempo = reduce_by(b,w*(change+reverse)/2)/reduce_by(b,w)
        gain = reduce_by(b,w*z*(change-reverse)/2)/reduce_by(b,w*z*z)
        records.append(dict(name=name,rms=float(np.sqrt(np.mean(change**2))),
                            tempo=tempo.tolist(),gain=gain.tolist()))
        for metric,y,weights,rho in chosen:
            mass,num = errors(x,change,y,weights,rho)
            assert np.isclose(num.sum()/mass.sum(),loss(x,change,weights,rho,y))
            numerators[metric].append(num)
    rows = [dict(id=i,loss={name:[float(v[i]) for v in nums] for name,nums in numerators.items()})
            for i in range(512)]
    for name,_,weights,_ in chosen:
        den=np.bincount(x["id"],weights,minlength=512)
        for r,m in zip(rows,den,strict=True):
            r.setdefault("mass",{})[name]=float(m)
    return [dict(names=list(NAMES),stats=records),*rows]


def measure_report(data):
    meta,*rows=data
    cases = read(HERE/"data/measure.jsonl.gz")
    assert meta["names"]==list(NAMES) and all(r["id"]==c["id"] for r,c in zip(rows,cases,strict=True))
    cluster=np.array([r["cluster"]for r in cases])
    print("RMS of integer change; max absolute changes in tempo / positional coefficient")
    for entry in meta["stats"]:
        print(entry["name"],round(entry["rms"],3),round(max(map(abs,entry["tempo"])),3),
              round(max(map(abs,entry["gain"])),4))
    for key in rows[0]["loss"]:
        loss_sum=np.array([r["loss"][key] for r in rows])
        mass=np.array([r["mass"][key] for r in rows])
        value=loss_sum.sum(0)/mass.sum()
        print(key,dict(zip(NAMES,np.round(value,2).tolist())))
        # Paired ratio of aggregate sums, with the centered influence per
        # group, not an unweighted average of sparse endgame ratios.
        for a,b in (("C","H"),("raw","H"),("U","H"),("W","H"),("R","H"),
                    ("P","H"),("D","H"),("A","H"),("R","U"),("R","P"),
                    ("R","W"),("D","R"),("A","R"),("U","raw")):
            i,j=NAMES.index(a),NAMES.index(b)
            delta=value[j]-value[i]
            residual=(loss_sum[:,j]-loss_sum[:,i]-mass*delta)/mass.mean()
            print(f" {a:3} vs {b:3} loss reduction",fmt(delta+residual,cluster))


def decisions(cases,name):
    config = ["H",32768] if name=="twice" else [name if name=="H" else "lut:"+name,16384]
    if name not in ("twice","H"):
        restore(name)
    results=[]
    with player(EXE,config) as ask:
        for c in cases:
            assert ask("new")=="ready"
            answer=json.loads(ask(prefix(c).rstrip("\n")))
            results.append(answer)
    return results


def play(cases,workers):
    with ThreadPoolExecutor(workers) as pool:
        jobs = {name:pool.submit(decisions,cases,name)for name in (*NAMES,"twice")}
        cols = {name:job.result() for name,job in jobs.items()}
    return [dict(id=c["id"],**{name:v[i] for name,v in cols.items()}) for i,c in enumerate(cases)]


def audit(cases,plays):
    expected=read(LIVE/"dev-trace-16384.jsonl.gz")
    for c,p,ref in zip(cases,plays,expected,strict=True):
        assert c["id"]==p["id"]==ref["id"]
        for name in ("H","twice"):
            assert p[name][:4]==ref[name][:4]
        legal={m.uci()for m in board_after(c["past"]).legal_moves}
        for name in NAMES:
            a=p[name]
            assert a[0] in legal and 0<a[3]==a[5]<=16384 and a[4]==0
    print("H and double verified", len(plays))
    for name in NAMES:
        print(name,"changes",sum(p[name][0]!=p["H"][0] for p in plays),
              "depth",round(np.mean([p[name][2]for p in plays]),3))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--measure",action="store_true")
    p.add_argument("--run",action="store_true")
    p.add_argument("--grades",action="store_true")
    p.add_argument("-j",type=int,default=2)
    a=p.parse_args()
    if a.measure:
        if MEASURE.exists():
            p.error("Measurement exists")
        write(MEASURE,generate_measure())
    if MEASURE.exists():
        measure_report(read(MEASURE))
    cases=read(LIVE/"dev.jsonl.gz")
    if a.run:
        if MOVES.exists():
            p.error("Moves exist")
        results=play(cases,a.j)
        audit(cases,results)
        write(MOVES,results)
    elif MOVES.exists():
        audit(cases,read(MOVES))
    if a.grades:
        contrasts=[(name,"H")for name in (*NAMES[1:],"twice")]
        contrasts += [("R","U"),("R","W"),("R","P"),("D","R"),("A","R"),("U","raw")]
        compare(cases,[read(MOVES)],[read(GRADES)],contrasts)
