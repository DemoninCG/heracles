"""Host gate for the lite 3.3 candidate (K90T8 head + ALPHARED1, no switch code):
heracles_uci -DHERACLES_V33 -DHERACLES_FEATURES=0 -DRC_ALPHARED1 == the C binary with SW_ALPHARED1 and HeadFile K90T8.
Use: python -B ../../../../recursive/caller/guard.py gate_lite.py LITE_UCI OUT.json"""
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import digest, guarded, heads, write_head  # noqa: E402
from gates import positions, same, sequence  # noqa: E402
from gate_v33 import C_BINARY, C_SHA  # noqa: E402

lite, dest = sys.argv[1], Path(sys.argv[2])
assert not dest.exists() and digest(C_BINARY) == C_SHA
guard = guarded()
with tempfile.TemporaryDirectory() as tmp:
    head = Path(tmp)/"K90T8.txt"
    write_head(heads()["K90T8"], head)
    setup = ["setoption name SW_ALPHARED1 value 1", f"setoption name HeadFile value {head}", "ucinewgame"]
    r = same("L1 lite == C binary (ALPHARED1 + K90T8)", sequence(lite, ["ucinewgame"], positions()),
             sequence(C_BINARY, setup, positions()))
dest.write_text(json.dumps(dict(passed=r["identical"], guard=guard, lite_sha256=digest(lite), result=r), indent=1)+"\n")
print("LITE HOST GATE PASSED" if r["identical"] else "LITE HOST GATE FAILED", flush=True)
