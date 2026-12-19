"""R10. Generate private X01 variants. Old manifests and sources are inputs."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
CONTROL=ROOT.parent/"control"
sys.path.insert(0,str(CONTROL))
from common import SOURCE, digest, lab, load, save
from lab import edit
from study import driver

OUT=ROOT/"evidence"
TMP=lab.WORK/"reply"
BASE=(SOURCE/"search.c").read_text()


def pins():
    locks=lab.pins()
    manifest=CONTROL/"SHA256SUMS"
    assert digest(manifest)=="dc718b8bad884568896ccc1eddf09b8a655fc1099468f532bb78b7187ea9db2f"
    for line in manifest.read_text().splitlines():
        want,name=line.split("  ",1)
        assert digest(CONTROL/name)==want,name
    TMP.mkdir(parents=True,exist_ok=True)
    return locks | {p.name:digest(p) for p in (manifest,ROOT/"R10.md",ROOT/"base.py",
                                                ROOT/"duel.h",SOURCE/"search.c")}


MEMORY="""
/* A context is a colored piece on the previous destination. A response
 * is a colored piece headed to the next destination, not its origin. */
typedef struct {
    int16_t value[64];
    uint8_t tag[64];
} ReplyRow;
"""

UPDATE="""
static inline int16_t reply_value(const ReplyRow *row, uint8_t prior, uint8_t pc, HMove m)
{
    int t = MV_TO64(m);
    return row->tag[t] == (prior | pc) ? row->value[t] : 0;
}

static inline void learn_reply(ReplyRow *row, uint8_t prior, const Board *b, HMove m, int16_t bonus)
{
    int t = MV_TO64(m);
    uint8_t tag = prior | b->sq[MV_FROM88(m)];
    if (row->tag[t] != tag) {
        row->tag[t] = tag;
        row->value[t] = 0;
    }
    update_history(&row->value[t], bonus);
}
"""

ELIGIBLE="""row && !pv_node && !in_chk && depth <= 6 &&
                 beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX"""


def install(order,reduce,body,extra=""):
    """`body` sees the original candidate and best alternative, sets exchange."""
    s=edit(BASE,"#define MV_STRIDE 256","#define MV_STRIDE 256\n"+MEMORY)
    s=edit(s,"} SearchCtx;","    ReplyRow     reply[64];\n} SearchCtx;")
    clear="memset(g_ctx.history, 0, sizeof(g_ctx.history));"
    s=edit(s,clear,clear+"\n    memset(g_ctx.reply, 0, sizeof(g_ctx.reply));")
    age="g_ctx.history[c][f][t] >>= 2;"
    s=edit(s,age,age+"""
        for (f = 0; f < 64; f++)
            for (t = 0; t < 64; t++)
                g_ctx.reply[f].value[t] /= 4;""")
    s=edit(s,"static int is_insufficient_material",UPDATE+"\nstatic int is_insufficient_material")
    local="""    ReplyRow *row = NULL;
    uint8_t prior = 0;
    int eligible;
"""
    if order:
        local+="""    int offered = 0;
    HMove delayed = MV_NONE;
    int16_t delayed_h = 0;
"""
    s=edit(s,"    int stage = STG_TT;",local+extra+"    int stage = STG_TT;")
    cm="cm = g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)];\n    }"
    s=edit(s,cm,cm[:-1]+"""    row = &g_ctx.reply[MV_TO64(pm)];
        prior = (uint8_t)(b->sq[MV_TO88(pm)] << 4);
    }
    eligible = """+ELIGIBLE+";")
    for m,v in (("m","bonus"),("qm","(int16_t)(-bonus)")):
        upd=f"update_history(&g_ctx.history[b->side][MV_FROM64({m})][MV_TO64({m})], {v});"
        indent=" "* (32 if m=="m" else 36)
        s=edit(s,upd,upd+f"\n{indent}if (row) learn_reply(row, prior, b, {m}, {v});")
    if order:
        skip="if (cand == tt_move || cand == k0 || cand == k1 || cand == cm) continue;"
        duel=edit((ROOT/"duel.h").read_text(),"ORDER_ON",order)
        duel=edit(duel,"DECIDE;",body)
        s=edit(s,skip,skip+"\n"+duel.rstrip())
    if reduce:
        lmr="R -= (int)(hval >> 11);"
        s=edit(s,lmr,f"""if (eligible && ({reduce})) {{
                                    int16_t c = reply_value(row, prior, moved_pc, m);
                                    R -= (int)(((int32_t)hval + 4L*c) >> 11);
                                }} else {lmr}""")
    return s
