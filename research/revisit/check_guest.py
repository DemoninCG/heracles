"""Replay the changed player's own host submissions on a booted Plus.

Keep the prescribed public moves of the historical replay suites even when
the new player chooses differently. No adjudication or strength estimate.
"""

import argparse
from contextlib import closing, ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from compile import HERE,OUT,LIVE,ROOT,build
from run import NET,read,write

sys.path.insert(0,str(ROOT))
from floppy.check import Worker, APPL_ZONE, lab

HOST = OUT/("test.exe" if os.name=="nt" else "test")
READOUT=HERE.parent/"readout"
READER=READOUT/"build"/("readout.exe" if os.name=="nt" else "readout")


def digest(b):
    return hashlib.sha256(b).hexdigest()


@contextmanager
def host(exe,mode,config,cap):
    p = subprocess.Popen([exe,NET,str(cap),mode,config],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                         text=True,bufsize=1)
    try:
        assert p.stdout.readline().strip()=="ready"
        def ask(command):
            p.stdin.write(command+"\n")
            p.stdin.flush()
            answer=p.stdout.readline().strip()
            if not answer:
                raise RuntimeError(command)
            return answer
        yield ask
    finally:
        try:
            p.communicate("quit\n",timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()


def workload(suite):
    if suite=="pilot":
        fens=[lab.START]+[r["fen"]for r in read(LIVE/"pilot.jsonl.gz")]
        return [("pilot",i,16384,[fen],None)for i,fen in enumerate(fens)]
    return lab.groups(lab.MAIN+lab.SPECIAL)


def measure(name,core,suite,readout=False,exe=None,config=None,base=None):
    directory=(base or (READOUT/"build" if readout else OUT))/name
    meta=json.loads((directory/"guest.json").read_text())
    disk=(directory/"guest.dsk").read_bytes()
    assert digest(disk)==meta["disk_sha256"] and len(disk)==819200
    if readout:
        exe=exe or READER
        config=config or READOUT/"build"/f"{name}.lut"
        assert digest(config.read_bytes())==meta["model"]
    else:
        exe=exe or HOST
        config=config or ("tag" if name=="jump" else name)
        if config=="branch":
            path=HERE/"models"/f"{name}.bin"
            config="branch:"+str(path)
    schema=dict(disk=digest(disk),exe=digest(exe.read_bytes()),name=name,core=core,suite=suite)
    if str(config).startswith("branch:"):
        schema["weights"]=digest(Path(config[7:]).read_bytes())
    jobs=workload(suite)
    use_counter=not readout and name!="jump" and "counter" in meta["labels"]
    header=meta["extra"]
    q=meta.get("site") in ("q","firstQ","every")
    trace=[]
    full={}
    with TemporaryDirectory()as d,ExitStack()as pool:
        temp=Path(d)/"test.dsk"
        temp.write_bytes(disk)
        w=pool.enter_context(closing(Worker(str(temp),core=core)))
        clients={}
        assert w.tt_bytes==1<<20
        edge = w.long(header["edge_bank"])
        captures = w.long(header["capture_bank"])
        third = w.long(captures+192*16+128*448)
        assert edge and captures and third
        schema.update(free=w.long(w.long(APPL_ZONE)+12),tt=w.tt_bytes,ready=w.ready,
                      screen=digest(w.screen(Path(d)/"board.pbm")),disk_free=meta["free_bytes"])
        if not readout:
            a,at=header["SECOND"],meta["at"]
            length=meta["code"]+meta["table_bytes"]
            got=b"".join(w._peek_bytes(a+j,min(4096,length-j)) for j in range(0,length,4096))
            assert got==disk[at:at+length]
            patch=b"\x4e\xf9"+a.to_bytes(4,"big")+(b"" if q else b"\x4e\x71")
            assert w._peek_bytes(header["SITE"],len(patch))==patch
        w.new_game()
        assert w.perft(4)[0]==197281
        for key,i,cap,lines,expected in jobs:
            if cap not in clients:
                clients[cap]=pool.enter_context(host(exe,"play" if readout or q else "audit",config,cap))
            ask=clients[cap]
            results=[]
            for line in lines:
                if line.startswith("+"):
                    w.play_move(line[1:])
                    moves.append(line[1:])
                    continue
                if not line.startswith("?"):
                    w.reset_snapshot()
                    w.new_game()
                    assert ask("new")=="ready"
                    fen=line.lstrip("!")
                    moves=[]
                    before=0
                    if line.startswith("!"):
                        assert fen==lab.START
                        continue
                    w.set_fen(fen)
                h=json.loads(ask(fen+"\t"+" ".join(moves)))
                r=w.search(0,0,max_nodes=cap)
                ans=[r[k]for k in ("move","score","depth","nodes","ticks")]
                assert h[:4]==ans[:4],(name,key,i,len(results),fen,moves,h,ans)
                hits=None
                if use_counter:
                    after=w.long(meta["labels"]["counter"])
                    hits=after-before
                    assert hits==h[4 if q else 6],(name,key,i,len(results),fen,moves,h,hits)
                    before=after
                if expected and name in ("jump","tag","original","identity"):
                    assert list(map(str,h[:4]))==expected[len(results)].split()[-4:]
                trace.append([key,i,len(results),*ans,hits])
                results.append(ans)
            if expected:
                assert len(results)==len(expected)
            full[key,i]=results
    parts,total=lab.summary(full)
    assert total["searches"]==(65 if suite=="pilot" else 299)
    schema.update(parts=parts,total=total)
    if use_counter:
        schema["hits"]=sum(r[-1]for r in trace)
    print(name,core,suite,total,"hits",schema.get("hits"),"free",schema["free"],flush=True)
    return [schema,*trace]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+")
    p.add_argument("--build",action="store_true")
    p.add_argument("--readout",action="store_true")
    p.add_argument("--suite",choices=("pilot","suite"),default="pilot")
    p.add_argument("--cores",nargs="+",choices=("jit","interp"),default=["jit"])
    p.add_argument("--save",action="store_true")
    p.add_argument("--exe",type=Path)
    p.add_argument("--config")
    args=p.parse_args()
    if args.build:
        build(HOST)
    for name in args.names:
        for core in args.cores:
            file=(READOUT if args.readout else HERE)/f"{name}-{core}-{args.suite}.jsonl.gz"
            if args.save and file.exists():
                p.error(f"{file} already exists")
            evidence=measure(name,core,args.suite,args.readout,args.exe,args.config)
            if args.save:
                write(file,evidence)
