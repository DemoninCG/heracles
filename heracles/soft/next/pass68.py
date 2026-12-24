"""Reassemble linked deletion certificates, using the pinned Retro68 tools."""
from collections import defaultdict
import re
import subprocess as sp

from lab_next import OUT, PLAYER, WIDE, binary, build, digest, directory, edit, init, load, save, screen
import context


def transform(src, recipe):
    """Emit the same two inputs as CMake, then optionally remove proved lines."""
    path = src/"mac/CMakeLists.txt"
    files = []
    before = ""
    for unit, flags, source in (("engine", "-std=gnu99 -S", "engine/engine_unity.c"),
                                ("hot", "-E -P", "mac/m68k_hot.S")):
        name = "pass_"+unit+".s"
        files.append("${CMAKE_CURRENT_BINARY_DIR}/"+name)
        before += f"""
execute_process(COMMAND ${{CMAKE_C_COMPILER}} -m68000 -O3 -fomit-frame-pointer
    -fno-ipa-cp-clone -Wall -Wextra ${{HERACLES_EXTRA}} {flags}
    /work/heracles/{source} -o {name} RESULT_VARIABLE status)
if(NOT status EQUAL 0)
    message(FATAL_ERROR "Failed to emit {name}")
endif()
set_source_files_properties({files[-1]} PROPERTIES COMPILE_OPTIONS "-Wa,-aln={unit}.lst")
"""
        if recipe:
            pin = recipe[unit]["input"]
            if recipe[unit]["applied"]:
                edits = sorted(recipe[unit]["applied"], key=lambda e: e["line"])
                if "code" in edits[0]:
                    script = ""
                    for change in edits:
                        if "insert" in change:
                            n, text = change["insert"]
                            script += f"{n}i\\\n{text}\n"
                        n = change["line"]
                        lines = change["code"]
                        script += f"{n}c\\\n"+"\\\n".join(lines)+"\n" if lines else f"{n}d\n"
                    before += f"file(WRITE ${{CMAKE_CURRENT_BINARY_DIR}}/{unit}.sed [[{script}]])\n"
                    expr = f"-f {unit}.sed"
                else:
                    expr = " ".join(f"-e {e['line']}d" for e in edits)
                before += f"""
file(SHA256 {files[-1]} source_hash)
if(NOT source_hash STREQUAL "{pin}")
    message(FATAL_ERROR "Wrong input for {name}")
endif()
execute_process(COMMAND sed -i {expr} {name} RESULT_VARIABLE status)
if(NOT status EQUAL 0)
    message(FATAL_ERROR "Failed to edit {name}")
endif()
"""
    edit(path, "add_application(Heracles", before+"\nadd_application(Heracles")
    edit(path, "    ../engine/engine_unity.c\n    m68k_hot.S", "\n".join("    "+f for f in files))


def control(player):
    name = "pass-control"
    r = build(player, name, lambda src: transform(src, None))
    base = load(directory(player, "control")/"screen.json")["build"]
    assert all(r[k] == base[k] for k in ("application", "free", "bytes", "uci"))
    print(player, "unchanged resource", r["application"], flush=True)
    return r


def listing(root, unit):
    name = "pass_"+unit+".s"
    obj = root/"CMakeFiles/Heracles.dir"/(name+".obj")
    syms = {f[3]: int(f[0], 16) for line in sp.check_output(["nm", "-Sn", obj], text=True).splitlines()
            if len(f := line.split()) == 4 and f[2] in ("t", "T")}
    asm = (root/name).read_text().splitlines()
    rows = defaultdict(list)
    for line in (root/(unit+".lst")).read_text().splitlines():
        if m := re.match(r"^\s*(\d+) ([0-9a-f]{4,}) ([0-9A-F]{4})\b", line):
            rows[int(m[2], 16)].append((int(m[1]), bytes.fromhex(m[3])))
    return syms, asm, rows


def recheck(cert, removed):
    seq = [context.decode(pc, text) for pc, text in cert["program"] if pc not in removed]
    cut, = (j for j, n in enumerate(seq) if n.pc == cert["pc"])
    assert seq[cut].pure
    return context.prove(seq, cut, cert["radius"])


def mapper(folder):
    root = folder/"heracles/build/cmake"
    units = ("engine", "hot")
    code = {unit: listing(root, unit) for unit in units}
    recipe = {u: dict(input=digest(root/f"pass_{u}.s"), applied=[]) for u in units}
    cache = {}

    def locate(sym, program):
        unit, = (u for u in units if sym in code[u][0])
        syms, asm, rows = code[unit]
        if sym not in cache:
            cache[sym] = binary(folder, sym)
        start, raw = cache[sym]
        lines = []
        for p, _ in program:
            i = p-start
            candidates = [n for n, op in rows[syms[sym]+i] if op == raw[i:i+2]]
            if len(candidates) != 1:
                return None
            lines.append(candidates[0])
        # No internal entry (including local labels, directives,
        # macro expansions and their definitions). Every non-comment
        # source line maps to exactly one instruction in this proof.
        region = range(lines[0], lines[-1]+1)
        active = {i: asm[i-1].partition("|")[0].strip() for i in region}
        if lines != [i for i, t in active.items() if t] or any(":" in t for t in active.values()):
            return None
        return unit, lines, active
    return recipe, locate


def prepare(folder, scan):
    recipe, locate = mapper(folder)
    dropped = set()
    for cert in scan["found"]:
        pc = cert["pc"]
        if match := locate(cert["symbol"], cert["program"]):
            unit, lines, active = match
            n = lines[cert["drop"]]
            if recheck(cert, dropped):
                recipe[unit]["applied"].append(dict(pc=pc, line=n, text=active[n]))
                dropped.add(pc)
    assert dropped
    return recipe


def check_link(original, changed, recipe, scan):
    removed = {edit["pc"] for r in recipe.values() for edit in r["applied"]}
    for unit, r in recipe.items():
        name = f"heracles/build/cmake/pass_{unit}.s"
        lines = (original/name).read_bytes().splitlines(True)
        omit = {edit["line"] for edit in r["applied"]}
        assert (changed/name).read_bytes() == b"".join(line for n, line in enumerate(lines, 1) if n not in omit)
    before, after = defaultdict(list), defaultdict(list)
    for pc, sym, text in context.dump(original)[0]:
        if pc not in removed:
            before[sym].append((pc, text))
    new, targets = context.dump(changed)
    for pc, sym, text in new:
        after[sym].append((pc, text))
    translated = {}
    for sym, ops in before.items():
        for (pc, _), other in zip(ops, after[sym], strict=True):
            translated[pc] = other
    for cert in scan["found"]:
        if cert["pc"] in removed:
            for j, (pc, op) in enumerate((p, t) for p, t in cert["program"] if p not in removed):
                new_pc, actual = translated[pc]
                assert actual == op and (j == 0 or new_pc not in targets)
    return len(removed)


def audit(record, scan):
    certs = {x["pc"]: x for x in scan["found"]}
    edits = sorted((e for u in record["recipe"].values() for e in u["applied"]), key=lambda e: e["pc"])
    removed = set()
    for change in edits:
        pc = change["pc"]
        assert pc not in removed and recheck(certs[pc], removed)
        removed.add(pc)
    assert len(removed) == record["deleted"] and removed


def trial(player, scan):
    base = control(player)
    original = directory(player, base["arm"])
    recipe = prepare(original, scan)
    arm = "auto"
    install = lambda src: transform(src, recipe)
    build(player, arm, install)
    count = check_link(original, directory(player, arm), recipe, scan)
    print(player, "linked deletions", count, "of", len(scan["found"]), flush=True)
    rec = dict(control=base, recipe=recipe, deleted=count, panel=screen(player, arm, install))
    audit(rec, scan)
    return rec


if __name__ == "__main__":
    init()
    scan = load(OUT/"context.json")
    save(OUT/"auto.json", {p: trial(p, scan[p]) for p in (WIDE, PLAYER)})
