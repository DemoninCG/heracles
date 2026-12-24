"""Map the permission cards onto the locked make/attack cut in m68k_hot.S."""
import re

from pilot import OUT, edit, load
from allocate import glue
import tables


def splice(path, start, stop, body):
    text = path.read_text()
    i = text.index(start)
    j = text.index(stop, i)
    edit(path, text[i:j], body)


def register(hot, trim):
    # Operator's register control vs the R answer: R also recognizes a
    # known zero byte of D1 on *every* incoming own-king edge.
    start = "\t| 1. Direct pawn check (zero callee-saved regs pushed on hit!)"
    edit(hot, start, ".l1_regs:\n"+start)
    push = "\tmove.l\t%d1, -(%sp)"
    call = """\tmove.w %d6,%d0
\tmove.l %a5,%a1
\tmove.l %a3,%a0
\tbsr.w .l1_regs
"""
    for label in (".mm_chk_leg:", ".mm_gc_full:"):
        text = hot.read_text()
        start = text.index(push, text.index(label))
        end = text.index("\n", text.index("\tlea\t12(%sp), %sp", start))
        hot.write_text(text[:start]+call+text[end+1:])
    if trim:
        edit(hot, ".mm_chk_leg:\n\tmoveq\t#0, %d1\n", ".mm_chk_leg:\n")


def renumber(code, assign):
    return re.sub(r"%[ad][0-7]", lambda m: "%"+assign.get(m[0][1:], m[0][1:]), code)


def allocate(code, plan):
    """In this loop D0/D7/D2 are the square, count and temp (word-only).
    The count can be the high word of original D2: DBRA is a word def.
    """
    assert len(set(plan["regs"])) == 3
    regs = {d: "d"+str(n) for d, n in zip(("d0", "d7", "d2"), plan["regs"])}
    code = renumber(code, regs)
    for n, how in zip(plan["regs"], plan["methods"]):
        if how == "swap":
            code = re.sub(fr"moveq\s+#0,\s*%d{n}\b", f"clr.w %d{n}", code)
            assert not re.search(fr"(moveq|\w+\.l)\s+.*%d{n}\b", code)
    return code


def public_loop(text, plan):
    # Generate private code by renaming the actual parent opcodes. Retain
    # pawn gates, candidate test, extra DBRA and all terminal results.
    p = text.index("\ttst.w\t%d1", text.index("is_square_attacked:"))
    raw = text[p:text.index("\t.size\tis_square_attacked,", p)]
    raw = "\n".join(s.split("|")[0].rstrip() for s in raw.splitlines())+"\n"
    raw = raw.replace(".isa_", ".l1_")
    pawns, rest = raw.split(".l1_np:\n")
    pawns = renumber(pawns.replace("moveq\t#1, %d0", "moveq #1, RET"), {"d0":"d6", "a0":"a3"})
    before, after = glue(plan)
    rest = rest[rest.index("\tmoveq"):]
    rest = re.sub(r"\tmoveq\t#([01]), %d0\n\tmovem\.l\t[^\n]+\n\trts",
                  r"EXIT\1", rest)
    assert rest.count("EXIT") == 3
    rest = renumber(rest, dict(d0="d6", d2="d0", d3="d7", d4="d2", a0="a3", a3="a0"))
    rest = allocate(rest, plan)
    for n in ("0", "1"):
        rest = rest.replace("EXIT"+n, after+f"\tmoveq #{n},%d0\n\trts")
    return ".l1_scan:\n"+pawns.replace("RET", "%d0")+".l1_np:\n"+before+rest


def modified(plan, response, peel):
    # M card: consume the selector in the form already produced by the
    # legality filter. Count and list cursor are now color-specific.
    prefix = """.l1_scan:
\ttst.b %d1
\tbne.s .l1_white
\tmoveq #9,%d0
\tcmp.b 17(%a3,%d6.w),%d0
\tbeq.s .l1_pawn
\tcmp.b 15(%a3,%d6.w),%d0
\tbeq.s .l1_pawn
BLACK
\tbra.s .l1_np
.l1_pawn:
\tmoveq #1,%d0
\trts
.l1_white:
\tmoveq #1,%d0
\tcmp.b -17(%a3,%d6.w),%d0
\tbeq.s .l1_pawn
\tcmp.b -15(%a3,%d6.w),%d0
\tbeq.s .l1_pawn
WHITE
.l1_np:
"""
    before, after = ("", "") if response else glue(plan)
    # The parent saves D2 only after selecting its count. In the generated
    # version this may be the counter itself, so push the save to each arm.
    def load_count(color):
        code = f"\tmoveq #0,%d7\n\tmove.b {32+color}(%a2),%d7\n"
        if color:
            code += "\tlea 16(%a2),%a2\n"
        return before+allocate(code, plan).rstrip()
    prefix = prefix.replace("BLACK", load_count(1)).replace("WHITE", load_count(0))
    if response:
        return prefix+tables.response_loop(peel)
    loop = """\tsubq.w #1,%d7
\tlea DELTA_ATK+128,%a0
\tsuba.w %d6,%a0
\tmoveq #0,%d0
\tmove.b (%a2)+,%d0
\tmoveq #64,%d1
\tand.b (%a0,%d0.w),%d1
\tbne.s .l1_hit
\tlea PC_ATK_BIT,%a1
\tmoveq #0,%d2
\tbra.s .l1_next
.l1_loop:
\tmove.b (%a2)+,%d0
\tmove.b (%a0,%d0.w),%d1
\tbeq.s .l1_next
\tmove.b (%a3,%d0.w),%d2
\tand.b (%a1,%d2.w),%d1
\tbeq.s .l1_next
\tand.b #0x38,%d1
\tbeq.s .l1_hit
\tmove.w %d6,%d1
\tsub.w %d0,%d1
\tlea DELTA_STEP+128,%a1
\tmove.b (%a1,%d1.w),%d1
\text.w %d1
.l1_ray:
\tadd.w %d1,%d0
\tcmp.w %d6,%d0
\tbeq.s .l1_hit
\ttst.b (%a3,%d0.w)
\tbeq.s .l1_ray
\tlea PC_ATK_BIT,%a1
.l1_next:
\tdbra %d7,.l1_loop
"""
    if not peel:
        loop = loop[loop.index("\tlea DELTA_ATK"):]
        loop = loop[:loop.index("\tmove.b (%a2)+")]+loop[loop.index("\tlea PC_ATK_BIT"):]
    return (prefix+allocate(loop, plan)+after+"\tmoveq #0,%d0\n\trts\n.l1_hit:\n"+
            after+"\tmoveq #1,%d0\n\trts\n")


def private(hot, key):
    plan = load(OUT/"allocation.json")
    if key in ("M", "safeM", "cold", "directed", "both", "repair"):
        plan = dict(regs=[0,7,2], methods=["free","free","long"], address="remake")
    if key == "alloc":
        scan = public_loop(hot.read_text(), plan)
        own = "\tmoveq #0,%d1\n\tmove.b 436(%a5),%d1\n"
        enemy = own+"\teor.b #1,%d1\n"
    else:
        scan = modified(plan, key in ("directed", "both"), key == "M")
        if key == "repair":
            scan = repaired(scan)
        own = ""
        enemy = "\tmove.b 436(%a5),%d1\n"
    splice(hot, ".mm_chk_leg:", "\tbeq.s\t.mm_legal\n\n\tmove.l\t%a4,",
           ".mm_chk_leg:\n"+own+"\tbsr.w .l1_scan\n")
    splice(hot, ".mm_gc_full:", "\taddq.l\t#1, %d0", ".mm_gc_full:\n"+enemy+"\tbsr.w .l1_scan\n")
    if plan["address"] == "remake":
        edit(hot, ".mm_gives_chk:\n", ".mm_gives_chk:\n\tlea 256(%a5),%a2\n")
    end = "\t.size\tmake_move_fast,"
    edit(hot, end, scan+end)


def repaired(parent):
    prefix = parent[:parent.index(".l1_np:\n")].replace("\tmove.l %d2,-(%sp)\n", "")
    return prefix+""".l1_np:
\tmove.l %d2,%a1
\tmoveq #0,%d2
\tmoveq #0,%d0
\tlea DELTA_ATK+128,%a0
\tsuba.w %d6,%a0
\tsubq.w #1,%d7
\tbmi.s .l1_miss
.l1_loop:
\tmove.b (%a2)+,%d0
\tmove.b (%a0,%d0.w),%d1
\tbne.s .l1_cand
.l1_next:
\tdbra %d7,.l1_loop
.l1_miss:
\tmove.l %a1,%d2
\tmoveq #0,%d0
\trts
.l1_cand:
\tmove.b (%a3,%d0.w),%d2
\tand.b .l1_bits(%pc,%d2.w),%d1
\tbeq.s .l1_next
\tand.b #0x38,%d1
\tbeq.s .l1_hit
\tmove.w %d6,%d1
\tsub.w %d0,%d1
\tlea DELTA_STEP+128,%a0
\tmove.b (%a0,%d1.w),%d1
\text.w %d1
.l1_ray:
\tadd.w %d1,%d0
\tcmp.w %d6,%d0
\tbeq.s .l1_hit
\ttst.b (%a3,%d0.w)
\tbeq.s .l1_ray
\tlea DELTA_ATK+128,%a0
\tsuba.w %d6,%a0
\tdbra %d7,.l1_loop
\tbra.s .l1_miss
.l1_hit:
\tmove.l %a1,%d2
\tmoveq #1,%d0
\trts
.l1_bits:
\t.byte 0,1,4,8,16,32,64,0,0,2,4,8,16,32,64,0
"""


def tagged(hot, peel):
    # F: eliminate the call, carry the continuation in the counter. Use
    # the old epilogues before the scanner to keep direct-hit branches short.
    splice(hot, ".mm_chk_leg:", "\tmove.l\t%a4, -(%sp)\n\tmove.l\t%a5, -(%sp)\n\tjsr\tunmake_move",
           """.mm_chk_leg:
\tmoveq #0,%d7
\tmoveq #0,%d1
\tmove.b 436(%a5),%d1
\tbra.w .l1_scan
.l1_reject:
""")
    splice(hot, "\tcmp.w\t#0x0808, %d1\t\t| MF_CASTLE_Q?", "\t| ---- Out-of-line capture path", """
\tcmp.w #0x0808,%d1
\tbeq.s .mm_gc_full
.l1_one:
\tmoveq #1,%d0
\tmovem.l (%sp)+,%d2-%d7/%a2-%a5
\trts
.mm_ret2:
\tmoveq #2,%d0
\tmovem.l (%sp)+,%d2-%d7/%a2-%a5
\trts
.mm_gc_full:
\tmoveq #-1,%d7
\tclr.w %d7
\tmoveq #0,%d1
\tmove.b 436(%a5),%d1
\teor.b #1,%d1
.l1_scan:
\ttst.w %d1
\tbne.s .l1_black
\tcmp.b #1,-17(%a3,%d6.w)
\tbeq.s .l1_hit
\tcmp.b #1,-15(%a3,%d6.w)
\tbeq.s .l1_hit
\tbra.s .l1_np
.l1_black:
\tcmp.b #9,17(%a3,%d6.w)
\tbeq.s .l1_hit
\tcmp.b #9,15(%a3,%d6.w)
\tbne.s .l1_np
.l1_hit:
\ttst.l %d7
\tbmi.s .mm_ret2
\tbra.w .l1_reject
.l1_miss:
\ttst.l %d7
\tbmi.s .l1_one
\tlea 256(%a5),%a2
\tmoveq #0,%d5
\tmove.b (%a3,%d3.w),%d5
\tbra.w .mm_legal
.l1_np:
\tmove.b 32(%a2,%d1.w),%d7
\tlsl.w #4,%d1
\tadda.w %d1,%a2
\tlea DELTA_ATK+128,%a0
\tsuba.w %d6,%a0
\tmoveq #0,%d0
\tmove.b (%a2)+,%d0
\tmove.b (%a0,%d0.w),%d1
\tbtst #6,%d1
\tbne.s .l1_hit
\tsubq.w #2,%d7
\tbmi.s .l1_miss
\tlea PC_ATK_BIT,%a1
.l1_loop:
\tmove.b (%a2)+,%d0
\tmove.b (%a0,%d0.w),%d1
\tbeq.s .l1_next
\tmoveq #0,%d5
\tmove.b (%a3,%d0.w),%d5
\tand.b (%a1,%d5.w),%d1
\tbeq.s .l1_next
\tand.b #0x38,%d1
\tbeq.s .l1_hit
\tmove.w %d6,%d1
\tsub.w %d0,%d1
\tlea DELTA_STEP+128,%a1
\tmove.b (%a1,%d1.w),%d5
\text.w %d5
.l1_ray:
\tadd.w %d5,%d0
\tcmp.w %d6,%d0
\tbeq.s .l1_hit
\ttst.b (%a3,%d0.w)
\tbeq.s .l1_ray
\tlea PC_ATK_BIT,%a1
.l1_next:
\tdbra %d7,.l1_loop
\tbra.w .l1_miss
""")
    if not peel:
        splice(hot, "\tmove.b (%a2)+,%d0\n\tmove.b (%a0,%d0.w),%d1\n\tbtst #6,%d1",
               ".l1_loop:", "\tlea PC_ATK_BIT,%a1\n\tbra.s .l1_next\n")


def installer(key):
    def install(src):
        hot = src/"mac/m68k_hot.S"
        if key in ("reg", "R"):
            register(hot, key == "R")
        elif key in ("alloc", "M", "safeM", "M-opt", "cold", "directed", "both", "repair", "cold-opt", "packed"):
            if key == "packed":
                private(hot, "both")
                tables.expose(hot)
                tables.pack(hot)
                return
            private(hot, key)
            if key in ("cold", "both", "cold-opt"):
                tables.expose(hot)
        elif key in ("F", "safeF"):
            tagged(hot, key == "F")
        elif key in ("shared", "open", "merged", "compact"):
            import rollback
            if key in ("shared", "open"):
                (rollback.shared if key == "shared" else rollback.clone)(hot)
            else:
                rollback.merge(hot, key == "compact")
        elif key.startswith("joint-"):
            suffix = key.removeprefix("joint-")
            assert suffix in ("merged", "compact", "shared")
            installer("repair")(src)
            installer(suffix)(src)
        elif key == "alloc-shared":
            installer("alloc")(src)
            installer("shared")(src)
        else:
            raise ValueError(key)
    return install
