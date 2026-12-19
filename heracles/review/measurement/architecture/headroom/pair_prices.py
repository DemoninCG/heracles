"""Price X01's 24 linked readout pair programs (D32-J) by lane state.

Port of discovery/joint_pair.c execute(): cycles depend only on
bin(l), bin(h) with bin(x) = 0 if x<0, 1 if x==0, 2 if 1..127, 3 if >127.
"""
import json
import sys

J = "/home/corban/heracles/heracles/discovery/pilot/joint/"
audit = json.load(open(J + "J-audit.json"))
keys = json.load(open(J + "J.json"))["keys"]
progs = {k: [int(h[i:i + 4], 16) for i in range(0, len(h), 4)] for k, h in audit["body"]["programs"].items()}


def execute(code, l, h):
    d = ((4 * h) * 65536 + (4 * l)) & 0xFFFFFFFF
    pc, cycles = 1, 12
    N, Z, C, V = d >> 31, int(d == 0), 0, 0
    reads = 0
    while True:
        op = code[pc]
        pc += 1
        if op == 0x4A40:                      # TST.W D0
            N, Z, C, V = (d >> 15) & 1, int((d & 0xFFFF) == 0), 0, 0
            cycles += 4
        elif op == 0xB043:                    # CMP.W D3,D0 ; D3 = 508
            src = d & 0xFFFF
            diff = (src - 508) & 0xFFFF
            N, Z, C = diff >> 15, int(diff == 0), int(src < 508)
            V = int((src >> 15) and not N)
            cycles += 4
        elif op == 0x4840:                    # SWAP D0
            d = ((d << 16) | (d >> 16)) & 0xFFFFFFFF
            N, Z, C, V = d >> 31, int(d == 0), 0, 0
            cycles += 4
        elif op == 0xD6F1:                    # ADDA.W d8(A1,D0.W),A3
            pc += 1
            cycles += 18
            reads += 1
        elif op == 0xD6E9:                    # ADDA.W d16(A1),A3
            pc += 1
            cycles += 16
            reads += 1
        elif op == 0xD2C4:                    # ADDA.W D4,A1 (end)
            return cycles + 8, reads
        else:
            cc = op >> 8
            take = {0x60: 1, 0x62: (not C) and (not Z), 0x63: C or Z, 0x6A: not N, 0x6B: N,
                    0x6E: (not Z) and N == V, 0x6F: Z or N != V}[cc]
            if take:
                off = op & 0xFF
                off = off - 256 if off > 127 else off
                pc += off // 2
            cycles += 10 if take else 8


REP = {0: -5, 1: 0, 2: 60, 3: 300}         # representative lane values per bin
table = {}
for k, code in progs.items():
    t = [[execute(code, REP[bl], REP[bh]) for bh in range(4)] for bl in range(4)]
    table[k] = t
    # spot-check that the price is constant within each bin
    for bl, ls in enumerate([(-1, -8191), (0,), (1, 127), (128, 8191)]):
        for bh, hs in enumerate([(-1, -8191), (0,), (1, 127), (128, 8191)]):
            for l in ls:
                for h in hs:
                    assert execute(code, l, h)[0] == t[bl][bh][0], (k, l, h)
names = ["<0", "=0", "1-127", ">127"]
for k, t in table.items():
    print(f"program {k}: used by pairs {[p for p, kk in enumerate(keys) if kk == k]}")
    print("   low\\high " + " ".join(f"{n:>9s}" for n in names))
    for bl in range(4):
        print(f"   {names[bl]:>8s} " + " ".join(f"{t[bl][bh][0]:5d}({t[bl][bh][1]})" for bh in range(4)))
json.dump(dict(keys=keys, table={k: [[c for c, _ in row] for row in t] for k, t in table.items()}),
          open(sys.argv[1] if len(sys.argv) > 1 else "pair_prices.json", "w"), indent=1)
