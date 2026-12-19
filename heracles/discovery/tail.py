#!/usr/bin/env python3
"""D21. Compile a fixed tied integer fixture; isolate copies from ancestral reads."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

from field import HERE, HOME, OUT, PILOT, build, digest, edit, load, save
from handoff import application, manifest
from integer import arrays, decode, lut, validate
from owner import fixtures
from reference import GOLDEN, HeraclesMacWorker, START, guest_check, probe
from resources import audit
from timing import identity, linked
from transitions import startup

ARMS = ("base","C","A","CA")
LOCK = PILOT/"compile-tail.md"
DATA = PILOT/"tail"
PARENT = OUT/"d16-all"


def encode_rows(a):
    """Keep the entire old prefix code. Only change the symbols being sent."""
    code = 0
    words = {}
    symbols = iter(a["NNUE_HUFF_SYMS"])
    for bits,n in enumerate(a["NNUE_HUFF_BLCNT"]):
        code *= 2
        for _ in range(n):
            value = int(a["NNUE_CODEBOOK"][next(symbols)])
            assert value not in words and code<2**bits
            words[value] = format(code,f"0{bits}b")
            code += 1
    x = decode(a).reshape(12,64,48).copy()
    palette = np.array(sorted(words))
    sq = np.arange(64)
    color = (sq+sq//8)%2
    for p in range(12):
        if p%6 in (0,5):
            continue
        for subset in ([color==0,color==1] if p%6==2 else [sq>=0]):
            bank = x[p,subset,32:]
            dist = np.abs(palette[:,None]*len(bank)-bank.sum(0))
            x[p,subset,32:] = palette[dist.argmin(0)]
    bits = "".join(words[k] for i,row in enumerate(x.reshape(-1,48))
                   if i//64%6 or 8<=i%64<56 for k in row)
    stream = np.packbits(np.frombuffer(bits.encode(),dtype="u1")-48)
    return x.reshape(-1,48),stream


def project(text):
    src = arrays(text)
    x,stream = encode_rows(src)
    dst = {k:v.copy() for k,v in src.items()}
    dst["NNUE_L0_COMP"] = stream
    for power in range(16):
        for key,cap in (("NNUE_W1",32767),("NNUE_BENDS",127)):
            orig = src[key].reshape(8,2,48,-1)[:,:,32:]
            out = dst[key].reshape(8,2,48,-1)[:,:,32:]
            pos = np.rint((orig[:,0]-orig[:,1])/(2<<power)).clip(-cap,cap)
            out[:,0],out[:,1] = pos,-pos
        table = lut(dst)
        left = table[:,32:48]
        np.testing.assert_array_equal(left,-table[:,80:])
        spans = np.ptp(left,axis=2).sum(1)
        if max(spans)<=32766:
            break
    assert max(spans)<=32766
    for key,n in (("NNUE_L0_COMP",16),("NNUE_W1",8),("NNUE_BENDS",16)):
        values = dst[key]
        body = ",\n".join("    "+", ".join(map(str,values[i:i+n])) for i in range(0,len(values),n))
        text,count = re.subn(key+r"\[\d+\]\s*=\s*\{[^}]*\}",f"{key}[{len(values)}] = {{\n{body}\n}}",text)
        assert count==1
    text = edit(text,f"#define NNUE_L0_COMP_LEN {len(src['NNUE_L0_COMP'])}u",
                f"#define NNUE_L0_COMP_LEN {len(stream)}u")
    parsed = arrays(text)
    for k in src:
        np.testing.assert_array_equal(parsed[k],dst[k])
    np.testing.assert_array_equal(decode(parsed),x)
    bound = int((abs(src["NNUE_B0"])+np.sort(abs(x),axis=0)[-33:].sum(0)).max())
    assert bound<=8191
    return text,dict(extra_halvings=power,spans=spans.tolist(),bound=bound,compressed=len(stream))


def key_files():
    return {s:digest(HERE/s) for s in ("tail.py","tail.S")}


def prepare():
    parent = load(PILOT/"combined.json")
    assert all(parent[k]==v for k,v in identity("d16-all").items())
    header,info = project((PARENT/"heracles/engine/nnue_data.h").read_text())
    DATA.mkdir(exist_ok=False)
    (DATA/"fixture.h").write_text(header)
    info.update(header=digest(DATA/"fixture.h"),lock=digest(LOCK),parent=parent["application"])
    save(DATA/"projection.json",info)
    print(info)


def transform(tree,slot):
    if slot=="base":
        return
    asm = tree/"mac/m68k_hot.S"
    body = asm.read_text()
    # The first move of an invariant run points back to its predecessor;
    # the predecessor can be dirty. Neither its values nor its tag are
    # consumed until a real readout. The same tag also steers SWAR copy.
    first = body.index("\tcmp.b\t#6, %d0",body.index("\n.mm_entry:"))
    last = body.index(".mm_acc_fill:\n",first)
    old = body[first:last]
    assert old.count(".mm_acc_fill")==2
    king = old[old.index("\tmove.w\t%d2, %d1"):].replace(".mm_acc_fill",".t_reset")
    body = body[:first]+"""\tcmp.b\t#6, %d0
\tbeq.s\t.t_king
\tcmp.b\t#1, %d0
\tbeq.s\t.t_reset
\ttst.w\t%d4
\tbmi.s\t.t_reset
\tmove.w\t#0x8001, 206(%a0)
\tbra.s\t.mm_acc_fill
.t_king:
"""+king+""".t_reset:
\tmove.w\t#0x8000, 206(%a0)
"""+body[last:]
    if "C" in slot:
        for offset in ("64","ACC_B2"):
            step = "\tSWAR_QUIET_8\t"+offset+"\n"
            body = edit(body,step,f"""\tcmpi.w\t#0x8001, 206(%a3)
\tbne.s\t.t_full_{offset}
\tmovem.l\t(%a0)+, %d0-%d7
\tmovem.l\t%d0-%d7, {offset}(%a3)
\tbra.s\t.t_join_{offset}
.t_full_{offset}:
{step}.t_join_{offset}:
""")
    if "A" in slot:
        marker = "\t.size\tnnue_eval_m68k, .-nnue_eval_m68k\n"
        assert body.count("\tjsr\tnnue_eval_m68k\n")==2
        body = body.replace("\tjsr\tnnue_eval_m68k\n","\tjsr\ttail_readout\n")
        body = edit(body,marker,marker+"\n"+(HERE/"tail.S").read_text()+"\n")
    asm.write_text(body)
    nn = tree/"engine/nnue.c"
    marker = "void nnue_refresh_slot(const Board *b, NnueAcc *acc)\n{"
    nn.write_text(edit(nn.read_text(),marker,marker+"""
#ifdef __m68k__
    typedef char tail_word[(sizeof(NnueAcc)==208 && offsetof(NnueAcc,pad)==205) ? 1 : -1];
    acc->pad[1] = 0x80;
    acc->pad[2] = 0;
#endif"""))


def disk(slot):
    name = "d21-"+slot
    base = load(DATA/"projection.json")
    assert slot in ARMS and base["lock"]==digest(LOCK) and base["header"]==digest(DATA/"fixture.h")
    info = identity("d16-all")
    assert info["application"]==base["parent"]
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(PARENT/"heracles"/sub,tree/sub)
        transform(tree,slot)
        build.HOME = tree
        try:
            build.build(name,manifest(PARENT)["flags"],True,DATA/"fixture.h")
        finally:
            build.HOME = HOME
    path = OUT/name
    raw = manifest(path)
    assert raw["free"]>=4096 and (path/"mac.dsk").stat().st_size==819200
    assert digest(path/"heracles/engine/nnue_data.h")==base["header"]
    assert digest(path/"heracles/engine/book_data.h")==digest(PARENT/"heracles/engine/book_data.h")
    _,_,macro = linked(path)
    assert macro.hex()==info["macro"]
    elf = path/"heracles/build/cmake/Heracles.code.bin.gdb"
    symbols = subprocess.check_output(["nm","-Sn",elf],text=True).splitlines()
    sizes = {r.split()[-1]:int(r.split()[1],16) for r in symbols if " T " in r or " t " in r
             if r.split()[-1] in ("tail_readout","nnue_eval_m68k","nnue_apply_both_m68k","make_move_fast")}
    assert ("tail_readout" in sizes)==("A" in slot)
    result = dict(name=name,slot=slot,uci=raw["uci"],application=application(path),disk=raw["disk"],
                  free=raw["free"],asm=digest(path/"heracles/mac/m68k_hot.S"),sizes=sizes,
                  files=key_files(),lock=base["lock"],header=base["header"],ticks_to_tt=startup(path),
                  seconds=round(time.monotonic()-start,3))
    save(DATA/(slot+".json"),result)


def population():
    suites = fixtures()
    specs = load(GOLDEN/"SprintAD.json")["suites"][1:]
    for item in specs:
        suites[str(item["nodes"])] = item
    assert list(suites)==["ordinary","late","transfer","64","1024","16384"]
    return suites


def baseline():
    inputs = population()
    arm = "d21-base"
    saved = load(DATA/"base.json")
    for slot in ARMS:
        current = load(DATA/f"{slot}.json")
        assert all(saved[k]==current[k] for k in ("uci","lock","header","files"))
        assert manifest(OUT/current["name"])["uci"]==saved["uci"]
    time0 = time.monotonic()
    host = {k:probe(arm,s["lines"],s["nodes"]) for k,s in inputs.items()}
    assert sum(map(len,host.values()))==299
    save(DATA/"oracle.json",dict(host=host,uci=saved["uci"],seconds=round(time.monotonic()-time0,3)))


def test(slot,core="jit"):
    assert slot in ARMS
    t0 = time.monotonic()
    config = load(DATA/f"{slot}.json")
    name = config["name"]
    src = OUT/name
    oracle = load(DATA/"oracle.json")
    assert manifest(src)["uci"]==config["uci"]==oracle["uci"]
    assert config["files"]==key_files() and application(src)==config["application"]
    assert digest(src/"mac.dsk")==config["disk"]
    rec = dict(core=core,application=config["application"],ticks={},oracle=digest(DATA/"oracle.json"))
    if core=="jit":
        subprocess.run([src/"uci","perft"],check=True)
        mac = HeraclesMacWorker(str(src/"mac.dsk"))
        try:
            kiwi = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
            for fen,depth,want in ((START,3,8902),(START,4,197281),(kiwi,3,97862)):
                mac.set_fen(fen)
                assert mac.perft(depth)[0]==want
        finally:
            mac.close()
        audit(name)
        rec["resources"] = load(src/"resources.json")
        validate(name,True)
    for k,spec in population().items():
        mac = HeraclesMacWorker(str(src/"mac.dsk"),core=core)
        result = guest_check(name,spec["lines"],spec["nodes"],oracle["host"][k],mac)
        rec["ticks"][k] = result["ticks"]
    assert sum(map(len,rec["ticks"].values()))==299 and digest(src/"mac.dsk")==config["disk"]
    rec["seconds"] = round(time.monotonic()-t0,3)
    save(DATA/f"{slot}-{core}.json",rec)


def score():
    records = {k:load(DATA/f"{k}-jit.json") for k in ARMS}
    oracle = load(DATA/"oracle.json")
    for k,r in records.items():
        b = load(DATA/f"{k}.json")
        assert b["lock"]==digest(LOCK) and b["files"]==key_files()
        assert b["header"]==digest(DATA/"fixture.h") and b["uci"]==oracle["uci"]
        assert b["application"]==r["application"] and b["free"]>=4096
        assert r["resources"]["tt"]==1572864 and r["oracle"]==digest(DATA/"oracle.json")
        assert {s:len(t) for s,t in r["ticks"].items()}=={s:len(t) for s,t in oracle["host"].items()}
    summary = {}
    for suite in ("ordinary","late","transfer"):
        totals = {k:sum(r["ticks"][suite]) for k,r in records.items()}
        dense,c,a,both = totals.values()
        gain = {k:100*(dense-v)/dense for k,v in totals.items()}
        summary[suite] = dict(ticks=totals,gain=gain,increment=100*(min(c,a)-both)/dense,
                              interaction=c+a-both-dense)
    def clears(k):
        return all(s["gain"][k]>=(0 if n=="late" else 1) for n,s in summary.items())
    joint = clears("CA") and all(s["increment"]>=(0 if n=="late" else .25)
                                 for n,s in summary.items())
    summary["prefer"] = "CA" if joint else next((k for k in ("C","A") if clears(k)),None)
    return summary


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    action = sys.argv[1]
    if action=="build" and len(sys.argv)==2:
        prepare()
    if action=="check" and len(sys.argv)==2:
        baseline()
    if action in ("build","check"):
        if len(sys.argv)==2:
            def launch(k):
                subprocess.run([sys.executable,__file__,action,k],check=True)
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(launch,ARMS))
        else:
            (disk if action=="build" else test)(sys.argv[2])
    elif action=="result":
        report = score()
        print(report)
        path = DATA/"result.json"
        if path.exists():
            assert load(path)==report
        else:
            save(path,report)
    elif action=="interp":
        selected = score()["prefer"]
        assert selected and selected==load(DATA/"result.json")["prefer"]
        test(selected,"interp")
    else:
        raise ValueError(action)
