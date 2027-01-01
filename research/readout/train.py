"""Execute the first readout plan, selecting on validation only."""

import argparse
import hashlib
import json
import time

from learn import (FAMILIES, HERE, OUT, PLAYERS, Rows, calibrated, calibration,
                   control, fields, file_hash, integer, load, loss, margins,
                   np, original, run_one, target, weight)
import model
from collect import score


def trial(curve, allowed, orig, valid, evaluate):
    for step in range(8,-1,-1):
        candidate, clipped = integer(curve,orig,allowed,step/8)
        try:
            _,_,folds = model.validated(*candidate)
        except ValueError as e:
            print("shrink:",e,flush=True)
            continue
        result = score(valid,*candidate)
        value = evaluate(result)
        return candidate,dict(valid=value,shrink=step/8,clipped=clipped,folds=folds)
    raise AssertionError("Original readout failed")


def raw_file(name):
    return OUT/f"fit-{name}.npz"


def extract(name,rows,x):
    """Separate restartable checkpoints for the six expensive linear solves."""
    path = raw_file(name)
    if not path.exists():
        data = run_one(rows,x,name)
        with path.with_suffix(".tmp").open("wb") as f:
            np.savez(f,tables=np.stack([r[1] for r in data]),info=np.array([(r,a,e)for r,_,a,e in data]))
        path.with_suffix(".tmp").replace(path)
    with np.load(path) as archive:
        return [(int(r),table,int(k),float(err)) for (r,k,err),table
                in zip(archive["info"],archive["tables"],strict=True)]


def train(names, folder):
    begin = time.monotonic()
    fit,valid = load("fit"),load("valid")
    x,z = fields(fit), fields(valid)
    rows = Rows(fit)
    weights = weight(z,"R")
    goal = target(z,"U")
    evaluate = lambda y:loss(z,y-z["h"].astype(float),weights,.9,goal)
    out = {}
    orig = original()
    allowed = margins(orig)
    sets = calibration(x)
    folder.mkdir(exist_ok=True,parents=True)
    print("active",rows.codes.size,"H validation",evaluate(z["h"]),flush=True)

    def keep(name,candidate,info):
        # Deltas compress well and retain every integer decision. Rebuild
        # from the immutable original, without serializing a compiler binary.
        bias, values = candidate
        info["valid_H"] = evaluate(z["h"])
        info["rms_valid"] = float(np.sqrt(np.mean((score(valid,bias,values)-z["h"]).astype(float)**2)))
        path = folder/f"{name}.lut"
        if not path.exists():
            model.write(path,bias,values)
        else:
            assert all(np.array_equal(u,v) for u,v in zip(model.read(path),candidate))
        info["sha256"] = file_hash(path)
        out[name] = info
        print(name,info["valid"],info["rms_valid"],info["sha256"],flush=True)
        note = folder/f"{name}.json"
        if note.exists():
            assert json.loads(note.read_text())["sha256"] == info["sha256"]
        else:
            note.write_text(json.dumps(info,indent=2)+"\n")
    if "C" in names:
        table,offset,gain = control(x,orig)
        c,info = trial(table,allowed,orig,valid,evaluate)
        keep("C",c,dict(offset=offset.tolist(),gain=gain.tolist(),**info))
    for name in names:
        if name=="C":
            continue
        fits = extract(name,rows,x)
        notes = []
        candidates = []
        for ridge,table,steps,err in fits:
            curve,offset,gain = calibrated(table,rows,sets,orig)
            c,info = trial(curve,allowed,orig,valid,evaluate)
            notes.append(dict(ridge=ridge,steps=steps,residual=err,
                              offset=offset.tolist(),gain=gain.tolist(),**info))
            candidates.append(c)
        pick = min(range(len(notes)),key=lambda j:(notes[j]["valid"],-notes[j]["ridge"]))
        keep(name,candidates[pick],dict(ridge=notes[pick]["ridge"],valid=notes[pick]["valid"],grid=notes))
        if name=="U":
            c,info = trial(fits[pick][1],allowed,orig,valid,evaluate)
            keep("raw",c,dict(ridge=notes[pick]["ridge"],**info))
        print(name,"total elapsed",round(time.monotonic()-begin,1),flush=True)
    return out


def restore(name, source=PLAYERS):
    record = json.loads((source/f"{name}.json").read_text())
    b,t = original()
    with np.load(source/f"{name}.npz",allow_pickle=False) as d:
        candidate = b+d["bias"], t+d["value"]
    content = b"".join(a.astype("<i2").tobytes() for a in candidate)
    assert hashlib.sha256(content).hexdigest()==record["sha256"]
    dest = OUT/f"{name}.lut"
    if dest.exists():
        assert file_hash(dest)==record["sha256"]
    else:
        model.write(dest,*candidate)
    return dest


def archive(names):
    PLAYERS.mkdir(exist_ok=True)
    orig = original()
    for name in names:
        data = model.read(OUT/f"{name}.lut")
        with (PLAYERS/f"{name}.npz").open("xb") as stream:
            np.savez_compressed(stream,bias=(data[0]-orig[0]).astype("<i4"),
                                value=(data[1]-orig[1]).astype("<i4"))
        with (PLAYERS/f"{name}.json").open("xb") as stream:
            stream.write((OUT/f"{name}.json").read_bytes())
        restore(name)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--names",default="C"+FAMILIES)
    p.add_argument("--archive",action="store_true")
    p.add_argument("--restore",action="store_true")
    args = p.parse_args()
    ordered = list(args.names)+(["raw"] if "U" in args.names else [])
    assert set(args.names)<=set("C"+FAMILIES)
    OUT.mkdir(exist_ok=True)
    if args.restore:
        for name in ordered:
            print(restore(name))
    else:
        train(args.names,OUT)
        if args.archive:
            archive(ordered)
