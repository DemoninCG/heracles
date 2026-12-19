#!/usr/bin/env python3
"""D33. Observe reduced scouts and their actual retries on unchanged searches."""
import gzip
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import chess
import numpy as np
import cash_data as prior
from cash_data import HERE, HOME, OUT, PILOT, SOURCE, digest, edit, load, save, uci, verify

LOCK = PILOT/"scouts.md"
DATA = PILOT/"scouts"
HALVES = ("design","transfer")
COLS = ("parent start mid end ply depth reduction legal quiets history improving static "
        "alpha best piece move bits scout final first_stop stop").split()
TESTS = "ABCDEFGHIJKLMN"


def instrument(tmp):
    eng = tmp/"engine"
    shutil.copytree(SOURCE/"heracles/engine",eng)
    shutil.copyfile(HERE/"scouts.h",eng/"scouts.h")
    path = eng/"search.c"
    code = path.read_text()
    mark = "static Score alphabeta("
    code = edit(code,mark,'#include "scouts.h"\n\n'+mark)
    mark = "    int stage = STG_TT;"
    code = edit(code,mark,mark+"\n    Siblings sib = {.entry=g_ctx.nodes+1};")
    mark = "                        sc = (Score)(-alphabeta(b, depth - 1 - R, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, 1, child_chk));"
    code = edit(code,mark,"""                        Offer offer = {0};
                        if (g_ctx.lim.soft_ticks && ply && !pv_node && !in_chk && !mate_threat &&
                            alpha > -SCORE_MATE_IN_MAX && beta < SCORE_MATE_IN_MAX &&
                            best_score > -SCORE_MATE_IN_MAX && depth >= 3 && depth <= 7 &&
                            R > 0 && have_hist && idx > q_spec_end && !child_chk &&
                            MV_FLAGS(m)==MF_QUIET && !is_special_quiet &&
                            g_ctx.eval_stack[ply]!=SCORE_NONE && !SEARCH_DRAW(b,ply+1) &&
                            !is_insufficient_material(b)) {
                            assert(legal>=3 && stage==STG_QUIET && beta==alpha+1);
                            assert(m!=k0 && m!=k1 && m!=cm && m!=tt_move && !is_tact);
                            begin_offer(&offer,&sib,b,m,ply,depth,R,legal,n_quiets,m_hist,
                                        improving,static_eval,alpha,best_score,PC_TYPE(moved_pc));
                        }
"""+mark+"""
                        if (offer.before) {
                            offer.middle = g_ctx.nodes;
                            offer.scout = sc;
                            offer.stopped = g_ctx.stopped;
                        }""")
    mark = "                        if (sc > alpha && sc < beta && !g_ctx.stopped) {"
    code = edit(code,mark,"""                        if (offer.before)
                            finish_offer(&offer,&sib,m,ply,depth,R,legal,n_quiets,m_hist,
                                         improving,static_eval,alpha,best_score,PC_TYPE(moved_pc),sc);
"""+mark)
    path.write_text(code)
    main = (HOME/"trials/probe.c").read_text()
    mark = "static void info("
    main = edit(main,mark,"static uint32_t synthetic(void) { return g_ctx.nodes; }\n"+mark)
    mark = "        search_go(&b, &lim, &res);"
    main = edit(main,mark,"""        lim.ticks_fn = synthetic;
        lim.soft_ticks = line[1]==' ' ? 0 : 102400;
        lim.hard_ticks = 2*lim.soft_ticks;
        offers = 0;
"""+mark+"""
        fprintf(stderr,"R %u %u\\n",offers,res.nodes);""")
    probe = tmp/"probe.c"
    probe.write_text(main)
    flags = load(SOURCE/"manifest.json")["flags"]
    assert flags==["-DTT_PROOF=2","-DFAST_PROOF"]
    exe = tmp/"observe"
    subprocess.run(["gcc","-std=c99","-Wall","-Wextra","-O3",*flags,"-I",eng,probe,"-o",exe],
                   check=True)
    return exe,dict(search=digest(path),probe=digest(probe))


def inputs(half):
    paths = (LOCK,HERE/"scouts.h",Path(__file__),HERE/"cash_data.py",HOME/"trials/probe.c",
             prior.DATA/"panel.json",prior.DATA/(half+".json"),PILOT/"joint/result.json")
    pins = {str(p.relative_to(HOME)):digest(p) for p in paths}
    if half=="transfer":
        pins["seal"] = digest(DATA/"seal.json")
    return pins


def run(half):
    if half=="design":
        DATA.mkdir(exist_ok=False)
    else:
        from scout_score import audit
        audit()
    pins = inputs(half)
    verify(SOURCE.name,"SprintAD")
    log = DATA/(half+".gz")
    assert not log.exists()
    roots = prior.panel(half)[128:]
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        exe,sources = instrument(Path(tmp))
        lines,events = prior.run(exe,roots,prior.STOP)
        elapsed = time.monotonic()-start
        with log.open("xb") as f:
            f.write(gzip.compress(("\n".join(events)+"\n").encode(),compresslevel=5,mtime=0))
        record = dict(inputs=pins,exe=digest(exe),sources=sources,columns=COLS,lines=lines,
                      seconds=round(elapsed,3),events=digest(log))
        save(DATA/(half+".json"),record)


def parse(log):
    rows,checks = [],[]
    with gzip.open(log,"rt") as f:
        for line in f:
            if line.startswith("V "):
                checks.append(line.split()[1:])
            elif line.startswith("R "):
                _,size,nodes = line.split()
                assert len(rows)==int(size)
                arr = np.fromstring("".join(rows),sep=" ",dtype=np.int32).reshape(len(rows),len(COLS))
                arr = arr[arr[:,1].argsort()]
                yield int(nodes),dict(zip(COLS,arr.T,strict=True)),checks
                rows,checks = [],[]
            else:
                rows.append(line)
    assert not rows and not checks


def witness(board,x,i,sample):
    start,side,clock,pieces,*path = sample
    assert x["start"][i]==int(start) and len(path)==x["ply"][i]+1
    assert int(path[-1])==x["move"][i]
    b = board.copy(stack=False)
    for m in map(int,path[:-1]):
        if m:
            b.push_uci(uci(m))
        else:
            assert not b.is_check()
            b.push(chess.Move.null())
            b.halfmove_clock -= 1
    assert not b.is_check()
    m = b.parse_uci(uci(int(path[-1])))
    assert b.piece_type_at(m.from_square)==x["piece"][i]
    assert not (b.is_capture(m) or b.is_castling(m) or m.promotion or b.gives_check(m))
    if x["piece"][i]==chess.PAWN:
        assert chess.square_rank(m.to_square) not in (1,6) and abs(m.to_square-m.from_square)==8
    b.push(m)
    assert b.turn==(int(side)==0) and b.halfmove_clock==int(clock)<100
    expected = ["0"]*64
    for j,p in b.piece_map().items():
        expected[j] = format(p.piece_type+8*(not p.color),"x")
    assert "".join(expected)==pieces


def validate(x,n):
    a,b,c,d = (x[k] for k in ("parent","start","mid","end"))
    assert np.all((0<a)&(a<=b)&(b<c)&(c<=d)&(d<=n)) and np.all(np.diff(b)>0)
    stop,first = x["stop"],x["first_stop"]
    assert np.all((stop==0)|(stop==1)) and np.all((first==0)|(first==1))
    assert np.all((stop==0)|(d==n)) and np.all(first<=stop)
    assert np.array_equal(d>c,(x["scout"]>x["alpha"])&(first==0))
    assert np.all((d>c)|((x["scout"]==x["final"])&(first==stop)))
    assert np.all((x["alpha"]>-28872)&(x["alpha"]+1<28872)&(x["best"]>-28872)&
                  (x["best"]<=x["alpha"])&(x["static"]!=-31000))
    assert np.all((x["move"]&0x8888)==0) and np.all((1<=x["piece"])&(x["piece"]<=6))
    assert np.all((x["ply"]>=1)&(x["ply"]<63))
    depth,r,legal,q,h,im = (x[k] for k in ("depth","reduction","legal","quiets","history","improving"))
    assert np.all((3<=depth)&(depth<=7)&(legal>=3)&(q>=0)&(q<legal)&(q<=64))
    assert np.all((abs(h)<=8000)&((im==0)|(im==1))&(r>0))
    table = np.array([0]+[round(256*math.log(z)) for z in range(1,64)])
    # Six entries of the deployed LN256 table are one above nearest.
    table[[50,53,56,58,60,61]] += 1
    raw = (192+table[depth]*table[np.minimum(63,legal)]//576)//256
    base = np.clip(raw,1,depth-2)
    assert np.array_equal(r,np.clip(base+(1-im)-h//2048,0,depth-2))

    # Rebuild evidence by grouping chronological calls by parent, independent
    # of the three local variables carried by search.c.
    order = a.argsort(kind="stable")
    prev = np.roll(order,1)
    same = a[order]==a[prev]
    if len(same):
        same[0] = False
    j,k = order[same],prev[same]
    assert np.all((d[k]<=b[j])&(legal[k]<legal[j])&(stop[k]==0)&(x["final"][k]<=x["alpha"][k]))
    assert np.all((x["alpha"][k]==x["alpha"][j])&(depth[k]==depth[j])&(x["best"][j]>=x["final"][k]))
    far,cheap,retried = np.zeros((3,len(a)),bool)
    far[j] = x["scout"][k]<=x["alpha"][k]-32
    cheap[j] = c[k]-b[k]<=2
    retry_at = np.full(n+1,n+1,dtype=np.int32)
    np.minimum.at(retry_at,a[d>c],b[d>c])
    retried[:] = retry_at[a]<b
    flags = [depth<=4,depth-1-r==1,r>=3,legal>=6,q>=3,h<=0,h<0,im==0,
             x["static"]<=x["alpha"]-64,x["piece"]!=1,x["best"]<=x["alpha"]-32,far,cheap,retried]
    assert np.array_equal(x["bits"],sum(v.astype(np.int32)<<i for i,v in enumerate(flags)))
    # Posted times are half-open (start, end]; the next sibling may start
    # at exactly end. A nested action must end in the same scout or retry.
    for lo,hi in ((b,c),(c,d)):
        ii = np.searchsorted(b,lo,"right")
        jj = np.searchsorted(b,hi,"left")
        for p,q0,end in zip(ii[ii<jj],jj[ii<jj],hi[ii<jj],strict=True):
            assert d[p:q0].max()<=end


def read(half):
    rec = load(DATA/(half+".json"))
    assert rec["inputs"]==inputs(half) and rec["columns"]==COLS
    if half=="transfer":
        assert rec["sources"]==load(DATA/"design.json")["sources"]
    log = DATA/(half+".gz")
    assert rec["events"]==digest(log)
    controls = load(prior.DATA/(half+".json"))["rows"][128:]
    assert rec["lines"]==[s for r in controls for s in (r["warm"],r["early"]) if s]
    stream = parse(log)
    rows = []
    for root,control in zip(prior.panel(half)[128:],controls,strict=True):
        warm = 0
        if root["warm"]:
            warm,blank,empty = next(stream)
            assert warm==int(control["warm"].split()[-1]) and not len(blank["bits"]) and not empty
        n,x,samples = next(stream)
        assert n==int(control["early"].split()[-1])<=prior.STOP
        validate(x,n)
        board = chess.Board()
        for move in root["moves"]:
            board.push_uci(move)
        assert board.fen()==root["fen"]
        for i,w in zip(range(0,len(x["bits"]),997),samples,strict=True):
            witness(board,x,i,w)
        rows.append(dict(x=x,work=n,warm=warm,ply=board.ply(),samples=len(samples)))
    assert next(stream,None) is None and len(rows)==128
    assert sum(r["work"]+r["warm"] for r in rows)<=10500000
    return rows


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["design"],["transfer"]):
        raise SystemExit("use scout_data.py [design | transfer] with assertions")
    if len(sys.argv)==2:
        run(sys.argv[1])
    for half in sys.argv[1:] or HALVES:
        rows = read(half)
        print(half,len(rows),"roots",sum(len(r["x"]["bits"]) for r in rows),"offers",
              sum(r["work"]+r["warm"] for r in rows),"counts")
