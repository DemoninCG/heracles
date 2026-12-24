"""Exploratory, read-only D32 pair-cost probe. Run under the project single-slot guard from the repository root."""
from pathlib import Path
import hashlib, json, subprocess as sp, tempfile
import numpy as np
import networkx as nx

lab = Path("heracles").resolve()
def load(path):
    return json.loads(path.read_bytes())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

book = Path("/home/corban/heracles-method/heracles/tune/books/8moves_v3.fen")
assert sha(book) == load(lab/"review/measurement/w2/evidence/panels.json")["book"]
lines = [f for f in book.read_text().splitlines() if f][18000:18064]
assert len(set(lines)) == len(lines) == 64
nom = load(lab/"discovery/pilot/lanes/nomination.json")
keys = [nom["plans"]["plus"][0][2]]
keys += sorted({k for _,_,k in nom["plans"]["plus"]} - set(keys))
assert keys[0] == "2:84" and len(keys) == 5
costs = np.array([nom["book"][k]["cost"] for k in keys], dtype=np.int64)

def sample(folder, exe, width, fens):
    text = ("\n".join(fens)+"\n").encode()
    baseline = sp.check_output([folder/"probe","8192"], input=text)
    r = sp.run([exe,"8192"], input=text, capture_output=True,check=True)
    assert len(baseline.splitlines()) == len(fens) and r.stdout == baseline
    data = np.frombuffer(r.stderr, dtype="<u4").astype(np.int64)
    totals = data[:len(fens)*7].reshape(-1,7).sum(0)
    n = totals[6]
    assert totals[:4].sum() == n * width
    hist = data[len(fens)*7:].reshape(width,width,4,4)
    i,j = np.triu_indices(width,1)
    assert not hist[j,i].any()
    hist[j,i] = hist[i,j].transpose(0,2,1)
    assert (hist.sum((2,3)) == 2*n).all()
    assert (hist.sum(3) == hist[:,0].sum(2)[:,None,:]).all()
    cube = hist.reshape(width,width,16) @ costs.T
    return n, cube, hist

def pairing(cube, original, *, orient=True, rematch=True, flexible=False):
    ways = cube if flexible else cube[:,:,:1]
    weights = ways.min(2)
    if rematch:
        graph = nx.Graph()
        for i,j in zip(*np.triu_indices(len(cube),1)):
            graph.add_edge(int(i),int(j),weight=int(min(weights[i,j],weights[j,i])))
        pairs = sorted((min(i,j),max(i,j)) for i,j in nx.min_weight_matching(graph))
        assert sorted([v for edge in pairs for v in edge]) == list(range(len(cube)))
    else:
        pairs = original
    plan = []
    for i,j in pairs:
        if orient and weights[i,j] > weights[j,i]:
            i,j = j,i
        plan.append((i,j,int(ways[i,j].argmin())))
    return plan

def run(width,prefix):
    folder = lab/"build/soft"/(prefix+"-quiet-joint")
    arch = load(lab/"soft/evidence/quiet"/f"W{width}_s2-{'unroll' if width == 64 else 'loop'}.json")["jit"]
    manifest = load(folder/"manifest.json")
    assert sha(folder/"probe") == arch["host"] and manifest["disk"] == arch["disk"]
    for file,digest in manifest["source"].items():
        assert sha(folder/file) == digest, file
    asm = (folder/"heracles/mac/m68k_hot.S").read_text()
    cell = asm[asm.index(".Lj0_in:"):asm.index(".Lj1_in:")]
    for i in range(width//2 if width == 64 else 4):
        assert cell.replace(".Lj0_",f".Lj{i}_") in asm
    original = [(i,i+1) for i in range(0,width,2)]
    # Reuse the exact D31 view observer, generalized only in its dimensions.
    lane = (lab/"discovery/lanes.h").read_text().replace("48",str(width)).replace("k < 24",f"k < {width//2}")
    prog = (lab/"trials/probe.c").read_text().replace('#include "traffic.h"',lane)
    prog = prog.replace("traffic_report();","finish_lanes();").replace("move_to_str(res.best_move, move);","observe_report(); move_to_str(res.best_move, move);")
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as temp:
        exe=Path(temp)/"observe"
        sp.run(["gcc","-std=c99","-O2","-mpopcnt","-DTRAFFIC_AUDIT","-DRELEASE_PROBE",*arch["flags"],"-I",folder/"heracles/engine","-x","c","-","-o",exe],input=prog.encode(),check=True)
        n,train,_ = sample(folder,exe,width,lines[:32])
        plans = dict(original=pairing(train,original,orient=False,rematch=False), flip=pairing(train,original,rematch=False), match=pairing(train,original))
        if width == 64: # In the unrolled build each slot can also have its own body.
            plans["body_only"] = pairing(train,original,orient=False,rematch=False,flexible=True)
            plans["joint"] = pairing(train,original,flexible=True)
        m,test,hist = sample(folder,exe,width,lines[32:])
    print(f"H{width} 32+32 openings, 8192 counts, {n}+{m} actual evaluations, baseline traces match")
    def price(plan,panel):
        return sum(panel[i,j,k] for i,j,k in plan)
    for name,plan in plans.items():
        per = price(plan,test)/m
        low_only = sum(hist[i,j,2:,:2].sum() for i,j,k in plan)/(m*width)
        print(f" {name:10s} fit saved {1-price(plan,train)/price(plans['original'],train):.3%}, check saved {1-price(plan,test)/price(plans['original'],test):.3%}, {per:.1f} modeled pair clocks/eval, lower-only {low_only:.2%}")

for h,p in [(64,"dev"),(96,"h96"),(112,"wide"),(128,"h128")]:
    run(h,p)
