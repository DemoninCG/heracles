"""Discover closed guarded append loops. The C source, not an operator site list, supplies bindings."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"stencil"))
import play19 as prev
import restore_stencil as parent
from play19 import PLAYER, WIDE, b, digest, gates, lab, load, read, save
from traffic19 import fixed

OUT = prev.OUT.parent/"streams"
KEY = "search"
CELLS = [x for x in range(128) if not x & 0x88]
PREFILTER = re.compile(rb"\*\s*\w+\s*\+\+\s*=\s*[^;{}]*\|[^;{}]*\w+\s*\[")


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def region(node):
    a, z = (node["range"][k] for k in ("begin", "end"))
    return a["offset"], z["offset"]+z["tokLen"]


def visit(tree, kind):
    if tree.get("kind") == kind:
        yield tree
    for child in tree.get("inner", []):
        yield from visit(child, kind)


def compact(buf):
    return re.sub(rb"\s+", b"", buf).decode()


def table_bytes(values):
    """Factor table[to] | from into two big-endian writes on the specified domain."""
    if len(values) != 128 or not all(0 <= v <= 65535 for v in values):
        return None
    samples = [(x, y, (values[y] | x).to_bytes(2, "big")) for x in CELLS for y in CELLS]
    functions = {"x": lambda x, y: x, "y": lambda x, y: y, "0": lambda x, y: 0,
                 "x|y": lambda x, y: x | y, "x^y": lambda x, y: x ^ y}
    keep = [[k for k, f in functions.items() if all(f(x, y) == data[i] for x, y, data in samples)]
            for i in range(2)]
    if not all(keep):
        return None
    rule = [part[0] for part in keep]
    wrong = sum(data[::-1] != data for x, y, data in samples)
    assert all(bytes(functions[k](x, y) for k in rule) == data for x, y, data in samples)
    return dict(rule=rule, pairs=len(samples), reversed_errors=wrong)


def arrays(tree, raw):
    result = {}
    for node in tree["inner"]:
        if node["kind"] != "VarDecl" or node.get("storageClass") != "static":
            continue
        ty = re.fullmatch(r"const (u?int\d+_t)\[(\d+)\]", node["type"]["qualType"])
        if not ty or "includedFrom" in node["loc"]:
            continue
        a, z = region(node)
        literal = re.search(r"=\{([0-9a-fA-FxX,-]+)\}$", compact(raw[a:z]))
        if literal:
            vals = [int(x, 0) for x in literal[1].rstrip(",").split(",")]
            assert len(vals) == int(ty[2])
            result[node["name"]] = (ty[1], vals)
    return result


def loop(raw, fn, store, data, stmt):
    """Recognize complete loop bodies. No live exit coordinate or post-blocker consumer."""
    a, z = region(stmt)
    ss, se = region(store)
    text = compact(raw[a:ss])+("@;"+compact(raw[se+1:z]))
    # Only a local, dead, signed word induction variable. Its final value
    # cannot escape through an address or a later use.
    head = re.match(r"for\((\w+)=0;\1<(\w+);\1\+\+\)\{", text)
    if not head:
        return None
    i, bound = head.groups()
    decls = [n for n in visit(fn, "VarDecl") if n["name"] == i and region(n)[0] < a]
    if not decls or decls[-1]["type"]["qualType"] != "int16_t":
        return None
    uses = [r for r in visit(fn, "DeclRefExpr") if r["referencedDecl"]["id"] == decls[-1]["id"]]
    if len(uses) != 4 or any(not a <= region(r)[0] < z for r in uses):
        return None
    out, x, tab, y = re.fullmatch(r"\*(\w+)\+\+=\(HMove\)\(\(uint16_t\)(\w+)\|(\w+)\[(\w+)\]\)",
                                  compact(raw[ss:se])).groups()
    rest = text[head.end():]
    dst = rf"int16_t{y}=\(int16_t\)\({x}\+"
    guard = rf"(\w+)\[{y}\]==0\)"
    leap = re.fullmatch(dst+rf"(\w+)\[{i}\]\);if\("+guard+r"\{@;\}\}", rest)
    ray = re.fullmatch(rf"int16_t(\w+)=\(int16_t\)(\w+)\[{i}\];"+dst+r"\1\);while\("+
                       guard+rf"\{{@;{y}=\(int16_t\)\({y}\+\1\);\}}\}}", rest)
    if not leap and not ray:
        return None
    if leap:
        table, src = leap.groups()
        if not bound.isdecimal() or table not in data or data[table][0] != "int8_t":
            return None
        tables = {table: data[table][1]}
        assert len(tables[table]) == int(bound)
    else:
        step, table, src = ray.groups()
        # The only definitions of the two live inputs must be corresponding
        # constant table/length pairs in this compound scope.
        prefix = compact(raw[region(fn)[0]:a])
        prefix = prefix[prefix.rindex("constint8_t*"+table+";"):]
        defs = re.findall(rf"\{{{table}=(\w+);{bound}=(\d+);\}}", prefix)
        assert re.fullmatch(rf"constint8_t\*{table};int16_t{bound},{i};"
                            rf"(?:if\(\w+==\w+\)\{{{table}=\w+;{bound}=\d+;\}}else)+"
                            rf"\{{{table}=\w+;{bound}=\d+;\}}", prefix)
        assert defs and all(data[t][0] == "int8_t" and len(data[t][1]) == int(n) for t, n in defs)
        tables = {t: data[t][1] for t, _ in defs}
    assert all(0 < len(v) <= 32768 and all(0 < abs(d) < 128 for d in v) for v in tables.values())
    assert len({out, src, x, y, i, tab, table}) == 7
    names = {r["referencedDecl"]["name"]: r["type"]["qualType"] for r in visit(stmt, "DeclRefExpr")}
    assert names[x] == names[y] == "int16_t" and names[out] == "HMove *" and names[src] == "const int8_t *"
    assert data[tab][0] == "uint16_t"
    # Derive how far each nonzero step can walk, including the final sentinel.
    edge = {}
    for d in sorted(set(sum(tables.values(), []))):
        largest = 0
        for fr in CELLS:
            k = 1
            while not leap and fr+k*d in CELLS:
                k += 1
            assert -64 <= fr+k*d < 192
            largest = max(k, largest)
        edge[str(d)] = largest
    return dict(kind="leap" if leap else "ray", out=out, x=x, y=y, tab=tab, i=i, bound=bound, src=src,
                table=table, tables=tables, limit=edge, span=[a, z], store=[ss, se+1], before=sha(raw[a:z]))


def unit(path, flags):
    raw = path.read_bytes()
    tree = json.loads(sp.check_output(["clang", "-std=gnu99", "-D__m68k__", *flags, "-fsyntax-only",
                                      "-Xclang", "-ast-dump=json", path.name], cwd=path.parent))
    data = arrays(tree, raw)
    proofs = {k: table_bytes(v) for k, (ty, v) in data.items() if ty == "uint16_t"}
    sites, misses = [], Counter()
    for fn in tree["inner"]:
        if fn["kind"] != "FunctionDecl" or "includedFrom" in fn["loc"]:
            continue
        for stmt in visit(fn, "BinaryOperator"):
            if stmt["opcode"] != "=" or stmt["inner"][0].get("opcode") != "*":
                continue
            if any("offset" not in loc for loc in stmt["range"].values()):
                misses["macro endpoint"] += 1
                continue
            a, z = region(stmt)
            if not PREFILTER.search(raw[a:z]):
                continue
            pattern = re.fullmatch(r"\*\w+\+\+=\(HMove\)\(\(uint16_t\)\w+\|(\w+)\[\w+\]\)",
                                   compact(raw[a:z]))
            if not pattern:
                misses["other expression"] += 1
                continue
            if not proofs.get(pattern[1]):
                misses["no two-wire solution"] += 1
                continue
            loops = [node for node in visit(fn, "ForStmt") if region(node)[0] <= a < region(node)[1]]
            site = loop(raw, fn, stmt, data, loops[-1]) if loops else None
            if not site:
                misses["open effects or different loop"] += 1
                continue
            sites.append(dict(site, file=path.name, function=fn["name"], line=raw.count(b"\n", 0, a)+1,
                              wire=proofs[site["tab"]]))
    for name, proof in proofs.items():
        if proof:
            changed = data[name][1][:]
            changed[CELLS[-1]] ^= 1
            assert table_bytes(changed) is None
    return dict(sites=sites, declined=dict(misses), tables=proofs, original=sha(raw))


def discover(engine, flags):
    files = sorted(engine.glob("*.c"))
    units = {f.name: unit(f, flags) for f in files if PREFILTER.search(f.read_bytes())}
    sites = [site for u in units.values() for site in u["sites"]]
    return dict(files=[f.name for f in files], units=units, sites=sites)


def perturb(engine, flags, sites):
    path = engine/sites[0]["file"]
    original = data = path.read_bytes()
    # Distinguish transfer of the recognizer from hard-coded spellings.
    names = sorted({s[key] for s in sites for key in ("out", "x", "y", "src", "tab", "i", "table",
                                                      "function")} | {k for s in sites for k in s["tables"]})
    rename = {k.encode(): f"r20_{i}".encode() for i, k in enumerate(names)}
    try:
        path.write_bytes(re.sub(rb"(?<!->)(?<!\.)\b\w+\b", lambda m: rename.get(m[0], m[0]), data))
        renamed = unit(path, flags)["sites"]
        assert [s["kind"] for s in renamed] == [s["kind"] for s in sites]
        assert [s["function"].encode() for s in renamed] == [rename[s["function"].encode()] for s in sites]
        for s in reversed(sites):
            j = s["store"][1]
            data = data[:j]+b" ++"+s["out"].encode()+b";"+data[j:]
        path.write_bytes(data)
        assert not unit(path, flags)["sites"]
    finally:
        path.write_bytes(original)
    return dict(renamed=len(renamed), effect_rejected=len(sites))


def measure(engine, flags, sites, panel):
    path = engine/sites[0]["file"]
    raw = path.read_bytes()
    for i, site in reversed(list(enumerate(sites))):
        a, z = site["span"]
        chunk = raw[a:z]
        assert site["before"] == sha(chunk)
        cell = f'{site["src"]}[{site["y"]}]'.encode()
        assert chunk.count(cell) == 1
        new = chunk.replace(cell, b"p20_read("+str(i).encode()+b","+cell+b")")
        new = new.replace(b"{", b"{ ++p20["+str(i).encode()+b"][0];", 1)
        raw = raw[:a]+new+raw[z:]
    path.write_bytes((f"static unsigned p20[{len(sites)}][3];\n"+"""
static int p20_read(int index, int v) {
    ++p20[index][1];
    p20[index][2] += !v;
    return v;
}
""").encode()+raw)
    probe = engine.parent/"probe.c"
    shutil.copy(lab.LAB/"trials/probe.c", probe)
    lab.edit(probe, "    tt_free();", f"""    for (int i=0;i<{len(sites)};++i)
        fprintf(stderr,"%u %u %u\\n",p20[i][0],p20[i][1],p20[i][2]);
    tt_free();""")
    exe = probe.with_suffix("")
    sp.run(["gcc", "-std=c99", "-O3", "-DRELEASE_PROBE", *flags, "-I", engine, probe, "-o", exe], check=True)
    results = {}
    for name, n, lines in lab.panel():
        trial = sp.run([exe, str(n)], input="\n".join(lines)+"\n", text=True, capture_output=True, check=True)
        trace = lab.hash_rows(trial.stdout.splitlines())
        assert trace == panel["suites"][name]["trace"]
        rows = [list(map(int, x.split())) for x in trial.stderr.splitlines()]
        for (directions, probes, empty), site in zip(rows, sites, strict=True):
            assert probes == directions+(empty if site["kind"] == "ray" else 0) and 0 <= empty <= probes, (
                name, site["line"], directions, probes, empty)
        results[name] = dict(trace=trace, rows=rows)
    return dict(suites=results, probe=digest(exe))


def source(tmp):
    return parent.extract(PLAYER, KEY, tmp), read(parent, PLAYER+"-"+KEY+"-panel")["panel"]


def scout():
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        (src, flags), panel = source(Path(tmp)/"src")
        engine = src/"engine"
        report = discover(engine, flags)
        sites = report.pop("sites")
        assert sites and len({s["file"] for s in sites}) == 1
        tests = perturb(engine, flags, sites)
        data = measure(engine, flags, sites, panel)
        return dict(input=panel["build"]["disk"], recognition=report, tests=tests, traffic=data,
                    clang=sp.check_output(["clang", "--version"], text=True).splitlines()[0])


if __name__ == "__main__":
    b.weave.guarded()
    OUT.mkdir(parents=True, exist_ok=True)
    r = fixed(OUT/"scout.json", scout())
    print(r["tests"], r["traffic"], flush=True)
