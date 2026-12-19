#!/usr/bin/env python3
"""D45. Factorial, host-only negative controls on paired middlegame histories."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import time

import tempo
from census import edit
from history import git
from measure import START
from tempo import HERE, OUT, PILOT, chess, digest, load, save
from threshold_build import HOME, checked

LOCK = PILOT/"split.md"
DATA = PILOT/"split"
SOURCE = tempo.DATA/"G.json.gz"
PROBE = HOME/"trials/probe.c"
ARMS = ("G","A","Q","AQ","E","AE","QE","F")
CONTROLS = ("plain","open","S")
FIELDS = "denied_ab denied_q extra_ab extra_q estimates changed raised_rfp lost_rfp".split()
FLAGS = ["-DTT_PROOF=2","-DFAST_PROOF"]
CAPS = (65536,102400)
SEED = 321245


def inputs():
    assert digest(LOCK)=="f0429db20d3be9418af57cec22330f56a63c5c30a2529e226315975823f40d0e"
    assert digest(tempo.DATA/"result.json")=="ec36bfde51cb45c4f2b5df8400580d96c8f15b1cdb30b44e9ca568785f8edf6c"
    assert digest(SOURCE)==load(tempo.DATA/"G.bill")["ledger"]
    d = load(tempo.DATA/"result.json")
    assert d["clean"] and not d["advance"]
    for f in (tempo.PANEL,tempo.DATA/"G.bill"):
        assert digest(f)==d["evidence"][str(f.relative_to(HERE))]
    files = [LOCK,SOURCE,tempo.DATA/"G.bill",tempo.DATA/"result.json",tempo.PANEL,
             Path(__file__),HERE/"tempo.py",HERE/"cash_data.py",HERE/"census.py",
             PROBE,HOME/"trials/measure.py",PILOT/"threshold/G.json"]
    return {str(p.relative_to(HOME)):digest(p) for p in files}


def sample():
    rows = json.loads(gzip.decompress(SOURCE.read_bytes()))
    rng = random.Random(SEED)
    selected,missing = [],[]
    for i,(pair,start) in enumerate(zip(rows,tempo.panel(),strict=True)):
        assert pair["idx"]==i and pair["prefix"]==start["moves"] and pair["cluster"]==start["cluster"]
        assert sorted(g["white"] for g in pair["games"])==[0,1]
        for leg,g in enumerate(pair["games"]):
            b = chess.Board()
            for m in pair["prefix"]:
                b.push_uci(m)
            eligible = []
            for j,t in enumerate(g["turns"]):
                ply = j+11
                if ply>120:
                    break
                if ply>=40 and j%2==g["white"] and b.legal_moves.count()>=2:
                    assert not b.is_game_over(claim_draw=True)
                    eligible.append(ply)
                b.push_uci(t["move"])
            if not eligible:
                missing.append([i,leg])
                continue
            ply = rng.choice(eligible)
            moves = pair["prefix"]+[t["move"] for t in g["turns"][:ply-11]]
            assert len(moves)==ply-1 and ply-13>=0 and (ply-13)%2==g["white"]
            selected.append(dict(idx=i,leg=leg,black=g["white"],ply=ply,choices=len(eligible),moves=moves))
    assert len(missing)+len(selected)==128
    return dict(seed=SEED,chess=chess.__version__,inputs=inputs(),missing=missing,rows=selected)


def panel(which):
    p = load(DATA/"panel.json")
    assert p["inputs"]==inputs() and p["chess"]==chess.__version__ and p["seed"]==SEED
    assert which in ("design","transfer")
    return [r for r in p["rows"] if (r["idx"]<32)==(which=="design")]


def program(engine):
    # Each denial is tested once. Preserve the ordering move even when
    # neither consumer can see the score. E only changes the estimate.
    s = (engine/"search.c").read_text()
    s = edit(s,"/* Logical requests start here. */","""#ifdef __m68k__
#error Host-only history ablation
#endif
enum { HS_AB, HS_Q, HS_RETURN, HS_QRETURN, HS_EST, HS_CHANGE, HS_RAISE, HS_LOST, HS_LEN };
static unsigned ablate, traffic[HS_LEN];""")
    s = edit(s,"    if (tte && tt_usable(tte, b)) {","""    int denied_q = tte && !tt_usable(tte,b);
    traffic[HS_Q] += denied_q;
    if (tte && (!denied_q || (ablate & 2))) {""")
    s = edit(s,"            PROOF(PROOF_TT(ply, tte);)\n            return ts;",
             "            traffic[HS_QRETURN] += denied_q;\n"
             "            PROOF(PROOF_TT(ply, tte);)\n            return ts;")
    s = edit(s,"    int pv_node = (beta - alpha > 1);",
             "    int denied_ab = 0;\n    int pv_node = (beta - alpha > 1);")
    s = edit(s,"            tte = NULL;","            denied_ab = 1;\n            ++traffic[HS_AB];")
    s = edit(s,"        if (ply > 0 && !pv_node && tte->depth >= depth) {",
             "        if ((!denied_ab || (ablate & 1)) && ply > 0 && !pv_node && tte->depth >= depth) {")
    s = edit(s,"                PROOF(PROOF_TT(ply, tte);)\n                return ts;",
             "                traffic[HS_RETURN] += denied_ab;\n"
             "                PROOF(PROOF_TT(ply, tte);)\n                return ts;")
    s = edit(s,"        if (tte) {\n            Score ts = tt_score_to_search(tte->score, ply);",
             "        if (tte && (!denied_ab || (ablate & 4))) {\n"
             "            Score ts = tt_score_to_search(tte->score, ply);")
    s = edit(s,"                eval = ts;","""                if (denied_ab) {
                    ++traffic[HS_EST];
                    traffic[HS_CHANGE] += ts != static_eval;
                }
                eval = ts;""")
    s = edit(s,"            if (eval - rfp_margin >= beta) {","""            if (denied_ab) {
                int prior = static_eval - rfp_margin >= beta;
                int now = eval - rfp_margin >= beta;
                traffic[HS_RAISE] += now && !prior;
                traffic[HS_LOST] += prior && !now;
            }
            if (eval - rfp_margin >= beta) {""")
    main = edit(PROBE.read_text(),"    board_init_tables();","""    if (argc!=3) return 5;
    ablate = (unsigned)atoi(argv[2]);
    if (ablate>7) return 6;
    board_init_tables();""")
    main = edit(main,"        search_go(&b, &lim, &res);","""        memset(traffic,0,sizeof traffic);
        search_go(&b, &lim, &res);
        for (int i=0;i<HS_LEN;++i) fprintf(stderr,"%u%c",traffic[i],i==HS_LEN-1?'\\n':' ');""")
    return s,main


def build(root):
    g,b = checked("G")
    src = g/"heracles/engine"
    old = OUT/"S"
    files = {}
    for name,path in (("G",g),("S",old)):
        info = path/"manifest.json"
        expected = load(tempo.DATA/"G.bill")["manifest"]["files"]
        assert [h for f,h in expected.items() if f.endswith(f"/{path.name}/manifest.json")]==[digest(info)]
        m = load(info)
        files[name] = {}
        for f in sorted((path/"heracles/engine").iterdir()):
            rel = str(f.relative_to(path))
            if name=="G":
                assert digest(f)==m["source"][rel] and m["flags"]==FLAGS
            else:
                assert m["flags"]==[] and f.read_bytes()==git("show",m["revision"]+":"+rel)
            files[name][f.name] = digest(f)
    assert files["G"]["search.c"]==b["changes"]["heracles/engine/search.c"]
    eng = root/"engine"
    shutil.copytree(src,eng)
    search,probe = program(src)
    (eng/"search.c").write_text(search)
    (root/"probe.c").write_text(probe)
    recipes = dict(split=(FLAGS,eng,root/"probe.c"),plain=(FLAGS,src,PROBE),
                   open=(FLAGS+["-DGRAFT_AUDIT","-DIGNORE_PATH"],src,PROBE),
                   S=(["-DRELEASE_PROBE"],old/"heracles/engine",PROBE))
    def compile_one(k):
        flags,inc,main = recipes[k]
        opts = ["gcc","-O3","-std=c99",*flags]
        subprocess.run([*opts,"-I",inc,main,"-o",root/k],check=True)
        return dict(binary=digest(root/k),flags=opts,probe=digest(main),search=digest(inc/"search.c"))
    with ThreadPoolExecutor(4) as pool:
        builds = dict(zip(recipes,pool.map(compile_one,recipes),strict=True))
    return dict(files=files,builds=builds,compiler=digest(Path(shutil.which("gcc"))))


def run(root,row,arm):
    lines = ["!"+START]
    for j,m in enumerate(row["moves"]):
        if j+2==len(row["moves"]):
            lines.append(f"? {CAPS[0]} 0")
        lines.append("+"+m)
    lines.append("?")
    args = [root/(arm if arm in CONTROLS else "split"),str(CAPS[1])]
    if arm in ARMS:
        args.append(str(ARMS.index(arm)))
    job = subprocess.run(args,input="\n".join(lines)+"\n",capture_output=True,text=True,check=True)
    answers = job.stdout.splitlines()
    assert len(answers)==2 and all(0<int(l.split()[-1])<=cap for l,cap in zip(answers,CAPS))
    stats = [list(map(int,v.split())) for v in job.stderr.splitlines()]
    assert len(stats)==(2 if arm in ARMS else 0) and all(len(v)==len(FIELDS) for v in stats)
    return dict(answers=answers,stats=stats)


def collect(which):
    path = DATA/f"{which}.json"
    assert not path.exists()
    if which=="transfer":
        from split_score import audit
        audit()
    start = time.monotonic()
    rows = panel(which)
    jobs = [(r,a) for r in rows for a in ARMS+CONTROLS]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        root = Path(tmp)
        version = build(root)
        with ThreadPoolExecutor(7) as pool:
            futures = [pool.submit(run,root,r,a) for r,a in jobs]
            records = [f.result() for f in futures]
    work = sum(int(l.split()[-1]) for rec in records for l in rec["answers"])
    data = dict(version=version,panel=digest(DATA/"panel.json"),fields=FIELDS,caps=list(CAPS),
                arms=list(ARMS+CONTROLS),records=records,work=work,seconds=round(time.monotonic()-start,3))
    if which=="transfer":
        data["seal"] = digest(DATA/"seal.json")
    save(path,data)
    print(which,len(rows),work,data["seconds"],digest(path))


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in ("sample","design","transfer"):
        raise SystemExit("split_data.py sample|design|transfer with assertions")
    if sys.argv[1]=="sample":
        d = sample()
        path = DATA/"panel.json"
        if path.exists():
            assert d==load(path)
        else:
            DATA.mkdir(exist_ok=False)
            save(path,d)
        print(len(d["rows"]),d["missing"],digest(path))
    else:
        collect(sys.argv[1])
