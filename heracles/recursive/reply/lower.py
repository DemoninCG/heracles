"""R12. Exact query bounds for R10 joint / unconditional ordering."""
import difflib
import json
from pathlib import Path
import subprocess as sp
import tempfile

from base import OUT, ROOT, SOURCE, TMP, digest, driver, edit, lab, load, pins, save
from compile_reply import MODEL, code, fixed
from deploy import jobs

LIMITS=[16000,127,15,0]


def compile_limits(p):
    assert p["features"]==["pull","near","tried","phase"]
    out=[]
    for cut in range(4):
        for i in range(4):
            v=p["rank"][4*i:4*i+4]
            assert sorted(v)==v
            gap=max((x for x,r in zip(LIMITS,v) if r>cut),default=-1)
            assert all((r>cut)==(x<=gap) for x,r in zip(LIMITS,v))
            out.append(gap)
    return out


def lower(s,p,k):
    s=edit(s,"uint8_t tag[64];","uint8_t tag[64];\n    int16_t upper[16];")
    old="update_history(&row->value[t], bonus);"
    s=edit(s,old,old+"""
    /* Stale high entries cost a scan; eviction can never raise C. */
    if (row->value[t] > row->upper[prior>>4])
        row->upper[prior>>4] = row->value[t];""")
    age="g_ctx.reply[f].value[t] /= 4;"
    s=edit(s,age,age+"""
        for (f = 0; f < 64; f++)
            for (t = 0; t < 16; t++)
                g_ctx.reply[f].upper[t] /= 4;""")
    prefix="""int16_t ceiling = row->upper[prior>>4];
                        int32_t cap = 4L*ceiling;
                        """
    if k=="joint":
        limits=", ".join(map(str,compile_limits(p)))
        cuts=", ".join(map(str,p["threshold"]))
        prefix+=f"""static const int16_t gap_limit[16] = {{{limits}}};
                        static const uint8_t threshold[16] = {{{cuts}}};
                        int column = 4*(legal < 3 ? legal : 3) + (b->phase>=6) + (b->phase>=12) + (b->phase>=18);
                        int pull = (ca<=0) + (ca<0) + (ca<=-64);
                        int16_t limit = gap_limit[4*threshold[column]+pull];
                        """
    test="ca < ceiling"+(" && limit >= 0" if k=="joint" else "")
    s=edit(s,"                        offered = 1;","                        "+prefix+"offered = 1;")
    loop="for (j = idx; j < cnt; j++) {"
    s=edit(s,loop,f"if ({test}) "+loop+"""
                            if (j >= q_pos_end && cap <= best) break;""")
    h="h = j >= q_pos_end && j < q_neg_start ? 0 : scores[j];"
    s=edit(s,h,h+"\n                            if ((int32_t)h + cap <= best) continue;")
    return edit(s,code(p),"(void)cb; exchange = "+("ha - hb <= limit;" if k=="joint" else "1;"))


COUNTERS="""
static unsigned active, offers, high, veto, rejected, prefix_stop, full, spent, duels, trades, writes, lifts;
"""
PROBE=r"""
static void probe(void)
{
    snapshot();
    char line[128];
    assert(fgets(line,sizeof line,stdin)); /* R10 common-line suffix unused here. */
    printf("[");
    for (int j=0;j<2;j++) {
        SearchLimits lim={.max_nodes=j ? 98304 : 16384};
        SearchResult r;
        restore();
        offers=high=veto=rejected=prefix_stop=full=spent=duels=trades=writes=lifts=0;
        active=1;
        search_go(&live,&lim,&r);
        active=0;
        char u[8];
        move_to_str(r.best_move,u);
        if (j) printf(",");
        printf("[\"%s\",%d,%d,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u]",u,r.score,r.depth,r.nodes,
               offers,high,veto,rejected,prefix_stop,full,spent,duels,trades,writes,lifts);
    }
    puts("]");
    restore();
}
"""


def instrument(s,p,k):
    # Compute a reference answer *before* changing the list. Independent
    # of the bound, the new gap test and skips. Never mutate the reference.
    shadow="""HMove wanted=cand;
                        int16_t wanted_h=m_hist;
                        {
                            int16_t hb=0, cb=0;
                            int32_t max_score=best;
                            HMove alt=0;
                            full++;
                            assert(ca<=ceiling && ceiling>=0);
                            for (int t=idx;t<cnt;t++) {
                                HMove m=moves[t];
                                if (m==tt_move || m==k0 || m==k1 || m==cm) continue;
                                int16_t x=(t<q_pos_end || t>=q_neg_start) ? scores[t] : 0;
                                int16_t y=reply_value(row,prior,b->sq[MV_FROM88(m)],m);
                                assert(x<=ha && y<=ceiling);
                                full++;
                                if (x+4L*y>max_score) {
                                    max_score=x+4L*y;
                                    alt=m; hb=x; cb=y;
                                }
                            }
                            if (alt) {
                                duels++;
                                int exchange;
                                """+code(p)+"""
                                if (exchange) { wanted=alt; wanted_h=hb; trades++; }
                            }
                        }
                        offers++; spent++;
                        high+=ca>=ceiling;
                        veto+=BLOCK;
                        rejected+=(ca>=ceiling || BLOCK);
                        offered = 1;"""
    shadow=shadow.replace("BLOCK","limit<0" if k=="joint" else "0")
    s=edit(s,"eligible && (1)","eligible && active")
    s=edit(s,"offered = 1;",shadow)
    s=edit(s,"if (j >= q_pos_end && cap <= best) break;",
           "if (j >= q_pos_end && cap <= best) { prefix_stop++; break; }")
    s=edit(s,"c = reply_value(row, prior, b->sq[MV_FROM88(q)], q);",
           "spent++; c = reply_value(row, prior, b->sq[MV_FROM88(q)], q);")
    s=edit(s,"update_history(&row->value[t], bonus);","writes++; update_history(&row->value[t], bonus);")
    s=edit(s,"row->upper[prior>>4] = row->value[t];","{ lifts++; row->upper[prior>>4] = row->value[t]; }")
    end="                    }\n                    m = cand;\n                }\n            } else if (stage == STG_BAD_TACT)"
    return edit(s,end,"                        assert(wanted==cand && wanted_h==m_hist);\n"+end)


def run(k,ledger,commands):
    menu=load(MODEL)["menu"]
    before=fixed(k,menu)
    assert (TMP/k/"search.c").read_text()==before
    assert digest(TMP/k/"search.c")==load(OUT/"build.json")["arms"][k]["source"]
    after=lower(before,menu[k],k)
    src=TMP/f"bounded-{k}.c"
    src.write_text(after)
    diff="".join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),"a/search.c","b/search.c"))
    patch=OUT/f"bounded-{k}.patch"
    if not patch.exists():
        with patch.open("x") as f:
            f.write(diff)
    assert patch.read_text()==diff
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as scratch:
        copy=Path(scratch)/"search.c"
        copy.write_text(before)
        sp.run(["git","apply",str(patch)],cwd=scratch,check=True)
        assert copy.read_text()==after
    audit=TMP/f"bound-proof-{k}.c"
    audit.write_text(driver(PROBE,COUNTERS+instrument(after,menu[k],k)))
    exe=lab.compile_c(f"reply/bound-proof-{k}",audit,SOURCE)
    rows=[]
    for (key,line),r in zip(commands,ledger["rows"],strict=True):
        assert key==r[:3]
        v=json.loads(sp.check_output([exe],input=line,text=True))
        for a,sample in zip(v,r[3],strict=True):
            ref=sample[ledger["keys"].index(k)][0]
            assert a[:4]==ref[:4] and a[9]==ref[5] and a[11:13]==ref[6:8] and a[13]==ref[13]
            assert a[4]<=a[10]<=a[9] and max(a[5:7])<=a[7]<=a[4]
        rows.append(v)
    totals={}
    for j,budget in enumerate(("16384","98304")):
        names="offers high veto rejected stop full spent duels trades writes lifts".split()
        totals[budget]={n:sum(r[j][i] for r in rows) for i,n in enumerate(names,4)}
    print(k,totals,flush=True)
    return dict(totals=totals,rows=rows,files={f.name:digest(f) for f in [src,audit,exe,patch]})


if __name__=="__main__":
    pins()
    ledger=load(OUT/"turns.json.gz")
    commands=list(jobs())
    results={k:run(k,ledger,commands) for k in ("always","joint")}
    files=[ROOT/"R12.md",ROOT/"lower.py",ROOT/"deploy.py",OUT/"turns.json.gz",MODEL]
    save(OUT/"bounds.json.gz",dict(inputs={f.name:digest(f) for f in files},arms=results))
    save(OUT/"bounds.json",dict(source=digest(OUT/"bounds.json.gz"),
         limits=compile_limits(load(MODEL)["menu"]["joint"]),totals={k:v["totals"] for k,v in results.items()}))
