"""Match played sources, binaries, settings and archive headers to the ledgers."""
import ast
import re
from inputs import BIG, C3, F3, NET, SEARCH, ZRT, archive, check, parse, settings


def assigned(file):
    tree=ast.parse((SEARCH/file).read_text(encoding="utf8"))
    return {s.targets[0].id:s.value for s in tree.body if isinstance(s,ast.Assign)
            and isinstance(s.targets[0],ast.Name)}


def table(node,previous):
    if isinstance(node,ast.Call):
        assert isinstance(node.func,ast.Name) and node.func.id=="dict" and not node.args
        return {k.arg:ast.literal_eval(k.value) for k in node.keywords}
    assert isinstance(node,ast.Dict)
    out={}
    for k,v in zip(node.keys,node.values):
        if k is None:
            assert isinstance(v,ast.Name)
            out.update(previous[v.id])
        else:
            out[ast.literal_eval(k)]=ast.literal_eval(v)
    return out


def main():
    assert __debug__
    settings()
    used={1:["engine.exe"],2:["f2-x1.exe","f2-wise4t.exe"],
          3:["f3-p17g2.exe","f3-wise4t.exe"],4:["f4-p17g2.exe"]}
    for i,names in used.items():
        raw=(SEARCH/f"F{i}-inputs.txt").read_bytes()
        text=raw.decode("utf16" if raw[:2]==b"\xff\xfe" else "utf8")
        fingerprints={n:s.lower() for s,n in (r.split()[:2] for r in text.splitlines() if r.strip())}
        path=SEARCH/"build"/f"engine-F{i}.c" if i<4 else SEARCH/"engine.c"
        check(path,fingerprints["engine.c"])
        for n in names: check(SEARCH/"build"/n,fingerprints[n])
        if i==3:
            check(ZRT,fingerprints["zrt_eval_v2.h"])
            check(SEARCH/"dev2.jsonl.gz",fingerprints["dev2.jsonl.gz"])
    net_copy=SEARCH/"build/net-X2_WISE_P17_G2"
    assert (net_copy/"nnue_data_v33.h").read_bytes()==NET.read_bytes()
    assert (net_copy/"nnue_other.c").read_bytes()==(BIG.parents[1]/"heracles/engine/nnue.c").read_bytes()
    parsed=assigned("factorial.py")
    players={}
    for tag in ("C1","C2","C3"):
        players[tag]=table(parsed[tag],players)
        header=archive(tag)[0]
        a=parse(header["a"])
        exe=a.pop("exe","engine")
        assert a==players[tag]
        assert exe==dict(C1="engine",C2="f2-wise4t",C3="f3-p17g2")[tag]
        print(tag,exe,len(a),"overrides confirmed")
    assert players["C3"]==C3
    assert ast.unparse(assigned("foreign.py")["PLAYERS"])==(
        "{'3.6': ('f2-x1', {'rc': 0}), 'C2': ('f3-wise4t', factorial.C2), 'C3': ('f3-p17g2', factorial.C3)}")
    def defaults(path):
        return {n:int(v) for n,v in re.findall(r"\bP\((\w+),\s*(-?\d+)\)",path.read_text(encoding="utf8"))}
    before,now=defaults(F3),defaults(SEARCH/"engine.c")
    assert len(before)==73 and now==dict(before,gl=256,gm=256,gh=256,ol=0,om=0,oh=0,qmc=0)
    print("F1-F4 source and selected binary hashes, network copy, opponent mapping and 73 defaults passed.")


if __name__=="__main__":
    main()
