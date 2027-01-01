"""Build the local host reference from the 3.6 engine and Simple."""

import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
OUT = HERE / "build"
EXE = OUT / ("readout.exe" if os.name == "nt" else "readout")
ENGINE = HERE.parents[1] / "heracles/engine"
SIMPLE = HERE.parent / "simple"


def build():
    OUT.mkdir(exist_ok=True)
    text = (ENGINE / "nnue.c").read_text(encoding="utf8")
    anchor = "#define NNUE_B1_RT(bkt) NNUE_B1[bkt]"
    assert text.count(anchor) == 1
    (OUT / "network.inc").write_text(text.replace(anchor, "#define NNUE_B1_RT(bkt) g_nnue_b1[bkt]"))
    subprocess.run([os.environ.get("CC","gcc"), "-O3", "-march=native", "-fwrapv",
                    "-std=c11", "-Wall", "-Wextra", "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
                    "-I", OUT, "-I", SIMPLE, "-I", ENGINE, HERE / "host.c",
                    SIMPLE / "history.c", ENGINE / "board.c", ENGINE / "movegen.c",
                    ENGINE / "tt.c", "-o", EXE], check=True)
    print(EXE)


if __name__ == "__main__":
    build()
