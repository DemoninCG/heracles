"""Warm trajectory intervention, decompose order/LMR and past/current."""
import json
import subprocess as sp
import sys
import time

from base import OUT, ROOT, SOURCE, TMP, digest, driver, edit, install, lab, load, pins, save
from compile_reply import CORE, MODEL, arms, code, fixed
from price import read

PRE="""
static int active;
static struct {
    unsigned reads,duels,swaps,tested,less,more,checked,stale,writes;
} meter;
"""
DEBUG="""
static int16_t snapshot_h[MAX_PLY][64][64];
static int clip_lmr(int r,int depth,int check)
{
    r-=check;
    return r<0 ? 0 : r>depth-2 ? depth-2 : r;
}
"""
LMR="""int delta = hval >> 11;
                                if (eligible && (active == K_reduce || active == K_both ||
                                                 active == K_joint_both || active == K_scale)) {
                                    int alt = active == K_scale ? (2L*hval) >> 11 :
                                        (hval + 4L*reply_value(row,prior,moved_pc,m)) >> 11;
                                    int before=clip_lmr(R-delta,depth,child_chk);
                                    int after=clip_lmr(R-alt,depth,child_chk);
                                    meter.tested++;
                                    meter.less+=after<before;
                                    meter.more+=after>before;
                                    delta=alt;
                                }
                                R-=delta;"""


def routed(menu):
    keys=arms(menu)
    cases=["meter.duels++; switch (active) {"]
    for k in keys:
        if k in ("X","reduce","scale"):
            continue
        policy={"both":"always","joint_both":"joint"}.get(k,k)
        cases.append(f"case K_{k}: {{\n"+code(menu[policy])+"\nbreak; }")
    cases+=["default: assert(0); }","meter.swaps+=exchange;"]
    s=install("active!=K_X && active!=K_reduce && active!=K_scale",None,"\n".join(cases))
    s=edit(s,"R -= (int)(hval >> 11);",LMR)
    s=edit(s,"return row->tag[t]","meter.reads++; return row->tag[t]")
    s=edit(s,"update_history(&row->value[t], bonus);","meter.writes++; update_history(&row->value[t], bonus);")
    s=edit(s,"uint32_t part = score_quiets_part","""for (int j=q_spec_end;j<cnt;j++) {
                                int f=MV_FROM64(moves[j]),t=MV_TO64(moves[j]);
                                snapshot_h[ply][f][t]=g_ctx.history[us][f][t];
                            }
                            uint32_t part = score_quiets_part""")
    s=edit(s,"                    m = cand;\n                }\n            } else if (stage == STG_BAD_TACT)",
           """                    if (idx>q_spec_end) {
                        int f=MV_FROM64(cand),t=MV_TO64(cand);
                        assert(m_hist==snapshot_h[ply][f][t]);
                        meter.checked++;
                        meter.stale+=m_hist!=g_ctx.history[b->side][f][t];
                    }
                    m = cand;
                }
            } else if (stage == STG_BAD_TACT)""")
    enums=", ".join(f"K_{k}" for k in keys)
    return PRE+DEBUG+f"enum {{ {enums}, ARMS, TRAJECTORIES={len(CORE)}, MIX=1 }};\n"+s


def audit_source(k,menu):
    # One additional enable flag for replaying historical X01 unchanged.
    # In particular this driver has no routing, snapshots of H or LMR meters.
    src=fixed(k,menu)
    assert digest(TMP/k/"search.c")==load(OUT/"build.json")["arms"][k]["source"]
    assert (TMP/k/"search.c").read_text()==src
    if k=="scale":
        src=edit(src,"((ply>0 && g_ctx.move_stack","((started && ply>0 && g_ctx.move_stack")
    elif k!="X":
        src=edit(src,"eligible = row &&","eligible = started && row &&")
    return PRE+f"static int started; enum {{ ARMS=1, TRAJECTORIES={int(k in CORE)}, MIX=0 }};\n"+src


def compile_driver(menu,k="routed"):
    inc=routed(menu) if k=="routed" else audit_source(k,menu)
    probe=(ROOT/"turns.c").read_text()
    if k not in ("routed","X"):
        probe=edit(probe,"first=warm;","first=warm; started=1;")
    src=TMP/f"turns-{k}.c"
    src.write_text(driver(probe,inc))
    exe=lab.compile_c("reply/turns-"+k,src,SOURCE)
    return exe,[digest(src),digest(exe)]


def jobs():
    for cmds,rows in lab.histories("check"):
        if len(rows)<9 or rows[0][0]%4:
            continue
        i=6 # R01's first retained own turn is turn 3.
        assert rows[i][2]//2==8 and rows[i+2][2]==rows[i][2]+4
        line="".join(cmds.split("*\n")[:i+1])+"*\n"+ " ".join(rows[i+2][3].split()[-4:])+"\n"
        yield rows[i][:3],line


def execute(exe,line):
    return json.loads(sp.check_output([exe],input=line,text=True))


def deploy(smoke):
    locks=pins()
    files=[ROOT/"deploy.py",ROOT/"deploy.md",ROOT/"turns.c",ROOT/"compile_reply.py",OUT/"build.json",MODEL]
    locks.update({p.name:digest(p) for p in files})
    menu=load(MODEL)["menu"]
    keys=arms(menu)
    exe,build=compile_driver(menu)
    commands=list(jobs())
    if smoke:
        print(execute(exe,commands[0][1])[0][:2])
        return
    tic=time.monotonic()
    old={tuple(r[:3]):r[5] for r in read("check")}
    rows=[]
    for key,line in commands:
        found=execute(exe,line)
        assert len(found)==2 and found[0][0][0][:4]==old[tuple(key)]
        rows.append([*key,found])
    rec=dict(inputs=locks,build=build,keys=keys,rows=rows,seconds=round(time.monotonic()-tic,3))
    save(OUT/"turns.json.gz",rec)


def audit():
    pins()
    d=load(OUT/"turns.json.gz")
    assert d["inputs"]["deploy.py"]==digest(ROOT/"deploy.py")
    menu=load(MODEL)["menu"]
    count=0
    builds={}
    for i,k in enumerate(d["keys"]):
        exe,hashes=compile_driver(menu,k)
        builds[k]=hashes
        for (key,line),row in list(zip(jobs(),d["rows"],strict=True))[:8]:
            assert key==row[:3]
            for res,v in zip(execute(exe,line),row[3],strict=True):
                for turn,w in zip(res[0],v[i][:3],strict=True):
                    assert turn[:5]==w[:5],(k,key,turn,w)
                    count+=1
    save(OUT/"turns-audit.json",dict(builds=builds,replayed=count,source=digest(OUT/"turns.json.gz")))
    print(count,"fixed-policy turns verified")


if __name__=="__main__":
    for arg in sys.argv[1:]:
        if arg=="audit":
            audit()
        else:
            assert arg in ("smoke","run")
            deploy(arg=="smoke")
