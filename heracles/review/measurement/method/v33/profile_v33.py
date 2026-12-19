"""PC-sample profile of a behaviour-changing tune build on exact32's ordinary suite.

guest.py's profile() compares every search with X01's host reference, so it
stops on the first 3.3 move. Parity for 3.3 is checked by verify_v33.py; this
only samples. Writes build/tune/NAME/pcs-ordinary.json for annotate.py.

Use: python -B ../../../../recursive/caller/guard.py profile_v33.py NAME
"""
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile

WT = Path("/home/corban/heracles-method/heracles")
sys.path.insert(0, str(WT/"tune/asm"))
import guest  # noqa: E402
from guest import OUT, Sampler, code_base, check, START  # noqa: E402


def main(name, suite_name="ordinary"):
    disk = OUT/name/"mac.dsk"
    for suite, n, lines, _ in check.suites():
        if suite != suite_name:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            w = Sampler(str(disk))
            w.output, w.pcs = Path(tmp)/"pc", Counter()
            try:
                assert w.tt_bytes == 2097152
                base = code_base(w, OUT/name/"heracles/build/cmake/Heracles.code.bin.gdb")
                for line in lines:
                    if line.startswith("+"):
                        w.play_move(line[1:])
                        continue
                    if line != "?":
                        w.reset_snapshot()
                        w.new_game()
                        if line.startswith("!"):
                            assert line[1:] == START
                            continue
                        w.set_fen(line)
                    w.search(0, 0, max_nodes=n)
            finally:
                w.close()
        (OUT/name/f"pcs-{suite}.json").write_text(json.dumps(
            {f"{k-base:x}": v for k, v in w.pcs.items() if k < 0x400000}))
        print(name, suite, sum(w.pcs.values()), "samples", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
