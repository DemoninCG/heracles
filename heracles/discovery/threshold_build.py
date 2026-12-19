#!/usr/bin/env python3
"""D40. Emit C declarations, matching callers and the 68000 tail gateway."""
from pathlib import Path
import shutil
import sys
import tempfile
import time

from parcel_build import (ASM, BASE, ELF, HEADER, PARENT, SEARCH, application, build, checked_disk,
                          edit, identify, manifest, OUT, repeated)
from threshold_write import DATA, HERE, HOME, PREVIOUS, digest, load, save
from threshold_wire import C, G, design

NAMES = dict(B="b",A="alpha",Z="beta",D="depth",P="ply",I="in_chk",N="allow_null",M="mode")
ARM = ("C","W","G","SF")
QA = "static Score qsearch(Board *b, Score alpha, Score beta, int ply, int q_in_chk)"
AB = "static Score alphabeta(Board *b, int depth, Score alpha, Score beta, int ply, int allow_null, int in_chk)"
MARK = "/* Logical requests start here. */"


def wires():
    r = load(DATA/"wires.json")
    assert r==design() and list(r["options"])==list(ARM)
    assert r["options"]==dict(C=C,W=G,G=G,SF=dict(ab="BAZpdin",q="BAZpM",offset=14,modes=[0,1,2]))
    return r


def pins():
    paths = [Path(__file__),HERE/"parcel_build.py",HERE/"spool_build.py",HOME/"trials/build.py",
             DATA/"wires.json",PARENT/"build.json",PREVIOUS/"result.json"]
    return {str(f.relative_to(HOME)):digest(f) for f in paths}


def declarations(arm,v):
    def declare(name,sig):
        def param(c):
            typ = {"A":"Score","Z":"Score","B":"Board *"}.get(c,"int16_t" if c.islower() else "int")
            return typ+" "+NAMES[c.upper()]
        return "Score "+name+"("+", ".join(map(param,sig))+")"
    def args(sig):
        return ",".join(f"({c})" for c in sig.upper())
    a,q = v["ab"],v["q"]
    a_sig,q_sig = declare("ab_entry",a),declare("q_entry",q)
    step = "BODY_AB(B,D,A,Z,P,N,I)"
    if arm!="W":
        step = "(((D)==0 && !(I)) ? TQ(B,A,Z,P,0) : "+step+")"
    step = "#define BODY_STEP(B,D,A,Z,P,N,I) "+step
    if arm not in ("C","W"):
        step = f"""#ifdef __m68k__
extern {declare("via_gate",a)};
#define BODY_STEP(B,D,A,Z,P,N,I) via_gate({args(a)})
#else
{step}
#endif"""
    lead = f"""#if TT_PROOF != 2 || defined(HERACLES_REPLAY) || defined(WDL_TRIAL) || VERIFY_LMR || defined(NODE_VIEW)
#error Wrong search recipe for the frame experiment
#endif
S_NOINLINE {a_sig};
S_NOINLINE {q_sig};
#define BODY_AB(B,D,A,Z,P,N,I) ab_entry({args(a)})
#define BODY_Q(B,A,Z,P,M) q_entry({args(q)})
{step}
#define TAB BODY_STEP
#define TQ BODY_Q
{MARK}
"""
    return lead,a_sig,q_sig


def search(s,arm,v):
    lead,a_sig,q_sig = declarations(arm,v)
    before,rest = s.split(QA)
    q,after = rest.split(AB)
    q = edit(q,"    Score orig_alpha = alpha;","    int q_in_chk = mode == 2;\n    Score orig_alpha = alpha;")
    q = repeated(q,"qsearch(b, (Score)(-beta), (Score)(-alpha), ply + 1, mk - 1)",
                 "TQ(b, (Score)(-beta), (Score)(-alpha), ply + 1, mk)",2)
    if arm!="W":
        # Mode zero is never a root, a recursive Q, a razor or a
        # checked node. AB's mate clamp precedes Q's orig_alpha.
        prefix = """    if (!mode) {
        g_ctx.nodes++;
        PROOF(PROOF_START(ply);)
        check_time();
        if (g_ctx.stopped) return 0;
        if (SEARCH_DRAW(b, ply)) return draw_or_mate(b, ply, 0);
        if (is_insufficient_material(b)) return 0;
        {
            Score mate_lo = (Score)(-SCORE_MATE + ply);
            Score mate_hi = (Score)(SCORE_MATE - ply - 1);
            if (alpha < mate_lo) alpha = mate_lo;
            if (beta > mate_hi) beta = mate_hi;
            if (alpha >= beta) return alpha;
        }
        if (ply >= MAX_PLY - 1) return eval_position(b);
        orig_alpha = alpha;
    }

"""
        q = edit(q,"    g_ctx.nodes++;",prefix+"    g_ctx.nodes++;")
        q = edit(q,"if (b->halfmove >= 4 && SEARCH_DRAW","if (mode && b->halfmove >= 4 && SEARCH_DRAW")
    after = edit(after,"qsearch(b, alpha, beta, ply, in_chk)","TQ(b, alpha, beta, ply, in_chk+1)")
    after = edit(after,"qsearch(b, alpha, beta, ply, 0)","TQ(b, alpha, beta, ply, 1)")
    # Arguments are side-effect free. The root always enters AB at d>=1.
    after = repeated(after,"alphabeta(","TAB(",7)
    assert "qsearch(" not in q+after and "alphabeta(" not in q+after
    adapter = """
#ifndef __m68k__
static inline Score qsearch(Board *b, Score alpha, Score beta, int ply, int checked)
{
    return TQ(b,alpha,beta,ply,checked+1);
}
#endif

"""
    return before+lead+q_sig+q+adapter+a_sig+after


def gateway(offset):
    return f"""
| Caller cleans up the full AB block in either case. Big endian:
| depth.w:check.w is also a zero long for the special Q entry.
	.text
	.even
	.globl	via_gate
	.type	via_gate, @function
via_gate:
	tst.l	{offset}(%sp)
	beq.s	.Lhorizon
	jmp	ab_entry
.Lhorizon:
	jmp	q_entry
	.size	via_gate, .-via_gate
"""


def materialize(tree,arm,v):
    for folder in ("engine","mac"):
        shutil.copytree(BASE/"heracles"/folder,tree/folder)
    f = tree/"engine/search.c"
    f.write_text(search(f.read_text(),arm,v))
    if arm not in ("C","W"):
        f = tree/"mac/m68k_hot.S"
        f.write_text(f.read_text()+gateway(v["offset"]))


def src(arm):
    return OUT/("d40-"+arm)


def identity(arm):
    path = src(arm)
    b,parent = manifest(path),manifest(BASE)
    assert b["flags"]==parent["flags"] and b["source"].keys()==parent["source"].keys()
    changed = {k:v for k,v in b["source"].items() if v!=parent["source"][k]}
    assert changed.keys()==({SEARCH} if arm in ("C","W") else {SEARCH,ASM})
    if b["free"]>=4096:
        rec = identify(path)
    else:
        assert digest(path/"mac.dsk")==b["disk"] and (path/"mac.dsk").stat().st_size==819200
        rec = dict(name=path.name,uci=b["uci"],disk=b["disk"],free=b["free"],application=application(path),
                   asm=digest(path/ASM),elf=digest(path/ELF),header=digest(path/HEADER))
    return dict(**rec,changes=changed,inputs=pins(),slot=arm,wire=load(DATA/"wires.json")["options"][arm])


def checked(arm):
    r = load(DATA/f"{arm}.json")
    assert r==dict(identity(arm),seconds=r["seconds"])
    return src(arm),r


def compile_arm(arm):
    t0 = time.monotonic()
    target = DATA/f"{arm}.json"
    assert not target.exists() and checked_disk()[0]==BASE
    v = wires()["options"][arm]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        materialize(tree,arm,v)
        build.HOME = tree
        try:
            build.build(src(arm).name,manifest(BASE)["flags"],True)
        finally:
            build.HOME = HOME
    rec = dict(identity(arm),seconds=round(time.monotonic()-t0,3))
    save(target,rec)
    print(arm,rec["application"],rec["free"],rec["seconds"],"s",flush=True)


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in ARM:
        raise SystemExit("use threshold_build.py C|W|G|SF with assertions")
    compile_arm(sys.argv[1])
