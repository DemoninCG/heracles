"""Cold-path challenge: dirty chains through captures, promotions and mirrors."""
from contextlib import closing
from math import comb
import sys

import chess
from check_tiles import (HERE, OUT, PLAYER, WIDE, arm, checks, choice, digest, edit, folder, init,
                         installer, lab, load, read_proof, save)

LINES = {
    chess.STARTING_FEN: "e2e4 c7c5 e4e5 d7d5 e5d6 e7d6 g1f3 g8f6 f1b5 b8c6 e1g1 f8e7 d2d4 e8g8",
    "r3k2r/ppp2ppp/8/3pP3/8/8/PPP2PPP/R3K2R w KQkq d6 0 1":
        "e1c1 e8d7 d1d5 d7e6 h1e1 e6d5 e1d1 d5e4",
    "r3k2r/1P6/8/3pP3/8/8/6p1/R2K3R w kq d6 0 1":
        "d1e1 e8d7 b7a8q g2h1q e1d2 h1a1 a8d5 d7e7",
}
SYMS = ("nnue_refresh_m68k", "nnue_apply_both_m68k", "nnue_upd_cap_m68k", "nnue_upd_quiet_m68k")


def lines():
    names, lengths, cases = [], [], []
    for fen, seq in LINES.items():
        board = chess.Board(fen)
        assert board.is_valid()
        for uci in seq.split():
            board.push_uci(uci)
        n = len(seq.split())
        assert n <= 16
        names.append("{"+",".join('"'+s+'"' for s in seq.split())+"}")
        lengths.append(str(n))
        cases.append(dict(fen=fen, moves=seq, intervals=comb(n+1, 2), checks=comb(n+2, 3)+comb(n+1, 2)))
    data = "static const char p4_names[3][16][6] = {"+",".join(names)+"};\n"
    data += "static const int p4_length[3] = {"+",".join(lengths)+"};\n"
    return data, cases


def challenge(player, key):
    data, cases = lines()
    mode = key.split("-")[-1]
    assert mode == choice()["winner"] == "mixed"
    plan = load(OUT/(player+"-design.json"))["choices"][mode]

    def transform(src):
        installer(player, key)(src)
        checks.test_disk(src, "views")
        template = (checks.HERE/"views.c").read_text()
        oracle = (HERE/"oracle.c").read_text().split("static int p4_artificial")[0]
        edit(src/"engine/search.c", template[template.index("static int slow_score"):],
             oracle+data+(HERE/"stack.c").read_text())

    trial = key+"-chains"
    build = lab.build(player, arm(trial), transform)
    d = folder(player, trial)
    prod = folder(player, key)
    assert read_proof.check(d, plan) == read_proof.check(prod, plan)
    signatures = {k: checks.normalized(d, k) for k in SYMS}
    assert signatures == {k: checks.normalized(prod, k) for k in SYMS}
    with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), core="interp")) as w:
        for mode, case in enumerate(cases, 1):
            w.set_fen(case["fen"])
            n, _, _ = w.perft(mode)
            assert n == case["checks"], (mode, n, case)
            print(player, key, mode, case["intervals"], n, flush=True)
    r = dict(build=build, body=digest(HERE/"stack.c"), cases=cases, signatures=signatures,
             production=digest(prod/"mac.dsk"))
    path = d/"stack.json"
    if not path.exists():
        save(path, r)
    assert load(path) == r


if __name__ == "__main__":
    init()
    for k in sys.argv[1:]:
        challenge(PLAYER if k == "mixed" else WIDE, k)
