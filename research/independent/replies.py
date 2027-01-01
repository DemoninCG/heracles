"""Does the common reply persist through exchanges? Follow-up on the same
27,070 exposed families. Run probe.py first, then this script [--reuse].
"""
import sys
import numpy as np
from probe import observe, load, BUILD

TRIAL = np.dtype([(k, "<i4") for k in "index witness sp stop h_id h_loss see_id nodes".split()] +
                 [(k, "<i4", 48) for k in "v shared h_available see_available both_pass".split()])


def rectangles(x, o, z, t):
    # Only pairs for which r was legal and eligible on both boards. z has
    # the raw score after r, even where the opponent would prefer to stand.
    i, j = np.nonzero((x["kind"] == 1) & (z["shared"] != 30000))
    r = z["best"][i]-1
    assert (r >= 0).all()
    a, b = r//64, r%64
    f, g = x["fr"][i,j].astype(int), x["to"][i,j].astype(int)
    assert ((a!=f) & (a!=g) & (b!=f) & (b!=g)).all()
    def ray(s, u):
        return (s//8 == u//8) | (s%8 == u%8) | (abs(s%8-u%8) == abs(s//8-u//8))
    touch = ray(f,a) | ray(f,b) | ray(g,a) | ray(g,b)
    shift = t["both_pass"][i,j] - o["s"][i]
    err = z["shared"][i,j] - z["worst"][i]
    for desc, mask in (("all", r>=0), ("shared line", touch), ("no shared line", ~touch)):
        v = (err-shift)[mask]
        print("mixed difference", desc, len(v), "RMS before/after %.1f %.1f" %
              (np.mean(err[mask]**2)**.5, np.mean(v**2)**.5),
              "absolute p50/p90/p99", np.percentile(abs(v), [50, 90, 99]),
              ">=100", (abs(v)>=100).sum())


def report():
    x, o, z = load()
    t = np.fromfile(BUILD / "replies.bin", TRIAL)
    assert np.array_equal(t["index"], z["index"])
    x, o = x[t["index"]], o[t["index"]]
    assert np.array_equal(t["sp"], o["sp"])
    rectangles(x, o, z, t)
    ok = x["kind"] == 1
    stand, v, shared, d = z["stand"], t["v"], t["shared"], o["d"]
    assert ((v <= shared) & (shared <= stand)).all()
    loss = t["sp"] - t["stop"]
    h_loss = t["h_loss"]
    severe = loss >= 100
    print("pass loss >=100: total / flagged by SEE / same capture",
          severe.sum(), (severe & (t["see_id"] > 0)).sum(),
          (severe & (t["see_id"] == t["witness"])).sum())
    victim = (t["see_id"]-1) % 64
    save = (x["fr"] == victim[:, None]) & (t["see_id"] != 0)[:, None]
    print("Further tactical static evaluations", t["nodes"].sum())
    for label, mask in (("all", loss >= 0), ("pass loss >=100", loss >= 100),
                        ("SEE detected", t["see_id"] != 0), ("SEE absent", t["see_id"] == 0)):
        use = mask[:, None] & ok
        big = use & (stand-v >= 100)
        print(label, mask.sum(), "families", use.sum(), "children; losses >=100", big.sum(),
              "missed by shared", (use & (shared-v >= 100)).sum(),
              "shared attains min", (big & (shared == v)).sum())
        top = np.where(ok, v, -1e9).max(1)
        for desc, pred in [
            ("history", np.zeros_like(d)), ("H", x["own"]), ("delta", d),
            ("delta + H eligible", d-h_loss[:, None]*t["h_available"]),
            ("delta + SEE eligible", d-100*t["see_available"]),
            ("delta + SEE move victim", d+100*save),
            ("teacher", stand), ("teacher + shared", shared)]:
            chosen = np.where(ok, pred, -1e9).argmax(1)
            reg = (top-v[np.arange(len(x)), chosen])[mask]
            print(f"{desc:26s} regret {reg.mean():6.2f} >=100 {sum(reg>=100):5d}")
    print("one-ply failure row 160: four-ply score for Qa8-c6",
          v[20][(x["fr"][20]==56) & (x["to"][20]==42)])
    for row in (0, 170024, 188336):
        import chess
        i = row//8
        b = chess.Board(None)
        b.turn = not x[i]["stm"]
        for j in range(x[i]["nf"]):
            pc = int(x[i]["pc"][j])
            b.set_piece_at(int(x[i]["sq"][j]), chess.Piece(pc%6 + 1, pc < 6))
        w = int(t["witness"][i]) - 1
        print(row, b.fen(), "pass static", t["sp"][i], "settled", t["stop"][i],
              "reply", "-" if w < 0 else chess.square_name(w//64)+chess.square_name(w%64))
        for j in np.flatnonzero(ok[i]):
            move = chess.square_name(x[i]["fr"][j]) + chess.square_name(x[i]["to"][j])
            print(" ", move, "static / shared / all", stand[i,j], shared[i,j], v[i,j])


if __name__ == "__main__":
    if "--reuse" not in sys.argv:
        observe("replies")
    report()
