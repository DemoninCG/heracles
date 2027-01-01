"""Weight-space soup / WiSE-FT interpolation of exact-basin x1 continuation .net models.
Usage: make_x1_soup.py OUT_NAME STEM1:W1 STEM2:W2 [STEM3:W3 ...]
Special stem 'x1' loads heracles/review/measurement/v35/speed/net/x1.net directly.
"""
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
sys.path.insert(0, str(BIG))

import eval_trees as et
import train_x1_gpu as tx


def main():
    if len(sys.argv) < 4:
        print("Usage: make_x1_soup.py OUT_NAME STEM1:W1 STEM2:W2 ...")
        sys.exit(1)
    out_name = sys.argv[1]
    specs = []
    for arg in sys.argv[2:]:
        stem, w_s = arg.split(":")
        specs.append((stem, float(w_s)))
    w_sum = sum(w for _, w in specs)
    specs = [(s, w / w_sum) for s, w in specs]

    blended = None
    for stem, w in specs:
        p = tx.X1_NET if stem == "x1" else (BIG / "models" / f"{stem}.net")
        wt = tx.read_h36_net(p)
        if blended is None:
            blended = [w * x for x in wt]
        else:
            blended = [b + w * x for b, x in zip(blended, wt)]

    net = tx.X1ExactNet()
    with tx.torch.no_grad():
        for param, arr in zip((net.w0, net.b0, net.w1, net.b1, net.u1, net.h1), blended):
            param.copy_(tx.torch.from_numpy(arr.astype(np.float32)))

    d_dev = et.load_unseen_trees()
    vus, vth, _, _ = et.extract_features(0, d_dev)
    meta = dict(soup_parents=[s for s, _ in specs], soup_weights=[round(w, 4) for _, w in specs])
    tx.calibrate_and_export_x1(net, d_dev, vus, vth, BIG / "models" / out_name, meta)


if __name__ == "__main__":
    main()
