"""Transfer the archived BIG10_s2 recipe to K90T8; reuse the release lane order."""
import json

import numpy as np

from lab import LAB, OUT, digest, guarded, make
from train import DATA, export, integer, validate
from collect import BIG


def big():
    guarded()
    path = BIG.parent/"nets/BIG10_s2.bin"
    assert digest(path) == "91a9b44d9d824c778815321979a48be49a9001597db3be96a7ca51eec9143632"
    plain = export("unshuffled", path)
    header = path.read_bytes()[:20]
    assert np.frombuffer(header, "<i4").tolist() == [0x484e4e33, 1, 48, 0, 1]
    a = np.fromfile(path, "<f4", offset=20)
    cols = json.loads((LAB/"discovery/pilot/joint/J.json").read_text())["columns"]
    assert sorted(cols) == list(range(48))
    # All rows through the last W1 are H wide. B1 has no lane index.
    v = a[:-8].reshape(768+1+16, 48)[:, cols]
    ordered = DATA/"big10.bin"
    ordered.write_bytes(header+v.tobytes()+a[-8:].tobytes())
    result = export("big10", ordered)
    x, y = (integer.arrays((DATA/k/"nnue_data_v33.h").read_text()) for k in ("unshuffled", "big10"))
    np.testing.assert_array_equal(integer.decode(x)[:, cols], integer.decode(y))
    np.testing.assert_array_equal(x["NNUE_B0"][cols], y["NNUE_B0"])
    np.testing.assert_array_equal(x["NNUE_B1"], y["NNUE_B1"])
    np.testing.assert_array_equal(integer.lut(x).reshape(16, 48, 128)[:, cols],
                                  integer.lut(y).reshape(16, 48, 128))
    if not (OUT/"big10").exists():
        make("big10")
    assert result["header"] == digest(OUT/"big10/heracles/engine/nnue_data_v33.h")
    result.update(unshuffled=plain, **validate("big10"))
    (DATA/"big10.json").write_text(json.dumps(result, indent=2)+"\n")
    print(result, flush=True)


if __name__ == "__main__":
    big()
