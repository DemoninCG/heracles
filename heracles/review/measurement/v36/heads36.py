#!/usr/bin/env python3
"""Heracles 3.6 readout heads.

All heads are rewritten from the locked 3.4 head with §11's exact
positional/tempo decomposition (v35/s11_s17_pilot.rewrite_head) and §11's
cached warm-board census (build/v35/p1_screen/warm_tempo_h112.json). The
3.5 head is alpha 1.0, g_pos 1.00, flat tempo 12 cp; `check()` proves the
rewrite reproduces 3.5's installed NNUE_W1/NNUE_B1 exactly.

  base     3.5:                       alpha 1, g 1.00 everywhere,       T 12
  tph      phase tempo:               alpha 1, g 1.00,  T b0 28, b1 16, b2-7 12
  gup      positional gain back up:   alpha 1, g 1/0.9 on b3-7 (undo K90's
           0.9 on the positional part), 1.00 on b0-2,                   T 12
  tph_gup  both
"""
import json
from pathlib import Path
import re
import sys
import tempfile

LAB = Path("/home/corban/heracles/heracles")
sys.path.insert(0, str(LAB / "review/measurement/v35"))
sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
STATS = LAB / "build/v35/p1_screen/warm_tempo_h112.json"

T_FLAT = lambda b, m: 12.0                                       # noqa: E731
T_PH = lambda b, m: 28.0 if b == 0 else (16.0 if b == 1 else 12.0)  # noqa: E731
G_ONE = lambda b: 1.0                                            # noqa: E731
G_UP = lambda b: (1.0 / 0.9) if b >= 3 else 1.0                  # noqa: E731
A_ONE = lambda b: 1.0                                            # noqa: E731

SPECS = {
    "base": (A_ONE, G_ONE, T_FLAT),
    "tph": (A_ONE, G_ONE, T_PH),
    "gup": (A_ONE, G_UP, T_FLAT),
    "tph_gup": (A_ONE, G_UP, T_PH),
}

_cache = {}


def _parse(txt):
    w1 = re.search(r"static const int16_t NNUE_W1\[\d+\] = \{([^}]+)\};", txt, re.S)
    b1 = re.search(r"static const int16_t NNUE_B1\[\d+\] = \{([^}]+)\};", txt, re.S)
    return ([int(x) for x in re.findall(r"-?\d+", w1.group(1))],
            [int(x) for x in re.findall(r"-?\d+", b1.group(1))])


def head_text(name: str) -> str:
    """nnue_data_v33.h text of the 3.4 header with head `name` rewritten."""
    if name in _cache:
        return _cache[name]
    import s11_s17_pilot as p1
    import engine34
    stats = json.loads(STATS.read_text())
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        hdr = src / "engine/nnue_data_v33.h"
        p1.rewrite_head(hdr, *SPECS[name], stats)
        _cache[name] = hdr.read_text()
    return _cache[name]


def arrays(name: str):
    return _parse(head_text(name))


def install(hdr: Path, name: str):
    """Replace NNUE_W1 and NNUE_B1 in a 3.5-derived header by head `name`."""
    txt = hdr.read_text()
    w1, b1 = arrays(name)
    for arr, vals, per in (("NNUE_W1", w1, 12), ("NNUE_B1", b1, 8)):
        m = re.search(r"(static const int16_t %s\[(\d+)\] = \{)([^}]+)(\};)" % arr, txt, re.S)
        assert int(m.group(2)) == len(vals)
        body = "\n" + "\n".join("    " + ", ".join(f"{v:6d}" for v in vals[i:i + per]) + ","
                                for i in range(0, len(vals), per)) + "\n"
        txt = txt[:m.start(3)] + body + txt[m.end(3):]
    hdr.write_text(txt)


def bounds(name: str) -> dict:
    """Largest |W1| and the largest possible |sum of LUT entries| per bucket."""
    w1, b1 = arrays(name)
    worst = 0
    for b in range(8):
        row = w1[b * 224:(b + 1) * 224]
        worst = max(worst, sum(abs(round(w * 16129 / 16384)) for w in row) + abs(b1[b]))
    return dict(max_w1=max(abs(w) for w in w1), max_abs_sum=worst)


def check(v35_header: Path) -> dict:
    """3.5's installed head must equal the rewritten `base` head."""
    got = _parse(v35_header.read_text())
    assert got == arrays("base"), "base head does not reproduce 3.5"
    out = {}
    for n in SPECS:
        w1, b1 = arrays(n)
        out[n] = dict(b1=b1, **bounds(n))
    return out


if __name__ == "__main__":
    import tarfile
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        with tarfile.open(LAB / "build/v35/final/Heracles-3.5-source.tar.gz") as tf:
            tf.extractall(td, filter="data")
        rep = check(Path(td) / "heracles-3.5/engine/nnue_data_v33.h")
    print(json.dumps(rep, indent=1))
