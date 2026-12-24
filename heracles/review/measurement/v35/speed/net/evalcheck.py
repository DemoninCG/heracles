"""evalcheck.py SRCDIR: the engine's network score against a separate calculation from the header, both sides to move"""
import sys; from pathlib import Path; src = Path(sys.argv[1]); sys.argv = ["x"]
from export36 import *; from permcheck_unrice import unrice
import chess, subprocess as sp
h = parse(src / "nnue_data_v33.h"); idx = unrice(h["NNUE_L0_COMP"]); w0 = np.zeros((768, 112), int); w0[ROWS] = h["NNUE_CODEBOOK"][idx]
T = entries(h["NNUE_W1"].reshape(8, 2, 112), [h[k].reshape(8, 2, 112) for k in ("NNUE_U1", "NNUE_H1")] if "NNUE_U1" in h else None)
boards = (HERE / "tempo_boards.txt").read_text().splitlines()[::12]; K = [0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]; PW = [0, 1, 1, 2, 4, 0]
exe = helper(src, '#include <stdio.h>\n#include <string.h>\n#include "engine_unity.c"\nint main(void){char l[256];Board b;board_init_tables();while(fgets(l,256,stdin)){l[strcspn(l,"\\n")]=0;board_set_fen(&b,l);b.acc=NULL;b.side=WHITE;int w=nnue_eval_board(&b);b.side=BLACK;int c=nnue_eval_board(&b);printf("%d %d\\n",w,c);}}', "e")
got = np.loadtxt(sp.check_output([str(exe)], input=("\n".join(boards) + "\n").encode()).decode().splitlines(), dtype=int); bad = 0; mats = []
for f, g in zip(boards, got):
    b = chess.Board(f); wf = 7 if chess.square_file(b.king(True)) >= 4 else 0; bf = 7 if chess.square_file(b.king(False)) >= 4 else 0; a = np.array([h["NNUE_B0"]] * 2).astype(int); ph = mat = 0
    for s, p in b.piece_map().items():
        t = p.piece_type - 1; c = 0 if p.color else 1; ph += PW[t]; mat += [94, 338, 353, 518, 981, 0][t] * (1 if p.color else -1); a[0] += w0[(c * 6 + t) * 64 + (s ^ wf)]; a[1] += w0[((1 - c) * 6 + t) * 64 + (s ^ 56 ^ bf)]
    q = np.clip(a, 0, 127); k = K[min(ph, 24)]; j = np.arange(112)
    e = [int(h["NNUE_B1"][k] + T[k, 0, j, q[v]].sum() + T[k, 1, j, q[1 - v]].sum()) >> 4 for v in (0, 1)]; e = [e[0] + mat, e[1] - mat]; bad += tuple(e) != tuple(g); mats.append((k, e[0] - g[0], e[1] - g[1], sum([0, 60, 215, 225, 330, 625, 0][p.piece_type] * (1 if p.color else -1) for p in b.piece_map().values()), sum([0, 100, 320, 330, 500, 900, 0][p.piece_type] * (1 if p.color else -1) for p in b.piece_map().values())))
print(src.name, len(boards), "boards, both sides to move:", bad, "differ;", "curves" if "NNUE_U1" in h else "plain")
if bad: print(mats[::90])
