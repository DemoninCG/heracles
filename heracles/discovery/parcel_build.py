#!/usr/bin/env python3
"""D39. Change both sides of the search return convention in private D37 trees."""
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

from census import edit
from handoff import application
from joint_build import ASM, ELF, HEADER
from spool_build import (DATA as PARENT, HERE, HOME, OUT, PILOT, build, checked_disk, digest,
                         identify, load, manifest, save)

LOCK = PILOT/"parcel.md"
DATA = PILOT/"parcel"
ARMS = "BMLPH"
BASE = OUT/"d37-P"
SEARCH = "heracles/engine/search.c"
TT = "heracles/engine/tt.c"


def pins():
    assert digest(LOCK)=="f34046e871329cc62787693423ee47a2439b20b1114c6c55a7b66225db65132c"
    assert digest(PILOT/"weft/result.json")=="a4bce376eea23880b3e93c55ea24de9fdc368ebed91e08f72fcbcca52eee86b2"
    paths = [LOCK,PILOT/"weft/result.json",HERE/"parcel.h",Path(__file__),HERE/"spool_build.py",
             HERE/"census.py",PARENT/"build.json",HOME/"trials/build.py"]
    return {str(p.relative_to(HOME)):digest(p) for p in paths}


def repeated(s,old,new,n):
    assert s.count(old)==n,(old,s.count(old))
    return s.replace(old,new)


def join_c(s):
    # Extract the actual Scope arithmetic. Retain its array interface
    # on host for the independent public TT regression tests.
    a = s.index("void tt_proof_edge(")
    b = s.index("static int proof_usable(",a)
    body = s[s.index("    if (child->halfmove)",a):b]
    body = repeated(body,"        unsigned c = tt_proof[ply+1];\n","",2)
    body = edit(body,"    tt_proof[ply] = a;","    return (uint16_t)a;")
    return s[:a]+"""static uint16_t parcel_join(const Board *child, unsigned a, unsigned c)
{
#if TT_PROOF >= 2
"""+body+"""void tt_proof_edge(const Board *child, int ply, int cut)
{
    AUDIT(audit_edge(child, ply, cut);)
    tt_proof[ply] = parcel_join(child,cut ? 0 : tt_proof[ply],tt_proof[ply+1]);
}

"""+s[b:]


def join_asm(s):
    a = s.index("\t.globl\ttt_proof_edge")
    b = s.index("\t.globl\ttt_usable",a)
    body = s[s.index("\ttst.b\t439(%a1)",a):b]
    body = edit(body,"move.w\t2(%a0), %d1","move.w\t14(%sp), %d1")
    body = edit(body,"\tmove.w\t%d0, (%a0)\n","")
    for code in ("0xf000","-1"):
        body = edit(body,f"move.w\t#{code}, (%a0)",f"move.w\t#{code}, %d0")
    body = repeated(body,"tt_proof_edge","parcel_join",2)
    return s[:a]+"""\t.globl\tparcel_join
	.type	parcel_join, @function
parcel_join:
	move.l	4(%sp), %a1
	move.w	10(%sp), %d0
"""+body+s[b:]


def calls(body):
    # Each negamax retry overwrites *both* fields in a single assignment.
    def convert(match):
        indent,score,fn,args = match.groups()
        return f"{indent}child = {fn}({args});\n{indent}{score} = (Score)-parcel_score(child);"
    body,n = re.subn(r"^([ \t]+)(n?sc) = \(Score\)\(-([a-z_]+)\((.*)\)\);$",convert,body,flags=re.M)
    assert n==7
    body = edit(body,"Score qsc = parcel_q(b, alpha, beta, ply, 0);",
                "Parcel razor = parcel_q(b, alpha, beta, ply, 0);\n            Score qsc = parcel_score(razor);")
    body = edit(body,"if (qsc <= alpha) return qsc;","if (qsc <= alpha) return razor;")
    # The direct horizon and successful razor are tail forwards even
    # on M/L: the recursive call already published its word.
    return body


def search(s,arm):
    a = s.index("static Score qsearch(")
    b = s.index("#ifdef HERACLES_KPK_DTZ",a)
    body = s[a:b].replace("qsearch(","parcel_q(")
    body = edit(body,"static Score parcel_q(","static Parcel parcel_q(")
    body = edit(body,"static Score alphabeta(","static Parcel alphabeta(")
    body = repeated(body,"    Score orig_alpha = alpha;","""    Score orig_alpha = alpha;
    Parcel child;
    uint16_t proof;""",2)
    body = repeated(body,"PROOF(PROOF_START(ply);)","proof = 0; AUDIT(audit_clear(ply);)",3)
    body = repeated(body,"PROOF(PROOF_TT(ply, tte);)","proof = tte->context; AUDIT(audit_load(ply,tte);)",3)
    body = edit(body,"PROOF(tt_proof[ply] = tt_proof[ply+1]; AUDIT(audit_null(ply);))",
                "proof = parcel_word(child,ply+1); AUDIT(audit_null(ply);)")
    for condition in ("if (q_in_chk) ",""):
        old = f"PROOF({condition}tt_proof_edge(b, ply, sc >= beta);)"
        indent = "            " if condition else "                "
        body = edit(body,old,condition+"{\n"+indent+"""    AUDIT(audit_edge(b,ply,sc>=beta);)
"""+indent+"    proof = parcel_join(b,sc>=beta ? 0 : proof,parcel_word(child,ply+1));\n"+indent+"}")
    body = calls(body)
    body,n = re.subn(r"^([ \t]+)tt_store\(",r"\1tt_proof[ply] = proof;\n\1tt_store(",body,flags=re.M)
    assert n==4
    def send(match):
        expr = match[1]
        if expr.startswith("draw_or_mate("):
            return "return "+expr.replace("draw_or_mate(","parcel_draw(")+";"
        if expr=="razor" or expr.startswith("parcel_q("):
            return match[0]
        return "return parcel_send("+expr+",proof,ply);"
    body = re.sub(r"\breturn ([^;\n]+);",send,body)
    tail = edit(s[b:],"sc = alphabeta(b, d, alpha, beta, 0, 1, root_chk);",
                "sc = parcel_score(alphabeta(b, d, alpha, beta, 0, 1, root_chk));")
    adapter = """
#ifndef __m68k__
/* Score-only entry used by the external host regression suite. */
static inline Score qsearch(Board *b, Score alpha, Score beta, int ply, int checked)
{
    return parcel_score(parcel_q(b,alpha,beta,ply,checked));
}
#endif

"""
    return s[:a]+f"#define PARCEL {ARMS.index(arm)}\n"+(HERE/"parcel.h").read_text()+"\n"+body+adapter+tail


def materialize(root,arm):
    assert arm in ARMS[1:]
    for folder in ("engine","mac"):
        shutil.copytree(BASE/"heracles"/folder,root/folder)
    for f,fn in ((TT,join_c),(ASM,join_asm),(SEARCH,lambda s:search(s,arm))):
        path = root/Path(f).relative_to("heracles")
        path.write_text(fn(path.read_text()))


def src(arm):
    return BASE if arm=="B" else OUT/("d39-"+arm)


def identity(arm):
    path = src(arm)
    m = manifest(path)
    before = manifest(BASE)
    assert m["flags"]==before["flags"] and m["source"].keys()==before["source"].keys()
    changes = {k:v for k,v in m["source"].items() if before["source"][k]!=v}
    assert changes.keys()==(set() if arm=="B" else {SEARCH,TT,ASM})
    if m["free"]>=4096:
        r = identify(path)
    else:
        assert digest(path/"mac.dsk")==m["disk"] and (path/"mac.dsk").stat().st_size==819200
        r = dict(name=path.name,uci=m["uci"],free=m["free"],disk=m["disk"],application=application(path),
                 asm=digest(path/ASM),elf=digest(path/ELF),header=digest(path/HEADER))
    return dict(**r,changes=changes,slot=arm,inputs=pins())


def checked(arm):
    rec = load(DATA/f"{arm}.json")
    assert dict(identity(arm),seconds=rec["seconds"])==rec
    return src(arm),rec


def compile_arm(arm):
    begin = time.monotonic()
    assert arm in ARMS and checked_disk()[0]==BASE
    DATA.mkdir(exist_ok=True)
    path = DATA/f"{arm}.json"
    assert not path.exists()
    if arm!="B":
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            tree = Path(tmp)
            materialize(tree,arm)
            build.HOME = tree
            try:
                build.build(src(arm).name,manifest(BASE)["flags"],True)
            finally:
                build.HOME = HOME
    result = identity(arm)
    result["seconds"] = round(time.monotonic()-begin,3)
    save(path,result)
    print(arm,result["application"],result["free"],result["seconds"],"s",flush=True)


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in (*ARMS,"all"):
        raise SystemExit("use parcel_build.py B|M|L|P|H|all with assertions")
    for slot in ARMS if sys.argv[1]=="all" else sys.argv[1]:
        compile_arm(slot)
