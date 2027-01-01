"""Update every raw neural write. Optimize the separate risk-only calculation."""

import argparse
import struct

from qwrite import HERE,OUT,CAP,HOST,template,sha,object_code,RELOCATE,json
from deploy import pack,MODELS,saved
from check_guest import measure
from run import write


def risk_table(t):
    # No attackers -> jump around this table. An undefended target maps
    # to column zero. Otherwise index by all distinct attacking types.
    val=[0,1,3,3,5,9,20,0]
    data=bytearray(pack("Risk",t)[:512])
    for side in range(2):
        for p in range(16):
            for mask in range(64):
                change=val[p&7]-(val[(mask&-mask).bit_length()]if mask else 0)
                data.append(max(0,change)*(20 if side else 2) if (p&7)<6 else 0)
    return bytes(data)


def install(name,discard):
    label="All"+name+("Cost"if discard else "")
    dest=OUT/label
    dest.mkdir(exist_ok=True,parents=True)
    price=(HERE/"guard.S").read_text()
    price=price.replace("move.w  2(%a0),%d0","").replace("jmp     RESUME","rts")
    if discard:
        assert price.count("add.w   (%sp)+,%d0")==1
        price=price.replace("add.w   (%sp)+,%d0","move.w  (%sp)+,%d0")
    t=saved()[MODELS.index(name)]
    if name=="Risk":
        start=price.index("| A3 points at 64 defender")
        end=price.index("piece_bits:")
        price=price[:start]+(HERE/"risk.inc").read_text()+"\n"+price[end:]
        data=risk_table(t)
    else:
        data=pack(name,t)
    source=(HERE/"every.S").read_text()+f"\n    .set HAS_GRAPH,{int(name!='Scale')}\n"+price
    obj=object_code(dest,"routine",source)
    raw,meta=template(every=True)
    addr=meta["extra"]["SECOND"]
    target=addr+len(obj.body[obj.section(".text")])
    code=RELOCATE(obj,addr,dict(meta["extra"],TABLE=target))
    for j,k in enumerate(("one","chain","fast","cstore")):
        assert code[4*j:4*j+4]==struct.pack(">Hh",0x6000,obj.symbol(k)-4*j-2)
    assert len(code)+len(data)<=CAP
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
    p.add_argument("names",nargs="+",choices=("Guard","Scale","Risk"))
    p.add_argument("--measure",choices=("pilot","suite"))
    p.add_argument("--cores",nargs="+",choices=("jit","interp"),default=["jit"])
    p.add_argument("--discard",action="store_true")
    p.add_argument("--save",action="store_true")
    args=p.parse_args()
    for name in args.names:
        label=install(name,args.discard)
        weights=HERE/"models"/(name+".bin")
        if args.discard:
            weights=OUT/"every-count.bin"
            weights.write_bytes(bytes(48))
        if args.measure:
            for core in args.cores:
                dest=HERE/f"{label}-{core}-{args.measure}.jsonl.gz"
                if args.save and dest.exists():
                    p.error(f"Archive exists {dest}")
                v=measure(label,core,args.measure,exe=HOST,config="every:"+str(weights))
                if args.save:
                    write(dest,v)
