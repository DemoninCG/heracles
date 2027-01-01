"""Build the 68000 cache-hit experiment from the unmodified release ELF.

Reserve a raw region for a small subroutine after the initialized data.
Build the packed template once per capacity; entries in the new region are
copied by the same startup loop as the ordinary precompressed arrays.
"""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OUT = HERE/"build"
ROOT = HERE.parents[1]
MAC = ROOT/"heracles/mac"
FLOPPY = ROOT/"floppy"
sys.path.insert(0,str(FLOPPY))
spec = importlib.util.spec_from_file_location("minimal", FLOPPY/"build.py")
minimal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(minimal)
LINK, RELOCATE, ELF = minimal.link, minimal.relocate, minimal.Elf
RELEASE = minimal.RELEASE/"Heracles-3.6.elf"
ORIGINAL = minimal.RELEASE/"Heracles-3.6.dsk"
ASSEMBLER_SHA = "49fb7f41a35986daea8ea732740e881459cc29ed0f052a5cb6998f1bd6e8f113"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def object_code(folder,name,source):
    assembler = os.environ.get("M68K_AS") or shutil.which("m68k-elf-as") or shutil.which("m68k-linux-gnu-as")
    if not assembler:
        assembler=HERE.parent/"live/build/m68k-as.exe"
        if not assembler.exists() or sha(assembler.read_bytes())!=ASSEMBLER_SHA:
            raise ValueError("Set M68K_AS to a GNU 68000 assembler")
    target=folder/(name+".o")
    subprocess.run([assembler,"-m68000","-o",target,"-"],input=source,text=True,check=True)
    return ELF(target.read_bytes())


def core_object(folder):
    path=MAC/"core68k.S"
    code=path.read_text()
    # Name two private assembly labels without changing the instructions.
    for name in ("Lnm_cached","Lnm_have","Lz_have"):
        assert code.count("."+name+":")==1
        code=code.replace("."+name+":","mark_"+name+":\n."+name+":")
    pre=subprocess.run([os.getenv("CC","gcc"),"-E","-P","-x","assembler-with-cpp",
                        "-D__m68k__","-DHERACLES_V33","-DC3=3","-DQ_MARGIN=31",
                        "-I",MAC,"-"],input=code,text=True,stdout=subprocess.PIPE,check=True)
    return object_code(folder,"core",pre.stdout)


def build_template(capacity,site_kind="main"):
    if capacity<24 or capacity%4 or capacity>185000:
        raise ValueError("Capacity must be a multiple of four in 24..185000")
    assert site_kind in ("main","q")
    folder=OUT/f"template-{site_kind}-{capacity}"
    folder.mkdir(exist_ok=True,parents=True)
    inputs = (RELEASE, ORIGINAL, MAC/"core68k.S", MAC.parent/"engine/tune.h",
              FLOPPY/"boot.S", FLOPPY/"start.S", FLOPPY/"link.py", FLOPPY/"build.py", Path(__file__))
    identity=sha(b"".join(p.read_bytes() for p in inputs))
    target=folder/"template.json"
    if target.exists():
        report=json.loads(target.read_text())
        raw=(folder/"template.dsk").read_bytes()
        if report["identity"]!=identity or report["disk_sha256"]!=sha(raw):
            raise ValueError("Template sources changed; use a new template directory")
        return raw,report
    boot=object_code(folder,"boot",(FLOPPY/"boot.S").read_text())
    text=(FLOPPY/"start.S").read_text()
    assert text.count("rawend:")==1
    text=text.replace("rawend:",f"\t.long\tSECOND,{capacity}\nrawend:")
    start=object_code(folder,"start",text)
    core=core_object(folder)
    extra={}
    def place(data,base,header,trailer=0):
        image,bss,lookup,report=LINK(data,base,header,trailer+capacity)
        addr=base+len(image)-trailer-capacity
        assert not any(image[addr-base:addr-base+capacity]) and addr%4==0
        here=lookup("via_gate")
        values={name:lookup(name) for name,_,_,_,sec in core.symbols if name and sec==0}
        body=RELOCATE(core,here,values)
        at=here-base
        assert len(body)==29852 and body==image[at:at+len(body)]
        assert here+len(body)==lookup("main")
        if site_kind=="main":
            site=here+core.symbol("mark_Lnm_cached")
            resume=here+core.symbol("mark_Lnm_have")
            old=image[site-base:site-base+8]
            assert old==struct.pack(">HHHh",0x3028,2,0x6000,resume-site-6)
            image[site-base:site-base+8]=struct.pack(">HIH",0x4ef9,addr,0x4e71)
        else:
            site=here+core.symbol("mark_Lz_have")
            resume=site+6
            old=image[site-base:site-base+6]
            assert old==bytes.fromhex("b0476f024e75")
            image[site-base:site-base+6]=struct.pack(">HI",0x4ef9,addr)
        if extra:
            assert extra["SECOND"]==addr and extra["SITE"]==site
        extra.update(SECOND=addr, SITE=site, RESUME=resume, CORE=here,
                     CORE_HASH=sha(body), REPLACED=bytes(old).hex())
        for sym in ("g_ctx","g_eval_tt","g_nnue_lut","core_area","edge_bank","capture_bank"):
            extra[sym]=lookup(sym)
        return image,bss,lookup,report
    minimal.BUILD=folder
    minimal.assemble=lambda:(boot,start)
    minimal.link=place
    minimal.relocate=lambda elf,base,syms:RELOCATE(elf,base,dict(syms,SECOND=extra["SECOND"]))
    raw,report=minimal.build(RELEASE,ORIGINAL,ORIGINAL)
    start_at=report["used_bytes"]
    end=start_at+capacity
    blocks=(end+511)//512
    if blocks*512>len(raw) or report["heap_start"]>=0x1F0000:
        raise ValueError("Buffer or disk limit")
    header=RELOCATE(boot,0,dict(report["symbols"],DISK_BYTES=blocks*512))
    assert len(header)==report["loader"]
    disk=header+raw[len(header):]
    report.update(extra=extra,identity=identity,capacity=capacity,at=start_at,site=site_kind,
                  used_bytes=end,used_blocks=blocks,free_bytes=len(raw)-blocks*512,
                  disk_sha256=sha(disk))
    (folder/"template.dsk").write_bytes(disk)
    target.write_text(json.dumps(report,indent=2)+"\n")
    return disk,report


def write(name,cap,source,data=b"",labels=(),site="main"):
    template,report=build_template(cap,site)
    if Path(name).name!=name:
        raise ValueError("Use one folder name")
    folder=OUT/name
    folder.mkdir(exist_ok=True,parents=True)
    text=object_code(folder,"extra",source)
    addr=report["extra"]["SECOND"]
    target=addr+len(text.body[text.section(".text")])
    linked=RELOCATE(text,addr,dict(report["extra"],TABLE=target))
    body=linked+data
    if len(body)>cap:
        raise ValueError(f"Need {len(body)} bytes, reserved {cap}")
    info=report.copy()
    first=info["at"]
    disk=template[:first]+body+template[first+len(body):]
    info.update(name=name,code=len(linked),table_bytes=len(data),table_address=target,
                labels={v:addr+text.symbol(v) for v in labels},disk_sha256=sha(disk))
    assert len(disk)==819200
    (folder/"guest.dsk").write_bytes(disk)
    (folder/"guest.json").write_text(json.dumps(info,indent=2)+"\n")
    print(name,len(body),"bytes; free disk",info["free_bytes"],"heap at",info["heap_start"],
          "SHA-256",info["disk_sha256"],flush=True)
    return info


def demo(name,capacity=32):
    assert name in ("tag","plus32","jump")
    source="\t.text\n\tmove.w 2(%a0),%d0\n"
    if name!="jump":
        source+="\taddq.l #1,counter\n"
    if name=="plus32":
        source+="\taddi.w #32,%d0\n"
    source+="\tjmp RESUME\n\t.balign 4\ncounter:\t.long 0\n"
    return write(name,capacity,source,labels=["counter"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+",choices=("tag","jump","plus32"))
    args=p.parse_args()
    for name in args.names:
        demo(name)
