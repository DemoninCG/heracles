"""Decode the installed unrolled bodies; prove each linked reader over packed sums.

Check effective addresses, including the high lane's borrow. Values in the zero
row must be independently checked as zero. The MOVEM/update prefixes are
matched literally, so the reader is entered with MOVE.L's sign and no live
scratch other than its corresponding stored value. Only A1 and A3 may change.
"""
from functools import lru_cache
import hashlib
import struct

from ranges import lab
from arena import checks
import z3 as z


def signed(word, bits):
    return word-(1 << bits) if word & (1 << (bits-1)) else word


def unpack(words, r, limit):
    """Decode just the tile language. Reject jumps into extension words."""
    code = {}
    pc = 0
    while pc < len(words):
        start = pc
        w = words[pc]
        pc += 1
        if w >> 8 in (0x60, 0x63, 0x6a, 0x6e, 0x6f):
            d = signed(w & 255, 8)
            assert d and not d % 2
            op = ("branch", w >> 8, pc+d//2)
        elif w == 0x4a40+r:
            op = ("test",)
        elif w == 0x4840+r:
            op = ("swap",)
        elif w in (0xb040+512*r+limit, 0xb040+512*r+limit+1):
            op = ("compare", (w & 7)-limit)
        elif w == 0xd040+513*r:
            op = ("double",)
        elif w == 0xd6f1:
            assert words[pc] >> 8 == r*16  # Dn.W, no scaling
            op = ("indexed", signed(words[pc] & 255, 8))
            pc += 1
        elif w == 0xd6e9:
            op = ("constant", signed(words[pc], 16))
            pc += 1
        else:
            break
        code[start] = (op, pc)
    end = max(n for _, n in code.values())
    assert all(op[0] != "branch" or op[2] in code or op[2] == end for op, _ in code.values())
    return tuple(code.items()), end


@lru_cache(None)
def prove(program, end, stride, disp, low, high):
    code = dict(program)
    lo, hi = z.BitVecs("lo hi", 16)
    a, b = lo*low, hi*high
    packed = z.Concat(b-z.If(a < 0, z.BitVecVal(1, 16), z.BitVecVal(0, 16)), a)
    domain = z.And(lo >= -(32767//low), lo <= 32767//low,
                   hi >= -(32767//high), hi <= 32767//high)
    def expected(x, col):
        clipped = z.If(x < 0, 0*x, z.If(x > 127, 0*x+127, x))
        return z.ZeroExt(16, clipped)*stride+disp+2*col
    first, second = expected(lo, 0), expected(hi, 1)
    failures = []
    touched = set()
    todo = [(0, packed, (packed, 0), domain, (), ())]
    while todo:
        pc, value, flags, path, reads, seen = todo.pop()
        if pc == end:
            if len(reads) == 2:
                ok = z.And(reads[0] == first, reads[1] == second)
            elif len(reads) == 1:
                ok = z.Or(z.And(reads[0] == first, hi <= 0), z.And(reads[0] == second, lo <= 0))
            else:
                assert not reads
                ok = z.And(lo <= 0, hi <= 0)
            failures.append(z.And(path, z.Not(ok)))
            continue
        assert pc not in seen
        seen += (pc,)
        touched.add(pc)
        op, nxt = code[pc]
        w = z.Extract(15, 0, value)
        if op[0] == "branch":
            _, cond, target = op
            if cond == 0x60:
                nxt = target
            else:
                x, y = flags
                condition = {0x63: z.ULE(x, y), 0x6a: x >= 0, 0x6e: x > y, 0x6f: x <= y}[cond]
                if cond == 0x6a:
                    assert y == 0
                todo.append((target, value, flags, z.And(path, condition), reads, seen))
                path = z.And(path, z.Not(condition))
        elif op[0] == "swap":
            value = z.Concat(w, z.Extract(31, 16, value))
            flags = (value, 0)
        elif op[0] == "double":
            value = z.Concat(z.Extract(31, 16, value), w+w)
            flags = (w+w, 0)
        elif op[0] == "test":
            flags = (w, 0)
        elif op[0] == "compare":
            flags = (w, (508, 1016 if stride == 8 else 512)[op[1]])
        else:
            # ADDA.W changes no condition codes. Indexed address addition
            # takes place after sign extension, not modulo a word.
            address = z.SignExt(16, w)+op[1] if op[0] == "indexed" else z.BitVecVal(op[1], 32)
            reads += (address,)
        todo.append((nxt, value, flags, path, reads, seen))
    assert touched == set(code)
    s = z.SolverFor("QF_BV")
    s.set(timeout=5000)
    s.add(z.Or(*failures))
    result = s.check()
    if result == z.sat:
        return dict(witness=[signed(s.model().eval(v, model_completion=True).as_long(), 16) for v in (lo, hi)])
    assert result == z.unsat
    return dict(paths=len(failures), solver=z.get_version_string())


def check_image(raw, plan, fused, refs):
    stride = plan["stride"]
    n = len(plan["scales"])//2
    limit = 4 if fused else 3
    value = 512 if stride == 4 else 1016
    if fused:
        assert refs == [[28, "NNUE_PHASE_BKT"], [40, "g_nnue_b1"], [56, "g_nnue_lut_bkt"], [98, "edge_direct"]]
        start = 178
        # Check both BSRs, the conditional view offsets and the complete
        # P2a preamble, modulo four checked absolute relocations and limit.
        head = bytearray(raw[:start])
        for off, _ in refs:
            head[off:off+4] = bytes(4)
        assert head == bytes.fromhex(f"""
            48e7 3f3e 246f 0030 286f 0034 7000 102a 01be 0c40 0018 6f02 7018
            41f9 0000 0000 1030 0000 d040 41f9 0000 0000 3230 0000 48c1 2641
            d040 43f9 0000 0000 2271 0000 41ec fe30 3968 01c0 01c0 426c 01c2
            1e2a 01b4 6704 43e9 7000 383c 01fc 3a3c {value:04x} 4bf9 0000 0000
            7200 122c 01c0 302c 01c4 342c 01c6 6100 0028 4a07 6706 93fc 0000
            e000 323c 0800 122c 00e1 302c 00e4 342c 00e6 6100 000a 200b 4cdf
            7cfc 4e75 b340 d040 d040 2475 0000 b342 d442 d442 2c75 2000""")
    else:
        assert not refs
        assert raw[:22] == bytes.fromhex("48e7 3830 206f 0018 246f 001c 226f 0020 266f 0024 363c")
        assert raw[22:30] == struct.pack(">4H", 508, 0x383c, value, 0x7401)
        start = 30
    body = raw[start:]
    words = struct.unpack(f">{len(body)//2}H", body)
    i = lut = paths = 0
    for j in range(n):
        r = j % 4 if fused else 0
        prefix = ((0x4cd8, 15) if not r else ())+(0x909a+r*512, 0xd09e+r*512, 0x28c0+r) if fused else (0x2018,)
        assert words[i:i+len(prefix)] == prefix
        i += len(prefix)
        program, length = unpack(words[i:], r, limit)
        disp = j*4 % stride
        assert lut+disp*128 == j*512
        result = prove(program, length, stride, disp, *plan["scales"][2*j:2*j+2])
        assert "witness" not in result, (j, result)
        paths += result["paths"]
        i += length
        if stride == 4:
            assert words[i] == 0xd2c0+limit+1
            lut += 512
            i += 1
        elif j % 2:
            assert words[i:i+2] == (0x43e9, 1024)
            lut += words[i+1]
            i += 2
    assert lut == n*512
    if fused:
        assert words[i:] == (0x4e75,)
    else:
        assert words[i:] == (0xc14a, 0x51ca, 65536-2*i-4, 0x200b, 0x4cdf, 0x0c1c, 0x4e75)
    return dict(body=hashlib.sha256(body).hexdigest(), paths=paths, pairs=n,
                advance=lut, solver=z.get_version_string())


def check(d, plan):
    results = {}
    for name in ("nnue_eval_m68k", "n1_sync") if len(plan["scales"]) == 112 else ("nnue_eval_m68k",):
        _, raw = lab.binary(d, name)
        sig = checks.normalized(d, name)
        data = check_image(raw, plan, name == "n1_sync", sig["refs"])
        image = bytearray(raw)
        for i, _ in sig["refs"]:
            image[i:i+4] = bytes(4)
        assert hashlib.sha256(image).hexdigest() == sig["code"]
        results[name] = dict(**data, signature=sig, image=image.hex())
    return results
