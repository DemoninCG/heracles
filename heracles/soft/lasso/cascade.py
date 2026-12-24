"""Carry the parent's actual check classification into a child, as in search."""
from contextlib import closing
import sys

from pilot import HERE, PLAYER, WIDE, arm, edit, folder, init, lab
from decide import locked
from guest_lasso import check_copies, diagnostic
from join import installer

FEN = "7k/8/5n2/8/8/8/2P5/K6R w - - 0 1"
CASE = """
#ifdef __m68k__
extern int original_make_move_search(Board *, HMove, Undo *, int);
uint64_t check_lasso(Board *b, int mode)
{
    HMove a = MAKE_MOVE(MAKE_SQ(2,1), MAKE_SQ(2,2), 0);
    HMove d = MAKE_MOVE(MAKE_SQ(5,5), MAKE_SQ(4,3), 0);
    Board other = *b;
    Undo u, v, x, y;
    if (!is_pseudo_legal(b,a) || in_check(b,b->side) ||
        !in_check(b,b->side^1)) return 0;
    int p = make_move_search(b,a,&u,0);
    int q = original_make_move_search(&other,a,&v,0);
    if (!is_pseudo_legal(b,d) || !in_check(b,b->side)) return 0;
    int m = make_move_search(b,d,&x,mode == 2 || p == 2);
    int n = original_make_move_search(&other,d,&y,mode == 2 || q == 2);
    return 0x10000UL + (p<<12) + (q<<8) + (m<<4) + n;
}
#endif
"""


def cascade(player, key):
    def test(src):
        diagnostic(src, installer(key))
        edit(src/"engine/search.c", (HERE/"compare.c").read_text(), CASE)
    name = key+"-cascade"
    trial = folder(player, name)
    disk = lab.build(player, arm(name), test)
    check_copies(player, key, trial)
    rows = []
    with closing(lab.bench.guest.HeraclesMacWorker(str(trial/"mac.dsk"), core="interp")) as w:
        for mode in (1, 2):
            w.set_fen(FEN)
            n, _, _ = w.perft(mode)
            assert n >> 16 == 1
            rows.append([(n >> i) & 15 for i in (12, 8, 4, 0)])
    print(player, key, "propagated, forced:", rows, flush=True)
    locked(folder(player, key)/"cascade.json", dict(fen=FEN, build=disk, rows=rows))
    return rows


if __name__ == "__main__":
    init()
    for key in sys.argv[2:]:
        cascade({"64": PLAYER, "112": WIDE}[sys.argv[1]], key)
