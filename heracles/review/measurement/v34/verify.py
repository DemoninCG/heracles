"""Extra gates on a promising 68000 candidate: allocation, rules, short interpreter stops."""
from contextlib import closing
import json
import struct
import subprocess as sp
import sys

from lab import OUT, FLAGS, digest, guarded, make
from v34.bench import bench
from mac_driver import HeraclesMacWorker


def verify(name, *, accelerator_mask=3):
    d = OUT/name
    data = json.loads((d/"jit.json").read_text())
    assert data["disk"] == digest(d/"mac.dsk")
    assert sum(s["searches"] for s in data["suites"].values()) == 299
    sp.run([d/"uci", "perft"], check=True)
    diag = name+"-mem"
    FLAGS[diag] = data["flags"][1:]+["-DMEMDIAG"]
    if not (OUT/diag).exists():
        make(diag)
    with closing(HeraclesMacWorker(str(OUT/diag/"mac.dsk"))) as w:
        assert w.tt_bytes == 2097152
        values = struct.unpack(">11I", w._peek_bytes(w.mb_addr+0xc4, 44))
        record = dict(disk=data["disk"], diagnostic=digest(OUT/diag/"mac.dsk"),
                      free_heap=values[9], max_block=values[10], accelerator_mask=values[8],
                      tt=w.tt_bytes, allocations=values)
        print(record, flush=True)
        assert values[8] == accelerator_mask and values[9] > 120*1024
    cases = [("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 4, 197281),
             ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862),
             ("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", 3, 9467)]
    with closing(HeraclesMacWorker(str(d/"mac.dsk"))) as w:
        for fen, depth, expected in cases:
            w.set_fen(fen)
            count, _, _ = w.perft(depth)
            assert count == expected, (fen, count, expected)
    record["guest_perft"] = cases
    bench(name, "interp")
    (d/"verify.json").write_text(json.dumps(record, indent=2)+"\n")


if __name__ == "__main__":
    guarded()
    for variant in sys.argv[1:]:
        verify(variant)
