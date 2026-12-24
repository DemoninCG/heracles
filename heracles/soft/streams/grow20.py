"""Lower recovered append sites with independent permissions for store and loop changes."""
from pathlib import Path
import subprocess as sp
import tempfile

from scout20 import OUT, b, digest, fixed, load, sha, source

TRACE = "3ec0fb56e2bdc39a7025507a064d26f6674824feba47144297ba8bfed321f31e"


def design(scout):
    unit, = scout["recognition"]["units"].values()
    sites = unit["sites"]
    rows = [v["rows"] for v in scout["traffic"]["suites"].values()]
    costs = []
    for i, site in enumerate(sites):
        dirs, probes, writes = (sum(v) for v in zip(*(r[i] for r in rows)))
        assert writes and site["wire"]["rule"] == ["y", "x"]
        leap = site["kind"] == "leap"
        # The destructive double for indexing needs a copy on a ray.
        word = 4+14+4+8+(0 if leap else 4)
        split = 8*len(site["wire"]["rule"])
        assert split < word
        if leap:
            # One LEA per sequence. Exclude common BNE and store.
            width = int(site["bound"])
            assert probes == dirs and dirs % width == 0
            options = dict(index=22*dirs, displaced=12*(dirs+dirs//width)+8*writes)
        else:
            # Price branches only. Rotating the loop adds one initial
            # test site but no extra dynamic test. In the rotated form,
            # two NT branches instead of taken on each productive ray
            # can only make it cheaper than this upper estimate.
            options = dict(top=10*dirs+18*writes, rotated=10*(dirs+writes))
        costs.append(dict(directions=dirs, reads=probes, stores=writes, word=word, split=split,
                          saved=(word-split)*writes, schedule=min(options, key=options.get), prices=options))
    order = sorted(range(len(sites)), key=lambda i: (-costs[i]["saved"], i))
    arms = {k: list(range(len(sites))) for k in ("leaf", "walk", "joint")}
    arms.update({"one"+str(i): [i] for i in order})
    return dict(sites=sites, original=unit["original"], order=order, costs=costs, arms=arms)


def program(site, i, schedule, key):
    """Yield statements and constraints. GCC chooses all physical registers."""
    write_only = key == "leaf"
    consume = key == "walk"
    leap = site["kind"] == "leap"
    label = f"p20_{i}_%=_"
    out = [label+"begin:"]
    declarations = []
    outputs = [f'[dst] "+&a"({site["out"]})']
    inputs = [f'[x] "d"({site["x"]})']
    if consume:
        inputs.append(f'[tab] "a"({site["tab"]})')

    def emit():
        if not consume:
            out.extend(f"move.b %[{reg}],(%[dst])+" for reg in site["wire"]["rule"])
        else:
            y = "%[y]"
            if not leap:
                out.append("move.w %[y],%[tmp]")
                y = "%[tmp]"
            out.extend([f"add.w {y},{y}", f"move.w (%[tab],{y}.w),{y}",
                        f"or.w %[x],{y}", f"move.w {y},(%[dst])+"])

    if write_only:
        inputs.append(f'[y] "d"({site["y"]})')
        emit()
    else:
        declarations.append("int16_t p20_y;")
        outputs.append('[y] "=&d"(p20_y)')
        inputs.append(f'[sq] "a"({site["src"]})')
        if leap:
            displaced = schedule == "displaced"
            if displaced:
                declarations.append("const int8_t *p20_base;")
                outputs.append('[base] "=&a"(p20_base)')
                out.append("lea (%[sq],%[x].w),%[base]")
            for j, delta in enumerate(site["tables"][site["table"]]):
                skip = f".Lskip%={j}"
                target = [f"moveq #{delta},%[y]", "add.w %[x],%[y]"]
                if displaced:
                    out.extend([f"tst.b {delta}(%[base])", "bne.s "+skip]+target)
                else:
                    out.extend(target+["tst.b (%[sq],%[y].w)", "bne.s "+skip])
                emit()
                out.append(skip+":")
        else:
            declarations.extend(["int16_t p20_step;", f'const int8_t *p20_dirs = {site["table"]};',
                                 f'int16_t p20_n = {site["bound"]}-1;'])
            outputs.extend(['[step] "=&d"(p20_step)', '[dirs] "+&a"(p20_dirs)', '[n] "+&d"(p20_n)'])
            if consume:
                declarations.append("int16_t p20_tmp;")
                outputs.append('[tmp] "=&d"(p20_tmp)')
            out.extend([".Ldir%=:", "move.b (%[dirs])+,%[step]", "ext.w %[step]", "move.w %[x],%[y]"])
            probe = ["add.w %[step],%[y]", "tst.b (%[sq],%[y].w)"]
            out.extend([".Ltest%=:"]+probe+["bne.s .Lnext%=", ".Lhit%=:"])
            emit()
            out.extend(probe+["beq.s .Lhit%="] if schedule == "rotated" else ["bra.s .Ltest%="])
            out.extend([".Lnext%=:", "dbra %[n],.Ldir%="])
    out.append(label+"end:")
    return declarations, out, outputs, inputs


def render(site, i, schedule, key, indent):
    decl, ops, outs, ins = program(site, i, schedule, key)
    lines = ["{", *("    "+s for s in decl), "    __asm__ volatile ("]
    lines.extend('        "'+s+'\\n\\t"' for s in ops)
    lines.extend(["        : "+", ".join(outs), "        : "+", ".join(ins), '        : "cc", "memory");', "}"])
    return "\n".join(indent+s for s in lines).encode()


def generate(src, plan, key):
    path = src/"engine"/plan["sites"][0]["file"]
    buf = path.read_bytes()
    # H112 has two pre-existing size attributes outside the lifted
    # function. Discount them for addressing, retain both in the file.
    attr = b'#ifdef __m68k__\n__attribute__((optimize("Os")))\n#endif\n'
    assert sha(buf.replace(attr, b"")) == plan["original"]
    def pos_at(offset):
        here = 0
        for part in buf.split(attr):
            if offset <= len(part):
                return here+offset
            here += len(part)+len(attr)
            offset -= len(part)
        raise ValueError(offset)
    for i in reversed(plan["arms"][key]):
        site = plan["sites"][i]
        a, z = map(pos_at, site["span"])
        assert sha(buf[a:z]) == site["before"]
        if key == "leaf":
            a, z = map(pos_at, site["store"])
        pos = buf.rindex(b"\n", 0, a)+1
        space = buf[pos:a].decode()
        assert space.isspace() and buf[z:z+1] == b"\n"
        replacement = render(site, i, plan["costs"][i]["schedule"], key, space)
        buf = buf[:pos]+b"#ifdef __m68k__\n"+replacement+b"\n#else\n"+buf[pos:z]+b"\n#endif"+buf[z:]
    path.write_bytes(buf)
    return sha(buf.replace(attr, b""))


def inputs(scout):
    data = design(scout)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        (src, flags), panel = source(Path(tmp)/"src")
        assert panel["build"]["disk"] == scout["input"]
        file = src/"engine"/data["sites"][0]["file"]
        original = file.read_bytes()

        def expand():
            return sha(sp.check_output(["gcc", "-E", "-P", "-std=gnu99", "-DRELEASE_PROBE",
                                        *flags, "engine_unity.c"], cwd=file.parent))

        native = expand()
        changed = {}
        for key in data["arms"]:
            file.write_bytes(original)
            changed[key] = generate(src, data, key)
            assert expand() == native
        assert len(set(changed.values())) == len(changed)
        return dict(data, files=changed, native=native)


if __name__ == "__main__":
    b.weave.guarded()
    assert digest(OUT/"scout.json") == TRACE
    plan = fixed(OUT/"plan.json", inputs(load(OUT/"scout.json")))
    print("Write costs", plan["costs"], "order", plan["order"])
