"""Retarget I1's fixed-width Mac readout and move-difference bank."""
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent


def replace(text, start, end, new):
    i = text.index(start)
    j = text.index(end, i)
    return text[:i]+new+text[j:]


def compact(src, width=None):
    """Spend fewer disk blocks on UI, FEN, setup and book code on the Plus."""
    if width is not None and width >= 96:
        # The size build called rice_get for every unary bit and missed
        # the stock driver's 2,400-tick startup deadline. Inline just that
        # reader; preserve the host code and the disk format.
        reader = src/"engine/rice.h"
        s = reader.read_text()
        assert s.count("static unsigned rice_get") == 1
        reader.write_text(s.replace("static unsigned rice_get",
                                   "#ifdef __m68k__\nstatic inline __attribute__((always_inline))\n"
                                   "#else\nstatic\n#endif\nunsigned rice_get"))
    ui = src/"mac/main_mac.c"
    ui.write_text('#pragma GCC optimize ("Os")\n'+ui.read_text())
    for unit, start, end in (
        ("board.c", "void board_init_tables", "/* Compile-time verification"),
        ("nnue.c", '#include "rice.h"', "#ifdef HERACLES_SWITCHBOARD"),
        ("nnue.c", "#define EDGE_WIDTH", None),
        ("eval.c", "static void kpk_lzss_decompress", "#ifdef HERACLES_SWITCHBOARD"),
        ("book.c", '#include "book.h"', None),
    ):
        path = src/"engine"/unit
        s = path.read_text()
        i = s.index(start)
        j = s.index(end, i) if end else len(s)
        # The D28 bank lives inside an existing __m68k__ conditional.
        if start == "#define EDGE_WIDTH":
            i = s.rindex("#ifdef __m68k__", 0, i)
        path.write_text(s[:i]+'#ifdef __m68k__\n#pragma GCC push_options\n#pragma GCC optimize ("Os")\n'
                        '#endif\n'+s[i:j]+'\n#ifdef __m68k__\n#pragma GCC pop_options\n#endif\n'+s[j:])


def decoder(engine):
    """Replace the QA128 single-network reader, retaining the original RAM layout."""
    shutil.copy(HERE/"rice.h", engine)
    path = engine/"nnue.c"
    s = path.read_text()
    s = replace(s, "typedef struct {\n    uint16_t first_code", "void nnue_init", '#include "rice.h"\n\n')
    s = s.replace("    NnueHuffDec hd;\n    int pc12, s64, j,", "    int j,")
    s = s.replace("    nnue_huff_init(&hd);\n", "")
    s = replace(s, "#if NNUE_PASSERS || NNUE_QEXPERTS\n    {", "    for (j = 0; j < NNUE_H2; j++) {\n#if NNUE_QA128\n        int16_t lo = (int16_t)(NNUE_B0",
                "    rice_unpack();\n")
    s = s.replace("NNUE_B0[j * 2] << 2", "NNUE_B0[j * 2] * 4")
    s = s.replace("NNUE_B0[j * 2 + 1] << 2", "NNUE_B0[j * 2 + 1] * 4")
    path.write_text(s)


def bank(engine, width):
    # Keep the packed D37 directory: unused legal moves have their own zero
    # slot, so both perspectives fall back to the original row arithmetic.
    # Each radius applies symmetrically to both colours and both directions.
    radii = {64: (2, 2, 2, 2, 1, 1), 80: (2, 2, 1, 0, 0, 1),
             96: (2, 2, 0, 0, 0, 0), 104: (2, 0, 0, 0, 0, 0)}[width]
    vectors = 0
    for f in range(64):
        for t in range(f+1, 64):
            x, y = abs(f % 8-t % 8), t//8-f//8
            d = max(x, y)
            legal = (8 <= f < 48 and y == 1 and x <= 1 or 8 <= f < 16 and y == 2 and not x,
                     x*y == 2, x == y, x*y == 0, x == y or x*y == 0, d == 1)
            vectors += 2*sum(ok and d <= radius for ok, radius in zip(legal, radii))
    path = engine/"nnue.c"
    s = path.read_text().replace("#define EDGE_WORDS 108380",
                                 f"#define EDGE_WORDS (EDGE_DIRECTORY + {vectors}u * NNUE_H2)")
    s = replace(s, "typedef char edge_layout", "const int32_t *edge_direct", """\
typedef char edge_layout[(sizeof(void *)==4 &&
    offsetof(NnueAcc,mv_from)==4*NNUE_H+5 && offsetof(NnueAcc,mv_to_pc)==4*NNUE_H+6 &&
    offsetof(NnueAcc,mv_to)==4*NNUE_H+7 && offsetof(NnueAcc,cap_sq)==4*NNUE_H+9) ? 1 : -1];
""")
    s = s.replace("    if (PC_TYPE(pc)!=PT_PAWN)", """\
    static const int8_t reach[] = {0, """+", ".join(map(str, radii))+"""};
    int r = reach[PC_TYPE(pc)];
    int x = (from & 7) - (to & 7), y = (from >> 4) - (to >> 4);
    if (x < -r || x > r || y < -r || y > r) return 0;
    if (PC_TYPE(pc)!=PT_PAWN)""")
    path.write_text(s)
    return dict(reach=radii, vectors=vectors, bytes=4*(14684+vectors*(width//2)))


def direct(src, width):
    """Drop the optional edge cache and use exact direct rows for every move."""
    path = src/"engine/nnue.c"
    s = replace(path.read_text(), "#define EDGE_WIDTH", "const int32_t *edge_direct", "")
    s = replace(s, "extern uint32_t *edge_memory", "void init_edges(void)", "")
    if width == 128:
        # Every legal 0x88 square is below 128. The first byte doubling
        # shifts the square only, leaving the piece in the high byte.
        s = s.replace("edge_direct[4096]", "edge_direct[2048]").replace("256*pc+", "128*pc+")
    path.write_text(replace(s, "/* D37. White offsets", "\n#endif", "}\n"))
    path = src/"mac/m68k_hot.S"
    s = replace(path.read_text(), "\tmove.l edge_bank,%d0", ".edge_direct:\n", "")
    if width == 128:
        index = "\tadd.w %d0,%d0\n\tadd.w %d0,%d0\n\tmove.l (%a5,%d0.w)"
        assert s.count(index) == 10
        s = s.replace(index, index.replace("add.w", "add.b", 1))
    path.write_text(s)
    path = src/"mac/main_mac.c"
    # No edge allocation follows the TT. Keep 128 KiB for the UI.
    s = path.read_text().replace("2097152u + 262144u + 0xff00u", "2097152u + 131072u + 0xff00u")
    if width >= 120:
        s = s.replace("sizes[i] + 196608u", "sizes[i] + 131072u")
    path.write_text(replace(s, "/* Free heap kept for the interface", "int main(void)", ""))


def cold_routines(src, mixed):
    targets = {
        "eval.c": ("probe_kpk", "eval_pawnless_endgame", "apply_endgame_scaling"),
        "search.c": ("search_go", "search_clear_state", "search_alloc_time"),
        "nnue.c": ("nnue_sync_slow", "nnue_refresh_white", "nnue_refresh_black"),
        "movegen.c": ("movegen_all", "perft"),
        "board.c": ("is_pseudo_legal",),
    }
    if mixed:
        targets["search.c"] += ("ab_entry",)
        targets["continuation.h"] = ("learn_quiets", "order_quiets")
    for unit, names in targets.items():
        path = src/"engine"/unit
        s = path.read_text()
        for name in names:
            pattern = rf"^(?=[a-zA-Z_][^;\n]*\b{name}\([^;()]*\)\n\{{)"
            s, n = re.subn(pattern, '#ifdef __m68k__\n__attribute__((optimize("Os")))\n#endif\n',
                           s, flags=re.M)
            assert n == 1, name
        path.write_text(s)


def share_updates(src):
    """Make room for a large H128 export by sharing identical SWAR blocks."""
    path = src/"mac/m68k_hot.S"
    s = path.read_text()
    for kind in ("quiet", "cap"):
        # The one-view ABI and both direct views use the same registers
        # for src, sub, add, dst and capture. Only the dst offset changes.
        start = s.index("\t| Chunk 0:", s.index(f"nnue_upd_{kind}_m68k:\n"))
        end = s.index("\tmovem.l\t(%sp)+", start)
        body = s[start:end]
        call = f"\tbsr.w .Lrows_{kind}\n"
        s = s[:start]+call+s[end:]
        rows = "".join("\t"+line.strip().replace("\t", " ").replace(", ", ",")+"\n"
                       for line in body.splitlines() if line.startswith("\t") and "|" not in line)
        rows = rows.replace(",(%a3)", ",0(%a3)")
        assert rows.count("(%a0)+") == 8
        for offset in (0, 256):
            block = re.sub(r",(\d+)\(%a3\)", lambda m: f",{int(m[1])+offset}(%a3)", rows)
            assert s.count(block) == 1
            # The second view's destination is no longer needed for
            # metadata reads, and a3 is restored in the epilogue.
            s = s.replace(block, ("\tlea 256(%a3),%a3\n" if offset else "")+call)
        tail = s.index(f"\t.size\tnnue_upd_{kind}_m68k,", start)
        assert s[start:tail].endswith("\trts\n")
        s = s[:tail]+f".Lrows_{kind}:\n"+body+"\trts\n"+s[tail:]
    path.write_text(s)


def mac(src, width, unroll=False, *, shared=False):
    """Apply the same layout to trained players, sizing fixtures and restores."""
    edge = bank(src/"engine", width) if width < 112 else dict(vectors=0, bytes=0)
    assembly(src, width, unroll)
    if width > 64:
        compact(src, width)
    if width >= 112:
        direct(src, width)
    if shared:
        assert width == 128
        share_updates(src)
    if width > 96:
        cold_routines(src, width == 120)
    return edge


def mac_flags(flags, width):
    return [*flags, "-Os"] if width == 128 else flags


def half_chunk(body):
    """Four SWAR longs rather than eight for a final eight lanes."""
    return re.sub(r"^\t(?:add|sub)\.l[^;\n]*%d[4-7]\n", "", body,
                  flags=re.M).replace("%d0-%d7", "%d0-%d3")


def apply_both(s, width):
    """Expand all forward, reverse, capture and direct paths, not just quiet hits."""
    chunks = width//16
    groups = re.compile(r"(?:\tmovem\.l \(%a0\)\+,%d0-%d7\n"
                        r"(?:\t(?:add|sub)\.l \(%a\d\)\+,%d\d\n)+"
                        r"\tmovem\.l %d0-%d7,\d+\(%a3\)\n){3}")

    def wider(m):
        text = m[0]
        first = text[:text.index("(%a3)\n")+6]
        offset = int(re.search(r",(\d+)\(%a3\)", first)[1])
        assert offset in (0, 96)

        def at(start):
            return first.replace(f",{offset}(%a3)", f",{start}(%a3)")

        assert text == "".join(at(offset+i*32) for i in range(3))
        base = 2*width if offset else 0
        body = "".join(at(base+i*32) for i in range(chunks))
        if width % 16:
            body += half_chunk(at(base+chunks*32))
        return body

    result, count = groups.subn(wider, s)
    assert count == 12, count
    return result


def assembly(src, width, unroll):
    assert width in (64, 80, 96, 104, 112, 120, 128)
    path = src/"mac/m68k_hot.S"
    s = path.read_text()
    # Derive byte displacements from the single H64 block. The sixteen
    # trailing bytes of a lazy accumulator never change with width.
    block = s[s.index("#define ACC_B0        128"):s.index("#else\n#error \"m68k_hot.S")]
    block = re.sub(r"^#define (ACC_\w+|NE_LOOPS)\s+(\d+)$", lambda m:
                   f"#define {m[1]} {width//8-1 if m[1]=='NE_LOOPS' else int(m[2])+(width-64)*(2 if int(m[2])<256 else 4)}",
                   block, flags=re.M)
    s = replace(s, "#if NNUE_H == 32", "| Hand-written Motorola", f"""\
#if NNUE_H != {width}
#error "Wrong W2 kernel width"
#endif
{block}
""")
    # Extend the cold single-view updates and full refresh past H64.
    if width % 16:
        i = s.index("\t.macro\tNR_CHUNK dst_off")
        j = s.index("\t.endm\n", i)+len("\t.endm\n")
        s = s[:j]+half_chunk(s[i:j]).replace("NR_CHUNK", "NR_HALF")+s[j:]

    def extend(m):
        body = m[1]
        assert "96(%a3)" in body or "NR_CHUNK\t96" in body
        more = "".join(body.replace("96", str(32*i)) for i in range(3, width//16))
        if width % 16:
            tail = half_chunk(body).replace("NR_CHUNK", "NR_HALF")
            more += tail.replace("96", str(32*(width//16)))
        return more

    s, n = re.subn(r"#if NNUE_H >= 64\n(.*?)#endif", extend, s, flags=re.S)
    assert n == 3
    start = s.index("nnue_apply_both_m68k:\n")
    end = s.index("\t.size\tnnue_apply_both_m68k", start)
    s = s[:start]+apply_both(s[start:end], width)+s[end:]

    # One already-tested D32 pair body, no assumptions about the H48 lane
    # order. Loop over four pairs per trip, or unroll one full perspective.
    cell = s[s.index(".Lj0_in:"):s.index(".Lj1_in:")]
    assert cell.endswith("\tadda.w %d4,%a1\n")
    count = width//2 if unroll else 4
    code = "\tmoveq #1,%d2\n.Lview:\n"
    if not unroll:
        code += f"\tmoveq #{width//8-1},%d1\n.Lpairs:\n"
        assert "%d1" not in cell
    code += "".join(cell.replace(".Lj0_", f".Lj{j}_") for j in range(count))
    if not unroll:
        code += "\tdbra %d1,.Lpairs\n"
    code += "\texg %a0,%a2\n\tdbra %d2,.Lview\n"
    s = replace(s, "\t| D32-J:", "\tmove.l\t%a3, %d0", code)
    path.write_text(s)
