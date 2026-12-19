"""R13 fixed-count replay: host iteration traces, target timings and state images."""
from base64 import b64encode
from pathlib import Path
import shutil
import struct
import subprocess as sp
import sys
import tempfile

import chess

from disks import (ARMS, CAPS, EXACT, FROZEN, H, HERE, OUT, WORK, digest, edit,
                   inspect, lab, load, path, pins, save, scope, sha)

sys.path.insert(0,str(H/"match"))
from mac_driver import HeraclesMacWorker, ROM_DEFAULT


def histories():
    old={tuple(r[:3]):r[3].split() for r in load(lab.DATA/"check.json.gz")}
    result=[]
    for i,l,j,_ in load(FROZEN/"turns.json.gz")["rows"]:
        if i%16:
            continue
        seq=old[i,l,j+4]
        assert old[i,l,j]==seq[:-4] and old[i,l,j+2]==seq[:-2]
        result.append([i,l,j,seq])
    assert [(i,l) for i,l,_,_ in result]==[(i,l) for i in range(768,1024,16) for l in range(2)]
    return result


def states(data):
    """Canonical common part (values and tags); check U against live cells."""
    if not data:
        return None
    width=len(data)//64
    assert width in (192,224)
    core=bytearray()
    for row in range(64):
        buf=data[row*width:(row+1)*width]
        core.extend(buf[:192])
        values=struct.unpack(">64h",buf[:128])
        tags=buf[128:192]
        assert all(abs(x)<=8000 and (tag or not x) for x,tag in zip(values,tags))
        if width==224:
            upper=struct.unpack(">16h",buf[192:])
            assert min(upper)>=0 and max(upper)<=8000
            assert all(x<=upper[tag>>4] for x,tag in zip(values,tags))
    return sha(core)


def host(k,images,jobs):
    d=path(k)
    script=H/"trials/probe.c"
    size=images["ram"]
    if size:
        marker="        move_to_str(res.best_move, move);"
        dump="""
        for (unsigned i=0;i<64;i++) {
            const ReplyRow *r=&g_ctx.reply[i];
            for (int j=0;j<64;j++) {
                uint16_t x=(uint16_t)r->value[j];
                putc(x>>8,stderr);
                putc(x&255,stderr);
            }
            if (fwrite(r->tag,1,64,stderr)!=64) return 8;
"""
        if size==14336:
            dump+="""
            for (int j=0;j<16;j++) {
                uint16_t x=(uint16_t)r->upper[j];
                putc(x>>8,stderr);
                putc(x&255,stderr);
            }
"""
        body=edit(script.read_text(),marker,dump+"        }\n"+marker)
        script=WORK/(k+"-host.c")
        script.write_text(body)
    exe=lab.compile_c("cost/"+k+"-probe",script,d/"heracles/engine",["-DRELEASE_PROBE"])
    commands=[]
    boards=[]
    for i,leg,j,moves in jobs:
        b=chess.Board()
        commands.append("!"+b.fen())
        for n,m in enumerate(moves):
            b.push_uci(m)
            commands.append("+"+m)
            rem=len(moves)-1-n
            if rem in (4,2,0):
                boards.append(b.copy(stack=False))
                commands.append(f"? {CAPS[2-rem//2]} 0")
    res=sp.run([exe,"0"],input=("\n".join(commands)+"\n").encode(),capture_output=True,check=True)
    traces=res.stdout.decode().splitlines()
    assert len(boards)==len(traces)==len(jobs)*3 and len(res.stderr)==size*len(traces)
    answers=[]
    cells=[]
    for n,(b,line) in enumerate(zip(boards,traces,strict=True)):
        u,s,d,w=line.split()[-4:]
        assert chess.Move.from_uci(u) in b.legal_moves and 0<int(w)<=CAPS[n%3]
        answers.append([u,int(s),int(d),int(w)])
        cells.append(res.stderr[n*size:(n+1)*size])
    perft=sp.check_output([path(k)/"uci","perft"],text=True)
    assert "11/11 passed, 16675186 total nodes" in perft
    record=dict(script=digest(script),exe=digest(exe),commands=sha(("\n".join(commands)+"\n").encode()),
                traces=traces,perft=perft.splitlines(),states=[states(x) for x in cells])
    return record,answers,cells


def read(mac,addr,n):
    assert not addr%2 and 0<addr<=addr+n<=4194304
    return b"".join(mac._peek_bytes(addr+j,min(4096,n-j)) for j in range(0,n,4096))


def play(mac,images,jobs,answers,cells):
    group=Path(f"/proc/{mac.proc.pid}/cgroup").read_text().strip()
    assert group==scope()
    syms=images["symbols"]
    slide=mac.mb_addr-syms["g_mailbox"][0]
    addr=slide+syms["g_ctx"][0]+syms["g_ctx"][1]-images["ram"]
    def word(x):
        return int.from_bytes(read(mac,x,4),"big")
    assert mac.tt_bytes==2097152 and word(slide+syms["g_mask"][0])==131071
    zone,limit,top=map(word,(0x118,0x130,0x908))
    assert zone<word(zone)<=limit<top<4194304
    output=[]
    samples=[]
    for i,leg,j,moves in jobs:
        mac.reset_snapshot()
        mac.new_game()
        before=read(mac,limit,top-limit)
        assert not any(read(mac,addr,images["ram"]))
        for n,m in enumerate(moves):
            mac.play_move(m)
            rem=len(moves)-1-n
            if rem not in (4,2,0):
                continue
            idx=len(output)
            cap=CAPS[idx%3]
            result=mac.search(0,0,max_nodes=cap)
            row=[result[f] for f in ("move","score","depth","nodes","ticks")]
            assert row[:4]==answers[idx],(i,leg,j,idx,row,answers[idx])
            data=read(mac,addr,images["ram"])
            assert data==cells[idx],(i,leg,j,idx,sha(data),sha(cells[idx]))
            assert states(data)==states(cells[idx])
            output.append(row)
            stack=read(mac,limit,top-limit)
            slack=next((q for q,(a,b) in enumerate(zip(before,stack)) if a!=b),len(before))
            free=word(zone+12)
            assert free>=196608 and slack>=16384
            samples.append([free,slack,sha(data)])
    assert len(output)==len(jobs)*3
    return dict(group=group,tt=mac.tt_bytes,eval_cache=syms["g_eval_tt"][1],
                stack=top-limit,samples=samples,turns=output)


def guest(k,core,images,jobs,answers,cells):
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        private=Path(shutil.copyfile(path(k)/"mac.dsk",Path(tmp)/"private.dsk"))
        assert digest(private)==images["disk"]
        w=HeraclesMacWorker(str(private),core=core,clock_scale=.95)
        try:
            return play(w,images,jobs,answers,cells)
        finally:
            w.close()


def run(k,locks,jobs):
    f=OUT/(k+"-disk.json")
    image=load(f)
    assert image==dict(inputs=locks,**inspect(k))
    record=OUT/(k+".json.gz")
    inputs=dict(disk_record=digest(f),script=digest(HERE/"bench.py"),histories=digest(OUT/"prefixes.json"))
    if record.exists():
        assert load(record)["inputs"]==inputs
        return
    check,answers,cells=host(k,image,jobs)
    if k in EXACT:
        other=load(OUT/(EXACT[k]+".json.gz"))["host"]
        assert other["traces"]==check["traces"]
        if k!="shadow":
            assert other["states"]==check["states"]
    results={}
    for core,subset in (("jit",jobs),("interp",jobs[:2])):
        found=guest(k,core,image,subset,answers,cells)
        results[core]=found
        print(k,core,len(found["turns"]),"ticks by turn:",
              [sum(row[4] for row in found["turns"][j::3]) for j in range(3)],flush=True)
    save(record,dict(inputs=inputs,host=check,images=[b64encode(x).decode() for x in cells],**results))


if __name__=="__main__":
    locks=pins()
    rom=digest(Path(ROM_DEFAULT))
    assert rom=="dd908e2b65772a6b1f0c859c24e9a0d3dcde17b1c6a24f4abd8955846d7895e7"
    jobs=histories()
    spec=dict(caps=list(CAPS),histories=jobs,rom=rom,scale=.95,source=digest(FROZEN/"turns.json.gz"))
    dest=OUT/"prefixes.json"
    if not dest.exists():
        save(dest,spec)
    assert load(dest)==spec
    for k in ARMS:
        run(k,locks,jobs)
