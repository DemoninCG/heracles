"""Generate a one-byte implementation and test every owner, access and transition."""
import subprocess as sp

from inputs import HERE, OUT, MODEL, WORK, digest, guard, load, save

# Logical order is negative, zero, positive, strong. Physical offset zero
# means neutral; the next three offsets belong to exactly one color pair.
OFFSET=(1,0,2,3)
INVERSE=(1,0,2,3)


def tables(p):
    def array(name,typ,items):
        return f"static const {typ} {name}[] = {{"+", ".join(map(str,items))+"};\n"
    priors=[18*((pc>>3)*6+(pc&7)-1) if 1<=pc%8<=6 else 0 for pc in range(16)]
    replies=[3*((pc&7)-1) if 1<=pc%8<=6 else 0 for pc in range(16)]
    text=array("rc_first","uint8_t",priors)+array("rc_second","uint8_t",replies)
    text+=array("rc_number","int16_t",[p["decode"][s] for s in INVERSE])
    text+=array("rc_next","uint8_t",[OFFSET[row[s]] for row in p["steps"][:4] for s in INVERSE])
    aging=[0]
    for base in range(0,216,3):
        for old in INVERSE[1:]:
            off=OFFSET[p["steps"][4][old]]
            aging.append(base+off if off else 0)
    text+="""
static inline int16_t rc_read(uint8_t cell,uint8_t first,uint8_t second)
{
    uint8_t delta=(uint8_t)(cell-(rc_first[first]+rc_second[second]));
    return delta<4 ? rc_number[delta] : 0;
}

static inline void rc_write(uint8_t *cell,uint8_t first,uint8_t second,int16_t bonus)
{
    uint8_t key=rc_first[first]+rc_second[second];
    uint8_t delta=(uint8_t)(*cell-key);
    int op=(bonus>0 ? 8 : 0) + ((bonus>=144 || bonus<=-144) ? 4 : 0);
    uint8_t off=rc_next[op+(delta<4 ? delta : 0)];
    *cell=off ? key+off : 0;
}
"""
    if any(aging):
        text+=array("rc_aged","uint8_t",aging)+"""
static void rc_age(uint8_t *cells)
{
    int j;
    for (j=0;j<4096;j++) cells[j]=rc_aged[cells[j]];
}
"""
    else:
        text+="""
static void rc_age(uint8_t *cells)
{
    memset(cells,0,4096);
}
"""
    return text


TEST=r"""
int main(void)
{
    uint8_t grid[4096];
    for (int j=0;j<4096;j++) grid[j]=(uint8_t)(j%217);
    rc_age(grid);
    fwrite(grid,1,sizeof grid,stdout);
    const int16_t signed_bonus[]={-16,-64,-144,-1200,16,64,144,1200};
    for (int a=1;a<=14;a++) if ((a&7)>=1 && (a&7)<=6) {
        for (int t=1;t<=6;t++) {
            int b=t+(a<8 ? 8 : 0);
            for (int cell=0;cell<=216;cell++) {
                uint16_t y=(uint16_t)rc_read(cell,a,b);
                putchar(y>>8); putchar(y&255);
                for (int i=0;i<8;i++) {
                    uint8_t x=(uint8_t)cell;
                    rc_write(&x,a,b,signed_bonus[i]);
                    putchar(x);
                }
            }
        }
    }
    return ferror(stdout);
}
"""


def verify(p):
    src=WORK/"test-byte.c"
    src.write_text("#include <stdio.h>\n#include <stdint.h>\n#include <string.h>\n"+tables(p)+TEST)
    exe=WORK/"test-byte"
    sp.run(["gcc","-std=c99","-O3","-Wall","-Wextra","-Werror",src,"-o",exe],check=True)
    got=sp.check_output([exe])
    def encode(owner,s):
        return 0 if s==1 else 3*owner+OFFSET[s]
    cells=[(None,1)]+[(n,s) for n in range(72) for s in (0,2,3)]
    ref=bytearray(encode(o,p["steps"][4][s]) for o,s in (cells[j%217] for j in range(4096)))
    for n in range(72):
        for owner,state in cells:
            old=state if owner==n else 1
            ref.extend(p["decode"][old].to_bytes(2,"big",signed=True))
            for op in range(4):
                ref.extend([encode(n,p["steps"][op][old])]*2)
    assert len(ref)==4096+72*217*10 and ref==got
    out=OUT/"byte.h"
    if not out.exists():
        with out.open("x") as f:
            f.write(tables(p))
    assert out.read_text()==tables(p)
    return {q.name:digest(q) for q in (src,exe,out,HERE/"encode.py",MODEL)}


if __name__=="__main__":
    guard()
    save(OUT/"byte.json",verify(load(MODEL)["models"]["action"]))
