"""Write nnue_data_v33.h: X01's nnue_data.h with the K90T8 readout head (Heracles 3.3).

Only NNUE_W1 and NNUE_B1 change. The head is descent/calib.json.gz's K90T8,
checked by integer.lut's bounds, in X01's (J) lane order.

Use: python -B make_v33_data.py /home/corban/heracles-method/heracles/engine
"""
from pathlib import Path
import re
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import heads  # noqa: E402  (also asserts k90t8(X) == calib.json.gz K90T8)
from integer import arrays, export  # noqa: E402


def main(engine):
    engine = Path(engine)
    src = (engine/"nnue_data.h").read_text()
    h = heads()
    x, k = h["X"], h["K90T8"]
    a = arrays(src)
    assert np.array_equal(a["NNUE_W1"], x[:, 1:].ravel()) and np.array_equal(a["NNUE_B1"], x[:, 0]), \
        "nnue_data.h is not X01's head"
    out = export(src, k[:, 1:].ravel(), k[:, 0])
    b = arrays(out)
    assert np.array_equal(b["NNUE_W1"], k[:, 1:].ravel()) and np.array_equal(b["NNUE_B1"], k[:, 0])
    for name in a:
        if name not in ("NNUE_W1", "NNUE_B1"):
            assert np.array_equal(a[name], b[name]), name
    strip = lambda t: re.sub(r"(NNUE_W1|NNUE_B1)\[\d+\] = \{[^}]+\}", "", t)
    assert strip(src) == strip(out), "something besides W1/B1 changed"
    (engine/"nnue_data_v33.h").write_text(out)
    print("wrote", engine/"nnue_data_v33.h", "changed W1 cells:",
          int((a["NNUE_W1"] != b["NNUE_W1"]).sum()), "B1:", list(b["NNUE_B1"]))


if __name__ == "__main__":
    main(sys.argv[1])
