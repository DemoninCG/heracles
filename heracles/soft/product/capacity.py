"""Factor a resource-fork price into aligned section lengths and relocation payloads."""
from itertools import product
from pathlib import Path
import sys
import time

from restore_product import HERE, PLAYER, callers, digest, exits, load, ports, read, virtual
import relink
import seal_relink
from relink import KEYS, evidence, lab, o
sys.path.insert(0, str(lab.LAB/"review/measurement/v35/disk_compress"))
import mac_rsrc

OUT = lab.LAB/"build/soft/product"
WORK = OUT/"capacity"
MAKE = dict(zip("0cgrb", ("", "clone", "guard", "route", "both")))
SEE = dict(zip("0pv", ("", "peel", "virtual")))
PAIRS = [a+b for a, b in product(MAKE, SEE)]
ALL = [k+s for k, s in product(KEYS, PAIRS)]


def parts(d):
    size = lab.installed(d)["resource_bytes"]
    raw = (d/"heracles/build/Heracles.bin").read_bytes()
    attrs, entries = mac_rsrc.parse_rsrc_fork(raw[128:128+size])
    lengths = {(t, i): len(b) for t, i, _, _, b in entries}
    assert len(lengths) == len(entries)
    return dict(total=size, code=lengths[b"CODE", 2], data=lengths[b"DATA", 0],
                reloc=lengths[b"RELA", 2])


def training():
    """Only P8 single-axis deltas and the P9d base plane."""
    unity = read(evidence, "report")["actual"]
    old = read(seal_relink, "report")["joined"]["rows"]
    predicted = read(callers, "prediction")["predicted"]
    rows = {}
    for k in KEYS:
        d = relink.ROOT/"result/joined"/k
        assert digest(d/"mac.dsk") == old[k]["disk"] and lab.bench.application(d) == old[k]["application"]
        m = parts(d)
        assert m["total"] == old[k]["resource_bytes"]
        rows[k] = dict(m, text=unity[k]["size"], local=predicted[k]["bytes"], clocks=predicted[k]["clocks"])
    kernels = {}
    for key, name in [("00", "three"), *((k+"0", v) for k, v in MAKE.items() if v),
                      *(("0"+k, v) for k, v in SEE.items() if v)]:
        mod, stage = ((ports, 8) if key == "00" else (exits, 10) if key[0] != "0" else (virtual, 11))
        test = read(mod, PLAYER+"-"+name+"-panel")
        panel = test["panel"]
        sig = test["kernels"] if mod == ports else test["oracle"]["kernels"]
        d = OUT.parent/mod.HERE.name/f"{PLAYER}-p1-P{stage}-{name}"
        assert digest(d/"mac.dsk") == panel["build"]["disk"]
        m = parts(d)
        assert m["total"] == panel["build"]["bytes"]
        kernels[key] = dict(m, ticks=panel["ticks"], text=sum(sig[s]["size"] for s in ("make_move_fast", "see_ge")))
    # The old assembly .text ends two bytes short of the next word pair.
    folder = o.folder(PLAYER, "00")
    obj = folder/relink.CM/relink.COMMON[1]
    assert digest(obj) == read(seal_relink, "protocol")["common"][str(relink.COMMON[1])]
    info = o.sp.check_output(["objdump", "-h", obj], text=True)
    length, = [int(line.split()[2], 16) for line in info.splitlines() if " .text " in line]
    return dict(callers=rows, kernels=kernels, asm=length, panel=read(callers, PLAYER+"-77-panel")["panel"]["ticks"])


def up(n, a):
    return (n+a-1)//a*a


def learn(rows):
    a, = [a for a in (1, 2, 4, 8, 16, 32, 64)
          if len({r["code"]-up(r["text"], a) for r in rows.values()}) == 1]
    q, = [q for q in (1, 2, 4, 8, 16, 32, 64, 128, 256)
          if len({(r["code"]+r["data"]) % q for r in rows.values()}) == 1
          and max(r["data"] for r in rows.values())-min(r["data"] for r in rows.values()) < q]
    rest, = {r["total"]-r["code"]-r["data"]-r["reloc"] for r in rows.values()}
    low = min(r["data"] for r in rows.values())
    assert max(r["data"] for r in rows.values()) == low+q-a
    return dict(a=a, q=q, low=low, residue=(rows["00"]["code"]+rows["00"]["data"]) % q, fixed=rest)


def forecast(train):
    rows, base, asm = train["callers"], train["kernels"], train["asm"]
    layout = learn(rows)
    a, q = layout["a"], layout["q"]
    def change(field, pair):
        return base[pair[0]+"0"][field]+base["0"+pair[1]][field]-2*base["00"][field]
    predictions = {}
    unit = rows["77"]["clocks"]
    for key in ALL:
        ctx, pair = key[:2], key[2:]
        prev = rows[ctx]
        code = prev["code"] + up(asm+change("text", pair), a)-up(asm, a)
        data = layout["low"] + (layout["residue"]-code-layout["low"]) % q
        reloc = prev["reloc"]+change("reloc", pair)
        predictions[key] = dict(local=prev["local"]+change("total", pair),
                                sum=prev["total"]+change("total", pair),
                                aligned=layout["fixed"]+code+data+reloc,
                                code=code, data=data, reloc=reloc,
                                cost=prev["clocks"]*train["panel"]+unit*change("ticks", pair))
        if pair == "00":
            assert predictions[key]["aligned"] == prev["total"]
    return dict(layout=layout, denominator=unit, cells=predictions)


def protocol():
    return dict(files={f: digest(HERE/f) for f in ("plan.md", "size.md", "capacity.py")},
                inputs={m.HERE.name: m.HASH for m in (ports, callers, exits, virtual)},
                emitted=seal_relink.HASH, unity=evidence.HASH, parser=digest(Path(mac_rsrc.__file__)))


if __name__ == "__main__":
    o.weave.init()
    assert not sys.argv[1:]
    WORK.mkdir(parents=True, exist_ok=True)
    t = training()
    start = time.process_time_ns()
    pred = forecast(t)
    cpu = time.process_time_ns()-start
    o.fixed(WORK/"training.json", t)
    o.fixed(WORK/"forecast.json", pred)
    o.fixed(WORK/"lock.json", dict(protocol=protocol(), data=digest(WORK/"training.json"),
                                  forecast=digest(WORK/"forecast.json")))
    print("Locked", digest(WORK/"lock.json"), pred["layout"], "CPU ns", cpu, flush=True)
