"""Run from the project root: python -B compare.py mac31 | mac32 | host.
Read-only with respect to the repository. Each invocation writes a new record
next to this script. No games, sealed inputs, or extra timed samples.
"""
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile

root = Path.cwd()
out = Path(__file__).resolve().parent
trials = root / "heracles/trials"
archive = root / "heracles/build/push/S"
sys.path.insert(0, str(trials))
from reference import late_lines, special
from mac_driver import HeraclesMacWorker, MAXPLUS_DEFAULT, ROM_DEFAULT

refs = {"31": "2728e7b5b1cb1c33f2eb799dbc8b0066f111094a", "32": "be3baf421f195e95f06735389a8c5ca48971d24e"}
images = {"31": root / "heracles/build/v3.1_800k.dsk", "32": archive / "mac.dsk"}
disk_sha = {"31": "329419b937f737bb6aa60fef4bd0cb2b68a8ef191dd5f3b2ff5bf25da2452dde",
            "32": "cea59c16aad7e2df7e32fd193b2089cdab7d1d2b8cf9cefc78ddd4e83a3ce2da"}
def sha(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()

def suites():
    a, = json.loads((archive/"reference.json").read_text())["suites"]
    b = json.loads((archive/"late-102400.json").read_text())
    yield "ordinary", a["lines"], a["nodes"], a["host"]
    yield "late", late_lines(b["rows"]), 102400, b["host"]
    for n in (64, 1024, 16384):
        yield "special_"+str(n), special(), n, None

def mac(v, tmp):
    assert sha(images[v]) == disk_sha[v]
    path = tmp / "mac.dsk"
    shutil.copyfile(images[v], path)
    mac = HeraclesMacWorker(str(path), clock_scale=0.95, core="jit")
    assert mac.tt_bytes == 2097152
    def fresh():
        mac.reset_snapshot()
        mac.new_game()
    def search(d=0, n=0):
        r = mac.search(0, 0, max_depth=d, max_nodes=n)
        return [r[k] for k in ("move", "score", "depth", "nodes", "ticks")]
    def cold(fen, d):
        fresh()
        mac.set_fen(fen)
        return search(d)
    try:
        results = {"disk":sha(images[v]), "tt":mac.tt_bytes, "witnesses":{}, "runs":{}}
        w = results["witnesses"]
        for h in (98,99):
            for d in (1,2):
                w[f"mate_{h}_d{d}"] = cold(f"k7/8/1QK5/8/8/8/8/8 w - - {h} 100",d)
        for d in (1,2):
            w[f"promotion_d{d}"] = cold("8/k1P5/2K5/8/8/8/8/8 w - - 0 1",d)
        dst = "6k1/8/8/8/8/8/5Q2/4K3 b - - 0 60"
        for h in (99,0):
            cold(f"7k/8/8/8/8/8/5Q2/4K3 w - - {h} 100",1)
            mac.set_fen(dst)
            w[f"after_clock_{h}"] = search(1)
        w["cold_clock"] = cold(dst,1)
        fresh()
        mac.set_fen("8/1K6/1PPp4/1r6/8/5R2/4P1k1/8 w - - 0 1")
        first = mac.eval_pos()
        other = "1R6/8/KP1p4/1p5r/4k3/8/6P1/8 b - - 0 1"
        mac.set_fen(other)
        warm = mac.eval_pos()
        fresh()
        mac.set_fen(other)
        w["collision"] = [first, warm, mac.eval_pos()]
        print(v, w, flush=True)
        for name, lines, n, known in suites():
            rows = results["runs"][name] = []
            for line in lines:
                if line.startswith("+"):
                    mac.play_move(line[1:])
                    continue
                if line != "?":
                    fresh()
                    if line.startswith("!"):
                        continue
                    mac.set_fen(line)
                rows.append(search(n=n))
            print(v,name,len(rows),sum(r[4] for r in rows),"ticks",
                  None if not known else sum(" ".join(map(str,r[:4])).split()!=k.split()[-4:]
                                            for r,k in zip(rows, known, strict=True)),flush=True)
        return results
    finally:
        mac.close()

check = r"""
#include <assert.h>
#include <stdio.h>
#include "engine_unity.c"
static int q(Board *b) {
    memset(g_eval_tt,0,sizeof g_eval_tt);
    return qsearch(b,-SCORE_INF,SCORE_INF,0,in_check(b,b->side));
}
int main(int argc, char **argv) {
    Board a, b;
    board_init_tables();
    if (argc > 1) {
        assert(board_set_fen(&a,"k7/8/1QK5/8/8/8/8/8 w - - 98 100"));
        printf("short history result %d\n", is_repetition_or_fifty(&a));
        return 0;
    }
    assert(tt_init(2u<<20));
    assert(board_set_fen(&a,"8/1K6/2Pp4/1r6/8/5R2/4P1k1/8 w - - 0 1"));
    assert(board_set_fen(&b,"1R6/8/K2p4/1p5r/4k3/8/6P1/8 b - - 0 1"));
    printf("keys %08x:%04x %08x:%04x\n",a.hash,a.hash_hi,b.hash,b.hash_hi);
    int x=q(&a), y=q(&b);
    tt_clear();
    printf("q A, B warm, B cold: %d %d %d\n",x,y,q(&b));
    board_set_startpos(&a);
    const char *moves[]={"g1f3","g8f6","f3g1","f6g8"};
    for(int i=0;i<4;++i) {
        Undo u; HMove m=move_from_str(&a,moves[i]);
        assert(m!=MV_NONE && make_move(&a,m,&u));
    }
    HMove l[MAX_MOVES];
    printf("after 1.Nf3 Nf6 2.Ng1 Ng8: draw predicate %d, legal moves %d\n",
         is_repetition_or_fifty(&a),movegen_legal(&a,l));
    tt_free();
}
"""

def host(v,tmp):
    path=tmp/v
    path.mkdir()
    data=sp.check_output(["git","archive",refs[v],"heracles/engine"])
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(path, filter="data")
    eng=path/"heracles/engine"
    sp.run(["gcc","-O3","-std=c99","-DRELEASE_PROBE","-I.",trials/"probe.c","-o",path/"probe"],cwd=eng,check=True)
    sp.run(["gcc","-std=c99","-O2","-fno-strict-aliasing","-x","c","-","-o",path/"check"],cwd=eng,input=check,text=True,check=True)
    sp.run(["clang","-std=c99","-O1","-fsanitize=array-bounds","-fno-sanitize-recover=array-bounds","-x","c","-","-o",path/"bounds"],cwd=eng,input=check,text=True,check=True)
    p=sp.run([path/"bounds","short"],capture_output=True,text=True)
    r=dict(check=sp.check_output([path/"check"],text=True), bounds=[p.returncode,p.stdout,p.stderr], runs={})
    print(v,r["check"],r["bounds"])
    for name,lines,n,known in suites():
        raw=sp.check_output([path/"probe",str(n)], input="\n".join(lines)+"\n",text=True)
        rows = r["runs"][name] = raw.splitlines()
        print(v,name,len(rows), "archived trace differences",None if not known else sum(a!=b for a,b in zip(rows,known,strict=True)))
    return r

if __name__=="__main__":
    task,=sys.argv[1:]
    assert task in ("host","mac31","mac32") and __debug__
    dest=out/(task+".json")
    assert not dest.exists()
    pins = {str(f):sha(f) for f in [Path(__file__),trials/"probe.c",trials/"reference.py",
                                     archive/"reference.json",archive/"late-102400.json",
                                     root/"heracles/match/mac_driver.py",MAXPLUS_DEFAULT,ROM_DEFAULT]}
    with tempfile.TemporaryDirectory(dir=out) as t:
        if task=="host":
            results={v:host(v,Path(t)) for v in refs}
            assert results["31"]["runs"]==results["32"]["runs"]
        else:
            results=mac(task[-2:],Path(t))
    with dest.open("x") as file:
        json.dump(dict(task=task,versions=refs,inputs=pins,results=results),file,indent=2)
        file.write("\n")
    print(dest,sha(dest))
