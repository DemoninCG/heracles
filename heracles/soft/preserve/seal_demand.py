"""Replay liveness against pinned profiles, including the measured token counterexample."""
import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile

import demand as d
import relax
import answer
import paths
from audit_contracts import hashes

RECORDS = d.HERE/"evidence"
HASH = "d88e9f8dbf547d4a85c9111d42c8001ff79a311b5f57b82e78040538cbec3243"


def check(root, collect):
    assert d.digest(root/"lock.json") == relax.LOCK
    lock = d.load(root/"lock.json")
    assert lock["parent"] == d.ports.HASH and lock["profile"] == d.PIN and lock["p9"] == d.P9
    p9, b = paths.pilot()
    for key, profile in (("p8", d.baseline()), ("p9", p9)):
        x = d.mine.delta.unpack(root/(key+".json.gz"))
        data = x["data"]
        if key == "p8":
            screen = d.read(d.ports, d.PLAYER+"-three-panel")["panel"]
            directory = d.mine.OUT/(d.PLAYER+"-p1-P8-three")
        else:
            screen = d.read(paths.parent, d.PLAYER+"-77-panel")["panel"]
            assert b == screen["build"]
            directory = paths.factor.folder(d.PLAYER, "77")
        if collect:
            assert d.capture(directory, profile, screen) == data
        assert data["disk"] == screen["build"]["disk"] == profile["disk"] and x["cpu_ns"] > 0
        for s, block in data["blocks"].items():
            for (pc, op, raw), (end, _, _) in zip(block, block[1:]):
                assert end-pc == len(raw)//2
                if str(pc) in profile["code"]:
                    assert profile["code"][str(pc)] == [s, op, int(raw[:4], 16)]
        sites, ledger = d.inspect(data, profile)
        assert x["report"]["ledger"] == ledger and x["report"]["sites"] == sites
        print(key, "sites", len(sites), "visits", sum(sum(v["visits"]) for v in sites))
    results = relax.compare(root)
    trace = d.mine.delta.unpack(root/"trace.json.gz")
    score = answer.run(root, trace)
    out = dict(sensitivity=results, measurements=score, analyzer=d.digest(d.HERE/"answer.py"))
    if collect:
        d.save(root/"result.json", out)
    assert out == d.load(root/"result.json")


if __name__ == "__main__":
    d.guarded()
    if sys.argv[1:] == ["freeze"]:
        paths.factor.init()
        assert not RECORDS.exists()
        with tempfile.TemporaryDirectory(dir=d.OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            for f in ("p8.json.gz", "p9.json.gz", "lock.json", "paths-lock.json"):
                shutil.copyfile(d.OUT/f, root/f)
            payload = json.dumps(d.load(d.OUT/"trace.json"), separators=(",", ":")).encode()
            (root/"trace.json.gz").write_bytes(gzip.compress(payload, mtime=0))
            check(root, True)
            d.save(root/"hashes.json", hashes(root))
            root.rename(RECORDS)
            print("Preservation manifest", d.digest(RECORDS/"hashes.json"))
    else:
        assert not sys.argv[1:]
        assert d.digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == d.load(RECORDS/"hashes.json")
        check(RECORDS, False)
