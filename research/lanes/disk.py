"""Initialize the UI, hidden sums and arbitrary output readout from one floppy."""

import argparse
import json

from complete import HERE,READER,OUT,blob,EXE
import image
from image import minimal,real_link,real_relocate,sha,RELEASE_ELF,ORIGINAL


def template():
    folder=OUT/"full"
    folder.mkdir(exist_ok=True,parents=True)
    source=(READER/"install.inc").read_text()
    assert source.count("moveq #3,%d0")==1
    source=source.replace("moveq #3,%d0","moveq #59,%d0") # B1 followed by B0
    source+="""
    lea g_nnue_w0,%a2
    move.w #10751,%d0
1:  move.l (%a3)+,(%a2)+
    move.l (%a3)+,(%a2)+
    move.l (%a3)+,(%a2)+
    move.l (%a3)+,(%a2)+
    dbra %d0,1b
"""
    key=sha(source.encode()+RELEASE_ELF.read_bytes()+(HERE/"disk.py").read_bytes())
    doc=folder/"template.json"
    if doc.exists():
        meta=json.loads(doc.read_text())
        raw=(folder/"template.dsk").read_bytes()
        if key!=meta["key"] or sha(raw)!=meta["disk_sha256"]:
            raise ValueError("Incompatible full-network template")
        return raw,meta
    objects=image.assemble(folder,True,source)
    extra={}
    def collect(*args):
        result=real_link(*args)
        lookup=result[2]
        for name in ("g_nnue_w0","g_nnue_b0","g_nnue_b1","g_nnue_lut","NNUE_B0","NNUE_B1",
                     "nnue_init","saved_view","edge_bank","capture_bank","g_ctx","g_nnue_heads"):
            extra[name]=lookup(name)
        assert extra["NNUE_B1"]+16==extra["NNUE_B0"]
        return result
    minimal.BUILD=folder
    minimal.assemble=lambda:objects
    minimal.link=collect
    minimal.relocate=lambda elf,base,symbols:real_relocate(elf,base,symbols|extra)
    original,meta=minimal.build(RELEASE_ELF,ORIGINAL,ORIGINAL)
    at=(meta["used_bytes"]+1)&~1
    end=at+631024
    n=(end+511)//512
    assert n*512<=819200 and meta["heap_start"]<0x1f0000
    boot=real_relocate(objects[0],0,dict(meta["symbols"],DISK_BYTES=n*512))
    assert len(boot)==meta["loader"]
    raw=boot+original[len(boot):]
    meta.update(key=key,extra=extra,table_start=at,used_bytes=end,used_blocks=n,
                free_bytes=819200-n*512,disk_sha256=sha(raw))
    (folder/"template.dsk").write_bytes(raw)
    doc.write_text(json.dumps(meta,indent=2)+"\n")
    return raw,meta


def make(name):
    if not name.isalnum():
        raise ValueError(name)
    model=OUT/f"{name}.net"
    data,folds=blob(model)
    raw,meta=template()
    start=meta["table_start"]
    disk=raw[:start]+data+raw[start+len(data):]
    assert len(disk)==819200
    dest=OUT/name
    dest.mkdir(exist_ok=True)
    meta.update(disk_sha256=sha(disk),model=sha(model.read_bytes()),folds=folds)
    (dest/"guest.dsk").write_bytes(disk)
    (dest/"guest.json").write_text(json.dumps(meta,indent=2)+"\n")
    print(name,meta["used_bytes"],meta["free_bytes"],meta["heap_start"],meta["disk_sha256"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+")
    for name in p.parse_args().names:
        make(name)
