"""Build raw in private scratch from the X01 application sources and test both cores."""
import difflib
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

from lab import DATA, EXACT, HERE, WORK, X, compile_c, digest, edit, load, pins, save
from replay import BIN, MODELS, UNIQUE, function

sys.path.insert(0,str(EXACT/"exact32"))
import check
import live
from handoff import application

RAW = WORK/"R02"
PATCH = DATA/"R02.patch"
PROBE = WORK/"probe-R02"
LOCK = HERE/"check.md"
RECORD = DATA/"guest.json.gz"


def files():
    impl=BIN+function("r02_eval",UNIQUE["raw"],"")+"\n"
    src=X/"heracles"
    ev=(src/"engine/eval.c").read_text()
    ev=edit(ev, "/* Reference piece values", impl+"\n/* Reference piece values")
    ev=edit(ev,"sc = nnue_eval_board(b);","""sc = nnue_eval_board(b);
        if (b->phase > 6)
            sc = (Score)r02_eval(b, b->acc ? b->acc : g_nnue_acc, sc);""")
    asm=edit((src/"mac/m68k_hot.S").read_text(),".ev_store:\n",""".ev_store:
\text.l\t%d0
\tmove.l\t%d0, -(%sp)
\tmove.l\t%a3, -(%sp)
\tmove.l\t%a2, -(%sp)
\tjsr\tr02_eval
\tlea\t12(%sp), %sp
""")
    return {"engine/eval.c":ev,"mac/m68k_hot.S":asm}


def build():
    pins()
    assert digest(LOCK)=="097c2c77c78ed9676323122a94449dbe296c01d3943e4ad2793c75c3ae221606"
    sys6=Path(os.environ.get("SYS6_BASE",
        "/home/corban/chessmaster/eval/runs/anchor_rr_chess/cm2000macii_gate_01dec/sys6/sys6_800k.img"))
    assert digest(sys6)=="94a2dffed2b9a7fdb0e053461a38c1ef5ae4a4e34f30341078c63d4b2d4a4ee0"
    assert sp.check_output(["podman","image","inspect","--format","{{.Digest}}",
        "ghcr.io/autc04/retro68"],text=True).strip()==(
        "sha256:4209fcd19d391ea8b5323f8e74453ec4e12f8e1c1b496070e77b009c43e70096")
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        base=Path(tmp)/"src"
        for d in ("mac","engine"):
            shutil.copytree(X/"heracles"/d,base/d)
        patches=[]
        for rel,text in files().items():
            src=(base/rel).read_text()
            patches.extend(difflib.unified_diff(src.splitlines(True),text.splitlines(True),
                           "a/heracles/"+rel,"b/heracles/"+rel))
            (base/rel).write_text(text)
        patch="".join(patches)
        if not PATCH.exists():
            with PATCH.open("x") as f:
                f.write(patch)
        assert PATCH.read_text()==patch
        sp.run(["git","apply","--check",str(PATCH)],cwd=X,check=True)
        os.environ["SYS6_BASE"]=shutil.copy(sys6,tmp)
        check.build.HOME,check.build.OUT=base,WORK
        check.build.build(RAW.name,[],True)


def verify():
    pins()
    m=load(RAW/"manifest.json")
    assert m["free"]>=4096 and (RAW/"mac.dsk").stat().st_size==819200
    assert m["disk"]==digest(RAW/"mac.dsk")
    baseline=load(X/"manifest.json")["source"]
    assert m["source"].keys()==baseline.keys()
    assert {k for k,v in m["source"].items() if baseline[k]!=v}=={"heracles/"+rel for rel in files()}
    for k,v in m["source"].items():
        assert digest(RAW/k)==v
    for k,text in files().items():
        assert (RAW/"heracles"/k).read_text()==text
    compile_c(PROBE.name,check.TRIAL/"probe.c",RAW/"heracles/engine",["-DRELEASE_PROBE"])
    perft=sp.check_output([RAW/"uci","perft"],text=True)
    assert "11/11 passed, 16675186 total nodes" in perft
    def size(p):
        return int.from_bytes((p/"heracles/build/Heracles.bin").read_bytes()[87:91],"big")
    rec=dict(disk=m["disk"],free=m["free"],patch=digest(PATCH),models=digest(MODELS),lock=digest(LOCK),
             script=digest(HERE/"mac.py"),probe=digest(PROBE),app=application(RAW),bytes=size(RAW),
             added=size(RAW)-size(X),perft=perft.splitlines(),tests={})
    live.X=RAW
    for core in ("jit","interp"):
        w=check.HeraclesMacWorker(str(RAW/"mac.dsk"),core=core)
        try:
            obs=live.Live(w)
            if core=="jit":
                rec["memory"]=obs.memory()
            tests=rec["tests"][core]={}
            for key,n,lines,_ in check.suites():
                expected=sp.check_output([PROBE,str(n)],input="\n".join(lines)+"\n",text=True).splitlines()
                rows=tests[key]=[]
                for line in lines:
                    if line.startswith("+"):
                        w.play_move(line[1:])
                        continue
                    if line!="?":
                        w.reset_snapshot()
                        w.new_game()
                        if line.startswith("!"):
                            assert line[1:]==check.START
                            continue
                        w.set_fen(line)
                    r=w.search(0,0,max_nodes=n)
                    vals=[r[k] for k in ("move","score","depth","nodes","ticks")]
                    assert list(map(str,vals[:4]))==expected[len(rows)].split()[-4:],(key,line,vals)
                    rows.append(vals)
                assert len(rows)==len(expected)
            assert sum(map(len,tests.values()))==299
            print(core,"299/299",flush=True)
        finally:
            w.close()
    print({k:v for k,v in rec.items() if k not in ("tests","perft")})
    save(RECORD,rec)


if __name__=="__main__":
    for cmd in sys.argv[1:]:
        {"build":build,"verify":verify}[cmd]()
