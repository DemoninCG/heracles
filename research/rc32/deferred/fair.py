"""Archived verification of guest decisions. Excluded from design selection."""
import argparse
import hashlib
import json
import subprocess
from host import SRC, OUT, R, ROOT, sha, snapshot
from suite import groups, reference
from port import FLAGS


def simple(gs):
    """Unedited 3.6 Simple, its own UCI trace driver, its published Makefile flags."""
    engine=SRC/"engine"
    source=SRC/"simple"
    exe=OUT/"simple.exe"
    files=[source/name for name in ("uci.c","search.c","history.c","evaluation.c")]
    files+=[engine/name for name in ("board.c","movegen.c","tt.c")]
    for p in files:
        original=(R/"simple" if p.parent==source else ROOT/"heracles/engine")/p.name
        assert sha(p)==sha(original),p
    subprocess.run(["gcc","-O2","-std=c11","-Wall","-Wextra","-I",engine,*FLAGS.split(),*files,"-o",exe],check=True)
    cmd=[]
    for _,_,cap,lines,_ in gs:
        cmd.append("ucinewgame")
        moves=[]
        for line in lines:
            if line[0]=="+": moves.append(line[1:]); continue
            if line[0]!="?": fen=line.lstrip("!")
            if line.startswith("!"): continue
            cmd.append("position fen "+fen+(" moves "+" ".join(moves) if moves else ""))
            cmd.append(f"go nodes {cap}")
    result=subprocess.run([exe,"--trace"],input="\n".join([*cmd,"quit",""]),text=True,capture_output=True)
    if result.returncode: raise RuntimeError(result.stderr[-300:])
    rows=[]
    for text in result.stderr.splitlines():
        move,score,depth,counts=text.split()[-4:]
        rows.append([move,int(score),int(depth),int(counts)])
    return rows


def audit(panel,versions):
    snapshot()
    gs=list(groups(panel))
    control=simple(gs)
    h=reference(gs,"H")
    rc=reference(gs)
    assert control==h,"3.6 Simple and H disagree"
    assert len(control)==len(rc)==sum(len(g[-1]) for g in gs)
    report={"panel":panel,"driver":sha(SRC/"pol_ram.exe"),"requests":len(control)}
    if panel in ("warm","prefix"):
        assert rc==[r for g in gs for r in g[-1]]
    else:
        assert h==[r for g in gs for r in g[-1]]
    print("3.6 Simple = H,",len(h),"searches; candidate",len(rc),"searches. Identical cap per request.")
    for tag in versions:
        path=OUT/f"{tag}-{panel}-jit.json"
        doc=json.loads(path.read_text())
        disk={"system":ROOT/"heracles/releases/3.6/Heracles-3.6.dsk",
              "control":ROOT/"floppy/Heracles-3.6-minimal.dsk"}.get(tag,OUT/tag/"minimal.dsk")
        assert sha(disk)==doc["sha"]
        rows=doc["rows"]
        assert [r[:2] for r in rows]==[[name,i] for name,i,_,_,exp in gs for _ in exp]
        replies=[r[2:-1] for r in rows]
        assert replies==(h if tag in ("system","control") else rc),tag
        fingerprint=hashlib.sha256(json.dumps(replies,separators=(",",":")).encode()).hexdigest()
        report[tag]=dict(disk=doc["sha"],decisions=fingerprint,counts=sum(r[-2] for r in rows),ticks=sum(r[-1] for r in rows))
        print(tag,report[tag])
    (OUT/f"fair-{panel}.json").write_text(json.dumps(report,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("panel",choices=("warm","prefix","main","special"))
    p.add_argument("versions",nargs="+",choices=("control","system","rc","fast","fastlut"))
    args=p.parse_args()
    audit(args.panel,args.versions)
