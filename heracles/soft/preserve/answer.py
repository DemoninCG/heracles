"""Measure what is gained by knowing a result or the entire future path."""
from collections import Counter
import re
import sys

import demand as d
import paths

LOCK = "c9bddcf4e040528caf7154e989673a2385e68ab127dba053891466d094aa15f1"


def split(graph, ops, site):
    start = site["pc"]+6
    if site["name"] == "unmake_move":
        return {"void": start}
    assert ops[start] == "tstl %d0" or re.fullmatch(r"movel %d0,%sp@\(\d+\)", ops[start])
    read, kill, (branch,) = graph[start]
    m = d.BCC.fullmatch(ops[branch])
    assert not read and not kill and m and m[1] in ("eq", "ne")
    read, kill, (skip, take) = graph[branch]
    assert not read and not kill and take == int(m[2], 16)
    return {"0": take, "1": skip} if m[1] == "eq" else {"0": skip, "1": take}


def analyze(row, trace, profile):
    assert trace["protocol"]["parent"] == paths.parent.HASH
    assert trace["meta"]["inputs"] == profile["metadata"]["inputs"]
    assert list(profile["suites"]) == list(trace["suites"])
    report = row["report"]
    graph, ops, targets, calls = paths.rules(row)
    sites = {s["pc"]: s for s in report["sites"]}
    assert {i: v["name"] for i, v in sites.items()} == calls
    regs, exits, conditional = {}, {}, {}
    for i, v in sites.items():
        regs[i] = sorted(set(report["ledger"][v["name"]]["mask"]) & set(d.REGS))
        exits[i] = split(graph, ops, v)
        for flag, addr in exits[i].items():
            dead = [r for r in regs[i] if d.confirm(graph, addr, r)]
            assert set(v["dead"]) <= set(dead)
            conditional[f"{i}/{flag}"] = dict(start=addr, drop=dead, visits=[], observed=None)
    jumps = {pc for pc, op in ops.items() if op == paths.JMP}
    edges = Counter()
    ab, = [i for i, v in sites.items() if v["caller"] == "ab_entry" and v["name"] == "make_move_search"]
    proof = []
    totals = {}
    actual_dead = {}
    rules = dict(graph)
    for pc in jumps:
        rules[pc] = 0, 0, targets
    for index, (name, sample) in enumerate(trace["suites"].items()):
        ref = profile["suites"][name]
        assert (sample["trace"], sample["ticks"]) == (ref["trace"], ref["ticks"])
        used, visits, outcomes, counter, by_site = Counter(), Counter(), Counter(), Counter(), Counter()
        for pc, flag, seq, n in sample["paths"]:
            assert n > 0 and flag in (0, 1) and seq[0] == pc+6
            outcome = "void" if "void" in exits[pc] else str(flag)
            key = f"{pc}/{outcome}"
            if outcome != "void":
                assert seq[2] == exits[pc][outcome]
            outcomes[key] += n
            visits[pc] += n
            live, old, after_jump = d.ALL, 0, False
            first_d5 = None
            for j, at in enumerate(seq):
                used[at] += n
                reads, kills, succ = rules[at]
                if j == len(seq)-1:
                    assert not succ and reads == d.ALL
                else:
                    next_pc = seq[j+1]
                    assert next_pc in succ, (at, ops[at], next_pc)
                    if at in jumps:
                        edges[f"{at}/{next_pc}"] += n
                        after_jump = True
                    if pc == ab and first_d5 is None and reads & live & d.bits("d5"):
                        first_d5 = j
                        counter["uses"] += n
                        if after_jump and ops[at] == "cmpal %d5,%a4":
                            assert reads & live & d.bits("d5") == d.bits("d5")
                            assert ops[next_pc].startswith("bge")
                            counter["cmp_after_jump"] += n
                            counter["cmp_answer_"+outcome] += n
                            assert seq[j+2] in rules[next_pc][2]
                            taken = seq[j+2] == rules[next_pc][2][1]
                            counter["taken" if taken else "fallthrough"] += n
                            path = seq[:j+3]
                            if not proof or len(proof) > len(path):
                                proof = path
                old |= reads & live
                live &= ~kills
            back = 0
            for at in reversed(seq):
                reads, kills, _ = rules[at]
                back = reads | (back & ~kills)
            assert old == back
            dead = {r for r in regs[pc] if not (d.bits(r) & old)}
            assert set(conditional[key]["drop"]) <= dead
            actual_dead.setdefault(key, dead.copy()).intersection_update(dead)
            by_site[pc] += 16*n*len(dead)
        for pc, site in sites.items():
            assert visits[pc] == site["visits"][index]
        for a, n in used.items():
            assert n <= ref["counts"][str(a)][1], a
        for key in conditional:
            conditional[key]["visits"].append(outcomes[key])
        totals[name] = dict(calls=sum(visits.values()), paths=len(sample["paths"]), events=sum(used.values()),
                            ticks=sample["ticks"], oracle=sum(by_site.values()),
                            oracle_by_site={str(k): v for k, v in by_site.items()}, witness=dict(counter))
    observed_sites = {}
    clocks = Counter()
    for pc in sites:
        options = []
        for outcome in exits[pc]:
            key = f"{pc}/{outcome}"
            v = conditional[key]
            n = sum(v["visits"])
            if n:
                options.append(actual_dead[key])
                v["observed"] = sorted(actual_dead[key])
                clocks["answer"] += 16*n*len(v["drop"])
                clocks["observed_answer"] += 16*n*len(v["observed"])
        if options:
            common = set.intersection(*options)
            observed_sites[str(pc)] = sorted(common)
            clocks["observed_site"] += 16*sum(sites[pc]["visits"])*len(common)
    clocks["site"] = report["levels"]["site"]["total"]
    clocks["path"] = sum(v["oracle"] for v in totals.values())
    assert clocks["site"] <= clocks["answer"] <= clocks["observed_answer"] <= clocks["path"]
    assert clocks["site"] <= clocks["observed_site"] <= clocks["observed_answer"]
    assert sum(v["calls"] for v in totals.values()) == sum(sum(s["visits"]) for s in sites.values())
    print("Clocks", dict(clocks), "ticks", sum(v["ticks"] for v in totals.values()), flush=True)
    print("AB make D5", [v["witness"] for v in totals.values()], "shortest", proof, flush=True)
    print("Answer splits", {k: (v["drop"], sum(v["visits"])) for k, v in conditional.items()
                            if v["drop"] != sites[int(k.split("/")[0])]["dead"]}, flush=True)
    return dict(totals=totals, clocks=dict(clocks), answer=conditional, observed=observed_sites,
                edges=dict(edges), proof=[[pc, ops[pc]] for pc in proof])


def run(root, trace):
    assert d.digest(root/"paths-lock.json") == LOCK
    f = d.load(root/"paths-lock.json")
    assert f == trace["protocol"] and f["input"] == d.digest(root/"p9.json.gz")
    assert f["files"] == {k: d.digest(d.HERE/k) for k in paths.FILES}
    return analyze(d.mine.delta.unpack(root/"p9.json.gz"), trace, paths.pilot()[0])


if __name__ == "__main__":
    d.guarded()
    assert not sys.argv[1:]
    run(d.OUT, d.load(d.OUT/"trace.json"))
