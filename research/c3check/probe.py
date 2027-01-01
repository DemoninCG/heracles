"""Replay C3's first four pairs privately and exercise the actual Q narrowing."""
import json
import shutil
import subprocess
import chess
from inputs import HERE, ENGINE, SEARCH, F3, OUT, NET, C3, archive, check, settings, starts, digest


def sub(s,a,b):
    if s.count(a)!=1: raise ValueError((a,s.count(a)))
    return s.replace(a,b)


def observed(s):
    s='#include "observe.h"\n'+s
    s=sub(s,'if (!strncmp(input, "quit", 4)) break;', 'if (!strncmp(input, "quit", 4)) { report(); break; }')
    s=sub(s,"    if (p.cgain != 256) cv = cv * p.cgain / 256;\n    return cv >> 8;",
          """    WATCH(cv,cv);
    cv=WATCH(gain_product,(int64_t)cv*p.cgain)/256;
    WATCH(scaled,cv);
    return WATCH(correction_score,cv>>8);""")
    s=sub(s,"return clamp(raw + add,","return clamp(WATCH(corrected,raw+add),")
    s=sub(s,"int bonus = clamp(p.cstep == 8 ? error * (depth + 1) / 8 : error * (depth + 1) * p.cstep / 64,",
          """WATCH(learn_error,error);
    int bonus = clamp(WATCH(learn_product,(int64_t)error*(depth+1)*p.cstep)/64,""")
    for k,m in (("minor",150),("nonpawn",186),("pair",140)):
        s=sub(s,"    if (p.wmaj) gravity",f"    WATCH({k}_product,bonus*{m});\n    if (p.wmaj) gravity")
    s=sub(s,"    v += bonus - ((v * abs(bonus)) >> shift);",
          """    assert(abs(v)<=limit);
    record_value(shift==10 ? obs_corr_decay:obs_hist_decay,(int64_t)v*abs(bonus));
    v += bonus - ((v * abs(bonus)) >> shift);""")
    s=sub(s,"    *cell = clamp(*cell + bonus", "    WATCH(hist_decay,(int64_t)*cell*abs(bonus));\n    *cell = clamp(*cell + bonus")
    for name,expr in (("depth_sq","p.hbm * depth * depth"),("pawn_product","*pawn_hist(b, m) * p.phw"),
                      ("lmr_log","log256[d] * log256[i]"),("lmr_hist","hist * p.lmrh"),
                      ("qneed","alpha - stand - p.qdelta"),("rfp_product","depth * (depth-1) / 2 * p.rfpc"),
                      ("null_product","(estimate - beta) * p.nmpx")):
        s=sub(s,expr,f"WATCH({name},{expr})")
    s=sub(s,"WATCH(null_product,(estimate - beta) * p.nmpx)",
          "WATCH(null_product,WATCH(null_gap,estimate-beta)*p.nmpx)")
    s=sub(s,"            s /= div;","            assert(div==6); WATCH(quiet_sum,s); s=WATCH(quiet_value,s/div);")
    s=sub(s,"bool pv = beta - alpha > 1;","bool pv = WATCH(pv_width,beta-alpha)>1;")
    s=sub(s,"    path[ply+1].killer = MV_NONE;","    WATCH(depth_seen,depth);\n    path[ply+1].killer = MV_NONE;")
    s=sub(s,"    tt_store(b->hash, b->hash_hi, n.winner, n.best, n.depth, flag, ply);",
          """    WATCH(score_stored,tt_score_from_search(n.best,ply)); WATCH(tt_depth,n.depth);
    tt_store(b->hash, b->hash_hi, n.winner, n.best, n.depth, flag, ply);""")
    s=sub(s,"    return (Score)((sum >> 4) + (b->side == WHITE ? b->mat : -b->mat));",
          """    WATCH(material,b->mat); WATCH(phase,b->phase); WATCH(net_sum,sum);
    return (Score)WATCH(net_score,(sum >> 4) + (b->side == WHITE ? b->mat : -b->mat));""")
    s=sub(s,"    return (Score)s;\n}\n#include \"eval_masked.inc\"",
          """    WATCH(zrt,s-initial);
    return (Score)WATCH(raw,s);
}
#include "eval_masked.inc\"""")
    s=sub(s,"    int s = network(b);","    int s = network(b), initial=s;")
    s=sub(s,'        if (!strncmp(input, "new", 3)) {',r'''        if (!strncmp(input, "boundary", 8)) {
            char pos[]="r1bqkbnr/pppppppp/8/8/1n6/K7/8/8 w kq - 0 40";
            load_line(&b,pos);
            assert(!in_check(&b,b.side));
            int a=28870, stand=stand_pat(&b,a,a+1,1,true), gap=a-stand-p.qdelta;
            int narrow=minimum_victim((int16_t)gap), wide=minimum_victim(gap);
            HMove list[256];
            int n=movegen_tactical_q(&b,list,narrow), w=movegen_tactical_q(&b,list,wide);
            int score=quiescence(&b,a,a+1,1,false,true);
            printf("[%d,%d,%d,%d,%d,%d,%d,%d]\n",stand,gap,(int16_t)gap,narrow,wide,n,w,score);
        } else if (!strncmp(input, "new", 3)) {''')
    return s


def build(src,name,watch=False):
    folder=OUT/name
    folder.mkdir(parents=True,exist_ok=True)
    for f,new in ((NET,"nnue_data_v33.h"),(ENGINE/"nnue.c","nnue_other.c"),
                  (SEARCH/"build/eval_masked.inc","eval_masked.inc")):
        shutil.copyfile(f,folder/new)
    code=folder/"review.c"
    code.write_text(observed(src) if watch else src,encoding="utf8")
    exe=folder/"review.exe"
    flags=["-DCHECK_KEYS"] if watch else []
    subprocess.run(["gcc","-std=gnu11","-O2","-march=native","-fwrapv","-DHERACLES_V33","-DC3=3",
                    '-DNETWORK="nnue_other.c"',*flags,"-I",folder,"-I",HERE,"-I",SEARCH,
                    "-I",HERE.parent/"simple","-I",ENGINE,code,"-static","-Wl,--stack,33554432",
                    "-o",exe],check=True)
    return exe


def cases():
    h,games=archive("C3")
    starts4=starts("dev2",4096,4)
    cmd=[]
    expected=[]
    targets={}
    for row in games:
        targets[row["id"]]=row
    for root in starts4:
        for side,line in enumerate(targets[root["id"]]["moves"]):
            cmd.append("new")
            past=[]
            for m in line.split():
                if len(past)%2==side:
                    cmd.append(root["fen"]+("\t"+" ".join(past) if past else ""))
                    expected.append(m)
                    if len(past)//2==7: break
                past.append(m)
    assert len(expected)==64 and h["cap_a"]==65536
    return cmd,expected


def run(exe,cmd,expected=None):
    prefix=[f"set {k} {v}" for k,v in C3.items()]+["names"]
    proc=subprocess.run([exe,"65536"],text=True,input="\n".join([*prefix,*cmd,"quit",""]),
                        capture_output=True)
    if proc.returncode: raise RuntimeError((proc.returncode,proc.stderr[-2000:]))
    lines=proc.stdout.splitlines()
    assert lines[0]=="ready" and lines[1:len(prefix)]==["ok"]*(len(prefix)-1)
    names=dict(x.split("=") for x in lines[len(prefix)].split())
    assert all(int(names[k])==v for k,v in settings().items())
    values=[json.loads(s) for s in lines[len(prefix)+1:] if s!="ready"]
    if expected is not None:
        assert [r[0] for r in values]==expected
        assert all(len(r)==5 and 0<r[3]<=65536 for r in values)
    return values,proc.stderr


def main():
    assert __debug__
    settings()
    original=SEARCH/"build/f3-p17g2.exe"
    check(original,"20e2b446b7c4426f")
    current=(SEARCH/"engine.c").read_text(encoding="utf8")
    actual_sha=digest(SEARCH/"engine.c")
    observer=build(F3.read_text(encoding="utf8"),"observed",True)
    pos=chess.Board("r1bqkbnr/pppppppp/8/8/1n6/K7/8/8 w kq - 0 40")
    assert pos.is_valid() and not pos.is_check()
    witness=run(observer,["boundary"])[0][0]
    print("Q fixture:",witness,flush=True)
    assert witness[:5]==[-4151,32801,-32735,1,6]
    cmd,expected=cases()
    control,_=run(original,cmd,expected)
    print("F3 binary matches",len(control),"archived moves",flush=True)
    seen,stats=run(observer,cmd,expected)
    assert seen==control
    print("observer matched all five fields; calls min max outside16 first-excursion\n"+stats,flush=True)
    latest,_=run(build(current,"current"),cmd,expected)
    assert latest==control
    print("Current source",actual_sha,"matched",len(control),"decisions,",sum(v[3] for v in seen),"counts")
    (OUT/"sample.json").write_text(json.dumps(dict(source=actual_sha,witness=witness,
        decisions=seen,stats=stats),indent=2))


if __name__=="__main__": main()
