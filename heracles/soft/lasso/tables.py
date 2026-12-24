"""Geometry encodings proposed by two independent second-round requests."""
from itertools import product

DIRS = (1, -1, 16, -16, 15, -15, 17, -17)
SQUARES = tuple(r*16+f for r in range(8) for f in range(8))


def responses():
    g, r = bytearray(256), bytearray(256)
    for d in (14, 18, 31, 33):
        g[128+d] = g[128-d] = 16
    for i, step in enumerate(DIRS):
        near = 160 if i < 4 else (176 if step > 0 else 192)
        far = 32+16*i
        g[128+step] = near
        for distance in range(2, 8):
            g[128+distance*step] = far
        for color in (0, 8):
            r[16+color+2] = r[near+color+6] = 128
            for pc in (4 if i < 4 else 3, 5):
                r[near+color+pc] = 128
                r[far+color+pc] = (-step) & 255
    r[176+9] = r[192+1] = 128
    return bytes(g), bytes(r)


def exposure():
    bits = bytearray(145)
    for us in (0, 1):
        for p in (3, 4, 5):
            bits[16*us+8*(1-us)+p] = 1 << p
    return bytes(bits)


def emit(label, raw):
    body = "".join("\t.byte "+",".join(map(str, raw[i:i+16]))+"\n" for i in range(0, len(raw), 16))
    return ".l1_"+label+":\n"+body+"\t.align 2\n"


def response_loop(peel):
    g, r = responses()
    code = """\tsubq.w #1,%d7
\tlea .l1_geo+128(%pc),%a0
\tsuba.w %d6,%a0
\tmoveq #0,%d0
\tmove.b (%a2)+,%d0
\tmoveq #-96,%d1
\tcmp.b (%a0,%d0.w),%d1
\tbls.s .l1_hit
\tlea .l1_resp+256(%pc),%a1
\tbra.s .l1_next
.l1_loop:
\tmove.b (%a2)+,%d0
\tmove.b (%a0,%d0.w),%d1
\tbeq.s .l1_next
\tor.b (%a3,%d0.w),%d1
\tmove.b (%a1,%d1.w),%d1
\tbeq.s .l1_next
\tcmp.b #0x80,%d1
\tbeq.s .l1_hit
\text.w %d1
.l1_ray:
\tadd.w %d1,%d0
\tcmp.w %d6,%d0
\tbeq.s .l1_hit
\ttst.b (%a3,%d0.w)
\tbeq.s .l1_ray
\tmoveq #-1,%d1
.l1_next:
\tdbra %d7,.l1_loop
\tmoveq #0,%d0
\trts
.l1_hit:
\tmoveq #1,%d0
\trts
"""
    if not peel:
        code = code[code.index("\tlea .l1_geo"):]
        code = code[:code.index("\tmove.b (%a2)+")]+"\tmoveq #-1,%d1\n"+code[code.index("\tlea .l1_resp"):]
    return code+emit("geo", g)+emit("resp", r)


def expose(hot):
    from pilot import edit
    from join import splice
    # D1.w = 0 or 16, replaced by a zero-extended occupied piece or $80.
    splice(hot, "\tmove.b\t(%a0, %d0.w), %d0\n\tand.b\t#24, %d0", ".mm_chk_leg:", """
\tmove.b (%a0,%d0.w),%d7
\tand.b #24,%d7
\tbeq.s .mm_legal
\tor.b #32,%d7
\tlea DELTA_STEP+128,%a1
\tmove.b (%a1,%d0.w),%d0
\text.w %d0
\tlea .l1_expose(%pc),%a1
\tadda.w %d1,%a1
\tlea (%a3,%d2.w),%a0
.l1_out:
\tadda.w %d0,%a0
\tmove.b (%a0),%d1
\tbeq.s .l1_out
\tand.b (%a1,%d1.w),%d7
\tbeq.s .mm_legal
\tmove.w %d2,%d1
.l1_in:
\tsub.w %d0,%d1
\tcmp.w %d6,%d1
\tbeq.s .l1_reject
\ttst.b (%a3,%d1.w)
\tbeq.s .l1_in
\tbra.s .mm_legal
""")
    label = "\tmove.l\t%a4, -(%sp)\n\tmove.l\t%a5, -(%sp)\n\tjsr\tunmake_move"
    edit(hot, label, ".l1_reject:\n"+label)
    end = "\t.size\tmake_move_fast,"
    edit(hot, end, emit("expose", exposure())+end)


def compact():
    """Overlay the response and exposure tables at equal live bytes.

    All nonzero geometry and all piece codes 0..15 are allowed. Check
    the shifted sentinel indexes as well as actual pieces. A single
    PC-relative displacement carries the origin of each table.
    """
    g, r = responses()
    e = exposure()
    used = {k|p for k in g if k for p in range(16)}
    candidates = []
    for start in range(0, len(e)+1, 2):
        size = max(145, start+max(used)+1)
        if any(e[i] != r[i-start] for i in (*range(32), 128, 144) if i-start in used):
            continue
        candidates.append((size, start))
    size, start = min(candidates)
    merged = bytearray(size)
    for k in used:
        merged[k+start] = r[k]
    for k in (*range(32), 128, 144):
        merged[k] = e[k]
    assert all(merged[k+start] == r[k] for k in used)
    return g[8:248], bytes(merged), start


def pack(hot):
    from pilot import edit
    g, r = responses()
    trimmed, joined, start = compact()
    old = emit("geo", g)+emit("resp", r)+emit("expose", exposure())
    edit(hot, old, emit("geo", trimmed)+emit("expose", joined))
    edit(hot, ".l1_geo+128(%pc)", ".l1_geo+120(%pc)")
    edit(hot, ".l1_resp+256(%pc)", f".l1_expose+{256+start}(%pc)")


def reference(src, target, pc):
    """Cartesian board geometry; independent of 0x88 delta or direction codes."""
    rank = target//16 - src//16
    file = target%16 - src%16
    a, b, p = abs(rank), abs(file), pc & 7
    if not a+b:
        return 0
    if p == 1:
        return 128 if b == 1 and rank == (1 if pc < 8 else -1) else 0
    if p == 2:
        return 128 if sorted((a, b)) == [1, 2] else 0
    if p == 6:
        return 128 if max(a, b) == 1 else 0
    if (a == b and p in (3, 5)) or (a*b == 0 and p in (4, 5)):
        n = max(a, b)
        return 128 if n == 1 else ((16*rank+file)//n) & 255
    return 0


def audit():
    g, r = responses()
    bits = exposure()
    trimmed, joined, start = compact()
    tests = steps = stops = 0
    for s, t, p in product(SQUARES, SQUARES, range(16)):
        code = g[128+s-t]
        assert code == trimmed[120+s-t]
        reply = r[code | p]
        if code:
            assert reply == joined[start+(code | p)]
        assert reply == reference(s, t, p)
        assert (code >= 160) == (reference(s, t, 6) == 128)
        tests += 1
        if reply in (0, 128):
            continue
        pc = s
        while pc != t:
            pc += reply if reply < 128 else reply-256
            assert pc in SQUARES
            steps += 1
    for us, k, step in product((0, 1), SQUARES, DIRS):
        s = k+step
        while s in SQUARES:
            s += step
        assert -64 <= s < 192 and bits[16*us+128] == joined[16*us+128] == 0
        stops += 1
    for us, p in product((0, 1), range(16)):
        assert bits[16*us+p] == joined[16*us+p] == (1 << (p&7) if (p>>3) != us and 3 <= p%8 <= 5 else 0)
    return dict(geometry=tests, ray_steps=steps, guard_exits=stops,
                packed_size=len(trimmed)+len(joined), offset=start)
