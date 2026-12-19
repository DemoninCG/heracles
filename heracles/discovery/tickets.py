#!/usr/bin/env python3
"""D13 mining fork. The only input to selection is the completed root prefix."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time

from census import HERE, HOME, OUT, ROOT, digest, edit, verify
from measure import START
from round import save
from score import load

PILOT = HERE/"pilot"
ARMS = ("stock", "ticket", "random", "second")


def compile_probes(src, dst):
    flags = load(src/"manifest.json")["flags"]
    assert flags == ["-DTT_PROOF=2", "-DFAST_PROOF"]
    eng = dst/"engine"
    shutil.copytree(src/"heracles/engine", eng)
    probe = HOME/"trials/probe.c"
    gcc = ["gcc", "-Wall", "-Wextra", "-O3", "-std=c99", *flags, "-I"]
    subprocess.run([*gcc, src/"heracles/engine", probe, "-o", dst/"baseline"], check=True)
    code = (eng/"search.c").read_text()
    # Mode 1 changes a single R. Mode 2 inserts after the first legal move
    # and skips the original occurrence without consuming the next stage.
    code = """static int arm, target_depth, requested, active, pass_no, spent;
""" + code
    code = edit(code, "    int stage = STG_TT;", """    int stage = STG_TT;
    int inserted = 0;
    HMove first_legal = MV_NONE;""")
    code = edit(code, "        /* Pick next move from current stage */", """
        int was_inserted = 0;
        if (!ply && arm==2 && g_ctx.root_depth==target_depth && pass_no==1 &&
            legal==1 && !spent && requested!=first_legal) {
            m=requested;
            was_inserted=inserted=spent=1;
            fprintf(stderr,"F %d %d %u 0\\n",target_depth,m,g_ctx.nodes);
        }""")
    code = edit(code, "        if (m == MV_NONE) break;", """        if (m == MV_NONE) break;
        if (inserted && !was_inserted && m==requested) continue;""")
    code = edit(code, "                g_ctx.move_stack[ply] = m;", """                g_ctx.move_stack[ply] = m;
                int reduced_only = 0;
                if (!ply && legal==1) first_legal=m;""")
    mark = "                        sc = (Score)(-alphabeta(b, depth - 1 - R,"
    code = edit(code, mark, """                        if (!ply && arm==1 && R>0 && !spent &&
                            g_ctx.root_depth==target_depth && m==requested) {
                            fprintf(stderr,"F %d %d %u %d\\n",target_depth,m,g_ctx.nodes,R);
                            R=0;
                            spent=1;
                        }
""" + mark)
    mark = "                        if (R > 0 && sc > alpha && !g_ctx.stopped) {"
    code = edit(code, mark, """                        if (!ply && !child_chk && !is_tact && R>0 && sc<=alpha)
                            reduced_only=R;
""" + mark)
    mark = "                PROOF(tt_proof_edge(b, ply, sc >= beta);)"
    code = edit(code, mark, """                if (!ply && active)
                    fprintf(stderr,"A %d %d %d %d %d %u %u %d\\n",g_ctx.root_depth,m,
                        reduced_only,alpha,sc,nodes_before,g_ctx.nodes,g_ctx.stopped);
""" + mark)
    mark = "    n_legal = movegen_legal(b, legal_moves);"
    code = edit(code, mark, mark + """
    if (active) {
        fprintf(stderr,"L");
        for (int i=0; i<n_legal; ++i) fprintf(stderr," %d",legal_moves[i]);
        fprintf(stderr,"\\n");
    }""")
    mark = "        g_ctx.root_depth = d;"
    code = edit(code, mark, mark + "\n        pass_no=0;")
    mark = "                sc = alphabeta(b, d, alpha, beta, 0, 1, root_chk);"
    code = edit(code, mark, "                ++pass_no;\n" + mark + """
                if (active) fprintf(stderr,"P %d %d %d %d %d\\n",d,alpha,beta,sc,g_ctx.stopped);""")
    mark = "            prev_best = g_ctx.root_best;"
    code = edit(code, mark, """            if (active)
                fprintf(stderr,"D %d %d %d %d %u\\n",d,g_ctx.root_best,sc,failed_low,g_ctx.nodes);
""" + mark)
    (eng/"search.c").write_text(code)
    mark = "        search_go(&b, &lim, &res);"
    (dst/"fork.c").write_text(edit(probe.read_text(), mark, """        spent=arm=0;
        active=lim.max_nodes==102400;
        if (active && sscanf(line,"? 102400 0 %d %d %d",&arm,&target_depth,&requested)!=3)
            return 7;
""" + mark + """
        if (active) fprintf(stderr,"E\\n");"""))
    subprocess.run([*gcc, eng, dst/"fork.c", "-o", dst/"fork"], check=True)


def stream(rows, plans, arm):
    for i, row in enumerate(rows):
        yield "!"+START
        for j, m in enumerate(row["moves"]):
            if row["warm"] and j==len(row["moves"])-2:
                yield "? 10240 0"
            yield "+"+m
        p = plans[i] if plans else None
        mode, depth, move = 0, 0, 0
        if p and arm!="stock":
            mode = 2 if arm=="second" else 1
            depth = p["depth"]+1
            move = p["other" if arm=="random" else "move"]
        yield f"? 102400 0 {mode} {depth} {move}"


def run(dst, rows, plans, arm):
    inputs = "\n".join(stream(rows, plans, arm))+"\n"
    with (dst/(arm+".log")).open("w") as f:
        out = subprocess.check_output([dst/("baseline" if arm=="baseline" else "fork"), "102400"],
                                      input=inputs, text=True, stderr=f)
    (dst/(arm+".host")).write_text(out)
    lines = iter(out.splitlines())
    traces = [(next(lines) if r["warm"] else None, next(lines)) for r in rows]
    assert next(lines, None) is None
    return traces


def events(path):
    block = []
    with path.open() as f:
        for line in f:
            if line=="E\n":
                yield block
                block = []
            else:
                assert line[0] in "LAPDF"
                block.append((line[0], *map(int, line.split()[1:])))
    assert not block


def nominate(block, i):
    kind, *legal = block[0]
    assert kind=="L" and len(set(legal))==len(legal)>=2
    pending, streak = defaultdict(list), {}
    previous = None
    failed = False
    for offset, (kind, d, *values) in enumerate(block[1:], 1):
        if kind=="A":
            m, reduction, alpha, score, start, end, stopped = values
            assert m in legal and start<=end and (not reduction or score<=alpha)
            pending[m].append((reduction, alpha, score, stopped))
        elif kind=="P":
            alpha, beta, score, stopped = values
            if stopped:
                return None
            failed |= score<=alpha
        else:
            assert kind=="D"
            winner, score, low, nodes = values
            assert low==failed and all(not a[-1] for v in pending.values() for a in v)
            if abs(score)>=28872:
                return None
            streak = {m: streak.get(m, [])+[pending[m][-1][0]] for m in legal
                      if m in pending and all(r and abs(s)<28872 for r,_,s,_ in pending[m])}
            pool = [m for m, run in streak.items() if len(run)>=2]
            if d>=6 and pool:
                best = max(pool, key=lambda m: (len(streak[m]), sum(streak[m])))
                other = random.Random(321230+i).choice([m for m in pool if m!=best] or [best])
                r, alpha, result, _ = pending[best][-1]
                z = int(winner!=previous) + 2*low + 4*(r>=2) + 8*(result>=alpha-24)
                return dict(depth=d, move=best, other=other, pool=len(pool), run=streak[best],
                            z=z, alpha=alpha, returned=result, nodes=nodes, prefix=offset+1)
            previous, pending, failed = winner, defaultdict(list), False


def compare(stock, actual, plan, arm, traces):
    before, after = traces
    assert before[0]==after[0]
    fires = [i for i, e in enumerate(actual) if e[0]=="F"]
    if not fires:
        assert before==after and stock==actual
        return None
    (index,) = fires
    assert plan and index>=plan["prefix"] and actual[:index]==stock[:index]
    _, d, m, n, r = actual[index]
    assert d==plan["depth"]+1 and m==plan["other" if arm=="random" else "move"]
    assert (r==0)==(arm=="second") and n>=plan["nodes"]
    _, depth, move, reduction, _, _, start, end, stop = actual[index+1]
    assert (depth,move,reduction,start)==(d,m,0,n)
    if arm=="second":
        first_pass = [v for v in actual[plan["prefix"]:] if v[0] in ("P","A")]
        cut = next(j for j,v in enumerate(first_pass) if v[0]=="P")
        assert cut>=2 and first_pass[1][2]==m and sum(a[2]==m for a in first_pass[:cut])==1
    else:
        assert stock[index][0:3]==("A",d,m) and stock[index][6]==start
    return dict(at=n, reduction=r, subtree=end-start, interrupted=stop)


def main(name, dst, target):
    start = time.monotonic()
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    verify(name, "SprintAD")
    cohort = PILOT/"cohort.json"
    data = load(cohort)
    assert data["lock"]==digest(PILOT/"ticket.md")
    rows = data["rows"]
    dst.mkdir(parents=True, exist_ok=False)
    compile_probes(OUT/name, dst)
    with ThreadPoolExecutor(max_workers=3) as pool:
        base, stock = pool.map(lambda a: run(dst,rows,None,a), ["baseline","stock"])
        assert base==stock
        plans = [nominate(b,i) for i,b in enumerate(events(dst/"stock.log"))]
        assert len(plans)==len(rows)
        answers = {"stock":stock}
        answers.update(zip(ARMS[1:],pool.map(lambda a: run(dst,rows,plans,a), ARMS[1:]),strict=True))
    blocks = [events(dst/(a+".log")) for a in ARMS]
    details = []
    for i, (original,*alts) in enumerate(zip(*blocks,strict=True)):
        fires = {arm:compare(original,block,plans[i],arm,(stock[i], answers[arm][i]))
                 for arm,block in zip(ARMS[1:],alts,strict=True)}
        result = {a:t[i][1].split()[-4:] for a,t in answers.items()}
        details.append(dict(nomination=plans[i], fires=fires, result=result))
    assert len(details)==len(rows)
    work = {a:sum(int(line.split()[-1]) for pair in traces for line in pair if line)
            for a,traces in answers.items()}
    work["baseline"] = work["stock"]
    print("nominated", sum(p is not None for p in plans), "counts", work)
    for a in ARMS[1:]:
        print(a,"fired",sum(bool(x["fires"][a]) for x in details),
              "changed",sum(x["result"][a][0]!=x["result"]["stock"][0] for x in details))
    save(target,dict(rows=details, work=work, cohort=digest(cohort), lock=data["lock"],
                     files={f.name:digest(f) for f in dst.iterdir() if f.is_file()},
                     seconds=round(time.monotonic()-start,3)))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    main(sys.argv[1],Path(sys.argv[2]).resolve(),Path(sys.argv[3]))
