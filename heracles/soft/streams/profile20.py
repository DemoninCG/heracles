"""P20b. Observe the original stock panel binaries in a private interpreter."""
import gzip
import json
from pathlib import Path
import sys
import tempfile

from play20 import HERE, OUT, PLAYER, b, digest, folder, lab, load, protocol, signature, windows
from profile19 import attribution, observe

LOCK = "869b93562cdbe9ce5e9ba14d379d04940669975ca391eea4f4c741310c249a8d"
PROFILES = OUT/"profiles"


def capture():
    b.weave.guarded()
    lab.disks.inputs()
    assert digest(OUT/"protocol.json") == LOCK and load(OUT/"protocol.json") == protocol(OUT)
    plan = load(OUT/"plan.json")
    PROFILES.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=PROFILES) as tmp:
        src = Path(tmp)
        meta = observe.build(src)
        lab.OUT = OUT
        for key in plan["arms"]:
            d = folder(PLAYER, key)
            row = load(d/"measured.json")
            assert row["panel"] == load(d/"screen.json")
            assert windows(d, plan, key) == row["links"]["windows"]
            assert signature(d, plan) == row["links"]["quiet"]
            path = PROFILES/(key+".json.gz")
            if not path.exists():
                record = attribution.profile(d, src/"maxplus", meta)
                record["start"] = lab.binary(d, "movegen_quiet")[0]
                attribution.economy.validate(d, record)
                path.write_bytes(gzip.compress(json.dumps(record, separators=(",", ":")).encode(), mtime=0))
            data = json.loads(gzip.decompress(path.read_bytes()))
            assert data["metadata"] == meta and data["disk"] == digest(d/"mac.dsk")
            print(key, digest(path), flush=True)


if __name__ == "__main__":
    assert not sys.argv[1:]
    capture()
