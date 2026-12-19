#!/usr/bin/env python3
"""Reconstruct lost table answers without acting on them. Run on a verified host build."""
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys

from history import HERE, ROOT
from build import HOME, OUT, digest
from handoff import verify
from reference import GOLDEN, late_lines

FIELDS = ("probes never_stored evicted recent_eviction eviction_cuts matches denied "
          "stock_cuts conflicts denied_without_usable alternative_usable losses extra "
          "after_denial old older_winner static_only shallow_static").split()
STORES = "fills overwritten protected evictions".split()


def edit(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"expected one anchor for {old!r}")
    return text.replace(old, new)


def instrument(src, dst):
    """Pin all hooks to the verified original; no separate copy of the TT policy."""
    eng = dst/"engine"
    shutil.copytree(src/"heracles/engine", eng)
    shutil.copyfile(HERE/"census.h", eng/"census.h")
    check = (HOME/"trials/proofcheck.h").read_text()
    check = edit(check, "static Dependencies *audit_slot",
                 "static TTEntry audit_alt;\nstatic Dependencies audit_alt_dep;\n"
                 "static Dependencies *audit_slot")
    check = edit(check, "    size_t i =", "    if (e == &audit_alt) return &audit_alt_dep;\n    size_t i =")
    (eng/"proofcheck.h").write_text(check)
    tt = (eng/"tt.c").read_text()
    tt = edit(tt, "int tt_init_buf(", '#include "census.h"\nint tt_init_buf(')
    tt = edit(tt, "void tt_clear(void)\n{", "void tt_clear(void)\n{\n    reset_losses();")
    tt = edit(tt, "    TTEntry *slot;", "    TTEntry *slot;\n    int protect = 0;")
    tt = edit(tt, "            slot->move = move;\n            return;", "            protect = 1;")
    tt = edit(tt, "    slot->key       = key;",
              "    Lost *loser = before_store(board,slot);\n    slot->key = key;")
    tt = edit(tt, "| (flag & 3u));", "| (flag & 3u));\n    after_store(loser,slot,protect);")
    (eng/"tt.c").write_text(tt)
    search = (eng/"search.c").read_text()
    # Wrapped calls delimit subtrees exactly, including AB -> q at the same ply.
    for fn, params, args, tail in [
        ("qsearch", "int q_in_chk", "q_in_chk", "0,0"),
        ("alphabeta", "int allow_null, int in_chk", "allow_null,in_chk", "depth,pv_node"),
    ]:
        depth = "int depth, " if fn == "alphabeta" else ""
        sig = f"static Score {fn}(Board *b, {depth}Score alpha, Score beta, int ply, {params})"
        inner = sig.replace(fn+"(", fn+"_observed(Visit *event, ")
        args = "b,"+("depth," if depth else "")+"alpha,beta,ply,"+args
        search = edit(search, sig+"\n{", f"""{inner};
{sig}
{{
    Visit record = {{0}};
    Score score = {fn}_observed(&record,{args});
    finish_visit(&record,score,g_ctx.nodes,g_ctx.stopped);
    return score;
}}
{inner}
{{""")
        marker = "    tte = tt_probe(b->hash, b->hash_hi);\n"
        after = "    if (tte) tt_move" if not depth else "    if (tte) {"
        search = edit(search, marker+after, marker+
                      f"    observe(event,b,tte,g_ctx.nodes,ply,{tail},alpha,beta);\n"+after)
    search = edit(search, "    /* A shallow LOWER", """    if (!in_chk)
        observe_static(event,static_eval,eval,depth);
    /* A shallow LOWER""")
    (eng/"search.c").write_text(search)
    probe = (HOME/"trials/probe.c").read_text()
    probe = edit(probe, "        search_go(&b, &lim, &res);",
                 "        search_go(&b, &lim, &res);\n        census_report();")
    (dst/"probe.c").write_text(probe)
    subprocess.run(["gcc", "-std=c99", "-O3", "-Wall", "-Wextra", "-DTT_PROOF=2",
                    "-DFAST_PROOF", "-DAUDIT_PROOF", "-I", eng, dst/"probe.c",
                    "-o", dst/"observe"], check=True)


def union(events):
    end = covered = 0
    for a, b, *_ in sorted(events):
        covered += max(0, b-max(end, a))
        end = max(end, b)
    return covered


def root(events, counts, stores, nodes):
    row = Counter(nodes=nodes, roots=1, covered=union(events), raw=sum(b-a for a,b,*_ in events),
                  censored=sum(r[2] for r in events), zero=sum(r[1] == r[0] for r in events))
    for k, test in [("ab", lambda r: not r[3]), ("q", lambda r: r[3]),
                    ("denial", lambda r: r[5]), ("protected", lambda r: r[4] == 2),
                    ("overwritten", lambda r: r[4] == 1), ("old", lambda r: r[11] != r[22])]:
        row[k+"_covered"] = union(r for r in events if test(r))
    assert len(counts) == 2
    for tag, vals in zip(("ab","q"), counts):
        c = dict(zip(FIELDS, vals, strict=True))
        assert c["probes"] == c["matches"] + c["never_stored"] + c["evicted"]
        assert c["extra"] == sum(r[3] == int(tag == "q") for r in events)
        assert c["old"] == sum(r[3] == int(tag == "q") and r[11] != r[22] for r in events)
        row.update({tag+"_"+k: v for k, v in c.items()})
    row.update(dict(zip(STORES, stores, strict=True)))
    assert row["covered"] <= row["raw"] and row["covered"] <= nodes
    return row


def replay(dst, name, lines, host):
    run = subprocess.run([dst/"observe", "102400"], input="\n".join(lines)+"\n",
                         text=True, capture_output=True)
    raw = dst/(name+".log")
    raw.write_text(run.stderr)
    run.check_returncode()
    assert run.stdout.splitlines() == host
    events, counts, rows, witnesses = [], [], [], []
    for line in run.stderr.splitlines():
        fields = line.split()
        if fields[0] == "E":
            event = [int(x, 16 if i == 10 else 10) for i, x in enumerate(fields[1:])]
            assert len(event) == 24 and event[0] <= event[1] <= 102400
            events.append(event)
        elif fields[0] == "C":
            counts.append(list(map(int, fields[1:])))
        elif fields[0] == "R":
            nodes = int(host[len(rows)].split()[-1])
            assert all(e[1] <= nodes for e in events)
            rows.append(root(events, counts, list(map(int, fields[1:])), nodes))
            if events:
                witnesses.append((len(rows)-1, max(events, key=lambda r: r[1]-r[0])))
            events, counts = [], []
        elif line.startswith("depth:"):
            break
        else:
            raise ValueError(line)
    assert len(rows) == len(host) and not events and not counts
    totals = {}
    for label in ["all", "even", "odd"]:
        data = Counter()
        for i, row in enumerate(rows):
            family = i//3 if name == "late" else i if i < 32 else 32+(i-32)//3
            if label == "all" or family%2 == int(label == "odd"):
                data.update(row)
        print(name, label, data["roots"], data["covered"], "/", data["nodes"],
              "%.4f%%" % (100*data["covered"]/data["nodes"]))
        totals[label] = dict(data)
    return dict(totals=totals, raw_sha256=digest(raw), max_examples=witnesses,
                per_root=[[r[k] for k in ("nodes","covered","raw","censored","ab_extra","q_extra")]
                          for r in rows])


def main(name, dst, result):
    if not __debug__:
        raise RuntimeError("enable assertions")
    subprocess.run(["sha256sum", "-c", "--quiet", "heracles/trials/golden/sources.sha256"],
                   cwd=ROOT, check=True)
    verify(name, "SprintAD")
    dst.mkdir(parents=True, exist_ok=False)
    instrument(OUT/name, dst)
    fixture = json.loads((GOLDEN/"SprintAD.json").read_text())["suites"][0]
    late = json.loads((GOLDEN/"late.json").read_text())
    log = dict(uci=digest(OUT/name/"uci"), observer=digest(dst/"observe"),
               per_root_fields="nodes covered raw censored ab_extra q_extra",
               example="root0, [start end stopped q kind denied ply depth alpha beta key48 age "
                       "then stock and alternative: move score depth flag age context]",
               ordinary=replay(dst, "ordinary", fixture["lines"], fixture["host"]),
               late=replay(dst, "late", late_lines([m.split() for m in late["moves"]]),
                           late["SprintAD"]["host"]))
    with result.open("x") as f:
        json.dump(log, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3]))
