"""Collect exact ordered histories of the cell at each eligible X01 reduction."""
from collections import Counter
import subprocess as sp
import sys

from inputs import (HERE, OUT, SOURCE, WORK, c_of, digest, driver, edit, guard,
                    install, jobs, lab, load, overlap, save, scope)

PROBE=r"""
static void probe(void)
{
    SearchLimits lim={.max_nodes=98304};
    SearchResult r;
    active=1;
    search_go(&live,&lim,&r);
    char u[8];
    move_to_str(r.best_move,u);
    printf("%s %d %d %u %u %u\n",u,r.score,r.depth,r.nodes,queries,blank);
}
"""


def build():
    s=install(None,None,"")
    marker="static inline void learn_reply"
    s=edit(s,marker,(HERE/"words.h").read_text()+"\n"+marker)
    s=edit(s,"if (row->tag[t] != tag) {","write_word(row,t,tag,bonus);\n    if (row->tag[t] != tag) {")
    s=edit(s,"g_ctx.reply[f].value[t] /= 4;","{ g_ctx.reply[f].value[t] /= 4; age_word(f,t); }")
    r="R -= (int)(hval >> 11);"
    s=edit(s,r,"""if (active && eligible) see(row,prior,moved_pc,m,hval,R-child_chk,depth-2);
                                """+r)
    src=WORK/"words.c"
    src.write_text(driver(PROBE,s))
    exe=lab.compile_c("state/words",src,SOURCE)
    return exe,{p.name:digest(p) for p in (HERE/"record.py",HERE/"words.h",src,exe)}


def trace(exe,split,locks):
    original=overlap() if split=="check" else {}
    words={}
    values=[]
    rows=[]
    n=m=hits=0
    for key,commands in jobs(split):
        lines=sp.check_output([exe],input=commands,text=True).splitlines()
        u,score,depth,count,total,blank=lines.pop().split()
        endpoint=[u,int(score),int(depth),int(count)]
        assert 0<endpoint[3]<=98304 and int(total)==int(blank)+len(lines)
        if key in original:
            assert endpoint==original.pop(key)
            hits+=1
        cases=Counter()
        for line in lines:
            text,h,r,d,c=line.split()
            if text not in words:
                words[text]=len(words)
                values.append(c_of(text))
            idx=words[text]
            assert values[idx]==int(c) and abs(int(h))<=8000 and 1<=int(d)<=4
            cases[idx,int(h),int(r),int(d)]+=1
        rows.append([*key,endpoint,int(blank),[[*x,f] for x,f in cases.items()]])
        n+=int(total)
        m+=len(lines)
    assert not original and (hits==128 if split=="check" else hits==0)
    print(split,len(rows),"forks",n,"queries",m,"nonempty",len(words),"distinct words",
          max(map(len,words)),"longest",hits,"matched X01",flush=True)
    save(OUT/(split+".json.gz"),dict(group=scope(),inputs=locks,total=n,nonempty=m,
                                     words=list(words),rows=rows))


if __name__=="__main__":
    pins=guard()
    exe,files=build()
    for split in sys.argv[1:]:
        assert split in lab.SPLITS
        f=OUT/(split+".json.gz")
        if f.exists():
            assert load(f)["inputs"]==pins|files
        else:
            trace(exe,split,pins|files)
