"""Replay the proposal experiment, independently of any model, emulator or build."""
import difflib
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile

from arena import (HASH, HERE, OUT, PARENT, PLAYER, WIDE, arm, base, digest, extract,
                   folder, gates, init, lab, load, save)
from player import control, guarded
from restore_contracts import HASH as SEAL, RECORDS, extract as restore, inventory
import entry_witness
import language
import link
import lower
import packets
import price_entry
import round3 as run
import trace_entry

PROTOCOL = "99c2d01f0fde003f1018e358bfbbe96f9c0a9a873b840afce420487f1b7c3c47"
PLAYERS = (PLAYER, WIDE)


def hashes(root):
    return {p.name: digest(p) for p in sorted(root.iterdir()) if p.name != "hashes.json"}


def compare_routes(b, c, counts):
    """Classify the actual R proposal, not just equality of its JSON."""
    z = language.z
    h, p = z.BitVecs("h p", 16)
    env = dict(h=h, p=p)

    def route(tree, when=True):
        if tree[0] == "if":
            cond = language.term(tree[1], env)
            yield from route(tree[2], z.And(when, cond))
            yield from route(tree[3], z.And(when, z.Not(cond)))
        else:
            yield tree, when

    def check(*conditions):
        s = z.SolverFor("QF_BV")
        s.set(timeout=5000)
        s.add(z.ULT(h, 256), *conditions)
        assert s.check() == z.unsat

    first, count = {}, {}
    for k, t in (("B", b), ("C", c)):
        routes = list(route(t))
        (f, cond), = [(v, test) for v, test in routes if v[0] == "filter"]
        assert f[3:] == [2, "hi"]
        first[k], count[k] = (language.term(a, env) for a in f[1:3])
        common = z.And(z.UGE(h, 4), z.ULT(h, 100), z.UGE(p, 4), z.ULE(p, 515))
        fast = common if k == "B" else z.And(common, z.ULE(h, p))
        check(cond != fast)
        check(z.Or(*(test for v, test in routes if v == "no")) != z.ULT(h, 4))
        check(z.Or(*(test for v, test in routes if v == "yes")) !=
              (z.UGE(h, 100) if k == "C" else z.BoolVal(False)))
        assert all(v in ("yes", "no", "slow") or v == f for v, _ in routes)
    check(fast, z.Or(first["C"] != first["B"], count["C"] != count["B"]))
    # No fifty-move hits or stored overrun in the design workload. For
    # 4 <= h < 100 the only empty interval left has p < 4 (hence p < h).
    assert not any(r.get(k, 0) for r in counts.values() for k in ("fifty", "p_over"))
    extra = {k: r.get("p_under_h", 0)-r.get("no_index", 0) for k, r in counts.items()}
    scans = sum(r["scans"] for r in counts.values())
    return dict(RB1_filters=scans, RC2_filters=scans-sum(extra.values()),
                RC2_extra_fallbacks=extra, identical_on_intersection=True)


def discovery(root):
    assert digest(root/"protocol.json") == PROTOCOL
    lock = load(root/"protocol.json")
    assert lock["files"] == run.sources() and lock["parent"] == HASH
    assert lock["model"] == packets.MODEL and lock["budget"] == run.LIMIT
    assert lock["preflight"] == run.PREFLIGHT
    for k in ("trace", "faults"):
        assert lock[k] == digest(root/(k+".json"))
    trace = load(root/"trace.json")
    panel = base(PLAYER)[1]
    assert trace["source"] == digest(HERE/"trace_entry.py") and trace["panel"] == panel
    assert trace_entry.total(trace["stats"]) == trace["counts"]
    faults = load(root/"faults.json")
    regenerated = entry_witness.cases()
    assert regenerated.keys() == faults.keys()
    for k, r in faults.items():
        assert regenerated[k]["tree"] == r["tree"] and regenerated[k]["proof"] == r["proof"] == "sat"
        assert entry_witness.disprove(k[0], r["tree"], r["witness_u16"]) == r["example"]
    choices = {}
    for t in run.TASKS:
        choice = choices[t] = load(root/(t+"-choice.json"))
        assert choice["protocol"] == PROTOCOL and packets.packet(t, trace) == lock["prompts"][t]
        known = {}
        trials = {}

        def price(k, tree, sha):
            path = root/(PLAYER+"-"+k+"-panel.json")
            assert digest(path) == sha == choice["measurements"][k]
            r = trials[k] = load(path)
            assert r["trees"] == {t: tree}
            known[k] = tree
            return r

        ctrls = lock["controls"][t]
        assert {k[1:]: r["tree"] for k, r in ctrls.items()} == language.controls(t)
        for k, r in ctrls.items():
            trial = price(k, r["tree"], r["measured"])
            assert run.charge(trial, k)+r["proof"] == r["charge"] <= run.LIMIT
            assert 0 <= r["generation"] <= run.LIMIT
        prior = None
        for i in (1, 2):
            key = t+"C"+str(i)
            path = root/(key+".json")
            assert digest(path) == choice["attempts"][i-1]
            a = load(path)
            prompt = packets.packet(t, trace, run.diagnostic(prior) if prior else None)
            prior = a
            assert a["protocol"] == PROTOCOL and a["prompt"] == prompt
            reply = a["proposal"]
            assert reply["model"] == lock["model"]
            assert reply["sha"] == hashlib.sha256(packets.body(prompt).encode()).hexdigest()
            assert a["charge"] == a["check_seconds"]+a.get("reuse_seconds", 0)
            if "error" in reply:
                assert a["test"] == {"proof": "transport"} and "measured" not in a and "error" in a
                continue
            assert reply["seconds"] <= run.LIMIT and a["proof_seconds"] <= a["charge"] <= run.LIMIT
            assert price_entry.request(t, reply["raw"]) == a["test"] and a["test"]["proof"] == "unsat"
            tree = a["test"]["tree"]
            same = next((k for k in known if known[k] == tree), None)
            assert a.get("reuse") == same and "error" not in a
            if same:
                trial = trials[same]
                assert a["reuse_seconds"] == run.charge(trial, same)
                assert a["measured"] == choice["measurements"][same]
            else:
                trial = price(key, tree, a["measured"])
            assert a["price"] == run.brief(trial["panel"], panel)
        assert known == choice["trees"] and known.keys() == choice["hunks"].keys() == choice["measurements"].keys()
        assert all(choice[k] == v for k, v in run.decide(t, trials, panel).items())
    r = choices["R"]["trees"]
    return choices, compare_routes(r["RB1"], r["RC2"], trace["counts"])


def check_full(player, r, panel, *, representation=None):
    parent, _ = base(player)
    if representation is not None:
        # P4 verifies the inverse layout and the installed bank separately.
        assert representation["normalized"] == parent["guest_tables"]
        assert representation["bank"] == dict(parent["bank"], disk=r["jit"]["disk"],
                                              deltas=representation["bank"]["deltas"])
        parent = dict(parent, bank=representation["bank"], guest_tables=representation["tables"])
    jit, interp, mem = (r[k] for k in ("jit", "interp", "memory"))
    assert r["baseline"] == parent["total"] and r["reference"] == parent["jit"]["disk"]
    assert all(jit[k] == v for k, v in panel["build"].items())
    assert jit["host"] == panel["host"] and jit["disk"] == interp["disk"] == mem["disk"]
    assert jit["bytes"] == r["installed"]["resource_bytes"] <= 157184 and jit["free"] >= 0
    assert r["diagnostic"]["resource_bytes"] <= 157184 and r["diagnostic"]["free"] >= 0
    assert set(r["startup"]) == {"jit", "interp"} and max(r["startup"].values()) <= 2400
    assert mem["tt"] == jit["tt_bytes"] == interp["tt_bytes"] == 2097152
    assert r["runtime"]["eval_bytes"] == 262144 and mem["free_heap"] > 120*1024
    assert min(jit["remaining"].values()) > 0 and mem["guest_perft"] == parent["memory"]["guest_perft"]
    assert mem["accelerator_mask"] == parent["memory"]["accelerator_mask"]
    assert r["bank"] == dict(parent["bank"], disk=jit["disk"]) and jit["decoder"] == parent["jit"]["decoder"]
    assert all(r[k] == parent[k] for k in ("runtime", "screen", "guest_tables"))
    for field in ("application", "rom", "maxplus", "host", "flags", "free"):
        assert jit[field] == interp[field]
    for mode, count in (("jit", 299), ("interp", 51)):
        suites = r[mode]["suites"]
        assert set(suites) == set(parent[mode]["suites"])
        assert sum(v["searches"] for v in suites.values()) == count
        assert all(v == dict(parent[mode]["suites"][k], ticks=v["ticks"]) for k, v in suites.items())
    total = r["total"]
    assert total == {k: sum(jit["suites"][s][k] for s in lab.PANEL) for k in ("ticks", "nodes")}
    assert total["nodes"] == parent["total"]["nodes"] == control(player)["total"]["nodes"]
    assert r["speed_pct"] == round(100*(parent["total"]["ticks"]/total["ticks"]-1), 5)
    assert r["passes"] == gates.beats_full(r, parent)
    print(player, jit["arm"], [jit["suites"][s]["ticks"] for s in lab.PANEL], total["ticks"],
          r["speed_pct"], "resource/diag", jit["bytes"], r["diagnostic"]["resource_bytes"],
          "heap/stack", mem["free_heap"], min(jit["remaining"].values()), r["startup"], flush=True)


def copies(root):
    for k in ("protocol", "trace", "faults", "R-choice", "W-choice"):
        shutil.copyfile(OUT/(k+".json"), root/(k+".json"))
    for t in run.TASKS:
        for i in (1, 2):
            file = f"{t}C{i}.json"
            a = load(run.ATTEMPTS/file)
            assert a["proposal"] == load(run.ATTEMPTS/file.replace(".json", ".reply.json"))
            assert a["prompt"] == (run.ATTEMPTS/file.replace(".json", ".prompt.txt")).read_text()
            shutil.copyfile(run.ATTEMPTS/file, root/file)
        for k in load(root/(t+"-choice.json"))["trees"]:
            shutil.copyfile(folder(PLAYER, k)/"measured.json", root/(PLAYER+"-"+k+"-panel.json"))


def trial(root, player, key, trees, expected, capture):
    name = player+"-"+key
    srcdir = folder(player, key)
    path = root/(name+"-panel.json")
    if capture:
        test = folder(player, key+"-test")
        shutil.copyfile(srcdir/"measured.json", path)
        trial = load(path)
        assert trial["oracle"] == load(test/"oracle.json")
        assert trial["oracle"]["signatures"] == price_entry.signatures(test)
        assert trial["panel"] == load(srcdir/"screen.json")
        assert digest(srcdir/"probe") == trial["panel"]["host"]
        for d, b in ((srcdir, trial["panel"]["build"]), (test, trial["oracle"]["build"])):
            assert digest(d/"mac.dsk") == b["disk"] and digest(d/"changes.patch") == b["patch"]
            assert digest(d/"uci") == b["uci"] and lab.bench.application(d) == b["application"]
            assert link.canonical(d) == trial["canonical"]
    r = load(path)
    p, o = r["panel"], r["oracle"]
    panel = base(player)[1]
    run.check_panel(p, panel)
    assert p == dict(panel, build=p["build"], suites=p["suites"], ticks=p["ticks"])
    assert r["trees"] == trees and r["qualifies"] == gates.wins(p, panel)
    assert p["build"]["arm"] == arm(key) and p["build"]["player"] == player
    assert o["source"] == digest(HERE/"probe.c") and o["build"]["arm"] == arm(key+"-test")
    assert o["counts"] == [3465*("R" in trees)+3600*("W" in trees)]*4
    assert {"ab_entry", "q_entry"} <= r["canonical"].keys()
    assert all(r["canonical"][k]["size"] == v["size"] for k, v in o["signatures"].items())
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        d = Path(tmp)
        src, flags = extract(player, PARENT, d/"input")
        assert p["build"]["mac_flags"] == flags and p["build"]["flags"] == panel["build"]["flags"]
        file = src/"engine/search.c"
        orig = file.read_text()
        lower.install(src, trees)
        patch = d/"delta"
        patch.write_text("".join(difflib.unified_diff(orig.splitlines(True), file.read_text().splitlines(True),
                                                     "a/heracles/engine/search.c", "b/heracles/engine/search.c")))
        assert digest(patch) == p["build"]["patch"]
        signature = run.hunk(patch)
        if expected is not None:
            assert signature == expected
        return p, signature, inventory(src)


def evaluate(root, capture=False):
    choices, routes = discovery(root)
    print("Filter routes", routes, flush=True)
    advance = [k for c in choices.values() for k in c["transfer"]]
    leaders = [c["rank"][0] for c in choices.values()]
    trees = {k: {t: tree} for t, c in choices.items() for k, tree in c["trees"].items()}
    trees["joint"] = {k[0]: trees[k][k[0]] for k in leaders}
    signatures = {k: sig for c in choices.values() for k, sig in c["hunks"].items()}
    panels, full, status = ({} for _ in range(3))
    controls = {}
    for player in PLAYERS:
        panels[player], full[player], status[player] = {}, {}, {}
        parent, panel = base(player)
        if capture:
            d = folder(player, "base")
            controls[player] = dict(panel=load(d/"screen.json"), restored=digest(d/"tournament.dsk"))
        else:
            controls[player] = load(root/"baselines.json")[player]
        ctrl = controls[player]
        assert ctrl["restored"] == parent["jit"]["disk"]
        b = ctrl["panel"]["build"]
        assert ctrl["panel"] == dict(panel, build=b)
        assert b == dict(panel["build"], disk=b["disk"], arm=arm("base"), patch=b["patch"])

    def check(player, k):
        name = player+"-"+k
        d = folder(player, k)
        compare = leaders if k == "joint" else []
        if k in advance or k == "joint":
            st = status[player][k] = load((OUT if capture else root)/(name+(".json" if capture else "-run.json")))
            assert st["trees"] == trees[k] and st["wall"] > 0
            assert st["expected"] == signatures.get(k)
            if capture:
                save(root/(name+"-run.json"), st)
            if st.get("stop") == "verification":
                assert not st["passed"] and st["failure"]
                print(name, st["failure"].splitlines()[-1])
                measured = d/"measured.json" if capture else root/(name+"-panel.json")
                if measured.exists():
                    panels[player][k] = trial(root, player, k, trees[k], signatures.get(k), capture)[0]
                return
        else:
            st = None
        p, sig, sources = trial(root, player, k, trees[k], signatures.get(k), capture)
        panels[player][k] = p
        if st is None:
            return
        signatures[k] = sig
        assert st["panel"] == p["ticks"] and st["bytes"] == p["build"]["bytes"] and st["hunk"] == sig
        if not all(gates.wins(p, b) for b in [base(player)[1], *(panels[player][i] for i in compare)]):
            assert not st["passed"] and st["stop"] == "panel"
            return
        if capture:
            r = dict(load(d/"result.json"), **load(d/"details.json"))
            mem = folder(player, k+"-mem")
            diag = lab.bench.manifest(mem)
            assert diag["disk"] == digest(mem/"mac.dsk") == r["memory"]["diagnostic"]
            assert diag["source"] == sources and diag["flags"] == p["build"]["flags"]+["-DMEMDIAG"]
            assert lab.installed(d) == r["installed"]
            assert r["diagnostic"] == dict(resource_bytes=lab.installed(mem)["resource_bytes"], free=diag["free"])
            save(root/(name+".json"), r)
            shutil.copyfile(d/"changes.patch", root/(name+".patch"))
        r = full[player][k] = load(root/(name+".json"))
        assert r["sources"] == sources and r["hunks"] == sig
        assert digest(root/(name+".patch")) == r["jit"]["patch"]
        check_full(player, r, p)
        assert r["jit"]["disk"] == st["disk"] and r["total"]["ticks"] == st["full"]
        assert r["speed_pct"] == st["speed_pct"] and r["diagnostic"]["resource_bytes"] == st["diagnostic"]
        assert st["passed"] == (r["passes"] and all(gates.beats_full(r, full[player][i]) for i in compare))

    for player in PLAYERS:
        for k in list(trees)[:-1] if player == PLAYER else advance:
            check(player, k)
    if all(status[p][k]["passed"] for p in PLAYERS for k in leaders):
        check(PLAYER, "joint")
        if status[PLAYER]["joint"]["passed"]:
            check(WIDE, "joint")
    qualified = {p: [k for k, v in status[p].items() if v["passed"]] for p in PLAYERS}
    both = [k for k in qualified[PLAYER] if k in qualified[WIDE]]
    comparisons = {}
    for p in PLAYERS:
        comparisons[p] = {k: {j: dict(panel=gates.wins(panels[p][k], panels[p][j]),
                                     full=gates.beats_full(r, s)) for j, s in full[p].items() if k != j}
                          for k, r in full[p].items()}
    selected = dict(routes=routes, leaders=leaders, qualified=qualified, both=both, comparisons=comparisons)
    if capture:
        save(root/"baselines.json", controls)
        save(root/"selection.json", selected)
        save(root/"hashes.json", hashes(root))
    else:
        assert selected == load(root/"selection.json")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        for p, keys in qualified.items():
            for k in keys:
                restore(p, k, Path(tmp)/(p+"-"+k), root)
    print("Qualified", qualified, flush=True)


def rebuild(player, key):
    report = load(RECORDS/(player+"-"+key+".json"))
    panel = load(RECORDS/(player+"-"+key+"-panel.json"))
    jit = report["jit"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, mac = restore(player, key, Path(tmp)/"input")
        d = Path(tmp)/(player+"-"+key)
        lab.disks.compile_disk(src, d, jit["flags"], mac)
        lab.verify_rebuild(d, {**jit, **report["installed"]})
        assert link.canonical(d) == panel["canonical"]
        out = OUT/"restored"/(d.name+".dsk")
        out.parent.mkdir(exist_ok=True)
        if not out.exists():
            (d/"tournament.dsk").rename(out)
        assert digest(out) == jit["disk"]
        print(out, digest(out), flush=True)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] in (["discovery"], ["freeze"]):
        init()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            copies(root)
            if sys.argv[1] == "discovery":
                choices, routes = discovery(root)
                print(routes)
                for c in choices.values():
                    for k, tree in c["trees"].items():
                        trial(root, PLAYER, k, {k[0]: tree}, c["hunks"][k], False)
            else:
                if RECORDS.exists():
                    raise FileExistsError(RECORDS)
                evaluate(root, True)
                root.rename(RECORDS)
                print("Manifest:", digest(RECORDS/"hashes.json"))
    elif sys.argv[1:] in ([], ["rebuild"]):
        assert digest(RECORDS/"hashes.json") == SEAL and hashes(RECORDS) == load(RECORDS/"hashes.json")
        if len(sys.argv) == 1:
            evaluate(RECORDS)
        else:
            init()
            for p, keys in load(RECORDS/"selection.json")["qualified"].items():
                for k in keys:
                    rebuild(p, k)
    else:
        raise SystemExit("usage: audit_contracts.py [discovery|freeze|rebuild]")
