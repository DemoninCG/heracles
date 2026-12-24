"""Specialize a reversible one-byte edit at the first iteration of P8 SEE."""
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/k) for k in ("returns", "ports")]
from traffic import PLAYER, WIDE, digest, guarded, lab, load, ports, read, save
from lower_ports import clean, sha

OUT = HERE.parents[1]/"build/soft/virtual"
ARMS = ("peel", "virtual")


def one(rows, pattern):
    at, = [i for i in range(len(rows)) if rows[i:i+len(pattern)] == pattern]
    return at


def transform(src, key):
    assert key in (*ARMS, "fault")
    virtual = key != "peel"
    path = src/"mac/m68k_hot.S"
    text = path.read_text()
    a = text.index("\nsee_ge:\n")+1
    b = text.index("\t.size\tsee_ge,", a)
    rows = [op for line in text[a:b].splitlines() if (op := clean(line))]
    # Find a word push patched with the displaced piece in the high byte.
    # Its frame-base register is unused until the first depth check.
    write, = [i for i, s in enumerate(rows) if s.startswith("clr.b ")]
    m = re.fullmatch(r"clr.b \((%a\d),(%d\d)\.w\)", rows[write])
    base, origin = m.groups()
    push = rows[write-2:write+1]
    assert push[:2] == [f"move.w {origin},-(%sp)", f"move.b ({base},{origin}.w),(%sp)"]
    start = write-3
    assert rows[start] == ".Lplay:" and (base, origin) == ("%a0", "%d5")
    frame, = [v.split(",")[1] for v in rows[:start] if v.startswith("move.l %sp,")]
    assert frame == "%a4"
    stop = rows.index(".Lmiss:")
    assert rows[stop-2:stop] == ["move.w %d6,%d7", "bra.w .Lplay"]
    depth = one(rows, ["lea 34(%sp),%a1", "cmpa.l %a4,%a1", "beq.s .Lhit"])
    assert start < depth < stop
    assert all(frame not in v and "%sp" not in v for i, v in enumerate(rows[write+1:stop], write+1)
               if i not in (depth, depth+1))
    assert rows[write+1:write+4] == ["moveq #1,%d1", "sub.w %a5,%d1", "move.w %d1,%a5"]
    assert rows[stop:stop+10] == [".Lmiss:", "moveq #0,%d0", "move.w %a5,%d0", "bra.s .Lout",
                                 ".Lhit:", "moveq #1,%d0", "sub.w %a5,%d0", ".Lout:",
                                 "move.b 372(%a0),%d1", "eor.b %d1,%d0"]
    undo = ["moveq #0,%d2", ".Lundo:", "move.b 1(%sp),%d2", "move.b (%sp),(%a0,%d2.w)",
            "addq.l #2,%sp", "cmpa.l %a4,%sp", "bne.s .Lundo", ".Lreturn:"]
    assert rows[stop+10:stop+18] == undo
    epilogue = rows[stop+18:stop+20]
    assert epilogue == ["movem.l (%sp)+,%d2-%d7/%a2-%a6", "rts"]
    # Every square read in the loop has to be accounted for. Indexes
    # through A2 are piece-list metadata at +192, never square bytes.
    sites, extra = [], {}
    for i in range(write+1, stop):
        op = rows[i]
        if base not in op:
            continue
        if re.fullmatch(r"cmp.b #[19],-?1[57]\(%a0,%d0.w\)", op):
            which = "pawn"
        elif op == "move.b (%a0,%d2.w),%d4":
            which = "candidate"
            assert rows[i+1] == "beq.s .Lskip"
            extra[i+1] = ["cmp.w %a4,%d2", "beq.s .Lskip"]
        elif op == "tst.b (%a0,%d1.w)":
            which = "ray"
            assert rows[i+1] == "beq.s .Lray"
            if key != "fault":
                extra[i+1] = ["cmp.w %a4,%d1", "beq.s .Lray"]
        elif op == "tst.b (%a0,%d5.w)":
            which = "royal"
            assert rows[i+1] == "beq.s .Lmiss"
            extra[i+1] = ["cmp.w %a4,%d5", "beq.s .Lmiss"]
        else:
            assert op == "lea 192(%a0),%a2"
            which = "metadata"
        sites.append([i, op, which])
    assert [v[2] for v in sites] == ["pawn"]*4+["metadata", "candidate", "ray", "royal"]
    pawn = one(rows, [".Lpawn:", "add.w %d0,%d5", "moveq #101,%d6"])
    extra[pawn+1] = ["cmp.w %a4,%d5", "beq.w .Lretry"]
    assert rows[start-2:start] == ["move.b 372(%a0),%d2", "move.w %d2,%a5"]
    assert rows[start-4:start-2] == ["lea DELTA_ATK+128,%a3", "sub.w %d0,%a3"]
    assert rows[:start].count("move.l %sp,%a4") == 1
    prefix = list(rows[:start])
    if virtual:
        prefix.remove("move.l %sp,%a4")
    first = ["move.w %d5,%a4"] if virtual else list(push)
    # Copy the scan, redirect only the two backedges and the two
    # terminal classes. Skip the bound check at known log depth one.
    continues = []
    for i in range(write+1, stop):
        if depth <= i <= depth+2:
            continue
        op = rows[i]
        if op == "bra.w .Lplay":
            continues.append(i)
            op = "bra.w .Lcommit"
        if op == "beq.s .Lknight" and virtual:
            op = "beq.w .Lknight"
        first.append(op)
        if virtual:
            first.extend(extra.get(i, []))
    assert len(continues) == 2
    assert rows[continues[0]-1] == "move.w #20001,%d7" and continues[1] == stop-1
    first += [".Lmiss:", "moveq #1,%d0", "bra.s .Lfinish", ".Lhit:", "moveq #0,%d0", ".Lfinish:"]
    if not virtual:
        # MOVE.B (SP)+ steps by two, including for the oldest word.
        first += [undo[0], undo[2], undo[3].replace("(%sp),", "(%sp)+,")]
    first += epilogue
    if virtual:
        first += [".Lretry:", "move.w %a4,%d5", "move.l %sp,%a4", "moveq #0,%d2",
                  *rows[start-2:start], "bra.w .Llater", ".Lcommit:", "move.w %a4,%d1",
                  "move.l %sp,%a4", *(v.replace("%d5", "%d1") for v in push)]
    else:
        first.append(".Lcommit:")
    names = {v[:-1] for v in first if v.endswith(":")} | {".Llater"}
    refs = set(re.findall(r"\.L\w+", "\n".join(first)))
    assert refs == names or (not virtual and refs == names-{".Llater"})
    renamed = [re.sub(r"\.L(\w+)", r".v11_\1", v) for v in first]
    new = prefix+renamed+[".v11_later:"]+rows[start:]
    rendered = "".join(("" if line.endswith(":") else "\t")+line+"\n" for line in new)
    path.write_text(text[:a]+rendered+text[b:])
    return dict(before=sha(text[a:b]), after=sha(rendered), start=start, write=push,
                register=frame, reads=sites, backedges=continues, depth=depth, first=renamed)


def proof():
    # Alias forwarding for byte reads. Includes *all* possible old octets;
    # some are deliberately outside the valid-piece domain. A pawn alias
    # that was positive retries with a physical edit before using the result.
    reads = 0
    for alias in (False, True):
        for octet in range(256):
            value = 0 if alias else octet
            for pawn in (1, 9):
                match = octet == pawn
                retry = match and alias
                assert (False if retry else match) == (value == pawn)
                reads += 1
            assert (not octet or alias) == (not value)
            assert (octet if octet and not alias else 0) == value
            reads += 3
    for side in (0, 1):
        opponent = 1-side
        assert (opponent ^ side) == 1 and ((1-opponent) ^ side) == 0
    # Both forms use the signed 16-bit indexed EA. An address-register
    # copy sign-extends; its low word and every equality are unchanged.
    for raw in range(65536):
        word = int.from_bytes(raw.to_bytes(2, "big"), "big", signed=True)
        assert word & 65535 == raw
        piece, sq = divmod(raw, 256)
        pushed = bytearray(sq.to_bytes(2, "big"))
        pushed[0] = piece
        assert bytes(pushed) == raw.to_bytes(2, "big") and (pushed[1], pushed[0]) == (sq, piece)
        assert (word == sq) == (raw == sq)
    return dict(read_cases=reads, sides=2, words=65536, first_bytes=2, later_limit=34)


def plans():
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        return {k: transform(ports.extract(PLAYER, "three", Path(tmp)/k)[0], k)
                for k in (*ARMS, "fault")}
