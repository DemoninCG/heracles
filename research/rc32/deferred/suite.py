"""Deferred guest checks. Excluded from design selection."""
import argparse
from contextlib import closing
import hashlib
import json
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from host import HERE, OUT, ROOT, SRC, archive, sha
from port import FLAGS, SYSTEM, prepare

sys.path.insert(0,str(ROOT/"floppy"))
from check import Worker, lab
from link import Elf, link


def groups(panel):
    if panel in ("warm","prefix"):
        cap,cmd,expected=archive(65,0,4)
        for g in range(8):
            i=cmd.index("new")+1
            size=12 if panel=="warm" else 2
            items=cmd[i:i+size]
            assert "new" not in items
            lines=["!"+items[0].split("\t")[0]]
            past=[]
            for x in items:
                history=x.partition("\t")[2].split()
                assert history[:len(past)]==past
                lines.extend("+"+m for m in history[len(past):])
                lines.append("?")
                past=history
            yield "warm",g,cap,lines,[r[:4] for r in expected[i:i+size]]
            cmd,expected=cmd[i:],expected[i:]
        return
    # Exclude the reserved suite before decoding any positions or results.
    s=(lab.HERE/"results/suites-x1.json").read_text()
    public=json.loads(s[:s.index(', {"key": "second"')]+s[s.index(', {"key": "special-64"'):])
    lab.suites=lambda:public
    keys=("ordinary","late") if panel=="main" else lab.SPECIAL
    for name,i,cap,lines,rows in lab.groups(keys):
        if panel=="smoke" and (i>2 or cap==64): continue
        if panel=="subset" and i>=4: continue
        if panel=="spot" and (i or cap!=1024): continue
        want=[r.split()[-4:] for r in rows]
        yield name,i,cap,lines,[[r[0],*map(int,r[1:])] for r in want]


def native(tag,gs,dump=None):
    tree=OUT/tag
    if not tree.exists(): prepare(tag)
    exe=tree/"probe.exe"
    cmd=["gcc","-std=gnu11","-O3","-fwrapv","-march=native",*FLAGS.split(),"-I",tree/"engine",
         HERE/"probe.c","-static","-Wl,--stack,33554432","-o",exe]
    build_id=hashlib.sha256(repr(cmd).encode()+b"".join(p.read_bytes() for p in
                [HERE/"probe.c",*sorted((tree/"engine").glob("*.[ch]"))])).hexdigest()
    cache=tree/"probe.id"
    if not (exe.is_file() and cache.is_file() and cache.read_text()==build_id):
        subprocess.run(cmd,check=True)
        cache.write_text(build_id)
    commands=[]
    for _,_,cap,lines,_ in gs:
        commands.append("new")
        for line in lines:
            if line[0]=="!": commands.append(line[1:])
            elif line[0]=="+": commands.append(line)
            else:
                if line[0]!="?": commands.append(line)
                commands.append(f"?{cap}")
    out=subprocess.run([exe,*([dump] if dump else [])],input="\n".join(commands)+"\n",capture_output=True,text=True)
    if out.returncode: raise RuntimeError(out.stderr or out.returncode)
    return [json.loads(line) for line in out.stdout.splitlines()]


def reference(gs,mode="H+RC32+E"):
    bycap={}
    for name,i,cap,lines,_ in gs:
        cmd=bycap.setdefault(cap,[])
        cmd.append(("new",None))
        past=[]
        for line in lines:
            if line[0]=="+": past.append(line[1:]); continue
            if line[0]!="?": fen=line.lstrip("!")
            if line[0]=="!": continue
            cmd.append((fen+("\t"+" ".join(past) if past else ""),(name,i)))
    results={}
    for cap,cmd in bycap.items():
        out=subprocess.run([SRC/"pol_ram.exe",str(cap),mode],
                           input="\n".join([*(x for x,_ in cmd),"quit",""]),text=True,capture_output=True,check=True)
        lines=out.stdout.splitlines()
        assert lines[0]=="ready" and len(lines)==len(cmd)+1
        for line,(_,k) in zip(lines[1:],cmd):
            if k: results.setdefault(k,[]).append(json.loads(line)[:4])
    return [r for name,i,*_ in gs for r in results[name,i]]


def guest(w,gs,expected,diag=None):
    rows=[]
    totals=[0]*12
    for name,i,cap,lines,_ in gs:
        w.reset_snapshot()
        w.new_game()
        for line in lines:
            if line[0]=="+": w.play_move(line[1:]); continue
            if line[0]!="?": w.set_fen(line.lstrip("!"))
            if line[0]=="!": continue
            r=w.search(0,0,max_nodes=cap)
            reply=[r[k] for k in ("move","score","depth","nodes")]
            if reply!=expected[len(rows)]:
                raise RuntimeError(f"{name}/{i} row {len(rows)}: guest {reply}, C {expected[len(rows)]}, {w.get_fen()}")
            rows.append([name,i,*reply,r["ticks"]])
        if diag:
            stats=struct.unpack(">12I",w._peek_bytes(diag,48))
            totals=[a+b for a,b in zip(totals,stats)]
    assert len(rows)==len(expected)
    if diag:
        names="read main teach qscore order quiet_up quiet_down frontier miss network lists zero".split()
        counts=sum(r[-2] for r in rows)
        print("Counters",dict(zip(names,totals)))
        print("Rate per count",dict(zip(names,[round(x/counts,5) for x in totals])))
    return rows


def symbol_addresses(w,tree):
    # Recompute the fixed-address loader's separate DATA and BSS relocations.
    raw=(tree/"cmake/Heracles.code.bin.gdb").read_bytes()
    start=Elf((tree/"floppy/build/start.o").read_bytes())
    head=len(start.body[start.section(".text")])
    image,_,_,_=link(raw,0x4e04,head)
    tail=json.loads((tree/"minimal.json").read_text())["image_bytes"]-len(image)
    _,_,lookup,_=link(raw,0x4e04,head,tail)
    assert lookup("g_mailbox")==w.mb_addr
    sizes={sym[0]:sym[2] for sym in Elf(raw).symbols}
    return lookup,sizes


def verify_tables(w,tree,dump):
    lookup,sizes=symbol_addresses(w,tree)
    data=dump.read_bytes()
    for name in ("correction","continuation","g_eval_tt"):
        address,size=lookup(name),sizes[name]
        # Sample every nonzero word and evenly spaced clean words on this short test.
        ref=struct.pack(">"+str(size//2)+"H",*struct.unpack("<"+str(size//2)+"H",data[:size]))
        data=data[size:]
        checked=0
        for start in range(0,size,256):
            part=ref[start:start+256]
            if any(part) or start%4096==0:
                got=w._peek_bytes(address+start,len(part))
                if got!=part:
                    k=next(i for i,(a,b) in enumerate(zip(got,part)) if a!=b)
                    raise ValueError(f"{name} byte {start+k}: guest {got[k]} C {part[k]}")
                checked+=len(part)
        print(name,size,"bytes, verified",checked,flush=True)
    assert not data


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("tag",choices=("control","system","rc","lut","diag","fast","fastlut","packed","proof"))
    parser.add_argument("panel",choices=("spot","smoke","special","main","warm","prefix","subset"))
    parser.add_argument("--core",choices=("jit","interp"),default="jit")
    parser.add_argument("--host",action="store_true")
    opt=parser.parse_args()
    gs=list(groups(opt.panel))
    ctl=opt.tag in ("control","system")
    tree=OUT/opt.tag
    gold=[r for g in gs for r in g[-1]]
    dump=tree/"spot.bin" if opt.panel=="spot" and not ctl else None
    ref=native("control" if ctl else opt.tag,gs,dump)
    if ctl and opt.panel in ("warm","prefix"): want=ref
    elif ctl or opt.panel in ("warm","prefix"): want=gold
    else: want=reference(gs)
    assert len(want)==len(ref)
    for j,(r,e) in enumerate(zip(ref,want)):
        if r!=e: raise ValueError(f"row {j}: native {r}, expected {e}")
    print(opt.tag,opt.panel,"native matched",len(ref),"searches",flush=True)
    if opt.host: return
    disk=SYSTEM if opt.tag=="system" else tree/"minimal.dsk"
    if opt.tag=="control":
        disk=ROOT/"floppy/Heracles-3.6-minimal.dsk"
        assert sha(disk).startswith("4e9add712c05479f")
    with TemporaryDirectory(dir=OUT) as tmp:
        copy=shutil.copyfile(disk, str(tmp)+"/work.dsk")
        with closing(Worker(copy,core=opt.core)) as w:
            print("Boot",w.ready,"TT",w.tt_bytes,"disk",sha(disk)[:16],flush=True)
            assert w.tt_bytes==1048576
            if not ctl:
                lookup,_=symbol_addresses(w,tree)
                bank=w.long(lookup("capture_bank"))
                print("Accelerators (edge/capture/third)",w.long(lookup("edge_bank")),
                      bank,w.long(bank+192*16+128*448) if bank else 0,flush=True)
            if opt.tag=="diag":
                print("Memory:",struct.unpack(">11I",w._peek_bytes(w.mb_addr+0xc4,44)),flush=True)
            if opt.tag=="proof":
                checked=w.perft(100)[0]
                assert checked==78050,checked
                print("Guest arithmetic: 76,001 quiet divisions and 2,049 six-cell blends passed",flush=True)
                w.reset_snapshot()
            if opt.panel in ("special","smoke"):
                w.new_game()
                assert w.perft(3)[0]==8902
            rows=guest(w,gs,ref,lookup("rc_stats") if opt.tag=="diag" else None)
            if dump: verify_tables(w,tree,dump)
    log=OUT/f"{opt.tag}-{opt.panel}-{opt.core}.json"
    log.write_text(json.dumps({"sha":sha(disk),"rows":rows},indent=1))
    for group in [*dict.fromkeys(row[0] for row in rows),"all"]:
        sub=[r for r in rows if group=="all" or r[0]==group]
        ticks=sum(r[-1] for r in sub)
        counts=sum(r[-2] for r in sub)
        print(opt.tag,opt.panel,opt.core,group,len(sub),counts,ticks,round(ticks*123728/counts,2),"clocks/count",flush=True)


if __name__=="__main__": main()
