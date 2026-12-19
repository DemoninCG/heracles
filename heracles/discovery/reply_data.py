#!/usr/bin/env python3
"""D27. Private search forks and an independent check of the live move sources."""
import gzip
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import chess
import cash_data as prior
from cash_data import HERE, HOME, OUT, PILOT, SOURCE, digest, edit, load, save, uci, verify

LOCK = PILOT/"replies.md"
DATA = PILOT/"replies"
LANES = "FEDXK"
HALVES = ("design","transfer")
N = 128


def instrument(tmp):
    eng = tmp/"engine"
    shutil.copytree(SOURCE/"heracles/engine",eng)
    shutil.copyfile(HERE/"replies.h",eng/"replies.h")
    path = eng/"search.c"
    code = path.read_text()
    mark = "static Score qsearch("
    code = edit(code,mark,'#include "replies.h"\n\n'+mark)
    mark = "tt_store(b, best_move, best, 0, TT_LOWER, ply);"
    before,between,after = code.split(mark)
    # T = fast q TT move actually searched, Q = generated q, A = ordinary AB.
    code = (before+mark+"\n                                publish(ply,best_move,'T');"
            +between+mark+"\n                    publish(ply,best_move,'Q');"+after)
    args = "Board *b, int depth, Score alpha, Score beta, int ply, int allow_null, int in_chk"
    sig = f"static Score alphabeta({args})"
    inner = f"static Score observed(Reply *record, {args})"
    code = edit(code,sig+"\n{",inner+";\n"+sig+"""
{
    Reply r = {0};
    publish(ply,MV_NONE,0);
    Score sc = observed(&r,b,depth,alpha,beta,ply,allow_null,in_chk);
    if (r.id) fprintf(stderr,"Z %u %u %d %d\\n",r.id,g_ctx.nodes,sc,g_ctx.stopped);
    return sc;
}
"""+inner+"\n{")
    # The razor calls q at the same ply, but that q cutoff cannot be
    # evidence for the AB result if it goes on to try real moves.
    mark = "            Score qsc = qsearch(b, alpha, beta, ply, 0);"
    code = edit(code,mark,mark+"\n            publish(ply,MV_NONE,0);")
    mark = "    g_ctx.child_best[ply] = best_move;"
    code = edit(code,mark,mark+"\n    if (best_score>=beta) publish(ply,best_move,'A');")
    mark = "                if (sc > best_score) {"
    code = edit(code,mark,"""                if (!forking && sc<=alpha) remember_capture(record,b,m,ply);
"""+mark)
    # These exclusions apply only at the opponent's first node in a
    # persistence check. Its children retain the normal selective search.
    for mark in ("if (!pv_node && !in_chk) {","if (depth >= 4 && tt_move == MV_NONE) {",
                 "if (!skip_quiets && !pv_node && !in_chk && !mate_threat && legal > 0 &&",
                 "if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {",
                 "if (depth >= 3 && legal >= 3 && !is_tact && !in_chk && !is_special_quiet) {"):
        code = edit(code,mark,mark.replace("if (","if (ply!=verify_at && "))
    mark = "if (stage == STG_QUIET && idx > q_spec_end) skip_quiets = 1;"
    assert code.count(mark)==2
    code = code.replace(mark,"""if (stage == STG_QUIET && idx > q_spec_end) {
                                assert(moves[idx-1]==m);
                                offer(record,b,depth,ply,alpha,beta,moves+idx-1,cnt-idx+1,
                                      tt_move,k0,k1,cm,threat_sq,n_quiets>=lmp_lim);
                                skip_quiets = 1;
                            }""")
    path.write_text(code)
    main = (HOME/"trials/probe.c").read_text()
    mark = "static void info("
    main = edit(main,mark,"static uint32_t synthetic(void) { return g_ctx.nodes; }\n"+mark)
    mark = "        search_go(&b, &lim, &res);"
    main = edit(main,mark,"""        lim.ticks_fn = synthetic;
        lim.soft_ticks = line[1]==' ' ? 0 : 102400;
        lim.hard_ticks = 2*lim.soft_ticks;
"""+mark+"\n        account(&res);")
    (tmp/"fork.c").write_text(main)
    flags = load(SOURCE/"manifest.json")["flags"]
    exe = tmp/"fork"
    subprocess.run(["gcc","-std=c99","-O3","-Wall","-Wextra",*flags,"-I",eng,tmp/"fork.c","-o",exe],
                   check=True)
    return exe,dict(search=digest(path),main=digest(tmp/"fork.c"))


def inputs(half):
    pins = {f.name:digest(f) for f in (LOCK,HERE/"replies.h",Path(__file__),HERE/"cash_data.py",
                                      HOME/"trials/probe.c",prior.DATA/"panel.json",
                                      prior.DATA/"result.json",prior.DATA/(half+".json"))}
    if half=="transfer":
        pins["seal"] = digest(DATA/"seal.json")
    return pins


def run(half):
    if half=="design":
        DATA.mkdir(exist_ok=False)
    else:
        from reply_score import audit
        audit()
    pins = inputs(half)
    roots = prior.panel(half)[:N]
    verify(SOURCE.name,"SprintAD")
    log = DATA/(half+".gz")
    assert not log.exists()
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(dir=OUT) as work:
        exe,sources = instrument(Path(work))
        cmd = []
        for row in roots:
            cmd.append("!"+prior.START)
            for i,m in enumerate(row["moves"]):
                if row["warm"] and i==len(row["moves"])-2:
                    cmd.append("? 10240 0")
                cmd.append("+"+m)
            cmd.append("?")
        p = subprocess.run([exe,str(prior.STOP)],input=("\n".join(cmd)+"\n").encode(),capture_output=True)
        t1 = time.monotonic()
        with log.open("xb") as f:
            f.write(gzip.compress(p.stderr,compresslevel=5,mtime=0))
        record = dict(inputs=pins,sources=sources,exe=digest(exe),events=digest(log),
                      lines=p.stdout.decode().splitlines(),status=p.returncode,seconds=round(t1-t0,3))
        save(DATA/(half+".json"),record)
        if p.returncode:
            print(p.stderr[-700:])
            p.check_returncode()


def move(m):
    return chess.Move.from_uci(uci(m)) if m else chess.Move.null()


def shape(piece,color,dest,target):
    dx = abs(chess.square_file(target)-chess.square_file(dest))
    dy = chess.square_rank(target)-chess.square_rank(dest)
    if piece==chess.PAWN:
        return dx==1 and dy==(1 if color else -1)
    dy = abs(dy)
    if piece==chess.KNIGHT:
        return dx*dy==2
    if piece==chess.KING:
        return max(dx,dy)==1
    if piece not in (chess.BISHOP,chess.ROOK,chess.QUEEN):
        raise ValueError(piece)
    return dest!=target and ((piece!=chess.ROOK and dx==dy) or (piece!=chess.BISHOP and dx*dy==0))


def check_event(b,e):
    # Walk the actual path from the PGN root, not the searcher's FEN.
    b = b.copy(stack=False)
    for m in e["path"]:
        if m:
            b.push_uci(uci(m))
        else:
            assert not b.is_check()
            b.push(chess.Move.null())
            b.halfmove_clock -= 1
    assert b.turn==e["white"] and not b.is_check() and b.halfmove_clock==e["clock"]
    rights = [b.has_kingside_castling_rights,b.has_queenside_castling_rights]
    assert sum(int(f(c))<<(2*i+j) for i,c in enumerate([True,False])
               for j,f in enumerate(rights))==e["castle"]
    board = ["0"]*64
    for i,p in b.piece_map().items():
        board[i] = format(p.piece_type+8*(not p.color),"x")
    assert "".join(board)==e["pieces"]
    reply = move(e["answer"])
    b.push_uci(uci(e["sibling"]))
    assert e["answer"]&0x8888==0x8000 and e["source"] in ("T","Q","A")
    if e["source"]!="A":
        assert e["depth"]==1
    if e["source"]=="T":
        assert not b.is_check()
    assert reply in b.legal_moves and b.is_capture(reply) and not b.is_en_passant(reply)
    assert not reply.promotion
    b.pop()
    victim = reply.to_square
    assert b.color_at(victim)==b.turn and b.piece_type_at(victim) in range(2,6)
    options = {k:[] for k in LANES}
    suffix = e["suffix"]
    assert len(suffix)==len({m for m,h in suffix})
    for i,(m,h) in enumerate(suffix):
        v = move(m)
        assert -8000<=h<=8000 and b.is_pseudo_legal(v)
        src,t = v.from_square,v.to_square
        pc = b.piece_type_at(src)
        if m in e["skip"] or v.promotion or b.is_capture(v) or (
                pc==chess.PAWN and chess.square_rank(t) in (1,6)):
            continue
        flags = [i==0,src==victim,src!=victim and shape(pc,b.turn,t,victim),
                 shape(pc,b.turn,t,reply.from_square),shape(pc,b.turn,t,b.king(not b.turn))]
        for k,test in zip(LANES,flags,strict=True):
            if test:
                options[k].append((m,h))
    proposals = [max(opts,key=lambda row:row[1])[0] if opts else 0 for opts in options.values()]
    assert proposals==e["lanes"] and proposals[0]==suffix[0][0]
    assert list(e["trials"])==list(dict.fromkeys(x for x in proposals if x))
    for m,t in e["trials"].items():
        v = move(m)
        expected = 1+int(b.gives_check(v)) if t["see"] and b.is_legal(v) else 0
        assert t["mk"]==expected


def parse(lines):
    events = []
    for raw in lines:
        tag,*args = raw.split()
        if tag=="A":
            idx,start,depth,ply,beta,lmp,m,answer,*rest = map(int,args[:15])
            tt,k0,k1,cm,side,clock,castle = rest
            assert idx==len(events)+1 and depth in (1,2) and lmp in (0,1)
            path = list(map(int,args[17:]))
            assert len(path)==ply and 1<=ply<=59 and -28872<beta-1<beta<28872
            e = dict(start=start,depth=depth,beta=beta,lmp=lmp,sibling=m,answer=answer,
                     skip=(tt,k0,k1,cm),white=not side,clock=clock,castle=castle,
                     source=args[15],pieces=args[16],path=path,trials={})
            events.append(e)
        elif tag=="S":
            it = map(int,args)
            e["suffix"] = list(zip(it,it,strict=True))
        elif tag=="L":
            e["lanes"] = list(map(int,args))
        elif tag=="T":
            m,see,mk,*rest = map(int,args)
            assert m not in e["trials"] and see in (0,1) and mk in (0,1,2)
            it = iter(rest)
            trials = list(zip(it,it,it,strict=True))
            assert bool(trials)==bool(mk)
            if trials:
                assert len(trials)==(3 if not trials[0][2] and trials[0][0]>=e["beta"] else 1)
                assert all(0<n<=8192 and stop==int(n==8192) for _,n,stop in trials)
            e["trials"][m] = dict(see=see,mk=mk,calls=trials)
        elif tag=="Z":
            idx,end,score,stopped = map(int,args)
            root = events[idx-1]
            assert "end" not in root and end>=root["start"] and stopped in (0,1)
            root.update(end=end,score=score,stopped=stopped)
        elif tag=="R":
            size,discards,captures,witnesses,count = map(int,args)
            assert size==len(events)<=discards and witnesses<=captures
            yield events,dict(discards=discards,captures=captures,witnesses=witnesses,count=count)
            events = []
        else:
            raise ValueError(raw)
    assert not events


def read(half,validate=True):
    assert half in HALVES
    record = load(DATA/(half+".json"))
    assert record["inputs"]==inputs(half) and record["status"]==0
    if half=="transfer":
        assert record["sources"]==load(DATA/"design.json")["sources"]
    log = DATA/(half+".gz")
    assert digest(log)==record["events"]
    roots = prior.panel(half)[:N]
    expected = load(prior.DATA/(half+".json"))["rows"][:N]
    assert record["lines"]==[line for r in expected for line in (r["warm"],r["early"]) if line]
    result,total = [],0
    with gzip.open(log,"rt") as file:
        it = parse(file)
        for r,a in zip(roots,expected,strict=True):
            warm = 0
            if r["warm"]:
                blank,stats = next(it)
                warm = int(a["warm"].split()[-1])
                total += warm
                assert not blank and stats["count"]==total
            events,stats = next(it)
            board = chess.Board()
            for m in r["moves"]:
                board.push_uci(m)
            assert board.fen()==r["fen"]
            work = int(a["early"].split()[-1])
            costs = [0,0,0]
            for e in events:
                assert e["end"]<=work and (not e["stopped"] or e["end"]==work)
                if validate:
                    check_event(board,e)
                for t in e["trials"].values():
                    for idx,(_,n,_) in enumerate(t["calls"]):
                        costs[idx]+=n
            total += work+sum(costs)
            assert total==stats["count"]<=100000000
            result.append(dict(warm=warm,work=work,costs=costs,stats=stats,events=events))
        assert next(it,None) is None
    return result


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["design"],["transfer"]):
        raise SystemExit("use reply_data.py [design | transfer] with assertions")
    if len(sys.argv)==2:
        run(sys.argv[1])
    for half in sys.argv[1:] or HALVES:
        t = time.monotonic()
        rows = read(half)
        print(half,len(rows),"roots",sum(len(r["events"]) for r in rows),"offers",
              rows[-1]["stats"]["count"],"charged",round(time.monotonic()-t,3),"s audit")
