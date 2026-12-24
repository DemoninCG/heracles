"""CODE 2 marginal repricing on already-linked, unchanged Lasso applications."""
from collections import Counter
import hashlib
from itertools import combinations
from math import log2
from pathlib import Path
from statistics import median
import sys
from time import process_time_ns
import zlib

from workshop import LAB, OUT, PLAYER, RECORDS, WIDE, base, checks, digest, init, lab, load, save

sys.path.insert(0, str(LAB/"review/measurement/v35/disk_compress"))
import mac_rsrc


def measure(path, build):
    assert digest(path/"mac.dsk") == build["disk"]
    size = lab.installed(path)["resource_bytes"]
    assert size == build["bytes"] and lab.bench.application(path) == build["application"]
    rf = (path/"heracles/build/Heracles.bin").read_bytes()[128:128+size]
    attrs, entries = mac_rsrc.parse_rsrc_fork(rf)
    code, = [p for t, i, _, _, p in entries if (t, i) == (b"CODE", 2)]
    start = process_time_ns()
    compressed = zlib.compress(code, 9, wbits=-15)
    ns = process_time_ns()-start
    assert zlib.decompress(compressed, -15) == code
    wrapped = b"HDFL"+len(code).to_bytes(4, "big")+compressed
    changed = [(t, i, n, a, wrapped if (t, i) == (b"CODE", 2) else p) for t, i, n, a, p in entries]
    new = mac_rsrc.build_rsrc_fork(attrs, changed)
    assert mac_rsrc.parse_rsrc_fork(new) == (attrs, changed)
    # Compare the complete contiguous run, including embedded tables.
    first, prefix = lab.binary(path, "unmake_move")
    end, _ = lab.binary(path, "via_gate")
    assert code.count(prefix[:48]) == 1
    off = code.index(prefix[:48])
    span = code[off:off+end-first]
    # Elf2Mac rebases absolute references. Check everything else against
    # the linked symbols, but feed the *actual* bytes to the compressor.
    for name in ("unmake_move", "make_move_search", "make_move_fast"):
        address, raw = lab.binary(path, name)
        sig = checks.normalized(path, name)
        chunk = bytearray(span[address-first:address-first+len(raw)])
        for i, sym, *kind in sig["refs"]:
            if not kind or kind[0] == "R_68K_32":
                chunk[i:i+4] = bytes(4)
        assert hashlib.sha256(chunk).hexdigest() == sig["code"], (path, name)
    return dict(disk=build["disk"], raw=size, packed=len(new), payload=len(code),
                wrapped=len(wrapped), sha=hashlib.sha256(code).hexdigest(), cpu_ns=ns,
                span=len(span), local=len(zlib.compress(span, 9, wbits=-15)),
                entropy=round(sum(n*log2(len(span)/n) for n in Counter(span).values())/8))


def comparison(rows):
    data = {}
    for key in ("span", "entropy", "local", "raw"):
        pairs = [(r[key]-rows["base"][key], r["packed"]-rows["base"]["packed"])
                 for name, r in rows.items() if name != "base"]
        errors = [abs(x-y) for x, y in pairs]
        ranks = [(a-c)*(b-d) for (a, b), (c, d) in combinations(pairs, 2) if b != d]
        caps = range(0, 1025, 32)
        data[key] = dict(median_error=median(errors), max_error=max(errors), ranked=len(ranks),
                         inversions=sum(r < 0 for r in ranks), ties=ranks.count(0),
                         decisions=len(caps)*len(pairs),
                         false_fit=sum(x <= b < y for x, y in pairs for b in caps),
                         false_reject=sum(y <= b < x for x, y in pairs for b in caps))
    return data


def experiment(player):
    base(player)
    assert digest(RECORDS/"baselines.json") == load(RECORDS/"hashes.json")["baselines.json"]
    builds = {"base": load(RECORDS/"baselines.json")[player]["panel"]["build"]}
    for k, r in load(RECORDS/(player+"-panels.json")).items():
        builds[k] = r["panel"]["build"]
    root = LAB/"build/soft/lasso"
    rows = {k: measure(root/(player+"-"+b["arm"]), b) for k, b in builds.items()}
    return dict(rows=rows, scores=comparison(rows), median_ns=median(r["cpu_ns"] for r in rows.values()))


if __name__ == "__main__":
    init()
    result = dict(zlib=zlib.ZLIB_RUNTIME_VERSION, parser=digest(Path(mac_rsrc.__file__)))
    for player in (PLAYER, WIDE):
        r = result[player] = experiment(player)
        print(player, len(r["rows"]), r["scores"], r["rows"]["joint-compact"], r["median_ns"], flush=True)
    save(OUT/"packing.json", result)
