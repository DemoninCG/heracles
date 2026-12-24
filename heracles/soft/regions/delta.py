"""Explain the panel difference by disjoint buckets of executed instructions."""
from collections import Counter
from contextlib import closing
import gzip
import json
from pathlib import Path
import re
import sys
import tempfile

import economy
import observe
from observe import HERE, OUT, PLAYER, base, digest, guarded, lab, load, save


def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def capture(path):
    lab.disks.inputs()
    assert load(OUT/"choice.json")["transfer"] == ["thread"]
    d = OUT/(PLAYER+"-p1-P6-thread")
    trial = load(d/"measured.json")["panel"]
    disk = d/"mac.dsk"
    assert digest(disk) == trial["build"]["disk"] and digest(d/"probe") == trial["host"]
    assert lab.bench.application(d) == trial["build"]["application"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        source = Path(tmp)
        meta = observe.build(source)
        with closing(lab.bench.guest.HeraclesMacWorker(
                str(disk), maxplus_path=str(source/"maxplus"), core="interp")) as worker:
            assert worker.tt_bytes == 2097152
            r = observe.profile(d, worker, PLAYER)
        # The observer uses the parent as its independent submission oracle.
        # Bind this profile to the disk that actually supplied the instructions.
        assert r["disk"] == base(PLAYER)[0]["jit"]["disk"]
        r.update(disk=digest(disk), metadata=meta)
        path.write_bytes(gzip.compress(json.dumps(r, separators=(",", ":")).encode(), mtime=0))
    print(path, digest(path), flush=True)


def bucket(pc, sym, ins, table):
    if sym != "ab_entry":
        return "callee/"+sym
    if pc in table:
        return "dispatch/table"
    if re.fullmatch(r"jmp %a[0-5]@", ins):
        return "dispatch/indirect"
    if economy.COPY.fullmatch(ins):
        return "frame/copy"
    if economy.LOCAL.search(ins):
        return "frame/other"
    if ins.startswith(("jsr ", "bsr")):
        return "call"
    if re.match(r"^(?:b(?:ra|cs|cc|hi|ls|eq|ne|ge|lt|le|gt|pl|mi|vs|vc)[swl]?|db\w+|jmp) ", ins):
        return "branch"
    if "@" in ins:
        return "memory"
    return "other"


def subtotal(profile, suite):
    r = profile["suites"][suite]
    code = economy.identify(profile)
    table = {p for s, pcs in economy.dispatch(code) if s == "ab_entry" for p in pcs}
    clocks, hits = Counter(), Counter()
    for pc, (op, n, cost) in r["counts"].items():
        sym, text, op2 = code[int(pc)]
        assert op2 == op
        economy.budget(int(pc), op, n, cost)
        key = bucket(int(pc), sym, text, table)
        clocks[key] += cost
        hits[key] += n
    assert sum(clocks.values()) == r["clocks"]
    return hits, clocks


def explain(a, b, panel, native):
    assert a["disk"] == base(PLAYER)[0]["jit"]["disk"] and b["disk"] == panel["build"]["disk"]
    assert a["metadata"]["inputs"] == b["metadata"]["inputs"]
    assert a["metadata"]["executable"] == b["metadata"]["executable"]
    assert all(r["metadata"]["instrument"] in (economy.ORIGINAL, digest(HERE/"observe.py")) for r in (a, b))
    out = {}
    for s in lab.PANEL:
        x, y = a["suites"][s], b["suites"][s]
        assert x["trace"] == y["trace"] == panel["suites"][s]["trace"]
        aa, bb = subtotal(a, s), subtotal(b, s)
        assert aa[0]["dispatch/table"] == 4*native["traces"][s]["inner"]
        assert bb[0]["dispatch/table"] == aa[0]["dispatch/indirect"] == 0
        prices = {}
        for field, old, new in zip(("hits", "clocks"), aa, bb, strict=True):
            cats = sorted(old.keys() | new.keys())
            def sums(test):
                return [sum(v[k] for k in cats if test(k)) for v in (old, new)]
            amounts = {k: [old[k], new[k]] for k in cats if old[k] != new[k]}
            amounts["AB"] = sums(lambda k: not k.startswith("callee/"))
            amounts["rest"] = sums(lambda k: k.startswith("callee/"))
            prices[field] = amounts
        out[s] = dict(prices, panel_ticks=[x["ticks"], y["ticks"]], traced=[x["clocks"], y["clocks"]])
    return out


if __name__ == "__main__":
    guarded()
    assert not sys.argv[1:]
    path = OUT/(PLAYER+"-thread-pc.json.gz")
    if not path.exists():
        capture(path)
    d = OUT/(PLAYER+"-p1-P6-thread")
    a, b = [unpack(p) for p in (OUT/(PLAYER+"-pc.json.gz"), path)]
    economy.validate(d, b)
    out = explain(a, b, load(d/"screen.json"), load(OUT/(PLAYER+"-native.json")))
    if not (OUT/"delta.json").exists():
        save(OUT/"delta.json", out)
    assert load(OUT/"delta.json") == out
    for field in ("hits", "clocks"):
        keys = set().union(*(v[field] for v in out.values()))
        for k in sorted(keys):
            x, y = map(sum, zip(*(v[field].get(k, [0, 0]) for v in out.values())))
            if not k.startswith("callee/") or abs(x-y) > 10000:
                print(field, k, x, y, "saved", x-y)
