"""Host gates for Heracles 3.3 (-DHERACLES_V33).

V1  heracles_uci -DHERACLES_V33 == the confirmed C binary (F2 switchboard,
    d2a93a8a...) with SW_ALPHARED1, SW_CORR, SW_CONTH, SW_SE on and the K90T8
    head: every info line and bestmove on gates.py's 200 searches.
V2  the current switchboard build (hoisted continuation-history scorer)
    == the C binary with all eleven switches on: same searches.

Use: python -B ../../../../recursive/caller/guard.py gate_v33.py V33_UCI SWITCH_NEW OUT.json
"""
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import digest, guarded, heads, write_head  # noqa: E402
from gates import positions, same, sequence  # noqa: E402

C_BINARY = Path("/home/corban/heracles-method/heracles/build/F2/heracles_switch")
C_SHA = "d2a93a8a1e60ab7c44d1cd923f6a331a542e69095aaef6ff2c17bd7f954497a3"
PACKAGE = ("ALPHARED1", "CORR", "CONTH", "SE")
ALL = ("SPC", "LMRDS", "ALPHARED1", "DRAW", "QSMC", "CORR", "CONTH", "SE", "R50", "HIND", "THREAT")


def main(v33, switch_new, dest):
    dest = Path(dest)
    assert not dest.exists() and digest(C_BINARY) == C_SHA
    guard = guarded()
    pos = positions()
    # One ucinewgame first: it initialises CORR's pawn-key table in every build,
    # as in every game the method played (without it the C binary's keys are all 0).
    new = ["ucinewgame"]
    with tempfile.TemporaryDirectory() as tmp:
        head = Path(tmp)/"K90T8.txt"
        write_head(heads()["K90T8"], head)
        package = [f"setoption name SW_{s} value 1" for s in PACKAGE] + [f"setoption name HeadFile value {head}"]
        v1 = same("V1 3.3 == C package", sequence(v33, new, pos), sequence(C_BINARY, package+new, pos))
        every = [f"setoption name SW_{s} value 1" for s in ALL]
        v2 = same("V2 new switchboard == C binary, all on", sequence(switch_new, every+new, pos),
                  sequence(C_BINARY, every+new, pos))
    out = dict(passed=v1["identical"] and v2["identical"], guard=guard,
               v33_sha256=digest(v33), switch_new_sha256=digest(switch_new), c_sha256=C_SHA,
               results=[v1, v2])
    dest.write_text(json.dumps(out, indent=1)+"\n")
    print("V33 HOST GATES PASSED" if out["passed"] else "V33 HOST GATES FAILED", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
