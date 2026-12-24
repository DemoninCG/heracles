"""Private execution observer for P19b. Pin the disk before replaying the panel."""
import gzip
import json
from pathlib import Path
import sys
import tempfile

from play19 import OUT, PLAYER, b, digest, folder, lab, linked, load, lower
import observe
import attribution

LOCK = "78db085c1c68f668677297edb41e90f197fc4289a94087d24eab3a1a9dd04c4d"
PROFILES = OUT/"profiles"


def capture():
    b.weave.guarded()
    lab.disks.inputs()
    assert digest(OUT/"protocol.json") == LOCK == load(OUT/"choice.json")["protocol"]
    plan = load(OUT/"plans.json")
    PROFILES.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=PROFILES) as tmp:
        src = Path(tmp)
        meta = observe.build(src)
        for key in lower.ARMS:
            d = OUT/(PLAYER+"-p1-P19-"+key)
            assert linked(d, plan, key) == load(d/"measured.json")["oracle"]["kernels"]
            path = PROFILES/(key+".json.gz")
            if not path.exists():
                record = attribution.profile(d, src/"maxplus", meta)
                record["start"] = lab.binary(d, "n1_gen")[0]
                attribution.economy.validate(d, record)
                path.write_bytes(gzip.compress(json.dumps(record, separators=(",", ":")).encode(), mtime=0))
            data = json.loads(gzip.decompress(path.read_bytes()))
            assert data["metadata"] == meta and data["disk"] == digest(d/"mac.dsk")
            print(key, digest(path), flush=True)


if __name__ == "__main__":
    assert not sys.argv[1:]
    capture()
