"""Trace both R05 examples through the remainder of the *root* search.

Measure the isolated reduction and the complete pair and synth policies.
For each log all actual first qualifying raises at that board. Require
unchanged X01 history, exact released-source gate decisions and baseline.
"""
import json
import subprocess as sp

from common import OUT, ROOT, SOURCE, TMP, digest, lab, load, pins, save
import emit
from study import driver

DECL="""static unsigned enabled, once, visits;
static uint32_t key, target_count;
static int hi,target_depth;
"""
PROBE=r"""
static void probe(void)
{
    snapshot();
    for (enabled=0;enabled<=2;enabled++) {
        restore(); once=visits=0;
        SearchLimits lim={.max_nodes=16384};
        SearchResult r;
        printf("[[");
        search_go(&live,&lim,&r);
        char u[8]; move_to_str(r.best_move,u);
        printf("],[\"%s\",%d,%d,%u]]\n",u,r.score,r.depth,r.nodes);
        if (enabled==1) assert(once==1);
    }
    enabled=0;
    restore();
}
"""

LOG=r"""if (enabled!=2) {
                                reduce=enabled==1 && b->hash==key && b->hash_hi==hi &&
                                       node_count()==target_count && depth==target_depth;
                                once+=reduce;
                            }
                            if (b->hash==key && b->hash_hi==hi) {
                                char u[8]; move_to_str(m,u);
                                if (visits++) printf(",");
                                printf("[%u,%d,%d,%d,%d,\"%s\",%d]",node_count(),depth,
                                       orig_alpha,sc,beta,u,reduce);
                            }
                            depth -= reduce;"""


def build(k):
    f=TMP/k/"search.c"
    assert digest(f)==load(OUT/"build.json")["arms"][k]["source"]
    src=lab.edit(f.read_text(),"if (!raised &&","if (enabled && !raised &&")
    src=lab.edit(src,"depth -= reduce;",LOG)
    code=driver(PROBE,DECL+src)
    code=lab.edit(code,"int main(void)\n{","""int main(int argc,char **argv)
{
    assert(argc==5);
    key=strtoul(argv[1],0,10); hi=atoi(argv[2]);
    target_count=atoi(argv[3]); target_depth=atoi(argv[4]);""")
    path=TMP/f"{k}-example.c"
    path.write_text(code)
    return lab.compile_c("control/"+k+"-example",path,SOURCE)


if __name__=="__main__":
    pins()
    src=OUT/"examples.json"
    jobs=list(lab.histories("tune"))
    outputs=[]
    for k in ("pair","synth"):
        exe=build(k)
        for n,item in enumerate(load(src)["rows"]):
            r=item["record"]
            e=r[6]
            cmds,group=next((c,g) for c,g in jobs if any(v[:3]==r[:3] for v in g))
            idx=next(j for j,v in enumerate(group) if v[:3]==r[:3])
            query="".join(cmds.split("*\n")[:idx+1])+"*\n"
            got=sp.check_output([exe,*map(str,[e[3],e[4],e[2],e[5]])],input=query,text=True)
            base,once,full=map(json.loads,got.splitlines())
            assert base[1]==r[3]
            assert any(v[:5]==[e[2],e[5],e[15],e[14],e[16]] and v[-1] for v in once[0])
            if k=="pair":
                outputs.append(dict(id=r[:3],base=base,once=once))
            assert (base,once)==(outputs[n]["base"],outputs[n]["once"])
            outputs[n][k]=full
    save(OUT/"consequence.json",dict(script=digest(ROOT/"consequence.py"),source=digest(src),rows=outputs))
    for row in outputs:
        print(row["id"],{k:(len(row[k][0]),row[k][1]) for k in ("base","once","pair","synth")})
