"""R01: generate host-only provenance hooks against the exact source hashes."""
import json
import multiprocessing as mp
import subprocess as sp
import sys
import time

from lab import DATA, HERE, WORK, X, compile_c, digest, edit, histories, pins, save


def instrument():
    src = X/"heracles/engine"
    inc = WORK/"track"
    inc.mkdir(parents=True, exist_ok=True)
    ev = (src/"eval.c").read_text()
    ev = edit(ev, "return (Score)ee->score;",
              "if (tracking) read_tag = etag[b->hash & EVAL_TT_MASK];\n            return (Score)ee->score;")
    ev = edit(ev, "sc = nnue_eval_board(b);",
              """sc = nnue_eval_board(b);
        if (b->phase > 6) sc = intercept(b, sc);
        if (tracking) etag[b->hash & EVAL_TT_MASK] = read_tag;""")
    tt = edit((src/"tt.c").read_text(), "slot->key16     = hash_hi;",
              """if (tracking) ttag[b-g_tt][slot-b->e] = prov[ply];
    slot->key16     = hash_hi;""")
    s = (src/"search.c").read_text()
    for start in ("int q_in_chk = mode == 2;", "int pv_node = (beta - alpha > 1);"):
        s = edit(s, start, "prov[ply] = 0;\n    "+start)
    # Clear the evaluation source on *every* request, including lazy material.
    s = edit(s, "return eval_position(b);",
             "{ observe(ply,alpha,beta,2); Score v = eval_position(b); prov[ply]=read_tag; return v; }",3)
    s = edit(s, "stand_pat = eval_position_lazy(b, alpha, beta);",
             "observe(ply,alpha,beta,0); stand_pat = eval_position_lazy(b, alpha, beta); prov[ply]=read_tag;")
    s = edit(s, "static_eval = eval_position(b);",
             "observe(ply,alpha,beta,1); static_eval = eval_position(b); eval_tag=read_tag;")
    s = edit(s, "Score static_eval, eval;", "Score static_eval, eval; int eval_tag = 0;")
    s = edit(s, "return ts;", "{ prov[ply]=tt_source(b,tte); return ts; }",6)
    s = edit(s, "eval = ts;", "eval = ts; eval_tag=tt_source(b,tte);")
    s = edit(s, "return eval;", "prov[ply]=eval_tag; return eval;")
    s = edit(s, "if (nsc >= SCORE_MATE_IN_MAX) nsc = beta;",
             "prov[ply]=-prov[ply+1]; if (nsc >= SCORE_MATE_IN_MAX) { nsc=beta; prov[ply]=0; }")
    s = edit(s, "best = sc;", "best = sc; prov[ply]=-prov[ply+1];", 2)
    s = edit(s, "best_score = sc;", "best_score = sc; prov[ply]=-prov[ply+1];")
    s = edit(s, "return in_chk ? (Score)(-SCORE_MATE + ply) : 0;",
             "prov[ply]=0; return in_chk ? (Score)(-SCORE_MATE + ply) : 0;")
    s = edit(s, "g_ctx.root_score_ok = sc;", "g_ctx.root_score_ok = sc; ok_tag=prov[ply];")
    s = edit(s, "res->score = g_ctx.root_score_ok;", "res->score = g_ctx.root_score_ok; sent_tag=ok_tag;")
    s = edit(s, "res->score = sc;", "res->score = sc; sent_tag=prov[0];")
    for name,text in (("teval.c",ev),("ttable.c",tt),("tsearch.c",s)):
        (inc/name).write_text(text)
    return compile_c("trace",HERE/"trace.c",inc,["-I",str(src)])


def collect(job):
    cmds, rows = job
    got = sp.check_output([WORK/"trace"], input=cmds, text=True).splitlines()
    for row,line in zip(rows,got,strict=True):
        row.extend(json.loads(line))
    return rows


if __name__=="__main__":
    tic = time.monotonic()
    files = pins()
    exe = instrument()
    files.update({p.name:digest(p) for p in [HERE/"lab.py",HERE/"trace.py",HERE/"trace.c",exe]})
    for split in sys.argv[1:]:
        todo = list(histories(split))
        with mp.Pool(7) as pool:
            rows = [row for group in pool.map(collect,todo,chunksize=3) for row in group]
        out = DATA/(split+".json.gz")
        save(out,rows)
        n = sum(cmds.count("?") for cmds,_ in todo)
        print(split, len(rows), n, round(time.monotonic()-tic,2), flush=True)
        save(DATA/(split+"-trace.json"),dict(inputs=files,archive=digest(out),warm=n,forks=len(rows)))
