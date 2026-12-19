#!/usr/bin/env python3
"""Find the first host/Mac search divergence in a reversible late-game replay."""
import argparse
import json
import struct
import subprocess
import numpy as np
from late import sample
from measure import HOME, OUT, START, HeraclesMacWorker


def compare(name, index, count):
    dst = OUT/name
    flags = json.loads((dst/"manifest.json").read_text())["flags"]
    assert "-DNODE_VIEW" in flags and count <= 102400
    subprocess.run(["gcc", "-O3", "-std=c99", *flags, "-I", dst/"heracles/engine",
                    HOME/"trials/probe.c", "-o", dst/"view"], check=True)
    moves = sample()[index//3]
    lines = ["!"+START] + ["+"+m for m in moves[:-4]]
    guest = HeraclesMacWorker(str(dst/"mac.dsk"))
    try:
        guest.new_game()
        assert guest.tt_bytes == 1536 * 1024
        for m in moves[:-4]:
            guest.play_move(m)
        for i in range(index%3):
            guest.search(0,0,max_nodes=count)
            lines.append("?")
            for m in moves[len(moves)-4+2*i:len(moves)-2+2*i]:
                lines.append("+"+m)
                guest.play_move(m)
        guest._cmd("SAVE 1")
        print("input",guest.get_fen())
        host = subprocess.check_output([dst/"view", str(count), dst/"view.bin"],
                                       input="\n".join(lines+["?"])+"\n", text=True)
        print("host", host.splitlines()[-1])
        expected = np.fromfile(dst/"view.bin", "<i2").reshape(-1,16)
        for start in range(0, len(expected), 16384):
            guest._cmd("LOAD 1")
            mb = guest.mb_addr+0xc4
            guest._poke_bytes(mb, struct.pack(">I",start))
            ans = guest.search(0,0,max_nodes=count)
            if not start:
                print("guest", ans)
            addr = int.from_bytes(guest._peek_bytes(mb+4,4), "big")
            assert 0 < addr < 4*1024*1024
            ref = expected[start:start+16384]
            n = ref.nbytes
            raw = b"".join(guest._peek_bytes(addr+k, min(4096,n-k)) for k in range(0,n,4096))
            got = np.frombuffer(raw,">i2").reshape(-1,16)
            mismatch = np.flatnonzero((got != ref).any(1))
            if len(mismatch):
                at = mismatch[0]
                print("count / hash / ply d chk a b hm from-to / tt mv score ctx d flag / eval")
                for j in range(max(0,at-8),min(len(got),at+6)):
                    for arm,a in (("host",ref[j]),("mac ",got[j])):
                        if arm == "mac " and np.array_equal(a,ref[j]):
                            continue
                        vals = [f"{int(x)&65535:04x}" if k in (0,1,2,9,10,12) else str(x)
                                for k,x in enumerate(a)]
                        print(start+j+1, arm, "".join(vals[:3]), *vals[3:])
                k = start+at
                line = []
                depth = expected[k,3]
                for j in range(k,-1,-1):
                    if expected[j,3] == depth:
                        line.append((j+1, f"{int(expected[j,9])&65535:04x}",int(expected[j,8])))
                        depth -= 1
                        if not depth:
                            break
                print("last edges", line[::-1])
                return
        assert len(expected) == ans["nodes"]
        print("identical", len(expected), "nodes")
    finally:
        guest.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name")
    ap.add_argument("index", type=int)
    ap.add_argument("--count", type=int, default=102400)
    args = ap.parse_args()
    compare(**vars(args))
