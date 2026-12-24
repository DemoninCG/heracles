"""One realization, independent guest diagnostic and linked player panel."""
from contextlib import closing
import json
import sys
import time

from arena import HERE, OUT, PLAYER, arm, base, checks, digest, edit, folder, gates, init, lab, load, save
from language import controls, parse, prove
import lower
import link


def signatures(d):
    # Both functions may contain absolute calls / data references.
    return {k: checks.normalized(d, k) for k in ("ab_entry", "q_entry")}


def diagnostic(player, key, trees):
    srcfile = HERE/"probe.c"
    def transform(src):
        lower.install(src, trees)
        checks.test_disk(src, "entries")
        macros = "".join("#define P3_"+{"R": "REP", "W": "WINDOW"}[k]+"\n" for k in trees)
        edit(src/"engine/search.c", (checks.HERE/"entries.c").read_text(), macros+srcfile.read_text())

    build = lab.build(player, arm(key+"-test"), transform)
    d = folder(player, key+"-test")
    sig = signatures(d)
    cache = d/"oracle.json"
    if cache.exists():
        r = load(cache)
        assert r["build"] == build and r["source"] == digest(srcfile) and r["signatures"] == sig
        return r
    counts = []
    with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), core="interp")) as w:
        for mode in range(1, 5):
            n, _, _ = w.perft(mode)
            assert n == 3465*("R" in trees)+3600*("W" in trees), (key, mode, n)
            counts.append(n)
    r = dict(build=build, source=digest(srcfile), counts=counts, signatures=sig)
    save(cache, r)
    print(player, key, "interpreter", sum(counts), flush=True)
    return r


def check(player, key, trees):
    t0 = time.monotonic()
    oracle = diagnostic(player, key, trees)
    t1 = time.monotonic()
    entry = lab.build(player, arm(key), lambda src: lower.install(src, trees))
    d = folder(player, key)
    linked = signatures(d)
    save(d/"signatures.json", linked)
    signature = link.canonical(d)
    test = link.canonical(folder(player, key+"-test"))
    save(d/"canonical.json", dict(production=signature, test=test))
    assert signature == test, "entry signature mismatch"
    t2 = time.monotonic()
    r = lab.screen(player, arm(key), lambda src: lower.install(src, trees))
    assert r["build"] == entry and r["host"] == base(player)[1]["host"]
    t3 = time.monotonic()
    times = dict(check=t1-t0, build=t2-t1, screen=t3-t2)
    path = d/"measured.json"
    if path.exists():
        times = load(path)["seconds"]
    row = dict(panel=r, trees=trees, oracle=oracle, seconds=times, canonical=signature,
               qualifies=gates.wins(r, base(player)[1]))
    if not path.exists():
        save(path, row)
    assert row == load(path)
    print(player, key, r["ticks"], r["build"]["bytes"], row["qualifies"], times, flush=True)
    return row


def request(task, text):
    try:
        t = parse(task, text)
    except (TypeError, ValueError, RecursionError) as e:
        return dict(proof="rejected", error=str(e))
    return dict(tree=t, **prove(task, t))


if __name__ == "__main__":
    init()
    if sys.argv[1] == "preflight":
        for key in sys.argv[2:]:
            task = key[0]
            answer = request(task, json.dumps(controls(task)[key[1:]]))
            assert answer["proof"] == "unsat", answer
            check(PLAYER, key, {task: answer["tree"]})
    elif sys.argv[1] == "run":
        task, key = sys.argv[2:]
        row = load(OUT/"attempts"/(key+".input.json"))
        assert row == request(task, row["raw"]) | {"raw": row["raw"]}
        assert row["proof"] == "unsat"
        check(PLAYER, key, {task: row["tree"]})
    else:
        raise SystemExit("usage: price_entry.py preflight KEY... | run TASK KEY")
