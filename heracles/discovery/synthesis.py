"""D10. Solve roles, storage and signed offsets; emit both sides of the contract."""
from itertools import product

from census import edit


def solve():
    # Columns: moving piece leaves, normal arrival, victim, promoted
    # arrival, rook leaves/arrives. Setup and the C helpers must continue
    # using unmodified keys. Null retains its own explicit operation.
    events = {
        "quiet":       (1,1,0,0,0,0),
        "capture/ep":  (1,1,1,0,0,0),
        "promotion":   (1,0,0,1,0,0),
        "promocap":    (1,0,1,1,0,0),
        "castle":      (1,1,0,0,1,1),
    }
    valid = []
    failed = {}
    for chosen in product((0,1),repeat=6):
        fails = [name for name,row in events.items()
                 if sum(x*y for x,y in zip(chosen,row))%2 != 1]
        if fails:
            failed["".join(map(str,chosen))] = fails[0]
        else:
            valid.append(chosen)
    roles = [v for v in valid if not any(v[3:])]
    assert roles == [(1,0,0,0,0,0)]
    squares = [s for s in range(128) if not s & 0x88]
    holes = set(range(128))-set(squares)
    # Preserve 8-byte entry strides and existing pointer postincrements.
    offsets = [d for d in range(-128,128,8) if {s+d//8 for s in squares} <= holes]
    assert offsets == [64]

    # One signed ADD.W with a fixed displacement must recover *both*
    # the address of the selected slot and the later dispatch condition.
    # Exhaust the entire array extent, including slot 15 and slot 7.
    bases = [0,16,34,42]  # W/B nonpawns, W/B pawns relative to b+256
    solutions = []
    for bias in range(-128,128):
        delta = [b-bias for b in bases]
        if all((delta[k]+i >= 0) == (k>=2) and bias+delta[k]+i == b+i
               for k,b in enumerate(bases) for i in range(16 if k<2 else 8)):
            solutions.append((bias,delta))
    assert [b for b,_ in solutions] == [32,33,34]
    return dict(events=events, odd=valid, immutable_helpers=roles, rejected=failed,
                offsets=offsets, lists=solutions)


def keys():
    """Compute the side key from the documented generator, not linked immediates."""
    u = 0xffffffff
    x = 0x5eed1987
    for _ in range(2*16*64+1):
        x ^= (x << 13) & u
        x ^= x >> 17
        x ^= (x << 5) & u
    z = (16*64+1)*0x9e3779b9 & u
    z = (z ^ (z >> 16))*0x85ebca6b & u
    z = (z ^ (z >> 13))*0xc2b2ae35 & u
    return x, (z ^ (z >> 16)) & 65535


def between(text, first, last, new):
    i = text.index(first)
    j = text.index(last,i+len(first))
    return text[:i]+new+text[j:]


def init(board, body):
    # Only the target reads these new fields. The host oracle must keep
    # the original keys, table construction, and transaction code.
    return edit(board, "    eval_init_tables();", "#ifdef __m68k__\n"+body+
                "#endif\n    eval_init_tables();")


def deterministic(slot, board, asm):
    solution = solve()
    gap, = solution["offsets"]
    bias, offsets = solution["lists"][0]
    local, fold, lists = slot=="G0", slot in ("G1","G3"), slot in ("G2","G3")
    assert local or fold or lists
    body = ""
    if lists:
        body += """    typedef char layout[(sizeof(PcSqEntry)==8 && offsetof(PcSqEntry,pad)==6 &&
        offsetof(Board,nplist)==256 && offsetof(Board,pwlist)==290) ? 1 : -1];
"""
    if fold or lists:
        body += """    for (pc=0; pc<16; ++pc) {
        for (s=0; s<64; ++s) {
            PcSqEntry *e = &PCSQ_TBL[pc][SQ88_TBL[s]];
"""
        if fold:
            body += f"""            e[{gap//8}].zob = e->zob ^ ZOB_SIDE;
            e[{gap//8}].zob_hi = e->zob_hi ^ ZOB_SIDE_HI;
"""
        if lists:
            w,b,p,q = offsets
            body += f"""            e->pad = (uint16_t)(PC_TYPE(pc)==PT_PAWN ?
                       (PC_COLOR(pc) ? {q} : {p}) : (PC_COLOR(pc) ? {b} : {w}));
"""
        board = init(board,body+"        }\n    }\n")
    prefix, make = asm.split("\n.mm_nocap:\n")
    if fold:
        anchor = "\tlea\t(%a1, %d0.w), %a0\n\tclr.b"
        make = edit(make,anchor,anchor.replace("(%a1",f"{gap}(%a1"))
    if fold or local:
        low,high = keys()
        replacement = (f"\teori.l\t#0x{low:08x}, %d6\n\teori.w\t#0x{high:04x}, %d7\n" if local else "")
        make = between(make,"\t| Flip side & XOR ZOB_SIDE","\tmove.l\t%d6, 440(%a5)",replacement)
    if lists or local:
        # There is no halfmove reader before these two labels. A promotion
        # MUST clear the clock before its first helper, even without a capture.
        make = between(make,"\tmove.w\t%d5, %d1","\t| Place piece at destination","")
        make = edit(make,".mm_promo:\n",".mm_promo:\n\tclr.b\t439(%a5)\n")
        if lists:
            make = edit(make,"\tmove.w\t(%a0), %d0\n\teor.w\t%d0, %d7\n\n\tmoveq",
                              "\tmove.w\t(%a0)+, %d0\n\teor.w\t%d0, %d7\n\n\tmoveq")
            test = "\tadd.w\t(%a0), %d0\n\tbpl.s\t.mm_pawn_to\n"
            store = f"\tmove.b\t%d3, {bias}(%a2, %d0.w)\n"
            np_store = pawn_store = store
        else:
            test = "\tmove.w\t%d5, %d1\n\tand.w\t#7, %d1\n\tcmp.b\t#1, %d1\n\tbeq.s\t.mm_pawn_to\n"
            color = "\tmove.w\t%d5, %d1\n\tand.w\t#8, %d1\n"
            np_store = color+"\tadd.w\t%d1, %d1\n\tadd.w\t%d0, %d1\n\tmove.b\t%d3, 0(%a2, %d1.w)\n"
            pawn_store = color+"\tadd.w\t%d0, %d1\n\tmove.b\t%d3, 34(%a2, %d1.w)\n"
        make = between(make,"\tcmp.b\t#1, %d1","\tbtst\t#11, %d4",test+np_store)
        make = between(make,".mm_pawn_to:\n","\tbtst\t#3, %d4",
                       ".mm_pawn_to:\n\tclr.b\t439(%a5)\n"+pawn_store)
    return board,prefix+"\n.mm_nocap:\n"+make
