#!/usr/bin/env python3
"""D08. Execute the draw recorded in pilot/draw.json and historical B controls."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np

from history import FE, HERE, LIMIT, REVS, HeraclesMacWorker, digest, guest_check, snapshot, source, workload
from census import edit
from checklayouts import zone
from fidelity import ACTIVE, arrays, away, net, scores
from layouts import application, array, build_tree, engine, verify_port
from reference import GOLDEN, START, special

PILOT = HERE/"pilot"
REVS["BH"] = "4744689a3603c223d91cda6178a5cd7acb50099e"


def sign_plane(src, checkpoint):
    """A-uses-L0. Use a second bit stream for sign, not the word Huffman codec."""
    w,b,_,_ = net(checkpoint)
    words = np.rint(128*w[ACTIVE]).astype(int).ravel()
    assert words.min() >= -255 and words.max() <= 255
    assert np.max(abs(np.rint(128*b)))+34*255 <= 16383
    low = words & 255
    high = np.packbits(words<0, bitorder="little")
    assert len(low)==35328 and len(high)==4416
    layers = arrays((src/"engine/nnue_data.h").read_text())
    data = (array("uint8_t","LOW",low)+array("uint8_t","SIGN_BITS",high)+
            array("int16_t","NNUE_B0",np.rint(b*128).astype(int))+
            array("int16_t","NNUE_W1",layers["NNUE_W1"])+array("int16_t","NNUE_B1",layers["NNUE_B1"]))
    (src/"engine/nnue_data.h").write_text(data)
    path = src/"engine/nnue.c"
    text = engine(path.read_text(),False)
    start = text.index("typedef struct {\n    uint16_t first_code")
    end = text.index("    int pc12, s64",start)
    text = text[:start]+"""static int16_t decode9(unsigned i)
{
    return LOW[i] - 256*((SIGN_BITS[i>>3] >> (i&7)) & 1);
}

void nnue_init(void)
{
    unsigned index = 0;
"""+text[end:]
    text = edit(text,"    nnue_huff_init(&hd);\n","")
    assert text.count("4 * nnue_huff_next(&hd)") == 2
    text = text.replace("4 * nnue_huff_next(&hd)","2 * decode9(index++)")
    text = text.replace("4 * NNUE_B0[","2 * NNUE_B0[")
    text = edit(text,"word / (4)","word / 2")
    text = edit(text,">>16) / 4",">>16) / 2")
    assert text.count("q*2+lane")==2
    path.write_text(text.replace("q*2+lane","129*lane+q"))
    path = src/"mac/m68k_hot.S"
    text = path.read_text()
    start = text.index("#else\n",text.index("\nnnue_eval_m68k:\n"))
    end = text.index("\n#endif",start)
    body = edit(text[start:end],"moveq\t#126, %d3","move.w\t#256, %d3")
    body = edit(body,"move.w\t#256, %d4","move.w\t#516, %d4")
    body = edit(body,"\tadda.w\t0(%a1, %d0.w)","\taddq.w\t#4, %d0\n\tadda.w\t126(%a1, %d0.w)")
    path.write_text(text[:start]+body+text[end:])


def hash_pair(path):
    """B-near-L0. Exact instruction sequence from the anonymous card."""
    text = path.read_text()
    start = text.index("\tmove.l\t(%a0), %d1",text.index("\n.mm_nocap:"))
    end = text.index("\tmoveq\t#0, %d0",start)
    promo = text[start:text.index(".mm_not_p_from:\n",start)]
    text = text[:start]+"""	tst.b	%d4
	bmi.w	.mm_promo_origin
	move.b	%d5, (%a3, %d3.w)
	move.w	%d3, %d0
	lsl.w	#3, %d0
	lea	(%a2, %d0.w), %a1
	move.l	(%a0)+, %d1
	move.l	(%a1)+, %d0
	eor.l	%d0, %d1
	eor.l	%d1, 442(%a5)
	cmp.b	#1, %d6
	bne.s	.mm_pair_hi
	clr.b	441(%a5)
	eor.l	%d1, 448(%a5)
.mm_pair_hi:
	move.w	(%a0), %d1
	move.w	(%a1), %d0
	eor.w	%d0, %d1
	eor.w	%d1, 446(%a5)
"""+text[end:]
    text = edit(text,".mm_pawn_to:\n\teor.l\t%d1, 448(%a5)\n",".mm_pawn_to:\n")
    end = ".mm_not_p_from:\n\tbra.w\t.mm_promo\n"
    path.write_text(edit(text,"\t.size\tmake_move_fast,", ".mm_promo_origin:\n"+promo+end+
                         "\t.size\tmake_move_fast,"))


def verify_b(dst, kind):
    src = dst/"heracles"
    disk = src/"build/heracles_boot_800k.dsk"
    image = disk.read_bytes()
    assert len(image)==819200 and image[1024:1026]==b"BD"
    log = dict(kind=kind,revision=REVS["BH" if kind=="BH" else "B"],
               application=application(dst), disk=digest(disk), probe=digest(dst/"probe"),
               free=int.from_bytes(image[1044:1048],"big")*int.from_bytes(image[1058:1060],"big"),
               asm=digest(src/"mac/m68k_hot.S"))
    ctrl = json.loads((PILOT/"controls/B.json").read_text())
    if kind!="BH":
        assert log["probe"]==ctrl["probe"]
    mac = HeraclesMacWorker(str(disk))
    try:
        kiwi = ctrl["lines"][1]
        for fen,depth,n in [(START,4,197281),(kiwi,3,97862),(ctrl["lines"][2],4,43238)]:
            mac.set_fen(fen)
            assert mac.perft(depth)[0]==n
    finally:
        mac.close()
    ordinary = json.loads((GOLDEN/"SprintAD.json").read_text())["suites"][0]
    for name, lines, count in [("bench",workload(src/"engine"),LIMIT),
                               ("special",special(),1024),
                               ("ordinary",ordinary["lines"],ordinary["nodes"])]:
        def trace(path):
            return subprocess.check_output([path,str(count)],input="\n".join(lines)+"\n",text=True).splitlines()
        host = trace(dst/"probe")
        if name=="bench":
            assert host == ctrl["host"]
        if kind=="BH":
            # Compile the old probe too, without requiring an existing workspace.
            base = dst/"original"
            if not base.exists():
                snapshot("B",base)
                subprocess.run(["gcc","-O3","-std=c99","-DRELEASE_PROBE","-I",base/"heracles/engine",
                                HERE.parent/"trials/probe.c","-o",base/"probe"],check=True)
            assert digest(base/"probe") == ctrl["probe"] and host == trace(base/"probe")
        got = guest_check("S",lines,count,host,HeraclesMacWorker(str(disk)))
        log[name] = dict(host=host,ticks=got["ticks"])
    log["observed"] = zone(disk)
    assert digest(disk)==log["disk"]
    return log


def run(kind, dst, checkpoint):
    draw = json.loads((PILOT/"draw.json").read_text())
    assert draw["protocol"] == digest(PILOT/"ports.md")
    dst.mkdir(parents=True,exist_ok=False)
    src = dst/"heracles"
    snapshot(dict(A9="A",BP="B").get(kind,kind),dst)
    if kind=="A9":
        assert draw["A"]["name"] == "A-uses-L0"
        sign_plane(src,checkpoint)
    if kind=="BP":
        assert draw["B"]["name"] == "B-near-L0"
        hash_pair(src/"mac/m68k_hot.S")
    build_tree(dst)
    if kind!="A9":
        return verify_b(dst,kind)
    pred,_ = scores(checkpoint)
    info = verify_port(dst,kind,pred["full_round"])
    for suite in ("bench","ordinary"):
        assert info[suite]["host"] == json.loads((PILOT/"G.json").read_text())[suite]["host"]
    w = arrays((src/"engine/nnue_data.h").read_text())["NNUE_W1"]
    expected = away(w[:,None]*np.arange(129)**2/16384).ravel()
    table = np.frombuffer(subprocess.check_output([dst/"features","lut"]),"<i2")
    np.testing.assert_array_equal(table,expected)
    info["observed"] = zone(src/"build/heracles_boot_800k.dsk")
    return info


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=["A9","B","BH","BP"])
    p.add_argument("build",type=Path)
    p.add_argument("result",type=Path)
    p.add_argument("--checkpoint",type=Path,default=FE)
    args = p.parse_args()
    if not __debug__:
        raise RuntimeError("enable assertions")
    data = run(args.kind,args.build.resolve(),args.checkpoint)
    with args.result.open("x") as f:
        json.dump(data,f,indent=2)
        f.write("\n")
    print(args.kind,"free",data["free"])
