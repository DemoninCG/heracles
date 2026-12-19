"""R18. Reuse the R16 lowering; connect its result to a new consumer."""
import difflib
import subprocess as sp
import tempfile
from pathlib import Path

from depth_io import HERE, OLD, OUT, SOURCE, WORK, digest, edit, load, pins, save
from inputs import BASE
from policy import compact, logical, sha
from encode import INVERSE, OFFSET, TEST, tables

PLAN="a777fb05b36f811db7db1c051d52d12c367abc2cd9124c5281658ac63c5f2e6c"
PATCH=OUT/"joint.patch"
POLICIES=OUT/"policies.json"


def program():
    assert digest(HERE/"R18.md")==PLAN
    d=load(POLICIES)
    assert digest(HERE/"budget.py")==d["inputs"]["budget.py"]
    return d["programs"]["joint"]


def packed(p):
    text=tables(dict(steps=p["steps"],decode=range(4)))
    values=[p["readout"][s][d] for d in range(4) for s in INVERSE]
    text=edit(text,"rc_number[] = {1, 0, 2, 3}","rc_number[] = {"+", ".join(map(str,values))+"}")
    text=edit(text,"rc_read(uint8_t cell,uint8_t first,uint8_t second)",
              "rc_read(uint8_t cell,uint8_t first,uint8_t second,int depth)")
    return edit(text,"rc_number[delta]","rc_number[4*(depth-3)+delta]")


def tagged(p):
    def rows(a):
        return ",".join("{"+",".join(map(str,v))+"}" for v in a)
    code=logical()
    start=code.index("static const int16_t number")
    stop=code.index("static void rc_write")
    return code[:start]+"""
static const int16_t number[4][4]={NUMBERS};
static const uint8_t transition[5][4]={ROWS};

static int16_t rc_read(Cell cell,uint8_t first,uint8_t second,int depth)
{
    return cell.tag==(first<<4|second) ? number[cell.state][depth-3] : 0;
}

""".replace("NUMBERS",rows(p["readout"])).replace("ROWS",rows(p["steps"]))+code[stop:]


def engine(p,unpacked):
    s=compact(unpacked)
    s=edit(s,logical(),tagged(p)) if unpacked else edit(s,(OLD/"byte.h").read_text(),packed(p))
    return edit(s,"rc_read(row[MV_TO64(m)], prior, moved_pc)","rc_read(row[MV_TO64(m)], prior, moved_pc, depth)")


def exhaustive(p):
    test=edit(TEST,"uint16_t y=(uint16_t)rc_read(cell,a,b);", """for (int d=3;d<=6;d++) {
                    uint16_t y=(uint16_t)rc_read(cell,a,b,d);""")
    test=edit(test,"putchar(y>>8); putchar(y&255);","    putchar(y>>8); putchar(y&255);\n                }")
    src=WORK/"test-depth.c"
    src.write_text("#include <stdint.h>\n#include <stdio.h>\n#include <string.h>\n"+packed(p)+test)
    exe=WORK/"test-depth"
    sp.run(["gcc","-std=c99","-Wall","-Wextra","-Werror","-O3",src,"-o",exe],check=True)
    raw=sp.check_output([exe])
    def decode(x):
        return (None,1) if x==0 else ((x-1)//3,INVERSE[(x-1)%3+1])
    def encode(n,s):
        return 0 if s==1 else 3*n+OFFSET[s]
    expected=bytearray()
    for j in range(4096):
        n,s=decode(j%217)
        expected.append(encode(n,p["steps"][4][s]))
    for i in range(72):
        for cell in range(217):
            n,s=decode(cell)
            if n!=i:
                s=1
            for v in p["readout"][s]:
                expected.extend(v.to_bytes(2,"big",signed=True))
            for op in range(4):
                expected.extend([encode(i,p["steps"][op][s])]*2)
    assert raw==expected and len(raw)==4096+72*217*16
    return {src.name:digest(src),exe.name:digest(exe)}


def prepare():
    locks=pins()
    p=program()
    code=engine(p,False)
    ref=engine(p,True)
    diff="".join(difflib.unified_diff(BASE.splitlines(True),code.splitlines(True),
                     "a/heracles/engine/search.c","b/heracles/engine/search.c"))
    for dest,text in ((PATCH,diff),(OUT/"joint.h",packed(p)),(OUT/"logical.c",ref)):
        if not dest.exists():
            with dest.open("x") as f:
                f.write(text)
        assert dest.read_text()==text
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as temp:
        target=Path(temp)/"heracles/engine/search.c"
        target.parent.mkdir(parents=True)
        target.write_text(BASE)
        sp.run(["git","apply",PATCH],cwd=temp,check=True)
        assert target.read_text()==code
    (WORK/"logical").mkdir(exist_ok=True)
    (WORK/"logical/search.c").write_text(ref)
    locks.update({f.name:digest(f) for f in (PATCH,OUT/"joint.h",POLICIES,HERE/"compile_depth.py",
                                             HERE/"R18.md",SOURCE/"search.c")})
    return locks|dict(compact=sha(code),logical=sha(ref))


if __name__=="__main__":
    save(OUT/"compiled.json",prepare()|exhaustive(program()))
