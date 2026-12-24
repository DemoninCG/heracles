"""Join scale assignment, packed update, LUT orientation and indexed readout."""
import gzip
from itertools import product
from pathlib import Path
import struct
import tempfile

from ranges import HERE, LAB, OUT, PARENT, PLAYER, WIDE, base, census, decoded, digest, extract, lab, load, save
from arena import edit

P1 = LAB/"review/measurement/architecture/wide_pairs/evidence"
MODES = ("flat", "late", "mixed")


def hits(player, width):
    """Recover index reads per lane at the frozen P1 matching, both views."""
    path = P1/(player+"-fit.json")
    pred = P1/(player+"-predict.json")
    assert digest(pred) == lab.rematched(player)["prediction"] and digest(path) == load(pred)["fit"]
    fit = load(path)
    path = P1/(player+"-counts.gz")
    assert digest(path) == fit["counts"]
    raw = gzip.decompress(path.read_bytes())
    assert len(raw) == 64*width*width
    row = fit["arms"]["match"]
    n = 2*fit["design"]["evaluations"]
    result = []
    bins = [0]*16
    for a, b in zip(row["order"][::2], row["order"][1::2], strict=True):
        i, j = sorted((a, b))
        cells = struct.unpack_from("<16I", raw, 64*(i*width+j))
        assert sum(cells) == n
        lo = hi = 0
        for slot, count in enumerate(cells):
            l, h = divmod(slot, 4)
            if a > b:
                l, h = h, l
            bins[4*l+h] += count
            # A zero high lane with a negative low lane is skipped:
            # SWAR borrows one unit from the upper word.
            lo += count*(l in (1, 2))
            hi += count*(h == 2 or (h == 1 and l != 0))
        result.extend([lo, hi])
    assert bins == row["bins"]
    return n, result


def assign(lanes, index, n, mode):
    """The product is separable. Check against complete enumeration per tile."""
    assert mode in MODES and len(lanes) == len(index) and len(lanes) % 4 == 0
    stride = 4 if mode == "flat" else 8
    domain = (4, 8) if mode == "mixed" else (4,)
    scales, work = [], 0
    feasible = 1
    for start in range(0, len(lanes), 4):
        ids = range(start, start+4)
        chosen = [max(s for s in domain if s <= lanes[i]["capacity"]) for i in ids]
        opts = []
        for trial in product(domain, repeat=4):
            if any(max(-lanes[i]["low"], lanes[i]["high"])*s > 32767
                   for i, s in zip(ids, trial, strict=True)):
                continue
            clocks = 4*sum(index[i] for i, s in zip(ids, trial, strict=True) if s < stride)
            opts.append((clocks, sum(s < stride for s in trial), trial))
        best, _, vector = min(opts)
        assert chosen == list(vector)
        work += best
        feasible *= len(opts)
        scales.extend(chosen)
    removed = n*8*(len(scales)//2-2*len(scales)//stride)
    return dict(mode=mode, stride=stride, scales=scales, feasible=feasible, extra_adds=work//4,
                steps_saved=removed//8, net=removed-work, saving_per_read=round(2*(removed-work)/n, 5))


def design(player):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src, _ = extract(player, PARENT, Path(tmp)/"input")
        rows, data = decoded(src, player)
    ranges = census(rows, data["B0"])
    n, index = hits(player, len(data["B0"]))
    choices = {m: assign(ranges[0]["lanes"], index, n, m) for m in MODES}
    return dict(parent=base(player)[0]["jit"]["disk"], header=base(player)[0]["sources"][
        "heracles/engine/nnue_data_v33.h"], ranges=ranges, views=n, index=index, choices=choices)


def tile_data(src, plan):
    """Change Mac data, leaving the host scalar representation as the oracle."""
    path = src/"engine/nnue.c"
    w = len(plan["scales"])
    bits = ",".join(str(int(x == 8)) for x in plan["scales"])
    edit(path, '#include "rice.h"', f"""#ifdef __m68k__
_Static_assert(NNUE_H == {w} && NNUE_QA128 && !NNUE_BIPOLAR, "tile layout");
static const uint8_t p4_eight[NNUE_H] = {{{bits}}};
#endif
#include "rice.h"
""".rstrip())
    edit(path, "static int16_t        g_nnue_lut[NNUE_N_BUCKETS][NNUE_H][128][2];",
         """#ifdef __m68k__
static int16_t g_nnue_lut[NNUE_N_BUCKETS][NNUE_H/2][128][4];
#else
static int16_t        g_nnue_lut[NNUE_N_BUCKETS][NNUE_H][128][2];
#endif""")
    edit(path, "            int pk = n >> 1;\n            int ph = n & 1;",
         """#ifdef __m68k__
            int pk = n >> 2, ph = n & 3;
#else
            int pk = n >> 1;
            int ph = n & 1;
#endif""")
    if plan["mode"] == "mixed":
        key = "        int16_t hi = (int16_t)(NNUE_B0[j * 2 + 1] * 4);"
        edit(path, key, key+"""
#ifdef __m68k__
        if (p4_eight[j*2]) lo += lo;
        if (p4_eight[j*2+1]) hi += hi;
#endif""")
        key = "                int32_t w = 4 * (int32_t)NNUE_CODEBOOK[ix];"
        edit(src/"engine/rice.h", key, key+"""
#ifdef __m68k__
                if (p4_eight[j]) w += w;
#endif""")


def pair(template, plan, j, fused):
    """Use the original D32 CFG; specialize both CMPs, borrow and address uses."""
    r = j % 4 if fused else 0
    name = (".Ljoined" if fused else ".Lj")+str(j)+"_"
    cut = 4 if fused else 3
    src = f"%d{r}"
    stride = plan["stride"]
    rows = plan["scales"][2*j:2*j+2]
    disp = (4*j) % stride
    body = []
    for line in template.splitlines():
        if line.startswith(".Lj0_"):
            label = line[5:-1]
            body.append(line.replace(".Lj0_", name))
            continue
        if line.startswith("\tmove.l"):
            if not fused:
                body.append(line)
            continue
        if line.startswith("\tcmp.w"):
            assert label in ("lower", "only", "check2", "both")
            lane = int(label in ("only", "both"))
            line = f"\tcmp.w %d{cut+int(rows[lane] == 8)},{src}"
        elif line.startswith("\tadda.w"):
            if label == "end":
                if stride == 4:
                    body.append(f"\tadda.w %d{cut+1},%a1")
                elif j % 2:
                    body.append("\tlea 1024(%a1),%a1")
                continue
            assert label in ("hi", "hiBorrow", "one", "two", "oneSat", "hiSat", "twoSat")
            lane = int(label.startswith("hi"))
            d = disp+2*lane
            if label.endswith("Sat"):
                line = f"\tadda.w {d+127*stride}(%a1),%a3"
            else:
                scale = rows[lane]
                assert stride in (scale, scale*2)
                if scale != stride:
                    body.append(f"\tadd.w {src},{src}")
                d += (stride//scale)*(label == "hiBorrow")
                assert 0 <= d < 128
                line = f"\tadda.w {d}(%a1,{src}.w),%a3"
        else:
            line = line.replace(".Lj0_", name).replace("%d0", src)
        body.append(line)
    return "\n".join(body)+"\n"


def assembly(src, plan):
    path = src/"mac/m68k_hot.S"
    text = path.read_text()
    template = text[text.index(".Lj0_in:"):text.index(".Lj1_in:")]
    assert template.endswith("\tadda.w %d4,%a1\n")
    n = len(plan["scales"])//2
    fused = "n1_sync:" in text
    assert fused == (n == 56) and n in (32, 56)
    ordinary = "".join(pair(template, plan, j, False) for j in range(n))
    start = text.index(".Lview:\n")+len(".Lview:\n")
    end = text.index("\texg %a0,%a2", start)
    if n == 32 and plan["mode"] == "flat":
        assert text[start:end] == ordinary
    text = text[:start]+ordinary+text[end:]
    if fused:
        # Keep MOVEM-4 and the original store-to-branch flags across both views.
        body = []
        for j in range(n):
            r = j % 4
            if r == 0:
                body.append("\tmovem.l (%a0)+,%d0-%d3\n")
            body.append(f"\tsub.l (%a2)+,%d{r}\n\tadd.l (%a6)+,%d{r}\n\tmove.l %d{r},(%a4)+\n")
            body.append(pair(template, plan, j, True))
        start = text.index("\tmoveq #(NNUE_H2/8-1),%d6\n.Lj_batch:")
        end = text.index("\trts\n\t.size n1_sync", start)
        if plan["mode"] == "flat":
            assert "".join(body[:18]) == text[text.index(".Lj_batch:\n")+11:text.index("\tdbra %d6,.Lj_batch")]
        text = text[:start]+"".join(body)+text[end:]
    path.write_text(text)
    if plan["stride"] == 8:
        edit(path, "\tmove.w\t#512, %d4\n\n\tmoveq #1,%d2", "\tmove.w\t#1016, %d4\n\n\tmoveq #1,%d2")
        if fused:
            edit(path, "\tmove.w #512,%d5", "\tmove.w #1016,%d5")
        edit(path, "\t| Zero-cycle QA=128 interleaved pair RAM-LUT: [pair][q 0..127][lo=0, hi=2] (512 B/pair).\n"
             "\t| Pre-quadrupled SWAR-32 accumulators (4*w) -> even 4-byte offsets 0,4,...,508!",
             "\t| P4: four 16-bit lanes per 8-byte slot. Scale by four or eight at boot.\n"
             "\t| Double only unresolved indices; high-lane borrow correction follows scaling.")


def install(src, design, mode):
    assert digest(src/"engine/nnue_data_v33.h") == design["header"]
    plan = design["choices"][mode]
    assert plan == assign(design["ranges"][0]["lanes"], design["index"], design["views"], mode)
    if mode != "flat":
        tile_data(src, plan)
    assembly(src, plan)


if __name__ == "__main__":
    lab.disks.inputs()
    OUT.mkdir(exist_ok=True)
    for player in (PLAYER, WIDE):
        data = design(player)
        for mode, plan in data["choices"].items():
            print(player, mode, {k: v for k, v in plan.items() if k != "scales"})
            with tempfile.TemporaryDirectory(dir=OUT) as tmp:
                src, _ = extract(player, PARENT, Path(tmp)/"input")
                install(src, data, mode)
        path = OUT/(player+"-design.json")
        if not path.exists():
            save(path, data)
        assert load(path) == data
