"""Can one good judgment of a position price all of its quiet children?

    python -B research/referee/inherit.py nodes
    research/bigdata/.venv/Scripts/python.exe -B research/referee/inherit.py train --K 16
    research/bigdata/.venv/Scripts/python.exe -B research/referee/inherit.py table delta16 delta64

`train` fits bigdata's Policy68kNet to centipawn differences between siblings
(pilot.py's nodes, weeks 1538-1567). `table` compares, on children of nodes
from weeks 1568-1569, ways of guessing Stockfish's static score of the child.
Everything is from the parent's mover's point of view.
"""

import argparse
import math
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import pilot
from make import BIG, ENGINE, OUT, ROOT, SIMPLE, patch
from pilot import M, NODE, PLAIN

FULL = np.dtype(NODE.descr+[("own", "<i2", M), ("parent", "<i2"), ("parent_own", "<i2")])


def nodes(workers=3):
    from match import TEACHER
    pilot.build()
    text = patch((OUT / "dump.c").read_text(encoding="utf8"), [
        ("    int16_t value[48], hist[48];\n} NodeRow;", "    int16_t value[48], hist[48], own[48], parent, parent_own;\n} NodeRow;"),
        ("sizeof(NodeRow) == 552", "sizeof(NodeRow) == 652"),
        ("    if (g_draw % 6) return;", "    if (g_draw % 4) return;"),
        ("        int v = check ? 0 : -judge(b);\n", "        int v = check ? 0 : -judge(b), h = 0;\n"
         "        if (!check) { g_judge = 'N'; h = -judge(b); g_judge = 'T'; }\n"),
        ("        r.value[k] = clamp(v, -20000, 20000);\n", "        r.value[k] = clamp(v, -20000, 20000);\n        r.own[k] = clamp(h, -20000, 20000);\n"),
        ("    if (plain < 2) return;\n", "    if (plain < 2) return;\n    r.parent = judge(b);\n"
         "    g_judge = 'N'; r.parent_own = judge(b); g_judge = 'T';\n"),
    ])
    (OUT / "full.c").write_text(text, encoding="utf8")
    built = BIG / "build"
    subprocess.run(["gcc", "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math", "-w", "-I", OUT, "-I", built,
                    "-I", SIMPLE, "-I", ENGINE, "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
                    "-c", OUT / "full.c", "-o", OUT / "full.o"], check=True)
    teacher = sorted((ROOT / "research/continuations/build").glob("sf_*.o"))
    subprocess.run(["g++", "-static", "-Wl,--stack,33554432", OUT / "full.o", OUT / "node_flags.o",
                    *(built / f"{n}.o" for n in ("p68_eval", "pb_board", "pb_movegen", "pb_nnue")),
                    *teacher, "-o", OUT / "full.exe", "-lpthread"], check=True)
    rows = [s for s in (OUT / "roots.txt").read_text().split("\n") if s[:1] == "v"]

    def work(k):
        p = subprocess.Popen([OUT / "full.exe", "none", "8192", "H", TEACHER, OUT / f"full{k}.bin"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, creationflags=0x4000)
        assert p.stdout.readline().strip() == "ready"
        for s in rows[k::workers]:
            p.stdin.write(s+"\n")
            p.stdin.flush()
            assert p.stdout.readline()
        p.stdin.write("quit\n")
        p.stdin.flush()
        p.wait()
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(work, range(workers)))
    x = np.concatenate([np.fromfile(OUT / f"full{k}.bin", FULL) for k in range(workers)])
    print(f"{len(x):,} nodes from {len(rows):,} held-out roots")


def forward(net, b, kb8):
    return net(b["us"], b["th"], kb8[b["king"]], b["bkt"], b["pt"], b["fr"], b["to"], b["fl"], (b["kind"] > 0).int())[0]


def train(a):
    import torch
    sys.path.append(str(BIG))
    from train_policy68k import Policy68kNet, export_pol68k
    import train_gpu as tg
    device = torch.device("cuda")
    torch.manual_seed(1)
    kb8 = torch.tensor(pilot.kb8_table(), device=device)
    x = pilot.load()
    x = x[x["held"] == 0]
    net = Policy68kNet(a.K, a.K if a.K < 32 else 32).to(device)
    net.load_frozen_h36(tg.X1_ENVNET)
    opt = torch.optim.AdamW(net.parameters(), lr=4e-3, weight_decay=1e-4)
    size, step, t0 = 4096, 0, time.monotonic()
    steps = a.epochs*(len(x)//size)
    rng = np.random.default_rng(1)
    for epoch in range(a.epochs):
        order = rng.permutation(len(x))
        for i in range(0, len(x)-size+1, size):
            step += 1
            f = step/steps
            for g in opt.param_groups:
                g["lr"] = 4e-3*f/0.03 if f < 0.03 else 1e-4+0.5*3.9e-3*(1+math.cos(math.pi*(f-0.03)/0.97))
            b = pilot.batch(x[np.sort(order[i:i+size])], device)
            plain = (b["kind"] == PLAIN).float()
            n = plain.sum(1, keepdim=True)
            center = lambda v: v-(v*plain).sum(1, keepdim=True)/n
            out = forward(net, b, kb8).masked_fill(b["kind"] == 0, 0)*100       # one unit is a pawn
            miss = (center(out)-center(b["value"].clamp(-3000, 3000)))*plain
            loss = torch.nn.functional.huber_loss(miss, torch.zeros_like(miss), delta=200.0, reduction="sum")/plain.sum()/1e4
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0)
            opt.step()
        print(f" epoch {epoch+1}: loss {loss.item():.4f}, {time.monotonic()-t0:.0f}s", flush=True)
    torch.save(dict(K=a.K, state=net.state_dict()), OUT / f"delta{a.K}.pt")
    export_pol68k(net, OUT / f"delta{a.K}.pol68k")


def table(a):
    import torch
    sys.path.append(str(BIG))
    from train_policy68k import Policy68kNet
    device = torch.device("cuda")
    kb8 = torch.tensor(pilot.kb8_table(), device=device)
    x = np.concatenate([np.fromfile(p, FULL) for p in sorted(OUT.glob("full*.bin"))])
    guess = {}
    for name in a.names:
        saved = torch.load(OUT / f"{name}.pt", map_location="cpu", weights_only=False)
        net = Policy68kNet(saved["K"], saved["K"] if saved["K"] < 32 else 32).to(device)
        net.load_state_dict(saved["state"])
        with torch.no_grad():
            guess[name] = np.concatenate([forward(net, pilot.batch(x[i:i+8192], device), kb8).cpu().numpy()*100
                                          for i in range(0, len(x), 8192)])
    rank = np.broadcast_to(np.arange(M), (len(x), M))
    ok = (x["kind"] == PLAIN) & (np.abs(x["parent"][:, None]) < 1000) & (np.abs(x["value"]) < 2000)
    rng = np.random.default_rng(1)
    for label, keep in (("every ordinary safe quiet child", ok), ("the first four in history's order", ok & (rank < 4))):
        row, col = np.nonzero(keep)
        t = x["value"][row, col].astype(float)
        h = x["own"][row, col].astype(float)
        p = x["parent"][row].astype(float)
        hp = x["parent_own"][row].astype(float)
        half = row % 2 == 0           # fit the few coefficients on half the nodes, report the other half

        def error(*terms):
            a_ = np.column_stack([np.ones(len(t)), *terms])
            w = np.linalg.lstsq(a_[half], t[half], rcond=None)[0]
            return np.sqrt(np.mean((a_[~half] @ w-t[~half])**2))
        print(f"\n{label}: {len(t):,} children, spread of Stockfish's score within a family "
              f"{np.sqrt(np.mean([np.var(x['value'][i][keep[i]]) for i in rng.choice(np.unique(row), 20000)])):.0f} cp")
        print(f"  3.6 evaluates the child                              {error(h):6.1f} cp")
        print(f"  3.6 evaluates the parent, no look at the child       {error(hp):6.1f}")
        for name, g in guess.items():
            print(f"  3.6's parent score + {name}                      {error(hp, g[row, col]):6.1f}")
            print(f"  3.6's child score, parent score + {name}         {error(h, hp, g[row, col]):6.1f}")
        for sd in (0, 60, 90):
            j = p+rng.normal(0, sd, len(x))[row] if sd else p
            print(f"  parent judged with {sd:2d} cp of error")
            print(f"    passed down unchanged                              {error(j):6.1f}")
            print(f"    + 3.6's child and parent scores                    {error(j, h, hp):6.1f}")
            for name, g in guess.items():
                print(f"    + {name}, child never evaluated                  {error(j, g[row, col]):6.1f}")
                print(f"    + {name} and 3.6's child and parent scores       {error(j, g[row, col], h, hp):6.1f}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=("nodes", "train", "table"))
    p.add_argument("names", nargs="*")
    p.add_argument("--K", type=int, default=16)
    p.add_argument("--epochs", type=int, default=4)
    a = p.parse_args()
    {"nodes": lambda _: nodes(), "train": train, "table": table}[a.mode](a)
