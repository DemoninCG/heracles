"""Disjoint caller and callee accounting for P8a; no changes to guest code."""
from collections import Counter
from contextlib import closing
import gzip
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

import mine
from mine import HERE, OUT, PLAYER, base, delta, digest, economy, guarded, lab, load, save
import branch
import observe
from lower_ports import PREFIX, stage
import restore_ports as ports
from audit_contracts import hashes

UNITS = ("make_move_search", "unmake_move", "see_ge")
KEYS = (*UNITS, "two", "three")
SUITES = tuple(lab.PANEL)


def common_see(d):
    """Count all SEE invocations, including calls that skip the public stub."""
    pc, raw = lab.binary(d, "see_ge")
    elf = d/"heracles/build/cmake/Heracles.code.bin.gdb"
    syms = [int(r[0], 16) for l in sp.check_output(["nm", "-n", elf], text=True).splitlines()
            if len(r := l.split()) == 3 and r[-1] == PREFIX+"see_ge"]
    if not syms:
        return pc, raw
    common, = syms
    assert common-pc == 12 and raw[:12].hex() == "206f0004302f0008322f000a"
    return common, raw[12:]


def profile(d, exe, meta):
    panel = load(d/"screen.json")
    disk = d/"mac.dsk"
    assert digest(disk) == panel["build"]["disk"] and digest(d/"probe") == panel["host"]
    assert lab.bench.application(d) == panel["build"]["application"]
    address = common_see(d)
    original, origin = lab.binary, observe.origin
    def anchor(worker, path):
        with patch.object(lab, "binary", original):
            return origin(worker, path)
    def counter(path, symbol):
        return address if symbol == "see_ge" else original(path, symbol)
    with closing(lab.bench.guest.HeraclesMacWorker(str(disk), maxplus_path=str(exe), core="interp")) as w:
        assert w.tt_bytes == 2097152
        with patch.object(observe, "origin", anchor), patch.object(lab, "binary", counter):
            record = observe.profile(d, w, PLAYER)
    assert record["disk"] == base(PLAYER)[0]["jit"]["disk"]
    return dict(record, disk=digest(disk), metadata=meta)


def collect(keys):
    lab.disks.inputs()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src = Path(tmp)
        meta = observe.build(src)
        for k in keys:
            assert k in KEYS
            d = OUT/(PLAYER+"-p1-P8-"+k)
            assert digest(d/"measured.json") == load(OUT/"choice.json")["measurements"][k]
            path = OUT/(k+"-pc.json.gz")
            if not path.exists():
                r = profile(d, src/"maxplus", meta)
                path.write_bytes(gzip.compress(json.dumps(r, separators=(",", ":")).encode(), mtime=0))
            r = delta.unpack(path)
            assert r["disk"] == digest(d/"mac.dsk") and r["metadata"] == meta
            print(k, digest(path), flush=True)
            economy.validate(d, r)


def classify(sym, ins):
    if sym in ("ab_entry", "q_entry", "search_go"):
        # Treat each instruction once. In particular a push from the frame
        # is stack setup, not a second frame-to-register transfer.
        if ins.endswith(",%sp@-") or ins.startswith(("pea ", "moveml ")):
            kind = "push/save"
        elif re.fullmatch(r"(?:addql #\d+|lea %sp@\(\d+\)),%sp", ins):
            kind = "pop"
        else:
            kind = delta.bucket(0, "ab_entry", ins, {})
        return sym+"/"+kind
    if sym in (*UNITS, "make_move_fast"):
        return "kernel/"+sym
    return "other"


def measure(r):
    code = economy.identify(r)
    out = {}
    for s, row in r["suites"].items():
        assert row["trace"] == base(PLAYER)[1]["suites"][s]["trace"]
        clocks, hits, extras = Counter(), Counter(), Counter()
        for pc, (op, n, cost) in row["counts"].items():
            sym, ins, word = code[int(pc)]
            assert op == word
            economy.budget(int(pc), op, n, cost)
            key = classify(sym, ins)
            clocks[key] += cost
            hits[key] += n
            if op in branch.ZERO:
                extras[sym] += 10*(n-cost//8)
        assert sum(clocks.values()) == row["clocks"]
        out[s] = dict(hits=hits, clocks=clocks, corrections=extras, ticks=row["ticks"])
    return out


def decompose(root, trials):
    ref = stage.RECORDS/(PLAYER+"-pc.json.gz")
    assert digest(stage.RECORDS/"hashes.json") == stage.HASH
    assert digest(ref) == load(stage.RECORDS/"hashes.json")[ref.name]
    original = delta.unpack(ref)
    assert original["disk"] == base(PLAYER)[0]["jit"]["disk"]
    table = {"base": measure(original)}
    for k in KEYS:
        r = delta.unpack(root/(k+"-pc.json.gz"))
        assert all(r["metadata"][f] == original["metadata"][f] for f in ("inputs", "executable"))
        assert r["metadata"]["instrument"] == digest(observe.HERE/"observe.py")
        assert r["disk"] == trials[k]["panel"]["build"]["disk"]
        table[k] = measure(r)
    def combine(weights):
        rows = {}
        for s in (*SUITES, "aggregate"):
            rows[s] = {}
            for f in ("clocks", "hits", "corrections"):
                diff = Counter()
                for k, w in weights.items():
                    for suite in SUITES if s == "aggregate" else (s,):
                        diff.update({a: w*b for a, b in table[k][suite][f].items()})
                parts = {a: b for a, b in sorted(diff.items()) if b}
                rows[s][f] = dict(total=sum(diff.values()), parts=parts)
                if f == "clocks":
                    totals = Counter()
                    for a, b in diff.items():
                        totals[a.split("/")[0]] += b
                    rows[s]["symbols"] = dict(totals)
                    rows[s]["copies"] = sum(b for a, b in diff.items() if a.endswith("/frame/copy"))
        return rows
    savings = {k: combine({"base": 1, k: -1}) for k in KEYS}
    surplus = {k: combine({"base": 1-n, k: -1, **{name: 1 for name in UNITS[:n]}})
               for k, n in (("two", 2), ("three", 3))}
    for k, v in {**savings, **{"extra/"+k: v for k, v in surplus.items()}}.items():
        a = v["aggregate"]
        print(k, a["clocks"]["total"], a["symbols"], "copies", a["copies"],
              "extra charges", a["corrections"]["total"], flush=True)
    return dict(table=table, savings=savings, surplus=surplus)


def audit(freeze):
    records = ports.RECORDS
    assert digest(records/"hashes.json") == ports.HASH
    trials = {}
    for k in KEYS:
        path = records/(PLAYER+"-"+k+"-panel.json")
        assert digest(path) == load(records/"hashes.json")[path.name]
        trials[k] = load(path)
    inputs = dict(p8=ports.HASH, p6=stage.HASH,
                  local={f: digest(HERE/f) for f in ("attribution.md", "attribution.py")})
    root = HERE/"profiles"
    if freeze:
        assert not root.exists()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            dest = Path(tmp)/"profiles"
            dest.mkdir()
            for k in KEYS:
                path = OUT/(k+"-pc.json.gz")
                economy.validate(OUT/(PLAYER+"-p1-P8-"+k), delta.unpack(path))
                shutil.copyfile(path, dest/path.name)
            save(dest/"inputs.json", inputs)
            save(dest/"delta.json", decompose(dest, trials))
            save(dest/"hashes.json", hashes(dest))
            dest.rename(root)
    else:
        assert hashes(root) == load(root/"hashes.json")
        assert load(root/"inputs.json") == inputs
        assert load(root/"delta.json") == decompose(root, trials)
    print("Profile manifest", digest(root/"hashes.json"))


if __name__ == "__main__":
    guarded()
    if sys.argv[1:] == ["collect"]:
        collect(KEYS)
    elif sys.argv[1:2] == ["collect"]:
        collect(sys.argv[2:])
    elif sys.argv[1:] in ([], ["freeze"]):
        audit(len(sys.argv) == 2)
    else:
        raise SystemExit("usage: attribution.py [collect [KEY ...] | freeze]")
