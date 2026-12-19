#!/usr/bin/env python3
"""D05: port the opposed and interleaved layouts to old FE, with common mathematics."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import numpy as np

from history import (HERE, ROOT, FE, LIMIT, digest, source, snapshot, workload,
                     guest_check, HeraclesMacWorker)
from census import edit
from fidelity import ACTIVE, arrays, away, compress, layouts, net, scores
from handoff import application
from integer import positions, ROW
from reference import GOLDEN


def array(kind, name, values):
    lines = [", ".join(map(str,values[i:i+16])) for i in range(0,len(values),16)]
    return f"static const {kind} {name}[{len(values)}] = {{\n"+",\n".join(lines)+"\n};\n"


def header(checkpoint):
    w,b,_,_ = net(checkpoint)
    counts, syms, stream = compress(np.rint(128*w[ACTIVE]).astype(int).ravel())
    orig = arrays(source("A","engine/nnue_data.h").decode())
    return (f"#define NNUE_L0_COMP_LEN {len(stream)}u\n" +
            array("uint8_t","NNUE_HUFF_BLCNT",counts) +
            array("int16_t","NNUE_HUFF_SYMS",syms) +
            array("uint8_t","NNUE_L0_COMP",stream) +
            array("int16_t","NNUE_B0",np.rint(128*b).astype(int)) +
            array("int16_t","NNUE_W1",orig["NNUE_W1"]) +
            array("int16_t","NNUE_B1",orig["NNUE_B1"]))


def engine(text, opposed):
    # Preserve both refresh paths, stack and delta algebra. The proven bounds
    # also fit signed longs; use unsigned intermediate sums for the C kernels.
    pairs = 257 if opposed else 258
    lo, hi = (-2,2) if opposed else (4,4)
    index = "128 + (lane ? q : -q)" if opposed else "q*2+lane"
    text = edit(text, "g_nnue_lut[NNUE_N_BUCKETS][2 * NNUE_H][64];",
                f"g_nnue_lut[NNUE_N_BUCKETS][NNUE_H][{pairs}];")
    text = edit(text,"static int8_t nnue_huff_next","static int16_t nnue_huff_next")
    text = edit(text,"return (int8_t)NNUE_HUFF_SYMS","return NNUE_HUFF_SYMS")
    for field, scale, j in [("lo",lo,"j * 2"),("hi",hi,"j * 2 + 1")]:
        text = edit(text,f"{field} = (int16_t)((int16_t)nnue_huff_next(&hd) << 1);",
                    f"{field} = {scale} * nnue_huff_next(&hd);")
        text = edit(text,f"{field} = (int16_t)(NNUE_B0[{j}] << 1);",
                    f"{field} = {scale} * NNUE_B0[{j}];")
    start = text.index("        g_nnue_b1[b] =")
    end = text.index("static void nnue_refresh_white",start)
    text = text[:start]+f"""        g_nnue_b1[b] = NNUE_B1[b] + 8;
        for (n = 0; n < 2 * NNUE_H; n++) {{
            int lane = n & 1;
            int16_t *row = g_nnue_lut[b][n/2];
            int32_t w1 = NNUE_W1[b*(2*NNUE_H)+n];
            for (q = 0; q <= 128; q++) {{
                int32_t num = w1*q*q;
                row[{index}] = num >= 0 ? (num+8192)>>14 : -((-num+8192)>>14);
            }}
        }}
    }}
}}

"""+text[end:]
    text = re.sub(r"(->(?:w|b)\[j\] = )((?:k|prev|cur)->[wb]\[j\])",
                  r"\1(uint32_t)\2", text)
    text = re.sub(r"(acc->[wb]\[j\] \+= )",r"\1(uint32_t)", text)
    start = text.index("#ifdef __m68k__",text.index("Score nnue_eval_board("))
    end = text.index("    {\n        int16_t mat_stm",start)
    return text[:start]+f"""    sum = g_nnue_b1[bkt];
#ifdef __m68k__
    sum = nnue_eval_m68k(acc_us, acc_th, g_nnue_lut_bkt[bkt], sum);
#else
    for (int pair=0; pair<NNUE_H; ++pair) {{
        uint32_t word = pair < NNUE_H2 ? acc_us[pair] : acc_th[pair-NNUE_H2];
        int levels[2] = {{ (int16_t)word / ({lo}), (int16_t)((word+32768u)>>16) / {hi} }};
        for (int lane=0; lane<2; ++lane) {{
            int q = levels[lane];
            if (q>128) q = 128;
            if (q>0) sum += g_nnue_lut[bkt][pair][{index}];
        }}
    }}
#endif

"""+text[end:]


def split_tail(opposed, both_last):
    """D06: X's two independent high tails; swap order and/or representation."""
    source = (HERE/"opposed.S").read_text()
    if not opposed:
        source = source[source.index("\t.macro"):]
        source = source.replace("NEG_LOW","POS_LOW").replace("%d5", "%d3")
        source = source.replace("bge.s", "ble.s").replace("bpl.s\t.xnext", "ble.s\t.xnext")
        start = source.index("\t.macro\tPOS_HIGH")
        source = source[:start]+source[start:].replace("0(%a1, %d0.w)", "2(%a1, %d0.w)")
    start = source.index("\tbmi.s\t.xboth")
    end = source.index(".xnext_\\@:\n")
    swap = "\tswap\t%d0\n"
    high = "\tPOS_HIGH\n"
    repair = "\taddq.w\t#1, %d0\n"
    both = ("\tNEG_LOW\n" if opposed else "\tPOS_LOW\n")+swap+(repair if opposed else "")+high
    only = swap+("" if opposed else repair)+high
    first, last = (only, both) if both_last else (both, only)
    branch = "bmi" if opposed == both_last else "bpl"
    data = (source[:start]+f"\t{branch}.s\t.xlast_\\@\n"+first+
            "\tbra.s\t.xnext_\\@\n.xlast_\\@:\n"+last+source[end:])
    if opposed and both_last:
        assert data.replace(".xlast_", ".xboth_") == source
        return source
    return data


def assembly(text, kind):
    opposed = kind in ("X", "Y")
    start = text.index("#else\n",text.index("\nnnue_eval_m68k:\n"))
    end = text.index("\n#endif",start)
    body = text[start:end]
    if opposed:
        body = body.replace("%d2-%d4/%a2-%a3", "%d2-%d5/%a2-%a3")
        body = re.sub(r"(\d+)\(%sp\)",lambda m: str(int(m[1])+4)+"(%sp)",body)
        body = body[:body.index("\tlea\t128(%a1)")]+"""\tlea\t256(%a1), %a1
\tmove.l\t40(%sp), %a3
\tmove.w\t#256, %d3
\tmove.w\t#514, %d4
\tmove.w\t#-256, %d5
"""+split_tail(True, kind=="X")+"\n"+body[body.index("\t| Perspective 1:"):]
    else:
        assert layouts(129) == [(4,0,2)]
        body = re.sub(r"\tlea\t128\(%a1\).*\n","",body)
        body = edit(body,"moveq\t#126, %d3","move.w\t#512, %d3")
        body = edit(body,"move.w\t#256, %d4","move.w\t#516, %d4")
        body = edit(body,"\tadda.w\t0(%a1, %d0.w)", "\tadda.w\t2(%a1, %d0.w)")
        assert body.count("-128(%a1, %d0.w)") == 2
        body = body.replace("-128(%a1, %d0.w)","0(%a1, %d0.w)")
        if kind=="R":
            prefix, parts = body.split("\tbmi.s\t.Lne_nohi_\\@\n")
            high, rest = parts.split("\tbra.s\t.Lne_nx_\\@\n.Lne_nohi_\\@:\n")
            low, rest = rest.split(".Lne_nx_\\@:\n")
            body = (prefix+"\tbpl.s\t.Lne_high_\\@\n"+low+"\tbra.s\t.Lne_nx_\\@\n"+
                    ".Lne_high_\\@:\n"+high+".Lne_nx_\\@:\n"+rest)
        elif kind in ("T","U"):
            body = (body[:body.index("\t.macro\tNE_PAIR")]+split_tail(False, kind=="T")+
                    "\n"+body[body.index("\t| Perspective 1:"):])
    return text[:start]+body+text[end:]


def compile_port(dst, kind, checkpoint):
    dst.mkdir(parents=True, exist_ok=False)
    snapshot("A",dst)
    src = dst/"heracles"
    eng = src/"engine"
    if kind=="I":
        for rel in ["engine/nnue.c","engine/nnue_config.h","engine/nnue_data.h","mac/m68k_hot.S"]:
            (src/rel).write_bytes(source("B",rel))
    elif kind in "XGRTUY":
        (eng/"nnue_data.h").write_text(header(checkpoint))
        (eng/"nnue.c").write_text(engine((eng/"nnue.c").read_text(),kind in "XY"))
        asm = src/"mac/m68k_hot.S"
        asm.write_text(assembly(asm.read_text(),kind))
    assert (eng/"search.c").read_bytes() == source("A","engine/search.c")
    build_tree(dst)


def build_tree(dst):
    src = dst/"heracles"
    eng = src/"engine"
    base = dst/"base/sys6.img"
    base.parent.mkdir()
    default = re.search(r"SYS6_BASE:-(.*?)\}",(src/"mac/build_mac.sh").read_text())[1]
    shutil.copyfile(os.environ.get("SYS6_BASE",default),base)
    ctrl = json.loads((HERE/"pilot/controls/A.json").read_text())
    assert digest(base) == ctrl["base"]
    with (dst/"build.log").open("w") as log:
        def run(*cmd):
            subprocess.run(cmd,cwd=eng,stdout=log,stderr=subprocess.STDOUT,check=True,
                           env=dict(os.environ,SYS6_BASE=str(base)))
        for exe, flags in [("features",[]), ("probe",["-DRELEASE_PROBE"])]:
            run("gcc","-O3","-std=c99","-I.",*flags,ROOT/f"heracles/trials/{exe}.c","-o",dst/exe)
        run("gcc","-O3","-std=c99","engine_unity.c","uci.c","-o",dst/"uci")
        run(dst/"uci","perft")
        run("bash","../mac/build_mac.sh")


def verify_port(dst, kind, expected):
    src = dst/"heracles"
    eng = src/"engine"
    disk = src/"build/heracles_boot_800k.dsk"
    image = disk.read_bytes()
    assert len(image)==819200 and image[1024:1026]==b"BD"
    fens = positions()
    rows = np.frombuffer(subprocess.check_output([dst/"features"],
                         input=("\n".join(fens)+"\n").encode()),ROW)
    np.testing.assert_array_equal(rows["raw"],expected)
    if kind in "XGRTUY":
        data = arrays((eng/"nnue_data.h").read_text())
        table = np.frombuffer(subprocess.check_output([dst/"features","lut"]),"<i2").reshape(8,48,-1)
        q = np.arange(129)
        for lane in (0,1):
            loc = 128+q*(1 if lane else -1) if kind in "XY" else 2*q+lane
            w = data["NNUE_W1"].reshape(8,48,2)[:,:,lane,None]
            np.testing.assert_array_equal(table[:,:,loc],away(w*q**2/16384))
    mac = HeraclesMacWorker(str(disk))
    try:
        tt = mac.tt_bytes
        assert tt==2097152
        for fen,row in zip(fens,rows,strict=True):
            mac.set_fen(fen)
            assert mac.eval_pos()==row["eval"], fen
    finally:
        mac.close()
    log = dict(kind=kind, application=application(dst), disk=digest(disk), tt=tt,
               free=int.from_bytes(image[1044:1048],"big")*int.from_bytes(image[1058:1060],"big"),
               rows=len(rows), network=digest(eng/"nnue_data.h"), asm=digest(src/"mac/m68k_hot.S"),
               nnue=digest(eng/"nnue.c"), search=digest(eng/"search.c"))
    fixture = json.loads((GOLDEN/"SprintAD.json").read_text())["suites"][0]
    for name, lines, budget in [("bench",workload(eng),LIMIT),
                                ("ordinary",fixture["lines"],fixture["nodes"])]:
        host = subprocess.check_output([dst/"probe",str(budget)],text=True,
                                       input="\n".join(lines)+"\n").splitlines()
        assert len(host)==(9 if name=="bench" else 56)
        if name=="bench" and kind=="P":
            assert host==json.loads((HERE/"pilot/controls/A.json").read_text())["host"]
        if kind in "RTUY":
            assert host==json.loads((HERE/"pilot/G.json").read_text())[name]["host"]
        got = guest_check("S",lines,budget,host,HeraclesMacWorker(str(disk)))
        log[name] = dict(ticks=got["ticks"],host=host)
    assert digest(disk)==log["disk"]
    return log


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind",choices=list("PIXGRTUY"))
    parser.add_argument("dst",type=Path)
    parser.add_argument("result",type=Path)
    parser.add_argument("--checkpoint",type=Path,default=FE)
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("enable assertions")
    pred,_ = scores(args.checkpoint)
    dst = args.dst.resolve()
    compile_port(dst,args.kind,args.checkpoint)
    log = verify_port(dst,args.kind,pred.get(args.kind,pred["full_round"]))
    with args.result.open("x") as f:
        json.dump(log,f,indent=2)
        f.write("\n")
    print(args.kind, "installed bytes free", log["free"])
