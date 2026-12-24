"""Reduce the interpreter mismatch to a single pseudo-move and entry."""
from contextlib import closing
import sys

from pilot import OUT, PLAYER, arm, folder, init, lab, save
from guest_lasso import check_copies, diagnostic
from join import installer

FENS = [
    "7k/8/5N2/8/8/8/8/K6R w - - 0 1",
    "7k/8/8/8/8/8/8/K6R w - - 0 1",
    "7k/8/8/8/8/8/2n5/K6R w - - 0 1",
    "7k/8/8/8/8/8/n7/K6R w - - 0 1",
]


def witness(player, key):
    lab.build(player, arm(key), installer(key))

    def install(src):
        diagnostic(src, installer(key))
        path = src/"engine/search.c"
        s = path.read_text().split("uint64_t check_lasso(")[0]
        path.write_text(s+"""uint64_t check_lasso(Board *b, int mode) {
    HMove m = MAKE_MOVE(SQ_H1, SQ_H8, MF_CAPTURE);
    Undo u, v;
    Board other = *b;
    int a = make_move_search(b, m, &u, mode-1);
    int r = original_make_move_search(&other, m, &v, mode-1);
    return 0x10000UL + (b->npcount[1] << 8) + a*16 + r;
}
#endif
""")
    test = key+"-witness"
    data = lab.build(player, arm(test), install)
    check_copies(player, key, folder(player, test))
    rows = []
    with closing(lab.bench.guest.HeraclesMacWorker(str(folder(player, test)/"mac.dsk"), core="interp")) as w:
        for fen in FENS:
            for checked in (0, 1):
                w.set_fen(fen)
                n, _, _ = w.perft(1+checked)
                assert n >> 16 == 1
                rows.append([fen, checked, n >> 8 & 255, n >> 4 & 15, n & 15])
                print(key, rows[-1], flush=True)
    save(OUT/("witness-"+key+".json"), dict(build=data, cases=rows))
    return rows


if __name__ == "__main__":
    init()
    for key in sys.argv[1:]:
        witness(PLAYER, key)
