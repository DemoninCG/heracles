"""Deferred Retro68 builds. Excluded from design selection."""
import argparse
import json
import os
import re
import subprocess
import sys

from host import HERE, ROOT, OUT, SRC, snapshot, sub, block, sha
import packed

IMAGE="ghcr.io/autc04/retro68"
FLAGS="-DHERACLES_V33 -DC3=3 -DQ_MARGIN=31"
MAC=ROOT/"heracles/mac"
SYSTEM=ROOT/"heracles/releases/3.6/Heracles-3.6.dsk"


def core(s):
    parts=re.split(r"\| @(\w+)\n",(HERE/"guest.S").read_text())
    a=dict(zip(parts[1::2],parts[2::2]))
    s=sub(s,".set\tS, 176",".set\tS, 184")
    s=sub(s,"lea\tply_rec+2*S","lea\tply_rec+4*S")
    assert s.count("#0x1ffff")==4
    s=s.replace("#0x1ffff","#0xffff")
    s=block(s,".macro\tCORR\n","| Depth 4 or less",parts[0])
    s=block(s,"| Correction cells of this node:", "| ------------------------------------------------",a["teach"])
    s=sub(s,"\tmove.l\tACCP(%a6),S+ACCP(%a6)", """\tmove.l\tACCP(%a6),S+ACCP(%a6)
	move.l	RCK(%a6),S+RCK(%a6)
	move.l	RCK+4(%a6),S+RCK+4(%a6)""")
    s=sub(s,"\tHASHQ\t%d5, %d5\n","\tHASHQ\t%d5, %d5\n\tRCMOVE\t%a3,%a2,S\n")
    s=sub(s,"\tPUTQ\t%d1, %a4, 0\n","\tPUTQ\t%d1, %a4, 0\n\tRCMOVE\t%a3,%a2,0\n")
    s=sub(s,"\tadd.w\t(%a2),%d6\n","\tRCMOVE\t%a3,%a2,S\n\tadd.w\t(%a2),%d6\n")
    s=sub(s,"\tmove.w\t64(%a3),DEST(%a6)","\tRCMOVE\t%a2,%a3,S\n\tmove.w\t64(%a3),DEST(%a6)")
    s=block(s,"| The victim leaves its list:"," .Lz1\\@:".lstrip(),r"""| Includes captures on promotion, which enter here directly.
	move.l	16384-6(%a0),%d0
	eor.l	%d0,S+RCK(%a6)
	move.l	16384-2(%a0),%d0
	eor.l	%d0,S+RCK+4(%a6)
	move.w	(%a0),%d6
""")
    s=block(s,"\tmoveq\t#0,%d1\t\t\t| moved piece, destination", "\ttst.w\t%d0\n2:\trts", """\tmove.w\t%d0,-(%sp)
	move.l	%a0,-(%sp)
	move.l	%a6,-(%sp)
	jsr	rc_delta
	addq.l	#8,%sp
	move.w	(%sp)+,%d0
""")
    # Obsolete pawn-only deltas. The pad also participates in list maintenance,
    # so keep PCSQ's physical layout and remove just the old key accesses.
    s=re.sub(r"^\tmove.w\t2-ACC_SIZE.*pawn structure.*\n","",s,flags=re.M)
    s=block(s,".macro\tPAWNKEY acc",".endm",".macro\tPAWNKEY acc\n")
    s=block(s,".macro\tPAWNX back","\tlea\tSQ64_TBL,%a3",".macro\tPAWNX back\n")
    s=sub(s,"\tmove.w\t(%a2),%d0\n\teor.w\t%d0,2(%a1)\n\tRCMOVE","\tRCMOVE")
    # Only the first cached frontier return and the material test bypass the blend.
    s=sub(s,"\tjbsr\t.Lv_low\t\t\t| at most one pawn a side\n\tjra\t.Lz_have",
            "\tjbsr\t.Lv_low\t\t\t| at most one pawn a side\n\tjra\t.Lz_corr")
    s=sub(s,".Lz_slow:\n\tjbsr\t.Lv_miss\n\tjra\t.Lz_have",
            ".Lz_slow:\n\tjbsr\t.Lv_miss\n\tjra\t.Lz_corr\n.Lz_cached2:\n\tmove.w\t2(%a0),%d0\n\tjra\t.Lz_corr")
    s=sub(s,"\tjeq\t.Lz_cached\n2:\ttst.w","\tjeq\t.Lz_cached2\n2:\ttst.w")
    s=sub(s,".Lz_have:\n",".Lz_corr:\n\tjbsr\trc_read\n.Lz_have:\n")
    s=sub(s,"\tjbsr\tevaluate\n\tcmp.w\tBETA(%a6),%d0","\tjbsr\tevaluate\n\tjbsr\trc_read\n\tcmp.w\tBETA(%a6),%d0")
    # Fast generator, special/slow partition, quiet learning, quiet evasions.
    s=block(s,".macro\tQSCORE next","| Pieces: a5 points",a["score"])
    s=block(s,"\tlea\tch_prefix,%a0\n","\tmove.l\tBADE(%a6),%a0\n",a["prepare"])
    for name,n in (("QHB",2),("QN",6),("QREC",8),("QFRAME",12)):
        s=sub(s,f".set\t{name}, {n}",f".set\t{name}, {n+10}")
    s=sub(s,"\tmove.l\t%a5,%d3\n.Lqg_next:",".Lqg_next:")
    s=sub(s,"\tmove.l\t%d0,%a2\n\tadd.w\t%d7,%a2\n\tmove.l\t%d3,%a5",
            "\tmove.l\tQHB(%sp),%a2\n\tadd.w\t%d7,%a2\n\tlea\tcore_area+192+SQ,%a5")
    s=block(s,"\norder:\n","| Countermove cell", "\n"+a["order"])
    s=block(s,"\teor.w\t#0x8000,%d2\t\t| from the middle of each table\n\tlea\tch_prefix,%a1",".endm",a["learn"])
    s=block(s,"\tlea\tch_prefix,%a0\n","\tlea\tg_ctx+CTX_HIST,%a3")
    s=block(s,"\tmove.w\t%d0,%d1\n\teor.w\t%d3,%d0\n\teor.w\t%d4,%d1",
            "\tINSERT\t.Lq_ref",a["evasion"]+"\n")
    return s


def instrument(s):
    # Diagnostic builds only. No instructions between a comparison and branch.
    s=sub(s,"ble.s\t.Lv_low","jle\t.Lv_low")
    def count(i):
        return f"\taddq.l\t#1,rc_stats+{4*i}\n"
    for marker,i in (("rc_read:\n",0),(".macro\tCORR\n",1),("corr_teach:\n",2),
                     ("rc_qscore:\n",3),("order:\n",4),("quiet_up:\n",5),
                     ("quiet_down:\n",6),(".Lz_cached:\n",7),
                     (".Lv_miss:\n",8),(".macro\tNETWORK\n",9),(".Lqg_go:\n",10)):
        s=sub(s,marker,marker+count(i))
    s=sub(s,"1:\tadd.w\t%d0,%d2\n#ifdef RC_LUT",
          "1:\tadd.w\t%d0,%d2\n\tjne\t6f\n"+count(11)+"\trts\n6:\ttst.w\t%d2\n"
          # Recreate the same signed overflow flags after counting zeros.
          "\tsub.w\t%d0,%d2\n\tadd.w\t%d0,%d2\n#ifdef RC_LUT")
    return s


def optimize(s):
    setup,score,teach=re.split(r"\| @\w+\n",(HERE/"fast.S").read_text())
    s=sub(s,"lea\t.Ltact_ref(%pc),%a4","lea\t.Ltact_ref,%a4")
    s=block(s,"rc_qscore:\n","| Pieces: a5 points",score)
    s=block(s,"\tlea\trc_prev,%a0\n","\tmove.l\tBADE(%a6),%a0\n",setup)
    for name,n in (("QHB",2),("QN",6),("QREC",8),("QFRAME",12)):
        s=sub(s,f".set\t{name}, {n+10}",f".set\t{name}, {n}")
    s=sub(s,"\teor.w\t#2,%d5\n\tjra\t3f","\tjra\t3f")
    s=sub(s,"\tmoveq\t#18,%d0\n\teor.w\t%d0,%d5","\tmove.w\t#144,%d5")
    s=sub(s,"\tmove.w\t(%sp),%d5\t\t| QK1\n\teor.w\t%d1,%d5",
          "\tmove.w\t%d1,%d5\n\tlsl.w\t#3,%d5")
    s=sub(s,"\tmove.l\tQHB(%sp),%d0\n\tlea\tSQ(%a5),%a5","")
    s=sub(s,"\tmove.l\tQHB(%sp),%d0\n\tjra\t.Lqg_next","\tjra\t.Lqg_next")
    s=sub(s,"\t\t\t| to88 << 8 | 2 * piece","")
    for reg in ("%d2","%d0"):
        s=sub(s,f"\tadd.b\t{reg},{reg}\n\tlea\trc_cur,%a",f"\tlsl.b\t#4,{reg}\n\tlsr.w\t#3,{reg}\n\tlea\trc_cur,%a")
    return block(s,"corr_teach:\n","| ------------------------------------------------",teach+"\n")


def short_tables(name,s):
    if name=="continuation.h":
        return sub(s,"(MV_TO88(m)<<7)","(MV_TO88(m)<<4)")
    s=sub(s,"rc_cur[16384]","rc_cur[2048]")
    s=block(s,"AB_LINK int16_t rc_zero","static uint16_t rc_piece","AB_LINK int16_t rc_bonus[513][4];\n")
    s=sub(s,"(SQ88_TBL[i&63]<<7)","(SQ88_TBL[i&63]<<4)")
    s=sub(s,"        rc_div[i]=((int)i-512)/5;", """        if (!i) rc_prev[i]=0;
    }
    for (int b=-256;b<=256;b++) {
        int16_t *row=rc_bonus[b+256];
        row[0]=b;
        row[1]=b*150/128;
        row[2]=b*186/128;
        row[3]=b*140/128;""")
    return s


def engine(name,s):
    if name in ("board.c","board.h"):
        s=sub(s,"PCSQ_TBL[16][128]","PCSQ_TBL[32][128]")
    if name=="eval.c":
        s=sub(s,"#define EVAL_TT_SIZE 131072u","#define EVAL_TT_SIZE 65536u")
    if name=="core.h":
        s=sub(s,"} PlyRec;","    uint16_t key[4];\n} PlyRec;")
        s=sub(s,"(MAX_PLY + 4)","(MAX_PLY + 6)")
        s=sub(s,"ply_rec[(p) + 2]","ply_rec[(p) + 4]")
        s=sub(s,"sizeof(PlyRec) == 176","sizeof(PlyRec) == 184")
    if name=="correction.h":
        return (HERE/"guest_corr.h").read_text()
    if name=="continuation.h":
        return (HERE/"guest_cont.h").read_text()
    if name=="quiet.h":
        s=sub(s,"\n    return eval_position(b);","\n    return corr_read(b,ply,eval_position(b));")
    if name=="search.c":
        s="#include <stdlib.h>\n"+s
        s=sub(s,"continuation[2][32768]","continuation[3][32768]")
        s=s.replace("p - 2","p - 4").replace("p < 2 || p >= MAX_PLY+2 ? 0 : p-2","p < 4 || p >= MAX_PLY+4 ? 0 : p-4")
        s=sub(s,"PLY(-1).dest = PLY(-2).dest = 0;","PLY(-1).dest = PLY(-2).dest = PLY(-3).dest = PLY(-4).dest = 0;")
        s=sub(s,"#ifdef __m68k__\n    corr_scale_init();\n#endif","    corr_scale_init();")
        s=sub(s,"b->acc->pawn_key = corr_rescan(b);","b->acc->pawn_key = 0; rc_rescan(b,&PLY(0));")
        s=sub(s,"static_eval = corr_read(b, ply, raw_eval);","raw_eval = static_eval = corr_read(b, ply, raw_eval);")
        s=sub(s,"PLY(ply).dest = 0;", "PLY(ply).dest = 0; memcpy(PLY(ply+1).key,PLY(ply).key,8);")
        s=sub(s,"#if defined(C3) && C3 != 3\n                    corr_push", "#ifdef C3\n                    PLY(ply).move = tt_move;\n                    corr_push")
        s=sub(s,"#if defined(C3) && C3 != 3\n            corr_push", "#ifdef C3\n            PLY(ply).move = m;\n            corr_push")
    return s


def write(path,body):
    if not path.is_file() or path.read_bytes()!=body:
        path.write_bytes(body)


def prepare(tag):
    snapshot()
    tree=OUT/tag
    proof=tag=="proof"
    if proof: tag="packed"
    for d,src in (("engine",SRC/"engine"),("mac",MAC),("floppy",ROOT/"floppy")):
        dest=tree/d
        dest.mkdir(exist_ok=True,parents=True)
        for p in src.iterdir():
            if not p.is_file() or p.suffix not in (".c",".h",".S",".py",".inc",".r",".txt"):
                continue
            data=p.read_bytes()
            if d=="floppy" and p.name=="build.py":
                data=data.replace(b'"run", "--rm"',b'"run", "--cpus=1", "--cpu-shares=2", "--rm"')
            if tag!="control":
                if d=="engine" and p.name in ("core.h","board.c","board.h","search.c","eval.c","quiet.h","correction.h","continuation.h"):
                    text=engine(p.name,p.read_text())
                    if tag in ("fast","fastlut","packed") and p.name in ("correction.h","continuation.h"):
                        text=short_tables(p.name,text)
                        if tag in ("fastlut","packed") and p.name=="correction.h":
                            text="AB_LINK int16_t rc_quot[32768];\n"+sub(text,"    ready=1;","    for (int k=-16384;k<16384;k++) rc_quot[16384+k]=k/5;\n    ready=1;")
                            if tag=="packed":
                                text=packed.tables(text)
                    data=text.encode()
                elif p.name=="core68k.S":
                    assert sha(p).startswith("6141e137d474254e")
                    asm=core(p.read_text())
                    if tag in ("fast","fastlut","packed"):
                        asm=optimize(asm)
                    if tag=="packed":
                        asm=packed.optimize_keys(asm)
                    if proof:
                        division=(HERE/"fast.S").read_text().split(".Lrcsum\\@:\n")[1].split(".endm")[0]
                        asm+="\n"+sub((HERE/"verify.S").read_text(),"| @division",division)
                    data=(instrument(asm) if tag=="diag" else asm).encode()
                elif p.name=="m68k_hot.S":
                    assert sha(p).startswith("c2eaf7e7f3eb09ba")
                    data=sub(p.read_text(),"#0x1FFFF","#0xFFFF").encode()
                elif p.name=="main_mac.c" and proof:
                    data=sub(p.read_text(),"uint64_t nodes = perft(&g_board, (int)g_mailbox.arg_depth);",
                             "extern int rc_selftest(void);\n        uint64_t nodes = g_mailbox.arg_depth==100 ? rc_selftest() : perft(&g_board, (int)g_mailbox.arg_depth);").encode()
                if tag=="diag" and p.name=="search.c":
                    data+=b"\nuint32_t rc_stats[12];\n"
            write(dest/p.name,data)
    (tree/"cmake").mkdir(exist_ok=True)
    return tree


def build(tag):
    tree=prepare(tag)
    out=tree/"cmake"
    if tag!="control":
        os.environ.setdefault("PACK_PASSES","1")  # stream compression only
    flags=FLAGS+(" -DRC_LUT" if tag=="lut" else "")+(" -DMEMDIAG" if tag=="diag" else "")
    if tag in ("fastlut","packed","proof"): flags+=" -DRC_WIDE_DIV"
    command=["docker","run","--rm","--network","none","--cpus=1","--cpu-shares=2","-e",f"HERACLES_CFLAGS={flags}"]
    for d in ("engine","mac","cmake"):
        command.extend(["-v",f"{tree/d}:/w/{d}:"+("rw" if d=="cmake" else "ro")])
    cmd="""set -eu
cd /w/cmake
cmake /w/mac -DCMAKE_TOOLCHAIN_FILE=/Retro68-build/toolchain/m68k-apple-macos/cmake/retro68.toolchain.cmake
nice -n 19 make -j1
m68k-apple-macos-nm -n -S Heracles.code.bin.gdb > symbols.txt
"""
    subprocess.run([*command,IMAGE,"bash","-c",cmd],check=True)
    sys.path[:0]=[str(tree/"floppy"),str(tree/"mac")]
    import build as floppy
    elf=out/"Heracles.code.bin.gdb"
    disk,report=floppy.build(elf,out/"Heracles.bin",SYSTEM)
    image=tree/"minimal.dsk"
    image.write_bytes(disk)
    report.update(disk_sha256=sha(image),flags=flags,pack_passes=int(os.getenv("PACK_PASSES","60")))
    (tree/"minimal.json").write_text(json.dumps(report,indent=2))
    print(tag,report["disk_sha256"],{k:report[k] for k in ("used_bytes","free_bytes","image_bytes","bss_bytes","heap_start")})
    if tag=="control":
        assert sha(image)==sha(ROOT/"floppy/Heracles-3.6-minimal.dsk")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("tag",choices=("control","rc","lut","diag","fast","fastlut","packed","proof"))
    parser.add_argument("--prepare",action="store_true")
    arg=parser.parse_args()
    (prepare if arg.prepare else build)(arg.tag)
