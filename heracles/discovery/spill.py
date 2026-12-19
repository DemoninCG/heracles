#!/usr/bin/env python3
"""D58. Replay Y's played prefixes, with nonparticipating eviction shadows."""
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import chess
from census import edit
from imprint_build import DATA as P, HERE, HOME, PILOT, checked, digest, load, save
import inherit
from postage import SEAL as JOBS, DATA as POST, stamp

DATA = PILOT/"spill"
LOCK = PILOT/"spill.md"
SEAL = DATA/"seal.json"
BLOCKS = ("design","transfer")
CC = [*inherit.CC,"-DAUDIT_PROOF"]
WRITERS = ("B0","X0","B2","X2")
CLASSES = ("q","ab","deep_ab")
FIELDS = ("reads hit writes protect two evict copied2 skipped ghost admitted moves bound hint").split()
FIELDS += list(CLASSES)+[w+"_"+k for w in WRITERS for k in CLASSES]
LEDGER = inherit.pace.DATA/"Y.json.gz"
SOURCE = "f8d28995a82791c487be1c529c57935daac9abe5302c4e80ca66b55924ab70e5"


def pins():
    assert digest(LOCK)=="12bf7adeb70121606ba23250fa827e710dc8a9c432b722abd7e1d00ba2b66819"
    assert digest(POST/"result.json")=="d7828e1b4d5501b9f433770ec7a31012dd8becb492fa1f1a427dc62e28a6c91f"
    assert digest(JOBS)=="09ebcd2965cb7ba138ef85cdc877d6692256a4d7b412aaa3e8dbcc7228ae0b11"
    assert load(inherit.RECORD)["inputs"]==inherit.pins()
    assert all(digest(HOME/k)==v for k,v in load(JOBS)["inputs"].items())
    assert digest(stamp.RAW)==load(stamp.RESULT)["raw"] and load(P/"result.json")["retain"]
    files = [LOCK,Path(__file__),HERE/"spill.c",HERE/"spill.h",HERE/"inherit.c",HERE/"census.py",
             HERE/"split_score.py",HOME/"trials/proofcheck.h",P/"P.json",P/"result.json",
             LEDGER,inherit.RECORD,POST/"result.json",JOBS,stamp.RAW]
    return {str(f.relative_to(HOME)):digest(f) for f in files}


def build(dst):
    src,b = checked("P")
    f = src/"manifest.json"
    assert digest(f)==SOURCE and all(digest(src/k)==v for k,v in load(f)["source"].items())
    assert b["uci"]==load(inherit.pace.RECORD["Y"])["uci"]
    eng = dst/"engine"
    shutil.copytree(src/"heracles/engine",eng)
    t = (HOME/"trials/proofcheck.h").read_text()
    m = "static Dependencies *audit_slot"
    t = edit(t,m,"static TTEntry audit_ghost;\nstatic Dependencies ghost_dep;\n"+m)
    m = "    size_t i ="
    (eng/"proofcheck.h").write_text(edit(t,m,"    if (e==&audit_ghost) return &ghost_dep;\n"+m))
    f = eng/"tt.c"
    t = edit(f.read_text(),"void tt_store(",'#include "spill.h"\nvoid tt_store(')
    m = "    /* 1. Exact key match"
    t = edit(t,m,"    ++bill.writes;\n    bill.both+=!!TT_FLAG(&b->e[1]);\n"+m)
    m = "            slot->move = move;"
    t = edit(t,m,"            ++bill.protected;\n"+m)
    m = "    slot->key       = key;"
    f.write_text(edit(t,m,"    displace((uint16_t)hash,key,slot);\n"+m))
    f = eng/"search.c"
    t = f.read_text()
    for fn,params,more,tag,after in (
        ("q_entry","int mode","mode","0,0","    if (tte) tt_move"),
        ("ab_entry","int16_t depth, int16_t in_chk, int allow_null","depth,in_chk,allow_null",
         "depth,pv_node","    if (tte) {")):
        sig = f"Score {fn}(Board * b, Score alpha, Score beta, int ply, {params})"
        inner = "static "+sig.replace(fn+"(",fn+"_observed(SpillVisit *watch, ")
        t = edit(t,sig+"\n{",f"""{inner};
{sig}
{{
    SpillVisit visit={{0}};
    Score s={fn}_observed(&visit,b,alpha,beta,ply,{more});
    finished(&visit,s,g_ctx.nodes,g_ctx.stopped);
    return s;
}}
{inner}
{{""")
        m = "    tte = tt_probe(b->hash, b->hash_hi);\n"
        t = edit(t,m+after,m+f"    missed(watch,b,tte,g_ctx.nodes,ply,{tag},alpha,beta);\n"+after)
    m = "    /* Staged move loop */"
    t = edit(t,m,"    watch->loop=g_ctx.nodes;\n"+m)
    t = edit(t,"uint32_t nodes_before = (ply == 0) ? g_ctx.nodes : 0u;",
             "uint32_t nodes_before = g_ctx.nodes;")
    m = "                            int16_t bonus = HIST_BONUS"
    t = edit(t,m,"                            delayed(watch,b,m,legal,nodes_before);\n"+m)
    m = "            TTEntry *tte = tt_probe(b->hash, b->hash_hi);"
    f.write_text(edit(t,m,m+"\n            ++bill.reads; bill.hits+=!!tte;"))
    exe = dst/"observe"
    # Relative generated includes keep __FILE__ in proof assertions stable.
    subprocess.run([*CC,"-Iengine","-I",HERE,HERE/"spill.c","-o","observe"],cwd=dst,check=True)
    return dict(source=SOURCE,flags=CC,binary=digest(exe),
                files={n:digest(eng/n) for n in ("tt.c","search.c","proofcheck.h")})


def jobs(block):
    """Played moves carry the board. Only Y's actual searches warm the TT."""
    d51 = json.loads(gzip.decompress(LEDGER.read_bytes()))
    old = load(JOBS)["jobs"][1::2]
    stats = load(stamp.RAW)["observations"]
    begin = BLOCKS.index(block)*16
    result = []
    for i in range(begin,begin+16):
        row = d51[i]
        assert row["idx"]==i and len(row["prefix"])==10
        assert sorted(g["white"] for g in row["games"])==[0,1]
        for j,g in enumerate(row["games"]):
            k = 2*i+j
            before = old[k]
            assert (before["index"],before["black"],before["source"])==(i,g["white"],"Y")
            prior = stats[str(k)]
            n = len(before["steps"])
            # D55b leg 0 starts directly with Y, all others include R + sparse.
            base = n+1 if k else 0
            assert len(prior["stats"])==base+n+1
            board = chess.Board()
            commands,steps = [],[]
            def play(m):
                board.push_uci(m)
                commands.append("+"+m)
            for m in row["prefix"]:
                play(m)
            for ply,t in enumerate(g["turns"][:110],11):
                assert board.ply()==ply-1
                if (ply-11)%2==g["white"]:
                    assert not board.is_game_over(claim_draw=True)
                    moves = {m.uci() for m in board.legal_moves}
                    cap,d = inherit.stop(t)
                    cap = cap or t["nodes"]+64
                    ref = [t[f] for f in ("move","score","depth","nodes")]
                    h = len(steps)
                    overlap = None
                    if h<n:
                        assert before["steps"][h]==[ply-1,cap,d,*ref]
                        assert before["prefix"][:ply-1]==[m.uci() for m in board.move_stack]
                        overlap = (prior["lines"][2*(base+h)],
                                   dict(zip(stamp.FIELDS,prior["stats"][base+h],strict=True)))
                    commands.append(f"? {cap} {d} {t['nodes']}")
                    steps.append((ply,cap,ref,moves,overlap))
                play(t["move"])
            assert n<=len(steps)<=55
            result.append((i,g["white"],("\n".join(commands)+"\n").encode(),steps))
    all_steps = [s for *_,steps in result for s in steps]
    size = len(all_steps),sum(s[2][-1] for s in all_steps),sum(s[1] for s in all_steps)
    assert size==dict(design=(1655,171578160,171673520),transfer=(1606,167902578,167991794))[block]
    assert 171673520+167991794==339665314<340000000
    return result


def verify(job,r,raw):
    i,color,cmd,steps = job
    assert (r["index"],r["black"])==(i,color) and r["commands"]==sha256(cmd).hexdigest()
    assert r["code"]==0 and not r["error"],r["error"][-800:]
    assert r["events"]==sha256(raw).hexdigest() and len(raw)==r["bytes"]
    assert len(r["lines"])==2*len(steps)
    off = 0
    rows = []
    for j,(ply,cap,ref,moves,old) in enumerate(steps):
        line,s = r["lines"][2*j:2*j+2]
        assert list(inherit.answer(line,moves,cap))==ref
        tag,*stats = s.split()
        v = dict(zip(FIELDS,map(int,stats),strict=True))
        assert tag=="S" and min(v.values())>=0
        assert v["protect"]<=v["writes"]<=v["reads"]<=ref[-1]+1
        assert v["copied2"]<=v["evict"]<=v["two"]<=v["writes"]
        misses = sum(v[k] for k in CLASSES)
        assert misses+v["skipped"]<=v["reads"]-v["hit"]<=misses+v["skipped"]+1
        assert v["bound"]<=v["admitted"]<=v["ghost"]<=misses
        assert v["hint"]<=v["moves"]<=v["ghost"] and v["bound"]+v["hint"]<=v["ghost"]
        for w in WRITERS:
            assert all(v[w+"_"+k]<=v[k] for k in CLASSES)
            assert sum(v[w+"_"+k] for k in CLASSES)<=v["ghost"]
        if old:
            assert line==old[0] and all(v[k]==old[1][k] for k in FIELDS[:5])
        end = off+40*(v["bound"]+v["hint"])
        rows.append((i,color,ply,j+1,ref[-1],v,raw[off:end]))
        off = end
    assert off==len(raw)
    return rows


def run(tmp,job):
    i,c,cmd,_ = job
    path = tmp/f"{i}-{c}.bin"
    p = subprocess.run([tmp/"observe",path],input=cmd,capture_output=True)
    raw = path.read_bytes() if path.exists() else b""
    record = dict(index=i,black=c,commands=sha256(cmd).hexdigest(),code=p.returncode,
                  error=p.stderr.decode(),lines=p.stdout.decode().splitlines(),
                  events=sha256(raw).hexdigest(),bytes=len(raw))
    return record,raw


def collect(block):
    t = time.monotonic()
    assert sys.byteorder=="little" and not (DATA/(block+".json")).exists()
    if block=="design":
        DATA.mkdir(exist_ok=False)
    else:
        from spill_score import selection
        assert load(SEAL)==selection() and not (DATA/"failure.json").exists()
    rec = dict(inputs=pins(),fields=FIELDS,records=[])
    if block=="transfer":
        rec["seal"] = digest(SEAL)
    tasks = jobs(block)
    path = DATA/(block+".gz")
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as temp,ThreadPoolExecutor(4) as pool:
        tmp = Path(temp)
        try:
            rec["build"] = build(tmp)
            if block=="transfer":
                assert rec["build"]==load(DATA/"design.json")["build"]
            with path.open("xb") as out,gzip.GzipFile(fileobj=out,mode="wb",mtime=0) as stream:
                for i in range(0,len(tasks),4):
                    batch = tasks[i:i+4]
                    results = list(pool.map(lambda j:run(tmp,j),batch))
                    for r,data in results:
                        stream.write(data)
                        rec["records"].append(r)
                    for job,(r,data) in zip(batch,results,strict=True):
                        verify(job,r,data)
        except Exception:
            rec["seconds"] = round(time.monotonic()-t,3)
            if path.exists():
                rec["data"] = digest(path)
            save(DATA/"failure.json",rec)
            raise
    rec.update(data=digest(path),seconds=round(time.monotonic()-t,3))
    save(DATA/(block+".json"),rec)
    print(block,len(tasks),sum(len(j[-1]) for j in tasks),rec["seconds"],"s",rec["data"])


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in BLOCKS:
        raise SystemExit("spill.py design|transfer with assertions")
    collect(sys.argv[1])
