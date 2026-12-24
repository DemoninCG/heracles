"""Trained H112 weights -> nnue_data_v33.h, by the released recipe.
  export36.py MODEL HEADER [--t12]     without --t12 the output biases are those before the tempo calibration
  tempo(engine_dir) measures the mean side-to-move bonus per phase bucket on the calibration boards."""
import json, re, struct, subprocess as sp, sys, tempfile
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; LAB = Path("/home/corban/heracles/heracles"); WORK = LAB / "build/fast35/work/heracles/engine"
sys.path.insert(0, str(LAB / "review/measurement/w2")); sys.path.insert(0, str(LAB / "review/measurement/v35/speed"))
import rice, build
CB = np.array(list(range(-220, -99, 4)) + list(range(-96, 97)) + list(range(100, 221, 4)) + [254])
ROWS = np.array([i for i in range(768) if i // 64 % 6 or 8 <= i % 64 < 56])

def read(path):
    r = Path(path).read_bytes(); mine = struct.unpack_from("<i", r)[0] == 0x36335648; off = 16 if mine else 20
    H = struct.unpack_from("<4i", r)[1] if mine else 112; f = np.frombuffer(r, "<f4", offset=off); o = 0; out = []
    for n in (768 * H, H, 16 * H, 8): out.append(f[o:o + n].astype(np.float64)); o += n
    return out[0].reshape(768, H), out[1], out[2].reshape(8, 2, H), out[3]

def curves_plain(path): return curves(path, 1.0)

def curves(path, gain=.9):
    """Extra table terms u q and h max(0, q - 1/2)^2 as integers: entry(q) = round((W q^2 + 128 U q + Hh max(0, q - 64)^2) / 2^14), q = 0..127"""
    r = Path(path).read_bytes(); bs = max(1, struct.unpack_from("<4i", r)[3] >> 8) if struct.unpack_from("<i", r)[0] == 0x36335648 else 1; H = 112; k = 400 * 1.57 * 16; out = []
    if bs == 1: return None
    assert struct.unpack_from("<4i", r)[2] == 0; f = np.frombuffer(r, "<f4", offset=16); o = 768 * H + H + 16 * H + 8
    for n in range(bs - 1): out.append(np.rint(f[o:o + 16 * H].astype(np.float64).reshape(8, 2, H) * k)); o += 16 * H
    if bs == 2: out.append(np.zeros((8, 2, H)))
    for x in out: x[3:] = np.rint(gain * x[3:]); assert np.abs(x).max() <= 32767, np.abs(x).max()
    return [x.astype(int) for x in out]

def entries(w1, cv):
    """All 8 x 2 x 112 x 128 table entries, by the engine's rounding"""
    q = np.arange(128, dtype=np.int64); x = np.maximum(0, q - 64); n = np.asarray(w1, dtype=np.int64)[..., None] * q * q
    if cv: n = n + cv[0][..., None].astype(np.int64) * (q << 7) + cv[1][..., None].astype(np.int64) * x * x
    assert np.abs(n).max() < 2 ** 31 - 8192; return np.where(n >= 0, (n + 8192) >> 14, -((-n + 8192) >> 14))

def quant(path):
    w0, b0, w1, b1 = read(path); t = w0[ROWS] * 128; lo = np.clip(np.searchsorted(CB, t), 0, 255); dn = np.maximum(lo - 1, 0)
    idx = np.where(np.abs(t - CB[dn]) < np.abs(t - CB[lo]), dn, lo)
    k = 400 * 1.57 * 16; W = np.clip(np.rint(w1 * k), -30000, 30000); B = np.rint(b1 * k); W[3:] = np.rint(.9 * W[3:]); B[3:] = np.rint(.9 * B[3:]) - 128
    return idx.astype(int), np.rint(b0 * 128).astype(int), W.astype(int), B.astype(int)

def arr(name, ty, v, per=12):
    v = [int(x) for x in np.ravel(v)]; return f"static const {ty} {name}[{len(v)}] = {{\n" + "\n".join("    " + ", ".join(map(str, v[i:i + per])) + "," for i in range(0, len(v), per)) + "\n};\n"

def header(idx, b0, w1, b1, path, cv=None):
    T = entries(np.reshape(w1, (8, 2, -1)), cv); assert -32768 <= T.min() and T.max() <= 32767, (T.min(), T.max())
    comp = rice.encode(idx, tune=True)
    Path(path).write_text("#ifndef HERACLES_NNUE_DATA_H\n#define HERACLES_NNUE_DATA_H\n\n#include <stdint.h>\n#include \"nnue_config.h\"\n\n" + "\n".join((
        arr("NNUE_L0_COMP", "uint8_t", list(comp), 16), arr("NNUE_CODEBOOK", "int16_t", CB), arr("NNUE_B0", "int16_t", b0), arr("NNUE_W1", "int16_t", w1), arr("NNUE_B1", "int16_t", b1))) + ("\n#define NNUE_CURVES 1\n" + arr("NNUE_U1", "int16_t", cv[0]) + arr("NNUE_H1", "int16_t", cv[1]) if cv else "") + "\n#endif\n")
    return len(comp)

def parse(path):
    t = Path(path).read_text(); return {m[1]: np.array([int(x, 0) for x in re.findall(r"-?(?:0x[0-9A-Fa-f]+|\d+)", m[2])]) for m in re.finditer(r"static const \w+ (NNUE_\w+)\[\d+\] = \{(.*?)\};", t, re.S)}

def helper(engine, code, name, flags=()):
    d = Path(tempfile.mkdtemp(dir="/tmp/claude-1000/s/700687860480/scratchpad")); (d / "h.c").write_text(code)
    sp.run(["gcc", "-O2", "-std=gnu99", "-w", *build.FLAGS, *flags, "-I", str(engine), str(d / "h.c"), "-o", str(d / name), "-lm"], check=True); return d / name

def tempo(engine, flags=()):
    boards = HERE / "tempo_boards.txt"
    if not boards.exists(): make_boards(boards)
    exe = helper(engine, '#include <stdio.h>\n#include <string.h>\n#include "engine_unity.c"\nint main(void){char l[256];Board b;board_init_tables();while(fgets(l,256,stdin)){l[strcspn(l,"\\n")]=0;board_set_fen(&b,l);b.acc=NULL;int k=NNUE_PHASE_BKT[b.phase>24?24:b.phase];b.side=WHITE;int w=nnue_eval_board(&b);b.side=BLACK;int c=nnue_eval_board(&b);printf("%d %d %d\\n",k,w,c);}}', "t", flags)
    r = np.loadtxt(sp.check_output([str(exe)], input=boards.read_bytes()).decode().splitlines(), dtype=int)
    return [float(np.mean((r[r[:, 0] == b, 1] + r[r[:, 0] == b, 2]) / 2)) for b in range(8)]

def make_boards(dest):
    import gzip, chess
    W = {chess.PAWN: 0, chess.KNIGHT: 1, chess.BISHOP: 1, chess.ROOK: 2, chess.QUEEN: 4, chess.KING: 0}; K = [0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]
    n = {b: [] for b in range(8)}; seen = set()
    with gzip.open(LAB / "review/measurement/v34/evidence/R3.jsonl.gz", "rt") as f:
        f.readline()
        for l in f:
            row = json.loads(l)
            for g in row["games"]:
                b = chess.Board(row["fen"])
                for i, t in enumerate(g["turns"][:g["plies"]]):
                    if i >= 4 and i % 3 == 0 and not b.is_check() and b.ep_square is None:
                        k = K[min(24, sum(W[p.piece_type] for p in b.piece_map().values()))]; s = b.board_fen()
                        if len(n[k]) < 3000 and s not in seen: seen.add(s); n[k].append(b.fen())
                    b.push_uci(t[3])
            if all(len(v) >= 3000 for v in n.values()): break
    dest.write_text("".join(x + "\n" for v in n.values() for x in v))

def calibrated(idx, b0, w1, b1, dest, target=None, cv=None, flags=()):
    """Write DEST (an engine source folder with a private header) with the tempo of the released tables, bucket by bucket."""
    target = target or tempo(WORK); header(idx, b0, w1, b1, dest / "nnue_data_v33.h", cv); got = tempo(dest, flags)
    b1 = np.rint(b1 + (np.array(target) - got) * 16).astype(int); header(idx, b0, w1, b1, dest / "nnue_data_v33.h", cv); return b1, got, tempo(dest, flags)

if __name__ == "__main__":
    idx, b0, w1, b1 = quant(sys.argv[1])
    if sys.argv[2] == "--check":
        r = parse(WORK / "nnue_data_v33.h"); d = Path(tempfile.mkdtemp(dir="/tmp/claude-1000/s/700687860480/scratchpad")) / "h.h"; n = header(idx, b0, w1, b1, d); g = parse(d)
        for k in r: print(k, "same" if np.array_equal(r[k], g.get(k)) else f"differs {len(r[k])} {len(g[k])}")
        print("B1 released", r["NNUE_B1"], "\nB1 here    ", b1, "\nimplied tempo", [round(12 - (a - b) / 16, 2) for a, b in zip(r["NNUE_B1"], b1)], "\nmeasured with released tables", [round(x, 2) for x in tempo(WORK)])
