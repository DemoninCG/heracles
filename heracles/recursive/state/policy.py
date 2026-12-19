"""R16. Compact policy against X01, plus separate unpacked implementation for checking."""
import difflib
import hashlib
import subprocess as sp
import tempfile
from pathlib import Path

from inputs import BASE, HERE, MODEL, OUT, REPLY, WORK, digest, edit, guard, install, load
from base import MEMORY, UPDATE

PLAN="6c708f6c463015e401bafa872604a6877718681fa90bceeb3eb17a8fc267c387"
P=OUT/"byte.patch"


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def pins():
    guard()
    assert digest(HERE/"R16.md")==PLAN
    assert digest(MODEL)=="40fe090e4e8ac82003410665e345c890b1698f465957be09763c38368a3c463b"
    assert digest(OUT/"byte.json")=="8425767ba254d27bd7326e6ff2a5594526f9fc2415b9b390b1785c493610f697"
    assert digest(OUT/"byte.h")==load(OUT/"byte.json")["byte.h"]
    assert digest(MODEL)==load(OUT/"byte.json")["machines.json"]
    return {p.name:digest(p) for p in (MODEL,HERE/"R16.md",HERE/"policy.py",OUT/"byte.h")}


def logical():
    p=load(MODEL)["models"]["action"]
    steps=",".join("{"+",".join(map(str,row))+"}" for row in p["steps"])
    values=",".join(map(str,p["decode"]))
    return """
typedef struct { uint8_t tag, state; } Cell;
static const int16_t number[4]={NUMBERS};
static const uint8_t transition[5][4]={ROWS};

static int16_t rc_read(Cell cell,uint8_t first,uint8_t second)
{
    return cell.tag==(first<<4|second) ? number[cell.state] : 0;
}

static void rc_write(Cell *cell,uint8_t first,uint8_t second,int16_t bonus)
{
    uint8_t tag=(first<<4)|second;
    int state=cell->tag==tag ? cell->state : 1;
    int symbol=bonus>0 ? (bonus>=144 ? 3 : 2) : (bonus<=-144 ? 1 : 0);
    cell->tag=tag;
    cell->state=transition[symbol][state];
}

static void rc_age(Cell *cells)
{
    for (int i=0;i<4096;i++) {
        if (cells[i].tag) cells[i].state=transition[4][cells[i].state];
    }
}
""".replace("NUMBERS",values).replace("ROWS",steps)


def compact(reference=False):
    # Start with exactly R10's reduction-only rule. Replace its memory
    # implementation; leave all conditions on the consumer intact.
    s=install(None,"1","")
    assert sha(s)==load(REPLY/"evidence/build.json")["arms"]["reduce"]["source"]
    code=logical() if reference else "typedef uint8_t Cell;\n"+(OUT/"byte.h").read_text()
    s=edit(s,MEMORY,"\n"+code)
    s=edit(s,UPDATE,"")
    s=edit(s,"ReplyRow     reply[64];","Cell         reply[4096];")
    s=edit(s,"ReplyRow *row = NULL;","Cell *row = NULL;")
    s=edit(s,"row = &g_ctx.reply[MV_TO64(pm)];","row = g_ctx.reply + (MV_TO64(pm) << 6);")
    s=edit(s,"prior = (uint8_t)(b->sq[MV_TO88(pm)] << 4);","prior = b->sq[MV_TO88(pm)];")
    for m,v in (("m","bonus"),("qm","(int16_t)(-bonus)")):
        s=edit(s,f"learn_reply(row, prior, b, {m}, {v});",
                 f"rc_write(&row[MV_TO64({m})], prior, b->sq[MV_FROM88({m})], {v});")
    s=edit(s,"reply_value(row, prior, moved_pc, m)","rc_read(row[MV_TO64(m)], prior, moved_pc)")
    s=edit(s,"if (eligible && (1))","if (eligible)")
    return edit(s,"""        for (f = 0; f < 64; f++)
            for (t = 0; t < 64; t++)
                g_ctx.reply[f].value[t] /= 4;""","        rc_age(g_ctx.reply);")


def write():
    text=compact()
    diff="".join(difflib.unified_diff(BASE.splitlines(True),text.splitlines(True),
                     "a/heracles/engine/search.c","b/heracles/engine/search.c"))
    if not P.exists():
        with P.open("x") as f:
            f.write(diff)
    assert P.read_text()==diff
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as temp:
        target=Path(temp)/"heracles/engine/search.c"
        target.parent.mkdir(parents=True)
        target.write_text(BASE)
        sp.run(["git","apply",P],cwd=temp,check=True)
        assert target.read_text()==text
    for k,s in (("compact",text),("logical",compact(True))):
        d=WORK/k
        d.mkdir(exist_ok=True)
        (d/"search.c").write_text(s)
    return {P.name:digest(P),"compact":sha(text),"logical":sha(compact(True))}
