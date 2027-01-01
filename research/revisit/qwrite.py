"""Apply a learned correction to all first quiescence writes on the Plus."""

import argparse
import json
from pathlib import Path
import struct

from deploy import HERE,saved,MODELS,pack
from inject import (minimal,LINK,RELOCATE,OUT,FLOPPY,RELEASE,ORIGINAL,object_code,core_object,sha)
from check_guest import measure
from run import write
import os

CAP=9216
HOST=OUT/("contacts.exe" if os.name=="nt"else "contacts")


def template(every=False):
    folder=OUT/("template-every" if every else "template-first-q")
    folder.mkdir(exist_ok=True,parents=True)
    source=(FLOPPY/"start.S").read_text().replace("rawend:",f"\t.long SECOND,{CAP}\nrawend:")
    key=sha((FLOPPY/"boot.S").read_bytes()+source.encode()+RELEASE.read_bytes()+
            (HERE.parents[1]/"heracles/mac/core68k.S").read_bytes())
    target=folder/"template.json"
    if target.exists():
        meta=json.loads(target.read_text())
        raw=(folder/"template.dsk").read_bytes()
        if sha(raw)!=meta["disk_sha256"] or key!=meta["template_key"]:
            raise ValueError("Incompatible template")
        return raw,meta
    boot=object_code(folder,"boot",(FLOPPY/"boot.S").read_text())
    first=object_code(folder,"start",source)
    core=core_object(folder)
    ext={}
    def place(data,base,header,trailer=0):
        image,bss,lookup,report=LINK(data,base,header,trailer+CAP)
        addr=base+len(image)-trailer-CAP
        begin=lookup("via_gate")
        orig=RELOCATE(core,begin,{name:lookup(name)for name,_,_,_,sec in core.symbols if name and not sec})
        assert len(orig)==29852 and image[begin-base:begin-base+len(orig)]==orig
        have=begin+core.symbol("mark_Lz_have")
        assert have==begin+24616
        if every:
            start=begin+1496
            sites=[
                (start,"d04130804e75",0,0x4ef9),
                (begin+1594,"308131400002",4,0x4eb9),
                (begin+2500,"e880d0433080",8,0x4eb9),
                (begin+24610,"e880d0433080",8,0x4eb9),
                (lookup("eval_position")+206,"328133400002",12,0x4eb9),
            ]
        else:
            start=have-6
            sites=[
                (start,"e880d0433080",0,0x4ef9),                # fast store
                (begin+24384,"6100a644600000e2",4,0x4ef9),    # slow miss
                (begin+24376,"6100a6a4600000ea",8,0x4ef9),    # few pawns
                (begin+26942,"61009c1ab06e00ac",12,0x4ef9),   # open window
            ]
            call=lookup("q_entry")+1514-base
            assert image[call-2:call+4]==struct.pack(">HI",0x4eb9,lookup("eval_position"))
            image[call:call+4]=struct.pack(">I",addr+16)
        for site,expected,offset,op in sites:
            at=site-base
            length=len(expected)//2
            assert image[at:at+length].hex()==expected
            image[at:at+length]=struct.pack(">HI",op,addr+offset)+(b"\x4e\x71"if length==8 else b"")
        ext.update(SECOND=addr,SITE=start,HAVE=have,MISS=begin+1414,
                   EVALUATE=begin+core.symbol("evaluate"),WIDE_RETURN=begin+26950,
                   C_EVAL=lookup("eval_position"),G_EVAL_TT=lookup("g_eval_tt"))
        for name in ("g_ctx","g_nnue_lut","edge_bank","capture_bank"):
            ext[name]=lookup(name)
        return image,bss,lookup,report
    minimal.BUILD=folder
    minimal.assemble=lambda:(boot,first)
    minimal.link=place
    minimal.relocate=lambda elf,base,symbols:RELOCATE(elf,base,dict(symbols,SECOND=ext["SECOND"]))
    disk,meta=minimal.build(RELEASE,ORIGINAL,ORIGINAL)
    at=meta["used_bytes"]
    end=at+CAP
    n=(end+511)//512
    assert n*512<=len(disk)==819200 and meta["heap_start"]<0x1f0000
    header=RELOCATE(boot,0,dict(meta["symbols"],DISK_BYTES=n*512))
    assert len(header)==meta["loader"]
    raw=header+disk[len(header):]
    meta.update(extra=ext,template_key=key,at=at,used_bytes=end,used_blocks=n,
                free_bytes=len(raw)-512*n,disk_sha256=sha(raw),site="every" if every else "firstQ")
    (folder/"template.dsk").write_bytes(raw)
    target.write_text(json.dumps(meta,indent=2)+"\n")
    return raw,meta


def install(name,discard=False,band=None):
    label=("First"if band is None else "Band"+str(band))+name+("Cost"if discard else "")
    dest=OUT/label
    dest.mkdir(exist_ok=True,parents=True)
    source=(HERE/"qwrite.S").read_text()+"\n"
    if band is not None:
        assert 0<band<=512
        source=f"    .set BAND,{band}\n"+source
        # q_entry+1512 calls eval_position, then compares the value to
        # beta in A3 and to alpha in A4. Guard this register convention.
        from inject import ELF
        elf=ELF(RELEASE.read_bytes())
        loc=elf.symbol("q_entry")-elf.addr[4]
        data=elf.body[4][loc:loc+3666]
        assert data[1518:1534].hex()=="3400588fb44b6c00fa9a3d42ffd0b44c"
    price=(HERE/"guard.S").read_text()
    assert price.count("move.w  2(%a0),%d0")==1 and price.count("jmp     RESUME")==1
    price=price.replace("move.w  2(%a0),%d0","").replace("jmp     RESUME","rts")
    if discard:
        price=price.replace("add.w   (%sp)+,%d0","move.w  (%sp)+,%d0")
    source+=f"    .set HAS_GRAPH,{int(name!='Scale')}\n"+price
    obj=object_code(dest,"price",source)
    data=pack(name,saved()[MODELS.index(name)])
    raw,meta=template()
    addr=meta["extra"]["SECOND"]
    target=addr+len(obj.body[obj.section(".text")])
    code=RELOCATE(obj,addr,dict(meta["extra"],TABLE=target))
    assert len(code)+len(data)<=CAP
    for j,k in enumerate(("fresh","slow","few","wide","fallback")):
        assert code[4*j:4*j+4]==struct.pack(">Hh",0x6000,obj.symbol(k)-4*j-2)
    at=meta["at"]
    disk=raw[:at]+code+data+raw[at+len(code)+len(data):]
    meta.update(name=label,code=len(code),table_bytes=len(data),table_address=target,
                labels=dict(counter=addr+obj.symbol("counter")),disk_sha256=sha(disk))
    (dest/"guest.dsk").write_bytes(disk)
    (dest/"guest.json").write_text(json.dumps(meta,indent=2)+"\n")
    print(label,len(code),len(data),meta["free_bytes"],meta["disk_sha256"],flush=True)
    return label


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+",choices=("Guard","Risk","Scale"))
    p.add_argument("--discard",action="store_true")
    p.add_argument("--band",type=int)
    p.add_argument("--measure",choices=("pilot","suite"))
    p.add_argument("--cores",nargs="+",choices=("jit","interp"),default=["jit"])
    p.add_argument("--save",action="store_true")
    a=p.parse_args()
    for name in a.names:
        label=install(name,a.discard,a.band)
        if a.measure:
            weights=HERE/"models"/f"{name}.bin"
            if a.discard:
                weights=OUT/"qcount.bin"
                weights.write_bytes(bytes(48))
            config=("qwrite"if a.band is None else "q"+str(a.band))+":"+str(weights)
            exe=HOST if a.band is None else OUT/("where.exe" if os.name=="nt"else "where")
            for core in a.cores:
                dest=HERE/f"{label}-{core}-{a.measure}.jsonl.gz"
                if a.save and dest.exists():
                    p.error("Results exist")
                report=measure(label,core,a.measure,exe=exe,config=config)
                if a.save:
                    write(dest,report)
