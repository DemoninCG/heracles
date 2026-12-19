"""Shared pieces for the M1 method: paths, output heads, and a raw UCI client.

The switchboard engine lives in the method worktree (branch method/m1):
  /home/corban/heracles-method/heracles/engine  (make heracles_switch)
It is the tuning branch's engine with the four re-check ideas as runtime
switches, a HeadFile option, and a full per-game reset on ucinewgame. Builds
without -DHERACLES_SWITCHBOARD are byte-identical to the tuning branch.
"""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
MEASURE = HERE.parent
DESCENT = MEASURE/"descent"
TRIALS = HERE.parents[2]/"trials"
WORKTREE = Path("/home/corban/heracles-method")
ENGINE_DIR = WORKTREE/"heracles/engine"
TUNE_DIR = WORKTREE/"heracles/tune"
SWITCH = ENGINE_DIR/"heracles_switch"
BOOK = TUNE_DIR/"books/8moves_v3.fen"
THETA = HERE/"theta5000.json"   # copy of heracles-tune runs/spsa1/theta5000.json

sys.path.insert(0, str(DESCENT))
sys.path.insert(0, str(TRIALS))
from heads import check  # noqa: E402  (|w| <= 30000 and integer.lut bounds)

# Engine switch bits (search.h). The first four are F1's; the rest are the F2
# ports, known only to the F2 binary. A seat sends only its design's switches.
SWITCHES = ("SPC", "LMRDS", "ALPHARED1", "DRAW",
            "QSMC", "CORR", "CONTH", "SE", "R50", "HIND", "THREAT")
SW_BITS = {"SPC": 0x1, "LMRDS": 0x2, "ALPHARED1": 0x4, "DRAW": 0x8, "QSMC": 0x10, "CORR": 0x20,
           "CONTH": 0x40, "SE": 0x80, "R50": 0x100, "HIND": 0x200, "THREAT": 0x400}


def load_gz(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def guarded():
    """Assert a thermal guard: mguard's scope, or the sealed single-slot guard
    (recursive/caller/guard.py, used for small jobs while a P12 run owns mguard's slice)."""
    line = Path("/proc/self/cgroup").read_text().strip()
    assert line.startswith("0::"), line
    path = Path("/sys/fs/cgroup"+line[3:])
    if path.parent.name == "heracles-recursive.slice":
        assert (path/"cpu.max").read_text().split() == ["12000", "20000"], "run under guard.py"
        return "guard.py"
    sys.path.insert(0, str(MEASURE/"throughput"))
    from mguard import inside
    inside()
    return "mguard.py"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def k90t8(head):
    """D1b's K90T8 (descent/calib.py): buckets 3-7 scaled by 0.9, bias lowered 128/16 cp."""
    h = np.array(head, dtype=np.int64).copy()
    h[3:] = np.rint(h[3:]*0.9).astype(np.int64)
    h[3:, 0] -= 128
    check(h)
    return h


def heads():
    """X, G8, K90T8 and K90T8 applied on top of G8, as (8, 97) int arrays."""
    pk = load_gz(DESCENT/"packages.json.gz")["arms"]
    ca = load_gz(DESCENT/"calib.json.gz")["arms"]
    x = np.array(pk["X"]["head"], dtype=np.int64)
    assert np.array_equal(x, np.array(ca["X"]["head"])), "X differs between head files"
    g8 = np.array(pk["G8"]["head"], dtype=np.int64)
    k = np.array(ca["K90T8"]["head"], dtype=np.int64)
    assert np.array_equal(k90t8(x), k), "k90t8() does not reproduce calib.json.gz K90T8"
    out = {"X": x, "G8": g8, "K90T8": k, "G8K90T8": k90t8(g8)}
    for h in out.values():
        check(h)
    return out


def write_head(head, path):
    """HeadFile format: one line per bucket, B1 then the 96 W1 values."""
    h = np.array(head, dtype=np.int64)
    Path(path).write_text("".join(" ".join(map(str, row))+"\n" for row in h))


def theta():
    return {k: int(v) for k, v in json.loads(THETA.read_text()).items()}


def tune_defaults():
    import re
    text = (ENGINE_DIR/"tune_params.h").read_text()
    return {m[0]: int(m[1]) for m in re.findall(r"TP\((\w+),\s*(-?\d+)\)", text)}


def book(lo, hi):
    lines = [s for s in BOOK.read_text().split("\n") if s]
    assert len(lines) == 34700
    return lines[lo:hi]


class UCI:
    """Minimal line-level UCI client that keeps every line it reads."""

    def __init__(self, exe):
        self.exe = str(exe)
        self.p = sp.Popen([self.exe], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL,
                          text=True, bufsize=1)
        self.send("uci")
        self.until("uciok")

    def send(self, s):
        self.p.stdin.write(s+"\n")
        self.p.stdin.flush()

    def until(self, token):
        out = []
        for line in self.p.stdout:
            line = line.rstrip("\n")
            out.append(line)
            if line.startswith(token):
                return out
        raise RuntimeError(f"{self.exe} exited waiting for {token}")

    def ready(self):
        self.send("isready")
        return self.until("readyok")[:-1]

    def search(self, position, nodes):
        """Return (normalized info lines, bestmove). nps and time are dropped."""
        self.send(position)
        self.send(f"go nodes {nodes}")
        lines = self.until("bestmove")
        info = []
        for s in lines[:-1]:
            t = s.split()
            if t[:1] == ["info"] and "nps" in t:
                i = t.index("nps")
                del t[i:i+4]   # "nps X time T"
            info.append(" ".join(t))
        return info, lines[-1].split()[1]

    def close(self):
        try:
            self.send("quit")
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()
