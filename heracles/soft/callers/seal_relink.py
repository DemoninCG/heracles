"""Re-emit ELF objects, independently compare installed images and replay cap errors."""
import gzip
from pathlib import Path
import shutil
import sys
import tempfile

import relink as r
from relink import HERE, KEYS, LINKED, PLAYER, ROOT, digest, evidence, folder, lab, load, o, save
import restore_callers as p9
from audit_contracts import hashes

LOCK = "7697d14e042ef2d004ef5a1e873d07734ad232ec0eda59b6df9909f8f4a4709c"
RECORDS = HERE/"linked"
HASH = "0c7c9dfbfaf8bff503fc071a508774bbc3cb7203ebe9d83f2fccacb3bb4962ee"


def check_disk(path, record):
    raw = (path/"mac.dsk").read_bytes()
    assert o.sha(raw) == record["disk"] and r.normalized(raw) == record["normalized"]
    assert lab.bench.application(path) == record["application"]
    assert lab.installed(path) == {k: record[k] for k in ("resource_bytes", "hfs_dates")}
    assert digest(path/"unity.obj") == record["object"]
    assert list(map(float, (path/"time").read_text().split())) == record["times"]
    return raw


def match(raw, truth):
    buf = bytearray(raw)
    for pos in r.HFS_DATES:
        buf[pos:pos+4] = truth[pos:pos+4]
    assert buf == truth


def check(root, capture):
    assert digest(root/"protocol.json") == LOCK
    lock = load(root/"protocol.json")
    assert all(digest(HERE/f) == h for f, h in lock["files"].items())
    assert lock["objects"] == evidence.HASH
    assert digest(p9.RECORDS/"hashes.json") == p9.HASH
    pins = load(p9.RECORDS/"hashes.json")
    assert digest(p9.RECORDS/"prediction.json") == pins["prediction.json"] == lock["prediction"]
    pred = load(p9.RECORDS/"prediction.json")["predicted"]
    result = load(root/"report.json")
    assert not result["mismatches"] and min(result["ns"].values()) > 0
    files, ns = r.products(gzip.decompress((root/"template.gz").read_bytes()), KEYS)
    assert {k: o.sha(raw) for k, raw in files.items()} == lock["emitted"]
    original = load(evidence.RECORDS/"report.json")["inputs"]
    for label, inputs in (("joined", lock["emitted"]), ("reference", original)):
        block = result[label]
        assert block["audit_ns"] > 0 and inputs == {k: t["object"] for k, t in block["rows"].items()}
        assert all(len(t["times"]) == 3 and sum(t["times"][:2]) > 0 for t in block["rows"].values())
    if capture:
        assert lock["sys6"] == digest(lab.disks.macbuild.SYS6)
        assert lock["common"] == {str(f): digest(folder(PLAYER, "00")/r.CM/f) for f in r.COMMON}
    sizes = {}
    for k in KEYS:
        a, b = [result[label]["rows"][k] for label in ("joined", "reference")]
        for name in ("normalized", "application", "resource_bytes"):
            assert a[name] == b[name]
        sizes[k] = b["resource_bytes"]
        if capture:
            x = check_disk(ROOT/"result/joined"/k, a)
            y = check_disk(ROOT/"result/reference"/k, b)
            match(x, y)
        if k in LINKED:
            name = f"{PLAYER}-{k}-panel.json"
            assert digest(p9.RECORDS/name) == pins[name]
            old = load(p9.RECORDS/name)["panel"]["build"]
            assert old["application"] == a["application"] and old["bytes"] == sizes[k]
            if capture:
                z = (folder(PLAYER, k)/"mac.dsk").read_bytes()
                assert o.sha(z) == old["disk"]
                match(x, z)
    assert len({t["application"] for t in result["joined"]["rows"].values()}) == len(KEYS)
    caps = r.limits(sizes, pred)
    assert caps == result["caps"]
    errors = list(caps["errors"].values())
    assert caps["counts"]["false_fit"] == sum(max(0, v) for v in errors)
    assert caps["counts"]["false_reject"] == sum(max(0, -v) for v in errors)
    print("Restored", len(files), "objects, exact size forecasts", errors.count(0), "replay ns", ns)
    print("Budget counts", caps["counts"], "leaders", caps["changes"])


if __name__ == "__main__":
    o.guarded()
    if sys.argv[1:] == ["freeze"]:
        o.weave.init()
        assert not RECORDS.exists()
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)/"linked"
            root.mkdir()
            for path in (ROOT/"protocol.json", ROOT/"result/report.json", ROOT/"result/template.gz"):
                shutil.copyfile(path, root/path.name)
            check(root, True)
            save(root/"hashes.json", hashes(root))
            root.rename(RECORDS)
            print("Linked manifest", digest(RECORDS/"hashes.json"))
    else:
        assert not sys.argv[1:]
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        check(RECORDS, False)
