"""Second round of eight networks (net9.py was the first), after run R7: more Stockfish, and the opposite direction for exponent and slope.
  net9.py train LO HI              networks LO..HI-1, one after the other
  net9.py build TREE               engine source + network -> approx/bin/w<i>/uci
  net9.py show FILES...            effects from the four matches w<i> against w<7-i>
"""
import itertools, json, math, subprocess as sp, sys
from pathlib import Path
import numpy as np
import export36 as E
HERE = Path(__file__).resolve().parent; Q = "/home/corban/heracles_review_work/qq"
NAMES = ("mixm", "mixe", "pow", "soft")
MIX = lambda m, e: ["--mix", str(m), str(e)]
def options(x): return MIX((.75, 1)[x[0] > 0], (.5, .75)[x[1] > 0]) + ["--pow", ("2", "1.7")[x[2] > 0]] + (["--soft", "1.25"] if x[3] > 0 else [])
def penalty(fl):
    """price of an active output: 1.5e-6 at the plain loss, in proportion to the start loss under these options"""
    p = sp.Popen([str(HERE / "train40"), "--cache", str(HERE / "data/big20x.bin"), "--init", "c3q_s2.net", "--basis", "3", "--qat", "--epochs", "60", "--seed", "11", *fl, "--save", "/dev/null"], cwd=HERE, stdout=sp.PIPE, text=True)
    for l in p.stdout:
        if l.startswith("start:"): v = float(l.split()[2].rstrip(",")); break
    p.kill(); p.wait(); return 1.5e-6 * v / .003395
X = [(a, b, c, a * b * c) for a, b, c in itertools.product((-1, 1), repeat=3)]       # X[7 - i] == -X[i]
FILES = [f"{Q}/base_E.epd", f"{Q}/targeted_E.epd", f"{Q}/main_E.epd", *(str(HERE / f"data/big_two_part0{k}.txt") for k in range(3))]
flags = lambda i: options(X[i])

def train(i, epochs=60, init="c3q_s2.net", out=None, extra=()):
    out = out or f"v{i}.net"; L = penalty(flags(i)); log = HERE / (out[:-4] + ".log")
    with log.open("w") as f: sp.run([str(HERE / "train40"), "--cache", str(HERE / "data/big20x.bin"), "--init", init, "--basis", "3", "--qat", "--epochs", str(epochs), "--lr", "0.0015", "--lrmin", "0.000005", "--avg", "10", "--seed", "11", "--sparse", f"{L:.3g}", "0.1", *flags(i), *extra, "--save", out], cwd=HERE, stdout=f, check=True)
    print(out, f"penalty {L:.3g}", " ".join(flags(i)), "|", log.read_text().splitlines()[-2], flush=True)

def boards(engine, fl=()):
    """White's view of the evaluation without the side-to-move part, and that part, on the calibration boards"""
    exe = E.helper(engine, '#include <stdio.h>\n#include <string.h>\n#include "engine_unity.c"\nint main(void){char l[256];Board b;board_init_tables();while(fgets(l,256,stdin)){l[strcspn(l,"\\n")]=0;board_set_fen(&b,l);b.acc=NULL;int k=NNUE_PHASE_BKT[b.phase>24?24:b.phase];b.side=WHITE;int w=nnue_eval_board(&b);b.side=BLACK;int c=nnue_eval_board(&b);printf("%d %d %d %d\\n",k,w,c,b.mat);}}', "t", fl)
    r = np.loadtxt(sp.check_output([str(exe)], input=(HERE / "tempo_boards.txt").read_bytes()).decode().splitlines(), dtype=int); return r[:, 0], (r[:, 1] - r[:, 2]) / 2 - r[:, 3], (r[:, 1] + r[:, 2]) / 2

def trim(W, C, top=32700):
    """A table entry and a weight must fit 16 bits. Refit the few curves (W, U, H) that leave the range to their own values cut at the limit."""
    q = np.arange(128.); F = np.stack([q * q, q * 128, np.maximum(0, q - 64) ** 2], 1) / 2 ** 14; T = E.entries(W, C); W, C, done = W.copy(), [x.copy() for x in C], []
    big = np.maximum(np.abs(W), np.maximum(np.abs(C[0]), np.abs(C[1])))
    for h in map(tuple, np.argwhere((np.abs(T) > 32767).any(-1) | (big > 32767))):
        cap = float(top)
        while True:
            y = np.clip(T[h], -cap, cap); s = np.linalg.lstsq(F, y, rcond=None)[0]
            for _ in range(20):                                       # weights are 16-bit too
                v = np.clip(s, -32767, 32767); 
                if (v == s).all(): break
                free = v == s; s = v.copy(); s[free] = np.linalg.lstsq(F[:, free], y - F[:, ~free] @ v[~free], rcond=None)[0]
            W[h], C[0][h], C[1][h] = np.rint(s).astype(int); n = E.entries(W[h], [x[h] for x in C])
            if np.abs(n).max() <= 32767: break
            cap -= 50
        done.append((h, int(np.abs(T[h]).max()), int(np.abs(n - np.clip(T[h], -32767, 32767)).max())))
    return W, C, done

def build(tree, nets, scale=None):
    """Gain and side-to-move bonus of every network are set, phase bucket by bucket, to those of the network in TREE.
    scale: eight gains and eight changes of the bonus on top of that, as at run time in tmfact_r7.py (gain acts around a bonus of 12 cp)."""
    G, O = (np.ones(8), np.zeros(8)) if scale is None else map(np.array, scale)
    import build as B, shutil
    tree = Path(tree) / "heracles/engine"; k, pr, tr = boards(tree); perm = np.load(HERE / "perm_released.npy")
    for name, model in nets:
        src = HERE / "src" / name; shutil.rmtree(src, ignore_errors=True); shutil.copytree(tree, src); cv = [x[:, :, perm] for x in E.curves(model)]; idx, b0, w1, b1 = E.quant(model)
        w1 = w1[:, :, perm]; idx = idx[:, perm]; b0 = b0[perm]; target = [float((tr[k == b].mean() - 12) * G[b] + 12 + O[b]) for b in range(8)]
        W, C, B1 = w1.copy(), [x.copy() for x in cv], b1.copy(); g = np.ones(8)
        W, C, cut = trim(W, C)
        for _ in range(2):          # tables are rounded, so look at the result once more
            E.header(idx, b0, W, B1, src / "nnue_data_v33.h", C); _, p, t = boards(src)
            g *= [G[b] * pr[k == b].std() / p[k == b].std() for b in range(8)]
            W = np.rint(w1 * g[:, None, None]).astype(int); C = [np.rint(x * g[:, None, None]).astype(int) for x in cv]
            W, C, cut = trim(W, C)
            assert max(np.abs(W).max(), *(np.abs(x).max() for x in C)) <= 32767
        B1, _, after = E.calibrated(idx, b0, W, B1, src, target=target, cv=C); _, p, t = boards(src)
        print(name, "trimmed (output, largest entry before, largest change below the limit)", [((int(h[0]), int(h[1]), int(h[2])), a, b) for h, a, b in cut], "gain", np.round(g, 3), "bonus", np.round(after, 1), "correlation with the present network", np.round([np.corrcoef(pr[k == b], p[k == b])[0, 1] for b in range(8)], 4), "bias", B1, flush=True)
        out = E.LAB / "build/fast35/approx/bin" / name; out.mkdir(parents=True, exist_ok=True); sp.run(["gcc", "-O3", "-std=c99", "-w", *B.FLAGS, "engine_unity.c", "uci.c", "-o", str(out / "uci")], cwd=src, check=True)

def show(files):
    sys.path.insert(0, str(E.LAB / "build/fast35/approx")); import match as M
    A, y, s = [], [], []
    for f in files:
        d = json.loads(Path(f).with_suffix(".json").read_text()); a, b = (int(d[c][1:]) for c in "ab"); r = M.elo(f); M.show(f); A.append(X[a]); y.append(r["elo"]); s.append(r["se"])
    A, y, s = np.array(A, float), np.array(y), np.array(s); C = np.linalg.inv(A)       # match = sum of x_k * (high - low)
    for n, e, v in zip(NAMES, C @ y, np.sqrt((C ** 2) @ s ** 2)): print(f"{n:5} {e:+6.2f} +- {v:.2f}  z {e / v:+.2f}")

if __name__ == "__main__":
    a = sys.argv
    if a[1] == "one": out, *o = a[2:]; X.append(tuple(int(v) for v in o)); train(8, out=out)
    elif a[1] == "train": [train(i) for i in range(int(a[2]), int(a[3]))]
    elif a[1] == "build": build(a[2], [(f"v{i}", str(HERE / f"v{i}.net")) for i in range(8)])
    else: show(a[2:])
