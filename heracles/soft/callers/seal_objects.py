"""Validate P9c against the original objects, replay with just eight donors thereafter."""
import gzip
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

import objects
from objects import DIAGONAL, HERE, KEYS, LINKED, OUT, PLAYER, WORK, digest, guarded, load, save, trio
from audit_contracts import hashes

PIN = "68d2237b764623345be51615cf18c5043f98e9375b4f039c0033e6672ecbb201"
FORECAST = "6c04d1be23df2e5134b9741c2926b2822af256a58497216aad71a784d8204db0"
RECORDS = HERE/"unity"
HASH = "6899f5a1ddec4aabb08b10baea377e96f638281ea4f4f711c71d1b596d4f7757"


def actual(file, obj):
    # Cross-check the new parser with binutils. No compiler FFI or
    # assembly dump is involved in joining the predictions themselves.
    rows = sp.check_output(["objdump", "-h", file], text=True).splitlines()
    text, = [r.split() for r in rows if " .text " in r]
    n, a = (int(text[i], 16) for i in (2, 5))
    assert file.read_bytes()[a:a+n].hex() == obj["text"]
    syms = sp.check_output(["nm", "-Sn", file], text=True).splitlines()
    sized = {f[3]: [int(f[0], 16), int(f[1], 16)] for line in syms
             if len(f := line.split()) == 4 and f[2] in ("t", "T")}
    assert sized == {k: v[:2] for k, v in obj["functions"].items()}
    data = sp.check_output(["readelf", "-Wr", file], text=True)
    rows = data.split("'.rela.text'")[1].split("\n\n")[0].splitlines()[2:]
    refs = []
    for row in rows:
        pc, _, typ, _, name, sign, offset = row.split()
        assert typ == "R_68K_32" and sign in ("+", "-")
        refs.append([int(pc, 16), name, int(sign+offset, 16)])
    assert sorted(refs) == obj["relocs"]


def check(root, capture):
    assert digest(root/"protocol.json") == PIN and digest(root/"forecast.json") == FORECAST
    protocol = load(root/"protocol.json")
    assert protocol["p9"] == objects.PROTOCOL and protocol["flags"] == objects.FLAGS
    assert all(digest(HERE/name) == h for name, h in protocol["files"].items())
    report = load(root/"report.json")
    assert report["protocol"] == protocol
    donors = json.loads(gzip.decompress((root/"donors.json.gz").read_bytes()))
    assert set(donors) == set(DIAGONAL)
    assert all(report["inputs"][k] == protocol["objects"][k] for k in DIAGONAL)
    assert set(report["inputs"]) == set(report["actual"]) == set(KEYS)
    for k, obj in donors.items():
        assert objects.describe(obj) == report["actual"][k]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, _ = trio.extract(PLAYER, "trio", Path(tmp)/"trio")
        c, asm = src/"engine/search.c", src/"mac/m68k_hot.S"
        a, b = c.read_bytes(), asm.read_bytes()
        assert set(report["compile"]) == (set(KEYS)-set(LINKED)) | {"00"}
        for k in KEYS:
            if k in report["compile"]:
                c.write_bytes(a)
                asm.write_bytes(b)
                objects.weave.install(src, k)
                r = report["compile"][k]
                assert digest(c) == r["source"] and r["object"] == report["inputs"][k]
                assert r["times"][0] > 0
            if capture:
                file = objects.existing(k) if k in LINKED else WORK/(k+".obj")
                assert digest(file) == report["inputs"][k]
                obj = objects.decode(file.read_bytes())
                assert objects.describe(obj) == report["actual"][k]
                actual(file, obj)
    cpu = sum(sum(r["times"][:2]) for k, r in report["compile"].items() if k != "00")
    assert round(cpu, 3) == report["cpu"]
    assert min(report["ns"].values()) > 0
    prediction, ns = objects.prices(donors)
    assert prediction == report["predicted"] == load(root/"forecast.json")
    assert objects.summarize(prediction, report["actual"]) == report["result"]
    print("CPU s fresh / joined", report["cpu"], report["ns"], "replay ns", ns, flush=True)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] == ["freeze"]:
        objects.weave.init()
        assert not RECORDS.exists()
        with tempfile.TemporaryDirectory(dir=WORK) as tmp:
            root = Path(tmp)/"unity"
            root.mkdir()
            for f in ("protocol.json", "forecast.json", "report.json", "donors.json.gz"):
                shutil.copyfile(WORK/f, root/f)
            check(root, True)
            save(root/"hashes.json", hashes(root))
            root.rename(RECORDS)
            print("Object manifest", digest(RECORDS/"hashes.json"))
    else:
        assert not sys.argv[1:]
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        check(RECORDS, False)
