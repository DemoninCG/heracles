"""One R16 System 6 disk, compared to the two sealed R13 players."""
from base64 import b64encode
from pathlib import Path
import shutil
import subprocess as sp

import chess

from inputs import COST, HERE, OUT, SOURCE, WORK, digest, edit, lab, load, save
from policy import P, compact, pins, sha, write
import disks
import bench
from price_guest import compare

PRIOR=COST/"evidence"
H=lab.HERE.parent
NAME="byte"
DISK=WORK/NAME


def setup():
    locked=pins()|write()
    inherited=disks.pins()
    assert inherited==load(PRIOR/"X-disk.json")["inputs"]
    # Reuse R13's actual guarded compiler and mailbox driver. Adapt only
    # the private build destination, which diff to apply, and byte layout.
    def source(k):
        assert k==NAME
        return P,None,locked["compact"]
    def states(raw):
        assert len(raw)==4096 and max(raw)<=216
        return bench.sha(raw)
    disks.source=source
    disks.WORK=WORK
    bench.states=states
    spec=load(PRIOR/"prefixes.json")
    assert spec["rom"]==digest(Path(bench.ROM_DEFAULT)) and spec["scale"]==.95
    assert spec["histories"]==bench.histories() and spec["caps"]==list(disks.CAPS)
    locked.update({p.name:digest(p) for p in (HERE/"linked.py",PRIOR/"prefixes.json",
                            PRIOR/"X.json.gz",PRIOR/"reduce.json.gz",PRIOR/"X-disk.json")})
    return locked,spec["histories"]


def inspect(locked):
    if not DISK.exists():
        disks.create(NAME)
    manifest=(DISK/"manifest.json").read_text()
    m=load(DISK/"manifest.json")
    assert m["source"]=={**load(lab.X/"manifest.json")["source"],"heracles/engine/search.c":locked["compact"]}
    assert not m["flags"] and all(digest(DISK/f)==h for f,h in m["source"].items())
    assert digest(DISK/"uci")==m["uci"] and digest(DISK/"mac.dsk")==m["disk"]
    disk=(DISK/"mac.dsk").read_bytes()
    assert len(disk)==819200 and disk[:2]==b"LK" and disk[1024:1026]==b"BD" and disk[90:99]==b"\x08Heracles"
    block=int.from_bytes(disk[1044:1048],"big")
    available=int.from_bytes(disk[1058:1060],"big")
    assert block*available==m["free"]>=4096
    build=DISK/"heracles/build"
    bin=(build/"Heracles.bin").read_bytes()
    n=int.from_bytes(bin[87:91],"big")
    assert bin[83:87]==bytes(4) and n and len(bin)==128+((n+127)//128)*128
    elf=build/"cmake/Heracles.code.bin.gdb"
    flags=(build/"cmake/CMakeFiles/Heracles.dir/flags.make").read_text()
    assert flags==load(PRIOR/"linked.json")["X"]["flags"]
    names={"g_mask","g_mailbox","g_ctx","g_eval_tt","search_go"}
    lines=sp.check_output(["nm","-Sn",elf],text=True).splitlines()
    syms={v[3]:[int(v[0],16),int(v[1],16)] for line in lines
          if len(v:=line.split())==4 and v[3] in names}
    assert syms.keys()==names and syms["g_ctx"][1]==0x1c2be+4096 and syms["g_eval_tt"][1]==262144
    log=(DISK/"build.log").read_text().splitlines()
    group,=[s.split(": ",1)[1] for s in log if s.startswith("verified before compilation: ")]
    assert "/heracles-recursive.slice/heracles-recursive-job-" in group
    return dict(inputs=locked,manifest=manifest,free=m["free"],block=block,available=available,
                disk=m["disk"],size=len(disk),startup="Heracles",bytes=n,app=bench.sha(bin[128:128+n]),
                elf=digest(elf),flags=flags,symbols=syms,ram=4096,guarded=group)


def host(histories):
    cmd=[]
    legal=[]
    for _,_,_,moves in histories:
        b=chess.Board()
        cmd.append("!"+b.fen())
        for j,m in enumerate(moves):
            cmd.append("+"+m)
            b.push_uci(m)
            if len(moves)-j in (5,3,1):
                cmd.append(f"? {disks.CAPS[len(legal)%3]} 0")
                legal.append({m.uci() for m in b.legal_moves})
    raw=("\n".join(cmd)+"\n").encode()
    assert bench.sha(raw)==load(PRIOR/"X.json.gz")["host"]["commands"]
    probe=H/"trials/probe.c"
    marker="        move_to_str(res.best_move, move);"
    text=edit(probe.read_text(),marker,"        if (fwrite(g_ctx.reply,1,4096,stderr)!=4096) return 8;\n"+marker)
    dump=WORK/"byte-host.c"
    dump.write_text(text)
    exe=lab.compile_c("state/byte-probe",dump,DISK/"heracles/engine",["-DRELEASE_PROBE"])
    run=sp.run([exe,"0"],input=raw,capture_output=True,check=True)
    logical=WORK/"logical"
    shutil.copyfile(SOURCE/"engine_unity.c",logical/"engine_unity.c")
    ref=lab.compile_c("state/logical-probe",probe,logical,["-I",str(SOURCE),"-DRELEASE_PROBE"])
    check=sp.check_output([ref,"0"],input=raw)
    assert run.stdout==check and len(run.stderr)==4096*len(legal)
    traces=run.stdout.decode().splitlines()
    answers=[]
    cells=[]
    for j,(line,options) in enumerate(zip(traces,legal,strict=True)):
        m,s,d,n=line.split()[-4:]
        assert m in options and 0<int(n)<=disks.CAPS[j%3]
        answers.append([m,int(s),int(d),int(n)])
        data=run.stderr[j*4096:(j+1)*4096]
        assert max(data)<=216
        cells.append(data)
    perft=sp.check_output([DISK/"uci","perft"],text=True)
    assert "11/11 passed, 16675186 total nodes" in perft
    return dict(inputs={p.name:digest(p) for p in (exe,dump,ref,probe)},commands=bench.sha(raw),
                traces=traces,logical=bench.sha(check),perft=perft.splitlines()),answers,cells


def prices(d):
    base={k:load(PRIOR/(k+".json.gz"))["jit"]["turns"] for k in ("X","reduce")}
    ids=[row[0] for row in load(PRIOR/"prefixes.json")["histories"] for _ in range(3)]
    out={}
    for count in (16384,98304):
        keys=[i for i in range(96) if disks.CAPS[i%3]==count]
        ours=[d["jit"]["turns"][i] for i in keys]
        out[count]=dict(ticks=sum(r[4] for r in ours),nodes=sum(r[3] for r in ours),
            contrasts={k:compare(ours,[rows[i] for i in keys],[ids[i] for i in keys]) for k,rows in base.items()})
    result=dict(source=digest(OUT/"byte.json.gz"),budgets=out,heap=min(s[0] for s in d["jit"]["samples"]),
                slack=min(s[1] for s in d["jit"]["samples"]),
                delta=[x[4]-y[4] for x,y in zip(d["interp"]["turns"],d["jit"]["turns"])])
    print(result,flush=True)
    save(OUT/"linked.json",result)


def run():
    locked,histories=setup()
    image=inspect(locked)
    f=OUT/"byte-disk.json"
    if not f.exists():
        save(f,image)
    assert image==load(f)
    print("app, disk free, RAM",image["bytes"],image["free"],image["ram"],flush=True)
    record,answers,cells=host(histories)
    results={core:bench.guest(NAME,core,image,subset,answers,cells)
             for core,subset in (("jit",histories),("interp",histories[:2]))}
    d=dict(disk=digest(f),host=record,images=[b64encode(x).decode() for x in cells],**results)
    save(OUT/"byte.json.gz",d)
    prices(d)


if __name__=="__main__":
    run()
