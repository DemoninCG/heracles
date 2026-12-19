"""R18. Link the standalone patch with R13's serial builder and R16's host tests."""
from base64 import b64encode
from types import SimpleNamespace

from depth_io import HERE, OLD, OUT, STATE, WORK, digest, load, pins, save
from compile_depth import PATCH, prepare
import linked
from price_guest import compare


def run():
    # Bind the sealed R16 tools to a new disk inside this process only.
    compiled=load(OUT/"compiled.json")
    assert prepare().items()<=compiled.items()
    linked.WORK=WORK
    linked.NAME="joint-depth"
    linked.DISK=WORK/linked.NAME
    linked.P=PATCH
    linked.pins=pins
    linked.write=lambda:compiled
    locked,jobs=linked.setup()
    locked.update({p.name:digest(p) for p in (HERE/"guest.py",OLD/"byte.json.gz",STATE/"linked.py")})
    image=linked.inspect(locked)
    f=OUT/"guest-disk.json"
    if not f.exists():
        save(f,image)
    assert load(f)==image
    # R16 hard-coded its two probe executable names. Leave those builds
    # alone and use the R18 directory even for these temporary binaries.
    compiler=linked.lab.compile_c
    def local(name,*args):
        assert name in ("state/byte-probe","state/logical-probe")
        return compiler("depth/"+name.split("/")[1],*args)
    linked.lab=SimpleNamespace(compile_c=local)
    record,answers,cells=linked.host(jobs)
    results={core:linked.bench.guest(linked.NAME,core,image,subset,answers,cells)
             for core,subset in (("jit",jobs),("interp",jobs[:2]))}
    data=dict(disk=digest(f),host=record,images=[b64encode(x).decode() for x in cells],**results)
    tape=OUT/"guest.json.gz"
    save(tape,data)
    jit=data["jit"]
    contrasts={}
    for cap in (16384,98304):
        subset=[i for i in range(96) if linked.disks.CAPS[i%3]==cap]
        ids=[jobs[i//3][0] for i in subset]
        rows=[jit["turns"][i] for i in subset]
        out={}
        for k in ("X","reduce","byte"):
            ref=load((OLD if k=="byte" else linked.PRIOR)/(k+".json.gz"))
            assert ref["host"]["commands"]==record["commands"]
            out[k]=compare(rows,[ref["jit"]["turns"][i] for i in subset],ids)
        contrasts[cap]=dict(ticks=sum(r[4] for r in rows),nodes=sum(r[3] for r in rows),contrasts=out)
    summary=dict(source=digest(tape),budgets=contrasts,heap=min(s[0] for s in jit["samples"]),
                 slack=min(s[1] for s in jit["samples"]),
                 delta=[x[4]-y[4] for x,y in zip(data["interp"]["turns"],jit["turns"])])
    print(image["bytes"],image["free"],image["ram"],summary,flush=True)
    save(OUT/"guest.json",summary)


if __name__=="__main__":
    run()
