#!/usr/bin/env python3
"""D26: compare a single in-flight poll to the real abort and normal completion."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import time

import chess
from census import edit, verify
from measure import START
from timed import HERE, HOME, OUT, PANEL, PILOT, digest, exclude, games, key, load, save

LOCK = PILOT/"cash.md"
DATA = PILOT/"cash"
SOURCE = OUT/"d03-ref"
ARCHIVE = "22e36f92673bdabdf56605aadb6e9dfcca4bcb6b2692771a5e361df67fdd7303"
SOFT, STOP, SIZE, SEED = 102400,76800,256,321226
FIELDS = "best score depth stable winner effort previous last ok value research low".split()


def sample(archive):
    assert digest(archive)==ARCHIVE
    used,_,hashes = exclude()
    for name,path in (("D17",PANEL),("D18",PILOT/"calibration/panel.json"),
                      ("D25",PILOT/"recovery-fit/panel.json")):
        hashes[name] = digest(path)
        for r in load(path)["rows"]:
            b = chess.Board()
            for m in r["moves"][:10]:
                b.push_uci(m)
            used.update((r["family"],key(b)))
            if "fen" in r:
                used.add(key(chess.Board(r["fen"])))
    pool = list(enumerate(games([archive])))
    rng = random.Random(SEED)
    rng.shuffle(pool)
    clusters,rows = set(),[]
    for game,moves in pool:
        if len(moves)<26:
            continue
        b = chess.Board()
        prefix = []
        for ply,m in enumerate(moves[:10],1):
            b.push(m)
            if ply in (6,8,10):
                prefix.append(key(b))
        cluster,family,opening = prefix
        if cluster in clusters or used.intersection([family,opening]):
            continue
        options = []
        for ply,m in enumerate(moves[10:-1],11):
            b.push(m)
            if ply>=12 and b.legal_moves.count()>=2 and not b.is_game_over(claim_draw=True):
                if key(b) not in used:
                    options.append((ply,key(b),b.fen()))
        if not options:
            continue
        ply,ident,fen = rng.choice(options)
        rows.append(dict(game=game,cluster=cluster,family=family,opening=opening,fen=fen,eligible=len(options),
                         moves=[m.uci() for m in moves[:ply]],warm=bool(len(rows)%2)))
        used.update((family,opening,ident))
        clusters.add(cluster)
        if len(rows)==SIZE*2:
            break
    DATA.mkdir(exist_ok=False)
    save(DATA/"panel.json",dict(rows=rows,games=len(pool),archive=ARCHIVE,seed=SEED,excluded=hashes,
                                chess=chess.__version__,script=digest(Path(__file__)),lock=digest(LOCK)))
    print(len(rows),"of",len(pool),"games")
    assert len(rows)==SIZE*2


def panel(which):
    src = load(DATA/"panel.json")
    assert src["archive"]==ARCHIVE and src["lock"]==digest(LOCK) and src["script"]==digest(Path(__file__))
    rows = src["rows"]
    assert len(rows)==len({r["cluster"] for r in rows})==2*SIZE
    return rows[:SIZE] if which=="design" else rows[SIZE:]


def compile_probes(dst):
    flags = load(SOURCE/"manifest.json")["flags"]
    assert flags==["-DTT_PROOF=2","-DFAST_PROOF"]
    main = (HOME/"trials/probe.c").read_text()
    anchor = "static void info("
    main = edit(main,anchor,"static uint32_t synthetic(void) { return g_ctx.nodes; }\n"+anchor)
    anchor = "        search_go(&b, &lim, &res);"
    main = edit(main,anchor,"""        lim.ticks_fn = synthetic;
        lim.soft_ticks = line[1]==' ' ? 0 : 102400;
        lim.hard_ticks = 2*lim.soft_ticks;
"""+anchor)
    def build(name,inc,src):
        path = dst/(name+".c")
        path.write_text(src)
        exe = dst/name
        subprocess.run(["gcc","-std=c99","-O3",*flags,"-I",inc,path,"-o",exe],check=True)
        return exe
    stock = build("stock",SOURCE/"heracles/engine",main)
    eng = dst/"engine"
    shutil.copytree(SOURCE/"heracles/engine",eng)
    f = eng/"search.c"
    code = f.read_text()
    mark = "static SearchCtx g_ctx;"
    code = edit(code,mark,mark+"""
static struct { int best, score, depth, stable, winner, effort, previous, research, low; } snap;
static void capture(void)
{
    if (g_ctx.nodes != 76800 || !g_ctx.lim.soft_ticks) return;
    fprintf(stderr,"%d %d %d %d %d %d %d %d %d %d %d %d",
            snap.best,snap.score,snap.depth,snap.stable,snap.winner,snap.effort,
            snap.previous,g_ctx.last_move_score,g_ctx.root_best_ok,g_ctx.root_score_ok,
            snap.research,snap.low);
}
""")
    mark = "static S_NOINLINE void check_time_slow(void)\n{"
    code = edit(code,mark,mark+"\n    capture();")
    mark = "        g_ctx.root_depth = d;"
    code = edit(code,mark,mark+"\n        snap.research = snap.low = 0;")
    for condition in ("R > 0 && sc > alpha","sc > alpha && sc < beta"):
        mark = f"                        if ({condition} && !g_ctx.stopped) {{"
        code = edit(code,mark,mark+"\n                            if (!ply) snap.research = 1;")
    mark = "                if (sc <= alpha) {\n                    failed_low = 1;"
    code = edit(code,mark,mark+"\n                    snap.low = 1;")
    mark = "            prev_best = g_ctx.root_best;"
    code = edit(code,mark,"""            snap.best = g_ctx.root_best;
            snap.score = sc;
            snap.depth = d;
            snap.stable = stable_iters;
            snap.winner = g_ctx.root_best_nodes;
            snap.effort = g_ctx.nodes - iter_nodes_start;
            snap.previous = prev_score;
"""+mark)
    f.write_text(code)
    main = edit(main,anchor,"        memset(&snap,0,sizeof snap);\n"+anchor+
                '\n        if (lim.soft_ticks) fprintf(stderr,"\\n");')
    return stock,build("observer",eng,main)


def run(exe,roots,cap):
    lines = []
    for r in roots:
        lines.append("!"+START)
        for i,m in enumerate(r["moves"]):
            if r["warm"] and i==len(r["moves"])-2:
                lines.append("? 10240 0")
            lines.append("+"+m)
        lines.append("?")
    p = subprocess.run([exe,str(cap)],input="\n".join(lines)+"\n",capture_output=True,text=True,check=True)
    return p.stdout.splitlines(),p.stderr.splitlines()


def uci(m):
    s,t = m&119,(m>>8)&119
    def square(x):
        return chess.square_name(x%16+8*(x//16))
    return square(s)+square(t)+("nbrq"[((m>>3)&1)|((m>>10)&2)] if m&128 else "")


def facts(snap,early,last):
    best,score,depth,stable,winner,effort,previous,prior,ok,value,research,low = snap
    iterations = [[int(v,16 if i==3 else 10) for i,v in enumerate(item.split(":"))]
                  for item in early.split()[:-4]]
    d,cp,n,m = iterations[-1]
    assert (best,score,depth)==(m,cp,d) and prior==last and n<STOP
    assert previous==iterations[-2][1] and effort==n-iterations[-2][2] and 0<winner<=effort
    assert 0<=stable<d and research in (0,1) and low in (0,1)
    if ok and ok!=best and value>=score:
        move,submitted = ok,value
    else:
        move,submitted = best,score
    assert early.split()[-4:]==[uci(move),str(submitted),str(depth),str(STOP)]
    return [stable>=2,stable>=4,5*winner>=2*effort,score+8>=previous,score+8>=last,
            ok==best,ok==best and value+8>=score,bool(ok and ok!=best),bool(research),bool(low)]


def validate(roots,records):
    count = 0
    rows = []
    for i,(r,a) in enumerate(zip(roots,records,strict=True)):
        b = chess.Board()
        prior = -31000
        assert r["warm"]==bool(i%2)
        for ply,m in enumerate(r["moves"],1):
            if r["warm"] and ply==len(r["moves"])-1:
                move,score,_,n = a["warm"].split()[-4:]
                assert chess.Move.from_uci(move) in b.legal_moves and 0<int(n)<=10240
                count += 3*int(n)
                if int(n)!=1 and abs(int(score))<28872:
                    prior = int(score)
            b.push_uci(m)
            if ply in (6,8,10):
                assert key(b)==r[{6:"cluster",8:"family",10:"opening"}[ply]]
        assert not b.is_game_over(claim_draw=True) and b.fen()==r["fen"] and b.legal_moves.count()>=2
        orig,early = a["stock"].split(),a["early"].split()
        for answer in (orig,early):
            assert chess.Move.from_uci(answer[-4]) in b.legal_moves
        full,capped = int(orig[-1]),int(early[-1])
        assert 0<capped<=full<=2*SOFT
        count += 2*full+capped
        bits = None
        if full>=STOP:
            assert early[:-4]==orig[:len(early)-4]
            bits = facts(a["snapshot"],a["early"],prior)
        else:
            assert not a["snapshot"] and early==orig
        rows.append(dict(bits=bits,work=full,saved=full-capped,change=early[-4]!=orig[-4]))
    return rows,count


def collect(which):
    assert which in ("design","transfer")
    path = DATA/(which+".json")
    assert not path.exists()
    if which=="transfer":
        from cash import audit
        audit()
    roots = panel(which)
    verify(SOURCE.name,"SprintAD")
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        base,obs = compile_probes(Path(tmp))
        with ThreadPoolExecutor(3) as pool:
            tasks = [pool.submit(run,exe,roots,n) for exe,n in ((base,0),(base,STOP),(obs,0))]
            (stock,a),(early,b),(observed,snapshots) = [t.result() for t in tasks]
        assert not a and not b and observed==stock and len(snapshots)==SIZE
        pins = {p.name:digest(p) for p in (base,obs)}
    full,cap = iter(stock),iter(early)
    raw = []
    for r,s in zip(roots,snapshots,strict=True):
        warm = next(full) if r["warm"] else None
        assert not r["warm"] or warm==next(cap)
        raw.append(dict(warm=warm,stock=next(full),early=next(cap),snapshot=list(map(int,s.split()))))
    assert next(full,None) is next(cap,None) is None
    record = dict(fields=FIELDS,rows=raw,binaries=pins,panel=digest(DATA/"panel.json"),
                  probe=digest(HOME/"trials/probe.c"),seconds=round(time.monotonic()-t0,3))
    if which=="transfer":
        record["seal"] = digest(DATA/"seal.json")
        assert pins==load(DATA/"design.json")["binaries"]
    save(path,record)
    rows,n = validate(roots,raw)
    print(which,len(rows),n,"counts",sum(v["bits"] is not None for v in rows),"polls",record["seconds"],"s")


def read(which):
    record = load(DATA/f"{which}.json")
    assert record["panel"]==digest(DATA/"panel.json") and record["fields"]==FIELDS
    assert record["probe"]==digest(HOME/"trials/probe.c")
    if which=="transfer":
        assert record["seal"]==digest(DATA/"seal.json")
        assert record["binaries"]==load(DATA/"design.json")["binaries"]
    return validate(panel(which),record["rows"])


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    if len(sys.argv)==3 and sys.argv[1]=="sample":
        sample(Path(sys.argv[2]))
    elif sys.argv[1:] in (["design"],["transfer"]):
        collect(sys.argv[1])
    else:
        raise SystemExit("expected sample TWIC1612_ZIP, design or transfer")
