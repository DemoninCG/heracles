"""Memory, boot and guest perft gates of a build, as review/measurement/v36/verify36.py runs them.  gates.py NAME"""
import struct, sys
from contextlib import closing
from pathlib import Path
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v36")
import verify36 as V
V.OUT = Path("/home/corban/heracles/heracles/build/fast35/out")
name = sys.argv[1]; V.memdiag(name)
for core in ("jit", "interp"):
    with closing(V.guest.HeraclesMacWorker(str(V.OUT / name / "mac.dsk"), core=core)) as w:
        bt = struct.unpack(">I", w._peek_bytes(0x016A, 4))[0]
        assert w.tt_bytes == 1048576 and bt <= 2400, (core, bt)
        for fen, dep, n in V.PERFT_GUEST:
            w.set_fen(fen); assert w.perft(dep)[0] == n
    print(f"  {core}: boot {bt} ticks, {len(V.PERFT_GUEST)}/{len(V.PERFT_GUEST)} guest perfts", flush=True)
