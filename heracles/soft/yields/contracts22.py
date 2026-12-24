"""Project the P6 continuation idiom onto reset locals and observable yield predicates."""
from collections import deque
from itertools import combinations
import json
from pathlib import Path
import re
import subprocess as sp
import tempfile

from observe22 import OUT, PLAYER, KEY, b, parent, t


def walk(n):
    yield n
    for x in n.get("inner", []):
        yield from walk(x)


def direct(n):
    while n.get("kind") in ("ParenExpr", "ImplicitCastExpr"):
        n, = n["inner"]
    return n


def ref(n):
    return direct(n).get("referencedDecl", {}).get("id")


def parse(src, flags):
    # Layout checks require the target and the whole unity translation
    # unit. No system library is linked; this host lacks 32-bit glibc.
    root = src.parent
    (root/"gnu").mkdir(exist_ok=True)
    (root/"gnu/stubs-32.h").touch()
    text = sp.check_output(["clang", "-target", "m68k", "-ffreestanding", "-fpack-struct=2",
                            "-I", root, "-std=gnu99", "-D__m68k__", "-DRELEASE_PROBE", *flags,
                            "-fsyntax-only", "-Xclang", "-ast-dump=json", "-Xclang",
                            "-ast-dump-filter=ab_entry", "engine_unity.c"], cwd=src/"engine", text=True)
    decl, end = json.JSONDecoder().raw_decode(text)
    body = json.loads(text[end:])
    assert decl["name"] == body["name"] == "ab_entry"
    return body


def project(tree, typed=True):
    """Outside the projected writes and transfers, every chess branch is opaque."""
    up = {id(c): n for n in walk(tree) for c in n.get("inner", [])}
    jump, = (n for n in walk(tree) if n.get("kind") == "IndirectGotoStmt")
    loop = up[id(up[id(jump)])]
    test, body = loop["inner"]
    assert loop["kind"] == "WhileStmt" and test["opcode"] == "=="
    assert direct(test["inner"][1])["referencedDecl"]["name"] == "MV_NONE"
    move = ref(test["inner"][0])
    stage, = (ref(n) for n in walk(jump) if n.get("kind") == "DeclRefExpr")
    initial, = (n["inner"][-1]["name"] for n in walk(tree) if n.get("id") == stage)
    outer = up[id(loop)]["inner"]
    i = outer.index(loop)
    decls = [s["inner"][0] for s in outer[:i]]
    assert decls[0]["id"] == move and direct(decls[0]["inner"][-1])["referencedDecl"]["name"] == "MV_NONE"
    guard = outer[i+1]
    assert guard["kind"] == "IfStmt" and guard["inner"][1]["kind"] == "BreakStmt"
    eq = guard["inner"][0]
    assert eq["opcode"] == "==" and ref(eq["inner"][0]) == move
    assert direct(eq["inner"][1])["referencedDecl"]["name"] == "MV_NONE"
    regs = {d["id"]: d["name"] for d in decls[1:]}
    assert all(direct(d["inner"][-1]).get("value") == "0" for d in decls[1:])
    tracked = {move, stage, *regs}
    flags, payloads = set(), set()

    def untouched(stmt):
        assert not any(n.get("kind") in ("ReturnStmt", "GotoStmt", "IndirectGotoStmt", "LabelStmt")
                       or n.get("referencedDecl", {}).get("id") in tracked for n in walk(stmt))

    # Enumerate one handler, stopping immediately on continue/break.
    # A path is (successor, yield type, names written, terminator).
    def step(stmt, paths):
        kind = stmt["kind"]
        if kind == "CompoundStmt":
            for child in stmt["inner"]:
                ended = {p for p in paths if p[-1]}
                paths = ended | step(child, paths-ended)
        elif kind == "IfStmt":
            cond, yes, *no = stmt["inner"]
            untouched(cond)
            paths = step(yes, paths) | (step(no[0], paths) if no else paths)
        elif kind in ("ContinueStmt", "BreakStmt"):
            paths = {(s, m, w, kind) for s, m, w, _ in paths}
        elif stmt.get("opcode") == "=" and ref(stmt["inner"][0]) in tracked:
            lhs, rhs = stmt["inner"]
            key = ref(lhs)
            untouched(rhs)
            rhs = direct(rhs)
            if key == stage:
                labels = rhs["inner"][1:] if rhs["kind"] == "ConditionalOperator" else [rhs]
                assert all(x["kind"] == "AddrLabelExpr" for x in labels)
                paths = {(x["name"], m, w, "") for _, m, w, _ in paths for x in labels}
            elif key == move:
                # Underpromotions in the quiet list mean even those yields
                # must admit tactical values. Only bad_caps has a type fact.
                bad = (rhs["kind"] == "ArraySubscriptExpr" and
                       direct(rhs["inner"][0])["referencedDecl"]["name"] == "bad_caps")
                domain = "T" if typed and bad else "QT" if bad else "-QT"
                paths = {(s, v, w, "") for s, _, w, _ in paths for v in domain}
            else:
                (flags if rhs.get("value") == "1" else payloads).add(key)
                paths = {(s, m, w | {regs[key]}, "") for s, m, w, _ in paths}
        else:
            untouched(stmt)
            assert kind != "ForStmt" or not any(x.get("kind") == "ContinueStmt" for x in walk(stmt))
        return paths

    statements = iter(body["inner"])
    assert next(statements) is jump
    graph = {}
    for label in statements:
        assert label["kind"] == "LabelStmt"
        name = label["name"]
        sub, = label["inner"]
        if sub["kind"] != "BreakStmt":
            assert next(statements)["kind"] == "ContinueStmt"
        paths = step(sub, {(name, "-", frozenset(), "")})
        assert all(m == "-" for _, m, _, end in paths if end == "BreakStmt")
        graph[name] = sorted({(s, m, tuple(sorted(w))) for s, m, w, end in paths if end != "BreakStmt"})
    assert set(regs) == flags | payloads and not flags & payloads

    # The supplied type observation is the immutable MV_IS_TACTICAL(m).
    tail = [n for stmt in outer[i+1:] for n in walk(stmt)]
    tactical, = (n for n in tail if n.get("kind") == "VarDecl" and n.get("name") == "is_tact")
    pred = direct(tactical["inner"][-1])
    assert pred["opcode"] == "!=" and direct(pred["inner"][1])["value"] == "0"
    masked = direct(pred["inner"][0])
    assert masked["opcode"] == "&" and ref(masked["inner"][0]) == move
    assert direct(masked["inner"][1])["value"] == str(0x8080)

    def facts(cond, truth):
        c = direct(cond)
        if c.get("opcode") == "!":
            return facts(c["inner"][0], not truth)
        if c.get("opcode") == "&&" and truth:
            return set().union(*(facts(x, True) for x in c["inner"]))
        if ref(c) == tactical["id"]:
            return {"T" if truth else "Q"}
        if ref(c) in flags and truth:
            return {regs[ref(c)]}
        return set()

    reads = {v: [] for v in regs.values()}
    for n in tail:
        if n.get("kind") != "DeclRefExpr" or ref(n) not in tracked | {tactical["id"]}:
            continue
        use = up[id(n)]
        while use["kind"] == "ParenExpr":
            use = up[id(use)]
        assert use.get("castKind") == "LValueToRValue"
        if ref(n) not in regs:
            continue
        guards = set()
        child = n
        while child is not loop and up[id(child)] is not up[id(loop)]:
            node = up[id(child)]
            if node["kind"] in ("IfStmt", "ConditionalOperator") and child is not node["inner"][0]:
                guards |= facts(node["inner"][0], child is node["inner"][1])
            child = node
        reads[regs[ref(n)]].append(sorted(guards))
    return initial, graph, reads, sorted(regs[f] for f in flags)


def solve(tree, typed=True):
    start, graph, reads, flags = project(tree, typed)
    # After yielding, any return to the picker resets all locals.
    queue = deque([(start, frozenset(), [])])
    seen, yields = set(), {}
    while queue:
        here, live, path = queue.popleft()
        if (here, live) in seen:
            continue
        seen.add((here, live))
        for dst, kind, writes in graph[here]:
            after = live.union(writes)
            if kind == "-":
                queue.append((dst, after, path+[here]))
            else:
                yields.setdefault((here, dst, kind, after), path+[here])
                queue.append((dst, frozenset(), []))

    # Independent simple path expansion between resets. Cut only a
    # repeated (handler, written set), never just a repeated handler.
    check, pending, resets = set(), {start}, set()
    def expand(here, live, visited):
        if (here, live) in visited:
            return
        for dst, kind, writes in graph[here]:
            after = live.union(writes)
            if kind != "-":
                check.add((here, dst, kind, after))
                if dst not in resets:
                    pending.add(dst)
            else:
                expand(dst, after, visited | {(here, live)})
    while pending:
        label = pending.pop()
        resets.add(label)
        expand(label, frozenset(), set())
    assert check == yields.keys()

    def report(name, rows):
        assert rows
        conflict = None
        keys = []
        features = ("entry", "next", "type")
        for size in range(4):
            for indices in combinations(range(3), size):
                known = {}
                for r in rows:
                    other = known.setdefault(tuple(r[i] for i in indices), r)
                    if (name in other[3]) != (name in r[3]):
                        if indices == (1,):
                            conflict = [dict(path=yields[x], successor=x[1], kind=x[2],
                                             written=sorted(x[3])) for x in (other, r)]
                        break
                else:
                    keys.append([features[i] for i in indices])
        rules = [s for s in graph if any(x[1] == s and name in x[3] for x in rows)]
        return dict(minimal=[k for k in keys if not any(set(j) < set(k) for j in keys)],
                    next_true=rules if not conflict else None, conflict=conflict)

    results = {}
    for name, guards in reads.items():
        demand = [x for x in yields if any(set(g) <= x[3] | {x[2]} for g in guards)]
        assert demand
        if name in flags:
            results[name] = dict(all=report(name, yields), used=report(name, demand))
        else:
            results[name] = dict(written_on_every_read=all(name in x[3] for x in demand))
    return dict(states=len(seen), outcomes=len(yields), reads=reads, results=results)


def run():
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        src, flags = parent.extract(PLAYER, KEY, Path(d)/"input")
        tree = parse(src, flags)
        original = solve(tree)
        weak = solve(tree, False)
        f = src/"engine/search.c"
        text = f.read_text()
        marker = "        if (m == excl) continue;"
        assert text.count(marker) == 1
        f.write_text(text.replace(marker, marker+"\n        (void)have_hist;"))
        extra = solve(parse(src, flags))
        names = {"is_bad_cap": "x22", "have_hist": "y22", "m_hist": "z22", "stage": "resume22"}
        pattern = r"\b("+"|".join(names)+r")\b"
        rename = lambda text: re.sub(pattern, lambda m: names[m[0]], text)
        f.write_text(rename(text))
        renamed = solve(parse(src, flags))
        wanted = json.loads(rename(json.dumps(original)))
        # Written sets are serialized in name order, unlike the path.
        for r in wanted["results"].values():
            for cut in ("all", "used"):
                for witness in r.get(cut, {}).get("conflict") or []:
                    witness["written"].sort()
        assert renamed == wanted, (renamed, wanted)
        r = original["results"]
        assert r["is_bad_cap"]["all"]["next_true"] == ["P6_STG_BAD_TACT"]
        assert r["have_hist"]["all"]["conflict"] and r["have_hist"]["used"]["next_true"] == ["P6_STG_QUIET"]
        assert r["m_hist"]["written_on_every_read"]
        assert all(v["results"]["have_hist"]["used"]["conflict"] for v in (weak, extra))
        return dict(original=original, untyped=weak["results"]["have_hist"]["used"],
                    extra=extra["results"]["have_hist"]["used"], renamed=names)


if __name__ == "__main__":
    b.weave.guarded()
    OUT.mkdir(parents=True, exist_ok=True)
    result = run()
    t.fixed(OUT/"contracts.json", result)
    print(result)
