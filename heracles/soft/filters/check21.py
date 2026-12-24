"""Anchor no-book interpreter comparisons to the actual P19 image and the original N1 oracle."""
from contextlib import closing
from unittest.mock import patch

from traffic21 import HERE, PLAYER, b, control, fixed, lab, old_image
from words21 import linked
import lower21 as lower
import check19


def arm(k):
    return "p1-P21-"+k


def folder(p, k):
    return lab.directory(p, arm(k))


def transform(plan, k):
    return lambda src: lower.generate(src, plan, k)


def challenge(src, plan, k):
    with patch.object(check19, "lower", lower):
        check19.challenge(src, plan, k)
    path = src/"engine/search.c"
    lab.edit(path, "static unsigned counts[3];", (HERE/"guest21.c").read_text()+"\nstatic unsigned counts[3];")
    lab.edit(path, "    memset(counts, 0, sizeof counts);",
             "    if (unused == 4 || unused == 5) return pawn_cases(unused-4);\n"
             "    memset(counts, 0, sizeof counts);")
    image = old_image()[0]
    place, symbol, kind, offset = control(PLAYER)["oracle"]["kernels"]["n1_gen"]["refs"][0]
    assert (symbol, kind, offset) == ("n1_score", "R_68K_PC16", "0")
    assert image[place-2:place] == b"\x61\x00"
    with (src/"mac/m68k_hot.S").open("a") as f:
        f.write("\n\t.text\n\t.align 2\n\t.globl p21_before\n\t.type p21_before,@function\np21_before:\n")
        for i in range(0, len(image), 2):
            if i == place-2:
                f.write("\tbsr.w n1_score\n")
            elif i != place:
                f.write("\t.word 0x"+image[i:i+2].hex()+"\n")
        f.write("\t.size p21_before,.-p21_before\n")


def reference(d):
    image = old_image()[0]
    original = control(PLAYER)["oracle"]["kernels"]["n1_gen"]
    observed = b.checks.normalized(d, "p21_before")
    assert observed["refs"] == original["refs"]
    loc = observed["refs"][0][0]
    raw = lab.binary(d, "p21_before")[1]
    assert raw[:loc]+image[loc:loc+2]+raw[loc+2:] == image
    return original["code"]


def oracle(p, k, plan):
    test = folder(p, k+"-test")
    build = lab.build(p, arm(k+"-test"), lambda src: challenge(src, plan, k))
    kernels = linked(test, plan, k)
    old = reference(test)
    path = test/"oracle.json"
    wanted = check19.CONTROL["cases"]
    if not path.exists():
        with closing(lab.bench.guest.HeraclesMacWorker(str(test/"mac.dsk"), core="interp")) as w:
            for fen in wanted:
                w.set_fen(fen)
                result = w.perft(1)[0]
                assert [(result >> i) & 1023 for i in (0, 10, 20)] == wanted[fen], (fen, result)
            tests = [w.perft(i)[0] for i in (2, 3, 4, 5)]
            assert tests == [1280, 1280, 1536, 1536], tests
            print(p, k, tests, build["disk"], flush=True)
    return fixed(path, dict(build=build, kernels=kernels, original=old, cases=wanted,
                            synthetic=[1280, 1280], pawns=[1536, 1536]))
