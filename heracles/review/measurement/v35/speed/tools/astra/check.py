"""Independent Mac checks for the H112 and tactical routines on 5900df9 and b7064c7.

Run from the owner repo with the same environment as speed/lab.py:
  /home/corban/chessmaster/.venv/bin/python -B heracles/build/fast35/out/astra-checks/check.py
Optional: pass check names, or set FAST_TREE to a different clone. Only
temporary copies are instrumented. Each test uses its own Mac application.
Run cache.py separately to compare two regular builds after each search.
"""

import argparse
import os
from pathlib import Path
import shutil
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
FAST = HERE.parents[1]
TREE = Path(os.environ.get("FAST_TREE", FAST / "astra")).resolve()
sys.path.insert(0, str(FAST.parents[1] / "review/measurement/v35/speed"))
import build
import lab

CHECKS = ("entry", "read", "bounds", "refresh", "view", "chain", "fold", "replay", "capture", "tactics")


def replace(path, before, after):
    text = path.read_text()
    if text.count(before) != 1:
        raise ValueError(f"Expected exactly one {before!r} in {path}")
    path.write_text(text.replace(before, after))


def append(path, text):
    with path.open("a") as f:
        f.write("\n" + text + "\n")


def upload_curves(w, dest):
    symbols = {v[-1]:int(v[0],16) for line in subprocess.check_output(
        ["nm","-Sn",dest / "mac.elf"],text=True).splitlines() if len(v:=line.split())==4}
    if "test_curves" not in symbols:
        return
    header = (dest/"heracles/engine/nnue_data_v33.h").read_text()
    data = bytearray()
    for k in ("W1", "U1", "H1"):
        body = header.split("NNUE_"+k+"[1792]")[1].split("{")[1].split("}")[0]
        data.extend(struct.pack(">1792h",*map(int,re.findall(r"-?\d+",body))))
    addr = w.mb_addr + symbols["test_curves"] - symbols["g_mailbox"]
    for i in range(0,len(data),512):
        part = data[i:i+512]
        w._poke_bytes(addr+i,part)
        assert w._peek_bytes(addr+i,len(part)) == part


def instrument(src, check):
    eng, mac = src / "engine", src / "mac"
    replace(mac / "main_mac.c", "g_mailbox.out_score = (int32_t)eval_position(&g_board);",
            "extern int32_t n1_test(Board *); g_mailbox.out_score = n1_test(&g_board);")
    # Bring host tactical routines into the same build as the assembly.
    if check == "tactics":
        moves = eng / "movegen.c"
        search = eng / "search.c"
        s = moves.read_text()
        end = s.index("#endif", s.index("int movegen_tactical_q("))
        ref = s[s.index("/* 68000-optimized tactical"):end]
        ref = ref.replace("#ifndef __m68k__", "").replace("#endif", "")
        append(moves, '#pragma GCC optimize ("Os")\n' + ref.replace("movegen_tactical", "ref_tactical"))
        s = search.read_text()
        start = s.index("static inline void first_tactical")
        append(search, '#pragma GCC optimize ("Os")\n' + s[start:s.index("#endif", start)])
        append(search, (HERE / "captest.c").read_text())
    else:
        nn = eng / "nnue.c"
        # Independently address the original piece planes for Mac builds
        # without the old C-only pointer tables. Do not use edge_direct.
        append(nn, """#ifndef W0_PTR
static inline const int32_t *W0_PTR(unsigned pc, unsigned sq) {
    return g_nnue_w0[PC_COLOR(pc) * 6 + PC_TYPE(pc) - 1][SQ64_TBL[sq]];
}
#endif""")
        if check in ("entry", "chain", "view", "replay", "fold"):
            append(nn, (HERE / "scalar.h").read_text())
        if check in ("chain", "fold", "capture", "replay", "edges"):
            append(nn, """/* Use the original phase map, independently of the assembly directory. */
static int32_t reference_sum(const Board *b, const NnueAcc *a) {
    unsigned phase = (uint8_t)b->phase;
    int k = NNUE_PHASE_BKT[phase > 24 ? 24 : phase];
    return nnue_eval_m68k(b->side ? a->b : a->w, b->side ? a->w : a->b,
                          g_nnue_lut_bkt[k], NNUE_B1[k]);
}""")
        if check in ("entry", "edges"):
            if ".ev_score:" in (mac / "m68k_hot.S").read_text():
                replace(mac / "m68k_hot.S", ".ev_score:\n", ".ev_score:\n\tmove.l %d0,test_unshifted\n")
                append(nn, "#define TRACK_SUM 1\nvolatile int32_t test_unshifted;")
        if check == "entry":
            append(eng / "eval.c", (HERE / "entry_cache.c").read_text())
            append(mac / "m68k_hot.S", (HERE / "entry_abi.S").read_text())
        if check == "view" and "n1_step_regs:" in (mac / "m68k_hot.S").read_text():
            append(nn, "extern void nnue_step_m68k(NnueAcc *, int, int);")
            append(mac / "m68k_hot.S", """
    .text
    .align 2
    .globl nnue_step_m68k
nnue_step_m68k:
    movem.l %d3-%d7/%a2-%a6,-(%sp)
    move.l 44(%sp),%a6
    move.l 48(%sp),%d3
    move.l 52(%sp),%d5
    jsr n1_step_regs
    movem.l (%sp)+,%d3-%d7/%a2-%a6
    rts""")
        if check in ("chain", "view", "replay", "fold") and ".ev_one:" in (mac / "m68k_hot.S").read_text():
            # The split readout now finishes synchronization. Exercise its
            # public uncached entry on the same dirty slots as before.
            append(nn, """static const NnueAcc *test_sync_slow(const Board *b) {
    nnue_eval_board(b);
    return b->acc ? b->acc : g_nnue_acc;
}
#define nnue_sync_slow test_sync_slow""")
        if check == "fold" and ".Lchain_fold:" in (mac / "m68k_hot.S").read_text():
            append(nn, "#define TEST_FOLD 1")
        if check == "replay" and "int nnue_sync_parent(" not in nn.read_text():
            append(nn, "#define TEST_SHARED_CHAIN 1")
        if check == "chain" and ".Lchain_promo:" in (mac / "m68k_hot.S").read_text():
            append(nn, "#define TEST_CHAIN_PROMOTION 1")
        if check == "capture" and "lazy_at" in nn.read_text():
            append(nn, "#define TEST_LAZY_CAPTURE 1")
        if check == "capture" and "#20251,%d1" in (mac / "m68k_hot.S").read_text():
            append(nn, "#define TEST_SET_55 1")
        if check == "capture" and "capture_bank->third" in nn.read_text():
            append(nn, "#define TEST_THIRD 1")
        if check == "sparse":
            append(nn, "#define TEST_SPARSE 1")
            append(nn, (HERE / "testread.c").read_text())
        else:
            append(nn, (HERE / f"test{check}.c").read_text())

    # The entry points are register-only; use the ordinary C ABI at the test boundary.
    entry = {
        "chain": ("chain_test", """
    move.l 44(%sp),%a5
    lea 192(%a5),%a5
    move.l 48(%sp),%a1
    jsr n1_chain_regs
    bpl.s 1f
    move.l #0x77777777,%d0
1:"""),
        "replay": ("q_test", """
    move.l 44(%sp),%a5
    lea 192(%a5),%a5
    move.l 48(%sp),%a1
    moveq #0,%d5
    jsr n1_sync_regs"""),
        "tactics": ("test_score", """
    move.l 44(%sp),%a1
    lea 64(%a1),%a1
    move.l 48(%sp),%a0
    move.l 52(%sp),%d0
    move.l 56(%sp),%d4
    jsr n1_score"""),
    }
    if check == "capture":
        name, body = entry["replay"]
        entry[check] = name, body.replace("moveq #0,%d5", "move.w 52(%sp),%d5")
    if check == "fold":
        entry[check] = entry["chain"]
    if check in ("edges", "sparse"):
        entry[check] = entry["replay"]
    entries = [entry[check]] if check in entry else []
    if check == "replay":
        entries.append(entry["chain"])
    for name, body in entries:
        append(mac / "m68k_hot.S", f"""
    .text
    .align 2
    .globl {name}
{name}:
    movem.l %d3-%d7/%a2-%a6,-(%sp)
    {body}
    movem.l (%sp)+,%d3-%d7/%a2-%a6
    rts""")


def run(worker, check):
    def step(index):
        if check == "capture" and index == 0:
            # The first group also repeats the entire Mac weight decode.
            from mac_driver import MB_CMD_EVAL
            worker._run_mb_cmd(MB_CMD_EVAL, 7200)
            result = int.from_bytes(worker._peek_bytes(worker.mb_addr + 0x28, 4), "big", signed=True)
        else:
            result = worker.eval_pos()
        if result <= 0:
            raise AssertionError(f"{check}: case {index}, guest result {result}")
        return result

    if check == "tactics":
        roots = [
            "7k/1P3P2/r7/2PpP3/5n2/3R4/6p1/4K3 w - d6 0 1",
            "7k/1P3P2/r7/5n2/2pPp3/8/6p1/4K3 b - d3 0 1",
            "r1r3rk/1P3P1P/8/8/8/8/4p1p1/1R1R1RK1 w - - 0 1",
            "r1r3rk/1P3P1P/8/8/8/8/4p1p1/1R1R1RK1 b - - 0 1",
        ]
        roots += list(dict.fromkeys(g[3][0].lstrip("!") for g in lab.groups(lab.MAIN + lab.SPECIAL)))
        count = 0
        for fen in roots:
            worker.set_fen(fen)
            count += step(fen)
        return f"{count} positions, {len(roots)} roots, 7 generators/thresholds each"
    if check == "bounds":
        bounds = [step(i) for i in range(112)]
        low = -max(x >> 15 for x in bounds)
        high = max(x & 32767 for x in bounds)
        edges = [step(i + 112) for i in range(12)]
        total = sum(x >> 12 for x in edges)
        hits = sum(x & 4095 for x in edges)
        if not hits:
            raise AssertionError("edge bank unavailable")
        return f"lane bounds [{low}, {high}], {total} source/destination pairs ({hits} hits)"
    if check in ("read", "sparse", "refresh"):
        target = {"read": 4096, "sparse": 8192, "refresh": 1728}[check]
        for n in range(32, target + 1, 32):
            val = step(n)
            if val != n:
                raise AssertionError((check, n, val))
        if check == "read":
            folds = (TREE / "heracles/engine/nnue_lanes.h").read_text().count("\nFOLD()")
            if folds:
                bounds = []
                for group in range(folds):
                    values = [step((group, i)) for i in range(16)]
                    bounds.append((-max(x >> 15 for x in values), max(x & 32767 for x in values)))
                return f"{target} cases, signed subtotal bounds {bounds}"
        return f"{target} cases"
    if check == "view":
        counts = [step(i) for i in range(24)]
        castle, ep, promo, count = counts[-4:]
        if count != 2 * counts[9]:
            raise AssertionError(counts)
        return f"{count} steps incl. {castle} castling, {ep} en passant, {promo} promotions"
    if check == "chain":
        counts = [step(i) for i in range(80)]
        return f"{counts[-1]} cases incl. rejected chains and cancelled destinations"
    if check == "entry":
        counts = [step(i) for i in range(128)]
        return f"{sum(counts)} entry calls incl. ABI, signed phase, cache, endings, null, promotions and chains"
    if check == "edges":
        counts = [step(i) for i in range(72)]
        assert sum(counts) == 5760
        return f"{sum(counts)} mixed positive, negative and absent edges, including split views"
    if check == "fold":
        counts = [step(i) for i in range(80)]
        return f"{sum(n >> 8 for n in counts)} pairs, {sum(n & 255 for n in counts)} deferred parents, undo and siblings"
    if check == "capture":
        counts = [step(i) for i in range(96)]
        if "lazy_at" in (TREE / "heracles/engine/nnue.c").read_text():
            assert sum(c%100 for c in counts) >= 384
        return (f"{sum(c//100 for c in counts)} capture updates, {sum(c%100 for c in counts)} skipped stores, "
                "all ways, replacement, mirror changes, EP, long sliders, fallback and reinitialization")
    counts = [step(i) for i in range(20)]
    return f"{sum(v // 100 for v in counts)} quiet moves, {sum(v % 100 for v in counts)} skipped stores"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    available = (*CHECKS, "edges", "sparse")
    parser.add_argument("checks", nargs="*", help="Choose from: " + ", ".join(available))
    checks = parser.parse_args().checks or CHECKS
    if set(checks) - set(available):
        parser.error("Unknown check")
    if not __debug__:
        parser.error("Run with assertions enabled")
    print("Testing", TREE, flush=True)
    with TemporaryDirectory(dir=HERE) as work:
        # Each :Z Podman mount needs its own System 6 directory.
        system = Path(work) / "sys6" / build.SYS6.name
        system.parent.mkdir()
        shutil.copyfile(build.SYS6, system)
        build.SYS6 = system
        for check in checks:
            dest = Path(work) / check
            src = dest / "heracles"
            shutil.copytree(TREE / "heracles", src, ignore=shutil.ignore_patterns("build"))
            instrument(src, check)
            extra = ["-DNNUE_LUT_T=" + os.environ["TEST_LUT_T"]] if os.environ.get("TEST_LUT_T") else []
            build.mac(src, dest, extra)
            for core in ("jit", "interp"):
                worker = lab.HeraclesMacWorker(str(dest / "mac.dsk"), core=core)
                try:
                    if check in ("read", "sparse"):
                        upload_curves(worker, dest)
                    print(check, core, run(worker, check), "passed", flush=True)
                finally:
                    worker.close()


if __name__ == "__main__":
    main()
