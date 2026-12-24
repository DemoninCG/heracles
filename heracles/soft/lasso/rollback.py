"""L2: public rollback with a borrowed save frame or a specialized clone."""
from pilot import edit

REGS = "%d2-%d4/%a2/%a4"
REMOVE = """\tmove.l\t%a4, -(%sp)
\tmove.l\t%a5, -(%sp)
\tjsr\tunmake_move
\taddq.l\t#8, %sp"""


def shared(hot):
    restore = f"\tmovem.l\t(%sp)+, {REGS}\n\trts"
    text = hot.read_text()
    i = text.index("unmake_move:\n")
    j = text.index("\t.size\tunmake_move,", i)
    old = text[i:j]
    assert old.count(restore) == 2
    new = old.replace(restore, "\trts")
    start = "\tsubq.w\t#1, 454(%a0)"
    new = new.replace(start, "\tbsr.s .l2_body\n"+restore+"\n.l2_body:\n"+start)
    edit(hot, old, new)
    edit(hot, REMOVE, """\tmove.l %a5,%a0
\tmove.l %a4,%a1
\tbsr.w .l2_body""")


def decode(hot):
    # The public decoder's masks throw away both high bytes, and the
    # promotion and castle tests consume only bits 7 and 3 respectively.
    text = hot.read_text()
    i = text.index("\tmoveq\t#0, %d2", text.index(".um_noacc:"))
    j = text.index("\tmove.w\t%d2, %d0", i)
    edit(hot, text[i:j], "\tmove.w (%a1),%d2\n\tmove.b (%a1),%d3\n")


ENTRY = """.ur_entry:
\tmove.l %a5,%a0
\tmove.l %a4,%a1
\tmove.l %a2,%a4
\tmove.l %a3,%a2
\tsubq.w #1,454(%a0)
\tmove.l 450(%a0),%d0
\tbeq.s .ur_noacc
\tmove.l %d0,%a3
\tlea -ACC_SIZE(%a3),%a3
\tmove.l %a3,450(%a0)
.ur_noacc:
\tmovem.l 6(%a1),%d0-%d1/%d6
\tmovem.l %d0-%d1/%d6,436(%a0)
\tmove.w 18(%a1),448(%a0)
\tmove.w %d2,%d0
\tmove.w %d3,%d1
\tmove.w %d4,%d3
"""


def clone(hot):
    decode(hot)
    text = hot.read_text()
    i = text.index("\tmove.b\t(%a2, %d1.w), %d4", text.index(".um_noacc:"))
    j = text.index("\t.size\tunmake_move,", i)
    tail = text[i:j].replace(".um_", ".ur_")
    tail = tail.replace("btst\t#3, %d3", "btst #11,%d3")
    restore = f"\tmovem.l\t(%sp)+, {REGS}\n\trts"
    assert tail.count(restore) == 2 and tail.count("btst #11,%d3") == 1
    reject = "\tmoveq\t#0, %d0\n\tmovem.l\t(%sp)+, %d2-%d7/%a2-%a5\n\trts"
    tail = tail.replace(restore, reject, 1).replace(restore, "\tbra.s .ur_done")
    edit(hot, REMOVE+"\n"+reject, "\tbra.w .ur_entry")
    entry = ENTRY+"\ttst.b %d4\n\tbmi.w .ur_promo\n"
    end = "\t.size\tmake_move_fast,"
    edit(hot, end, entry+tail+end)


def merge(hot, compact=False):
    """Operator: use A0 as a continuation, after moving its single
    remaining consumer (promotion) to the live list base in A4."""
    text = hot.read_text()
    i = text.index("\tmoveq\t#0, %d2", text.index(".um_noacc:"))
    j = text.index("\ttst.b\t%d2", i)
    k = text.index("\t.size\tunmake_move,", j)
    tail = text[j:k]
    assert tail.count("%a0") == 1
    tail = tail.replace("64(%a0)", "-192(%a4)")
    tail = tail.replace("btst\t#3, %d3", "btst #11,%d3").replace("tst.b\t%d2", "tst.b %d3", 1)
    restore = f"\tmovem.l\t(%sp)+, {REGS}\n\trts"
    assert tail.count(restore) == 2
    entry = """\tmove.w (%a1),%d3
\tmove.w %d3,%d0
\tand.w #0x77,%d0
\tmove.b (%a1),%d1
\tand.w #0x77,%d1
"""
    if compact:
        # Same continuation in the compact answer; literal masks and a
        # direct A5-relative restoration instead of adapting the clone.
        entry = """\tmove.w (%a1),%d3
\tmoveq #119,%d0
\tand.w %d3,%d0
\tmoveq #119,%d1
\tand.b (%a1),%d1
"""
    entry += """\tlea 64(%a0),%a2
\tlea 256(%a0),%a4
\tlea .l2_public(%pc),%a0
.l2_tail:
"""
    exit_block = ".l2_public:\n"+restore+"\n"
    tail = tail.replace(restore, "\tjmp (%a0)")
    if compact:
        tail = tail.replace("\tjmp (%a0)\n", "\tjmp (%a0)\n"+exit_block, 1)
    else:
        tail += exit_block
    edit(hot, text[i:k], entry+tail)
    entry = ENTRY.replace("move.l %a2,%a4", "lea 256(%a5),%a4")
    if compact:
        entry = """.ur_entry:
\tsubq.w #1,454(%a5)
\tmove.l 450(%a5),%d0
\tbeq.s .ur_noacc
\tmove.l %d0,%a2
\tlea -ACC_SIZE(%a2),%a2
\tmove.l %a2,450(%a5)
.ur_noacc:
\tmovem.l 6(%a4),%d0-%d1/%d6
\tmovem.l %d0-%d1/%d6,436(%a5)
\tmove.w 18(%a4),448(%a5)
\tmove.l %a4,%a1
\tmove.l %a3,%a2
\tlea 256(%a5),%a4
\tmove.w %d2,%d0
\tmove.w %d3,%d1
\tmove.w %d4,%d3
"""
    edit(hot, REMOVE, entry+"""\tlea .l2_reject(%pc),%a0
\tbra.w .l2_tail
.l2_reject:""")
