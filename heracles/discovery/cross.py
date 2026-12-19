#!/usr/bin/env python3
"""D30: strict Max Plus and independent MAME timing at identical work."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from timed import (HERE, HOME, MAXPLUS_DEFAULT, OUT, PILOT, ROM_DEFAULT,
                   digest, load, save)
from reference import GOLDEN, HeraclesMacWorker, guest_check, late_lines
from edge_result import diff

DATA = PILOT/"cross"
LOCK = PILOT/"cross.md"
LUA = HERE/"cross.lua"
MAME = Path("/usr/bin/mame")
RECORD = dict(R=PILOT/"ref-jit.json", Q=PILOT/"edges/Q-jit.json")
SUITES = ("ordinary","64","1024","16384","late")
INDICES = dict(ordinary=[0,8,16,24,32,33,34],late=[0,1,2,48,49,50])
STRICT = ["--rom",ROM_DEFAULT,"--disk","mac.dsk","--core","jit","--clock-scale","0.95","--ctl"]
EXTERNAL = ["macplus","-noreadconfig","-video","none","-sound","none","-skip_gameinfo",
            "-nothrottle","-rompath",".","-ram","4M","-bios","v3","-kbd","","-flop1",
            "mac.dsk","-autoboot_script","cross.lua","-seconds_to_run","5000"]
# From the pinned Q ELF. Check relocation before use.
BANK = 0xe4754-0x23660


def workloads():
    golden = load(GOLDEN/"builds.json")["SprintAD"]
    assert digest(GOLDEN/"SprintAD.json")==golden["reference"]
    assert digest(GOLDEN/"late.json")==golden["late"]
    suites = load(GOLDEN/"SprintAD.json")["suites"]
    late = load(GOLDEN/"late.json")
    suites.append(dict(nodes=102400,lines=late_lines([m.split() for m in late["moves"]]),
                       **late["SprintAD"]))
    return dict(zip(SUITES,suites,strict=True))


def subset():
    jobs,expected = [],[]
    for suite,w in workloads().items():
        if suite not in INDICES:
            continue
        # Keep whole chains, including the initial !start and all intervening moves.
        assert w["nodes"]==102400
        n = 0
        for line in w["lines"]:
            if line!="?" and not line.startswith("+"):
                active = n in INDICES[suite]
                if active:
                    jobs.append((4,0))
                    if not line.startswith("!"):
                        jobs.append((1,line))
            if line.startswith("+"):
                if active:
                    jobs.append((2,line[1:]))
            elif not line.startswith("!"):
                assert active==(n in INDICES[suite])
                if active:
                    jobs.append((3,w["nodes"]))
                    expected.append((len(jobs),w["host"][n].split()[-4:]))
                n += 1
        assert n==len(w["host"])
    assert len(expected)==13
    return jobs,expected


def manifest(tag):
    cfg = load(RECORD[tag[0]])
    strict = tag.endswith("-strict")
    fixed = load(PILOT/"clock-control.bill")["manifest"]["files"]
    h = {Path(f).name:v for f,v in fixed.items()}
    files = [LOCK,Path(__file__),LUA,RECORD[tag[0]],PILOT/"edges/result.json",
             GOLDEN/"SprintAD.json",GOLDEN/"late.json",HOME/"trials/reference.py",
             HOME/"match/mac_driver.py",HERE/"edge_result.py"]
    return dict(tag=tag,arm=cfg["name"],disk=cfg["disk"],rom=h["vMac.ROM"],
                executable=h["maxplus"] if strict else
                "f9a7b566ec6c146ff20f8f79140d99bb30bff4a14890170092a208e568f27267",
                args=STRICT if strict else EXTERNAL,settle=None if strict else 157 if tag=="R37" else 120,
                bank=BANK if tag[0]=="Q" else 0,files={f.name:digest(f) for f in files})


class Strict(HeraclesMacWorker):
    def __init__(self,disk,cfg):
        self.disk_path = str(disk)
        cmd = [MAXPLUS_DEFAULT,*cfg["args"]]
        cmd[cmd.index("mac.dsk")] = str(disk)
        self.proc = subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE,text=True,bufsize=1)
        self._boot_and_find()
        if cfg["bank"]:
            ptr = int.from_bytes(self._peek_bytes(self.mb_addr+cfg["bank"],4),"big")
            assert 0<ptr<=4194304-588288 and not ptr%2
        self.answers = []

    def search(self,*args,**kwargs):
        a = super().search(*args,**kwargs)
        self.answers.append([str(a[k]) for k in ("move","score","depth","nodes")]+[a["ticks"]])
        return a


def strict(disk,cfg):
    rows = {}
    for suite,w in workloads().items():
        mac = Strict(disk,cfg)
        guest_check(cfg["arm"],w["lines"],w["nodes"],w["host"],mac)
        rows[suite] = mac.answers
    return rows


def commands(cfg):
    jobs,_ = subset()
    text = ",\n".join("{%d,%s}"%(cmd,json.dumps(arg)) for cmd,arg in jobs)
    return "return {\n"+text+"\n}, %d, %d\n"%(cfg["settle"],cfg["bank"])


def mame(disk,cfg):
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        d = Path(tmp)
        chip = d/"macplus"
        chip.mkdir()
        rom = Path(ROM_DEFAULT).read_bytes()
        assert len(rom)==131072
        for i,f in enumerate(("342-0341-c.u6d","342-0342-b.u8d")):
            (chip/f).write_bytes(rom[i::2])
        shutil.copyfile(disk,d/"mac.dsk")
        shutil.copyfile(LUA,d/LUA.name)
        (d/"commands.lua").write_text(commands(cfg))
        env = dict(os.environ,HOME=tmp,SDL_VIDEODRIVER="dummy",SDL_AUDIODRIVER="dummy")
        proc = subprocess.run([MAME,*cfg["args"]],cwd=d,env=env,capture_output=True,
                              text=True,timeout=1800)
        return dict(code=proc.returncode,stdout=proc.stdout,stderr=proc.stderr)


def parse(row):
    cfg,raw = row["manifest"],row["raw"]
    if cfg["tag"].endswith("-strict"):
        out = {}
        for k,w in workloads().items():
            for h,r in zip(w["host"],raw[k],strict=True):
                assert h.split()[-4:]==r[:4] and len(r)==5
            out[k] = [r[4] for r in raw[k]]
        assert sum(map(len,out.values()))==203
        return out
    jobs,expected = subset()
    assert raw["code"]==0 and "FAIL" not in raw["stdout"] and not raw["stderr"]
    lines = [s.split() for s in raw["stdout"].splitlines() if s and not s.startswith("Average speed:")]
    assert lines[0][0]=="BOOT" and lines[-1]==["DONE",str(len(jobs))]
    frame,tick,mb,tt,bank = map(int,lines[0][1:])
    assert tt==1572864 and 0<mb<4194304 and bool(bank)==bool(cfg["bank"])
    if bank:
        assert 0<bank<=4194304-588288 and not bank%2
    ticks,delivery,drift = [],[],[]
    last = frame+cfg["settle"]
    for r,(i,answer) in zip(lines[1:-1],expected,strict=True):
        assert r[:6]==["SEARCH",str(i),*answer],(r,i,answer)
        inner,start,end,a,b,p = map(int,r[6:])
        assert last<=a<b and tick<=start<=end and end-start>=inner>0 and p==bank
        last,tick = b,end
        ticks.append(inner)
        delivery.append(end-start-inner)
        drift.append(b-a-(end-start))
    return dict(ordinary=ticks[:7],late=ticks[7:],delivery=delivery,frame_minus_ticks=drift)


def run(tag):
    DATA.mkdir(exist_ok=True)
    target = DATA/(tag+".json")
    assert not target.exists()
    cfg = manifest(tag)
    src = OUT/cfg["arm"]
    disk = src/"mac.dsk"
    assert digest(disk)==cfg["disk"] and disk.stat().st_size==819200
    assert digest(Path(ROM_DEFAULT))==cfg["rom"]
    assert load(PILOT/"edges/result.json")["development"]=="d28-Q"
    if cfg["bank"]:
        elf = src/"heracles/build/cmake/Heracles.code.bin.gdb"
        assert digest(elf)==load(RECORD["Q"])["elf"]
        syms = subprocess.check_output(["nm","-Sn",elf],text=True).splitlines()
        names = {s[3]:int(s[0],16) for line in syms if len(s:=line.split())==4}
        assert names["edge_bank"]-names["g_mailbox"]==BANK
    engine = strict if tag.endswith("-strict") else mame
    assert digest(Path(MAXPLUS_DEFAULT) if engine==strict else MAME)==cfg["executable"]
    t0 = time.monotonic()
    raw = engine(disk,cfg)
    r = dict(manifest=cfg,raw=raw,seconds=round(time.monotonic()-t0,3))
    save(target,r)
    assert digest(disk)==cfg["disk"] and manifest(tag)==cfg
    data = parse(r)
    print(tag,{k:sum(v) for k,v in data.items()},r["seconds"],"s")


TAGS = ("R","Q","R37","R-strict","Q-strict")


def result():
    evidence,observed = {},{}
    for tag in TAGS:
        file = DATA/(tag+".json")
        evidence[tag] = digest(file)
        row = load(file)
        assert row["manifest"]==manifest(tag)
        observed[tag] = parse(row)
    base = {k:load(p)["ticks"] for k,p in RECORD.items()}
    held = {a:{s:[b[s][i] for i in indices] for s,indices in INDICES.items()} for a,b in base.items()}
    record = {}
    for s in INDICES:
        def gains(r,q):
            return dict(R=sum(r),Q=sum(q),**diff(r,q))
        prod = gains(base["R"][s],base["Q"][s])
        full = gains(observed["R-strict"][s],observed["Q-strict"][s])
        subset_prod = gains(held["R"][s],held["Q"][s])
        external = gains(observed["R"][s],observed["Q"][s])
        aa = diff(observed["R"][s],observed["R37"][s])
        strict_delta = full["percent"]-prod["percent"]
        delta = external["percent"]-subset_prod["percent"]
        ok = (full["percent"]>0 and external["percent"]>2*abs(aa["percent"])
              and max(abs(delta),abs(strict_delta))<=.5)
        record[s] = dict(production=prod,strict=full,subset_production=subset_prod,
                         external=external,aa=aa,strict_pp=strict_delta,external_pp=delta,passed=ok)
    fit = sum(observed["R"]["ordinary"][:4])/sum(held["R"]["ordinary"][:4])
    errors = {}
    for a in RECORD:
        for s in INDICES:
            start = 4 if a=="R" and s=="ordinary" else 0
            pairs = list(zip(held[a][s][start:],observed[a][s][start:],strict=True))
            errors[a+"_"+s] = [sum(abs(k*x-y) for x,y in pairs) for k in (1,fit)]
    old,new = [sum(z) for z in zip(*errors.values())]
    keep = new<=old/2 and all(v[1]<=v[0] for k,v in errors.items() if k.endswith("_late"))
    return dict(evidence=evidence,measurements=record,ranking=all(d["passed"] for d in record.values()),
                frames={k:{f:observed[k][f] for f in ("delivery","frame_minus_ticks")}
                        for k in ("R","Q","R37")},
                fit=fit,errors=errors,total=[old,new],keep_factor=keep)


if __name__=="__main__":
    if not __debug__ or len(sys.argv)>2:
        raise SystemExit("cross.py [R|Q|R37|R-strict|Q-strict|result] with assertions")
    if sys.argv[1:] and sys.argv[1] in TAGS:
        run(sys.argv[1])
    else:
        assert sys.argv[1:] in ([],["result"])
        r = result()
        if sys.argv[1:]:
            save(DATA/"result.json",r)
        else:
            assert r==load(DATA/"result.json")
        print(r)
