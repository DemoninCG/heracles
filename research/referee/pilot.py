"""Pilot of FRONTIERS.md's policy V2: better targets, then more capacity.

    python -B research/referee/pilot.py roots            # positions from TWIC 1538-1569
    python -B research/referee/pilot.py nodes            # label search nodes with the oracle
    research/bigdata/.venv/Scripts/python.exe -B research/referee/pilot.py train soft16 --K 16
    research/bigdata/.venv/Scripts/python.exe -B research/referee/pilot.py score P1c_Policy68k_T80_K16_R16

V1 learned the move played in finished games. Here each example is a node of
3.6's own search at which a policy would sort, every quiet move carries the
oracle's value, and the target is a softmax over those values. The network is
bigdata's own Policy68kNet, so a trained file plays in its unchanged player.
Weeks 1568-1569 are held out.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import math
import random
import subprocess
import sys
import time

import numpy as np

from make import BIG, ENGINE, HERE, OUT, ROOT, SIMPLE, patch

M = 48
NODE = np.dtype([("nf", "u1"), ("stm", "u1"), ("wk", "u1"), ("bk", "u1"), ("bkt", "u1"), ("n", "u1"),
                 ("depth", "u1"), ("held", "u1"), ("sq", "u1", 32), ("pc", "u1", 32),
                 ("pt", "u1", M), ("fr", "u1", M), ("to", "u1", M), ("kind", "u1", M),
                 ("fl", "<u2", M), ("value", "<i2", M), ("hist", "<i2", M)])
ILLEGAL, PLAIN, UNSAFE, CHECK = range(4)

FEATURES = r"""
#include "policy_features.h"
extern "C" void node_flags(const uint8_t *sq, const uint8_t *pc, int nf, int stm, int wk, int bk,
                           const uint8_t *pt, const uint8_t *fr, const uint8_t *to, int n, uint16_t *out) {
    uint8_t occ[64] = {0}, files = 0, att[2][64], cnt[2][64];
    for (int i = 0; i < nf; ++i) {
        occ[sq[i]] = pc[i]+1;
        if (pc[i]/6 == stm && pc[i]%6 == 0) files |= 1u << (sq[i] & 7);
    }
    policy_attack_maps_cnt(sq, pc, nf, att, cnt);
    int ksq = stm ? bk : wk, flip = (stm ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
    for (int i = 0; i < n; ++i)
        out[i] = policy_move_flags(stm, pt[i], fr[i], to[i], wk, bk, occ, att, cnt, files, flip);
}
"""

DUMP = r"""
extern void node_flags(const uint8_t *, const uint8_t *, int, int, int, int,
                       const uint8_t *, const uint8_t *, const uint8_t *, int, uint16_t *);
typedef struct {
    uint8_t nf, stm, wk, bk, bkt, n, depth, held, sq[32], pc[32], pt[48], fr[48], to[48], kind[48];
    uint16_t fl[48];
    int16_t value[48], hist[48];
} NodeRow;
_Static_assert(sizeof(NodeRow) == 552, "layout");
static FILE *g_out;
static uint8_t g_held;
static uint64_t g_draw = 88172645463325252ull;

static void dump_node(Board *b, const MoveList *list, int ply, int depth) {
    g_draw ^= g_draw << 13; g_draw ^= g_draw >> 7; g_draw ^= g_draw << 17;
    if (g_draw % 6) return;
    NodeRow r;
    memset(&r, 0, sizeof r);
    for (int side = 0; side < 2; ++side) {
        for (int i = 0; i < b->npcount[side]; ++i) {
            uint8_t s = b->nplist[side][i];
            r.sq[r.nf] = ((s & 0x70) >> 1) | (s & 7);
            r.pc[r.nf] = side*6 + (b->sq[s] & 7) - 1;
            if (r.pc[r.nf] == 5) r.wk = r.sq[r.nf];
            if (r.pc[r.nf] == 11) r.bk = r.sq[r.nf];
            ++r.nf;
        }
        for (int i = 0; i < b->pwcount[side]; ++i) {
            uint8_t s = b->pwlist[side][i];
            r.sq[r.nf] = ((s & 0x70) >> 1) | (s & 7);
            r.pc[r.nf++] = side*6;
        }
    }
    static const uint8_t bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    r.stm = b->side; r.bkt = bucket[clamp(b->phase, 0, 24)]; r.depth = depth; r.held = g_held;
    MoveList by = *list;
    order_quiets(b, &by, ply);          /* rows keep history's order */
    int plain = 0;
    for (int i = 0; i < by.count; ++i) {
        HMove m = by.move[i];
        int flags = MV_FLAGS(m);
        if (flags == MF_CASTLE_K || flags == MF_CASTLE_Q || MV_IS_PROMO(m)) continue;
        if (r.n == 48) return;
        int k = r.n;
        Undo undo;
        bool safe = see_ge(b, m, 0);
        r.pt[k] = (b->sq[MV_FROM88(m)] & 7) - 1; r.fr[k] = MV_FROM64(m); r.to[k] = MV_TO64(m);
        r.hist[k] = by.score[i];
        if (!make_move(b, m, &undo)) continue;
        bool check = in_check(b, b->side);
        int v = check ? 0 : -judge(b);
        unmake_move(b, &undo);
        r.value[k] = clamp(v, -20000, 20000);
        r.kind[k] = check ? (safe ? 3 : 2) : safe ? 1 : 2;
        plain += r.kind[k] == 1;
        ++r.n;
    }
    if (plain < 2) return;
    node_flags(r.sq, r.pc, r.nf, r.stm, r.wk, r.bk, r.pt, r.fr, r.to, r.n, r.fl);
    fwrite(&r, sizeof r, 1, g_out);
}
"""


def build():
    text = patch((OUT / "player.c").read_text(encoding="utf8"), [
        ("static void order_quiets_pol68k(Board *b, MoveList *list, int ply, int depth, bool check, bool only_pushes) {\n",
         DUMP + "\nstatic void order_quiets_pol68k(Board *b, MoveList *list, int ply, int depth, bool check, bool only_pushes) {\n"
         "    if (!check && !only_pushes && depth >= 2 && list->count > 1) {\n"
         "        g_judge = 'T'; dump_node(b, list, ply, depth); g_judge = 0;\n    }\n"),
        ("    Board b;\n    board_set_startpos(&b);",
         '    open_teacher(argv[4]);\n    g_out = fopen(argv[5], "wb");\n    Board b;\n    board_set_startpos(&b);'),
        ("            load_line(&b, input);", "            g_held = input[0] == 'v';\n            forget();\n            load_line(&b, input+1);"),
    ])
    (OUT / "dump.c").write_text(text, encoding="utf8")
    (OUT / "node_flags.cpp").write_text(FEATURES)
    built = BIG / "build"
    subprocess.run(["gcc", "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math", "-w", "-I", OUT, "-I", built,
                    "-I", SIMPLE, "-I", ENGINE, "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
                    "-c", OUT / "dump.c", "-o", OUT / "dump.o"], check=True)
    subprocess.run(["g++", "-std=c++20", "-O3", "-march=native", "-I", BIG, "-I", ROOT / "research/envelope",
                    "-c", OUT / "node_flags.cpp", "-o", OUT / "node_flags.o"], check=True)
    teacher = sorted((ROOT / "research/continuations/build").glob("sf_*.o"))
    subprocess.run(["g++", "-static", "-Wl,--stack,33554432", OUT / "dump.o", OUT / "node_flags.o",
                    *(built / f"{n}.o" for n in ("p68_eval", "pb_board", "pb_movegen", "pb_nnue")),
                    *teacher, "-o", OUT / "dump.exe", "-lpthread"], check=True)


def week_roots(week):
    import chess
    import chess.pgn
    rng, out = random.Random(week), []
    with open(ROOT / f"research/envelope/build/pgn/twic{week}.pgn", encoding="latin1") as f:
        while len(out) < 2600 and (g := chess.pgn.read_game(f)):
            moves = list(g.mainline_moves())
            if g.errors or g.board().fen() != chess.STARTING_FEN or len(moves) < 30:
                continue
            at = set(rng.sample(range(14, min(len(moves), 130)), 2))
            b = chess.Board()
            for i, m in enumerate(moves):
                if i in at:
                    out.append(("v" if week >= 1568 else "t")+b.fen())
                b.push(m)
    return out


def roots():
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(5) as pool:
        rows = [s for part in pool.map(week_roots, range(1538, 1570)) for s in part]
    random.Random(1).shuffle(rows)
    (OUT / "roots.txt").write_text("\n".join(rows)+"\n")
    print(len(rows), "roots,", sum(s[0] == "v" for s in rows), "held out")


def nodes(workers=6):
    from match import TEACHER
    build()
    rows = (OUT / "roots.txt").read_text().split("\n")[:-1]

    def work(k):
        p = subprocess.Popen([OUT / "dump.exe", "none", "8192", "H", TEACHER, OUT / f"nodes{k}.bin"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, creationflags=0x4000)
        assert p.stdout.readline().strip() == "ready"
        for s in rows[k::workers]:
            p.stdin.write(s+"\n")
            p.stdin.flush()
            assert p.stdout.readline()
        p.stdin.write("quit\n")
        p.stdin.flush()
        p.wait()
    t = time.monotonic()
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(work, range(workers)))
    x = np.concatenate([np.fromfile(OUT / f"nodes{k}.bin", NODE) for k in range(workers)])
    print(f"{len(x):,} nodes, {x['held'].sum():,} held out, {x['n'].mean():.1f} quiets, {time.monotonic()-t:.0f}s")


def load():
    return np.concatenate([np.fromfile(p, NODE) for p in sorted(OUT.glob("nodes*.bin"))])


def batch(x, device):
    """bigdata/policy_loader.cpp's coordinates: side to move first, own king on files a-d."""
    import torch
    t = {k: torch.from_numpy(x[k].astype(np.int32 if k in ("fl", "value", "hist") else np.uint8)).to(device) for k in
         ("nf", "stm", "wk", "bk", "bkt", "sq", "pc", "pt", "fr", "to", "kind", "fl", "value", "hist")}
    stm = t["stm"].long()
    own = torch.where(stm == 0, t["wk"], t["bk"]).long()
    foe = torch.where(stm == 0, t["bk"], t["wk"]).long()
    fu = stm*56 ^ ((own & 7) >= 4).long()*7
    ft = (1-stm)*56 ^ ((foe & 7) >= 4).long()*7
    sq, pc = t["sq"].long(), t["pc"].long()
    side = (pc >= 6).long() ^ stm[:, None]
    there = torch.arange(32, device=device)[None] < t["nf"][:, None]
    us = torch.where(there, (side*6+pc % 6)*64+(sq ^ fu[:, None]), 768)
    th = torch.where(there, ((side ^ 1)*6+pc % 6)*64+(sq ^ ft[:, None]), 768)
    return dict(us=us, th=th, king=own ^ fu, bkt=t["bkt"].long(), pt=t["pt"].long(), fr=t["fr"].long() ^ fu[:, None],
                to=t["to"].long() ^ fu[:, None], fl=t["fl"], kind=t["kind"].long(), value=t["value"].float(),
                hist=t["hist"].float())


def kb8_table():
    """env_kb8 for own king squares on files a-d, read from the C header through the compiler."""
    src = '#include "env_arch.h"\n#include <cstdio>\nint main(){for(int s=0;s<64;++s)printf("%d ",(s&7)<4?env_kb8(s):0);}'
    (OUT / "kb8.cpp").write_text(src)
    subprocess.run(["g++", "-std=c++20", "-I", ROOT / "research/envelope", OUT / "kb8.cpp", "-o", OUT / "kb8.exe"], check=True)
    return [int(v) for v in subprocess.check_output([OUT / "kb8.exe"]).split()]


def target(b, temperature):
    """The oracle's values, except that a safe check ties the best ordinary move instead of beating it by 1,500."""
    import torch
    plain = b["kind"] == PLAIN
    best = b["value"].masked_fill(~plain, -1e9).amax(1, keepdim=True)
    v = torch.where(b["kind"] == CHECK, best, b["value"]-900.0*(b["kind"] == UNSAFE))
    return torch.softmax((v-best).masked_fill(b["kind"] == ILLEGAL, -1e9)/temperature, 1), plain, best


def gap(logits, b, plain, best):
    """What the first ordinary safe move, and the best of three, give up; as in orders.py."""
    import torch
    s = logits.masked_fill(~plain, -1e9)
    v = b["value"].masked_fill(~plain, -1e9)
    top = s.topk(3, 1).indices
    got = v.gather(1, top)
    first = (best[:, 0]-got[:, 0]).clamp(0, 1000)
    three = (best[:, 0]-got.amax(1)).clamp(0, 1000)
    return first.sum().item(), three.sum().item(), (first == 0).sum().item()


def evaluate(net, held, kb8, device, blend=2000.0):
    import torch
    total = np.zeros((3, 3))
    with torch.no_grad():
        for i in range(0, len(held), 8192):
            b = batch(held[i:i+8192], device)
            _, plain, best = target(b, 50.0)
            order = -torch.arange(M, device=device).float().expand(len(plain), M)
            p = net(b["us"], b["th"], kb8[b["king"]], b["bkt"], b["pt"], b["fr"], b["to"], b["fl"], (b["kind"] > 0).int())[0]
            for j, s in enumerate((order, p, p*blend+b["hist"])):
                total[j] += gap(s, b, plain, best)
    return total/len(held)


def show(total):
    base = total[0]
    for name, r in zip(("history", "policy", "policy+history"), total):
        print(f"  {name:15s} first {r[0]:6.2f}cp ({100*(1-r[0]/base[0]):+5.1f}% of the gap closed)   "
              f"best of three {r[1]:6.2f}cp ({100*(1-r[1]/base[1]):+5.1f}%)   first agrees {100*r[2]:.1f}%", flush=True)


def ceiling_net(width=512, dim=128):
    """Far too big for the Mac, and free to learn its own view of the board instead of 3.6's frozen accumulator."""
    import torch
    from torch import nn

    class Ceiling(nn.Module):
        def __init__(self):
            super().__init__()
            self.board = nn.Embedding(769, width, padding_idx=768)
            nn.init.normal_(self.board.weight, 0, 0.1)
            self.context = nn.Sequential(nn.Linear(2*width+8, 512), nn.ReLU(), nn.Linear(512, 256), nn.ReLU())
            self.gate = nn.Linear(256, dim)
            self.origin, self.goal = nn.Embedding(384, dim), nn.Embedding(384, dim)
            self.king = nn.Embedding(8*384, dim)
            self.flags = nn.Linear(13, dim)
            self.score = nn.Sequential(nn.Linear(2*dim, 128), nn.ReLU(), nn.Linear(128, 1))
            for e in (self.origin, self.goal, self.king):
                nn.init.normal_(e.weight, 0, 0.3)

        def forward(self, us, th, kb8, bkt, pt, fr, to, fl, there):
            view = torch.cat([self.board(us).sum(1).clamp(0, 1), self.board(th).sum(1).clamp(0, 1),
                              nn.functional.one_hot(bkt, 8).float()], 1)
            ctx = self.gate(self.context(view))[:, None]
            bits = ((fl[..., None] >> torch.arange(13, device=fl.device)) & 1).float()
            goal = pt*64+to
            move = self.origin(pt*64+fr)+self.goal(goal)+self.king(kb8[:, None]*384+goal)+self.flags(bits)
            out = self.score(torch.cat([move*ctx, move+ctx], 2))[..., 0]
            return out.masked_fill(there == 0, -1e9), ctx
    return Ceiling()


def train(a):
    import torch
    sys.path.append(str(BIG))
    from train_policy68k import Policy68kNet, export_pol68k
    import train_gpu as tg
    device = torch.device("cuda")
    torch.manual_seed(1)
    kb8 = torch.tensor(kb8_table(), device=device)
    x = load()
    held, x = x[x["held"] == 1], x[x["held"] == 0]
    if a.mode == "score":
        saved = torch.load(BIG / f"models/{a.name}.pt", map_location="cpu", weights_only=False)
        net = Policy68kNet(saved["args"]["K"], saved["args"]["R"]).to(device)
        net.load_state_dict(saved["state_dict"])
        print(a.name, f"on {len(held):,} held-out nodes")
        return show(evaluate(net, held, kb8, device))
    if a.ceiling:
        net = ceiling_net().to(device)
    else:
        net = Policy68kNet(a.K, a.R).to(device)
        net.load_frozen_h36(tg.X1_ENVNET)
    peak = 1.5e-3 if a.ceiling else 4e-3
    opt = torch.optim.AdamW(net.parameters(), lr=peak, weight_decay=1e-4)
    size = 4096
    steps = a.epochs*(len(x)//size)
    print(f"{a.name}: {'ceiling' if a.ceiling else f'K={a.K} R={a.R}'}, {sum(p.numel() for p in net.parameters()):,} parameters, "
          f"{len(x):,} nodes, {steps} steps", flush=True)
    rng, t0, step = np.random.default_rng(1), time.monotonic(), 0
    for epoch in range(a.epochs):
        order = rng.permutation(len(x))
        for i in range(0, len(x)-size+1, size):
            step += 1
            f = step/steps
            for g in opt.param_groups:
                g["lr"] = peak*f/0.03 if f < 0.03 else 1e-4+0.5*(peak-1e-4)*(1+math.cos(math.pi*(f-0.03)/0.97))
            b = batch(x[np.sort(order[i:i+size])], device)
            y, plain, _ = target(b, a.temperature)
            logits = net(b["us"], b["th"], kb8[b["king"]], b["bkt"], b["pt"], b["fr"], b["to"], b["fl"],
                         (b["kind"] > 0).int())[0]
            loss = -(y*torch.log_softmax(logits, 1).masked_fill(b["kind"] == ILLEGAL, 0)).sum(1).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0)
            opt.step()
        r = evaluate(net, held, kb8, device)
        print(f" epoch {epoch+1}: loss {loss.item():.4f}, held-out first {r[1][0]:.2f}cp, three {r[1][1]:.2f}cp, "
              f"{time.monotonic()-t0:.0f}s", flush=True)
    show(r)
    if not a.ceiling:
        export_pol68k(net, OUT / f"{a.name}.pol68k")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=("roots", "nodes", "train", "score"))
    p.add_argument("name", nargs="?")
    p.add_argument("--K", type=int, default=16)
    p.add_argument("--R", type=int, default=16)
    p.add_argument("--ceiling", action="store_true", help="a large unconstrained network, for reference only")
    p.add_argument("--epochs", type=int, default=8)
    p.add_argument("--temperature", type=float, default=50.0)
    a = p.parse_args()
    {"roots": roots, "nodes": nodes}.get(a.mode, lambda: train(a))()
