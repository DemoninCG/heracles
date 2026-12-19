#!/usr/bin/env python3
"""Fixed-work reference traces for later exact rewrites, including aborts."""
import argparse
import json
import subprocess

from build import digest, OUT, HOME
from measure import HeraclesMacWorker, probe, START

GOLDEN = HOME / "trials/golden"


def positions():
    """The same 1,024 training FENs used for integer parity (first 32 for clocks/heap)."""
    path = GOLDEN / "positions.fen"
    if not path.exists():
        from measure import deck
        return [r["fen"] for r in deck("train")[:1024]]
    assert digest(path) == "45001c1e0081e222279c0236d8f05d07b7863a29b85ce704ce65c1385953081c"
    return path.read_text().splitlines()


def special():
    return [
        START, "+g1f3", "+g8f6", "?", "+f3g1", "+f6g8", "?",
        "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "+e1g1", "?",
        "3r2k1/8/8/3pP3/4K3/8/8/8 w - d6 0 1", "+e5d6", "?",
        "4r1k1/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
        "4r2k/8/8/8/1b6/8/2B5/4K3 w - - 0 1",
        "r6K/3P4/8/8/8/8/8/4k3 w - - 0 1",
        "k7/8/1QK5/8/8/8/8/8 w - - 99 100",
        "8/k1P5/2K5/8/8/8/8/8 w - - 0 1",
        "6kr/8/8/8/8/8/8/RK6 w - - 98 100",
        "8/1K6/2Pp4/1r6/8/5R2/4P1k1/8 w - - 0 1",
        "1R6/8/K2p4/1p5r/4k3/8/6P1/8 b - - 0 1",
        # e7-e5 exposes Rb7 against Kf7 while creating a pinned EP target.
        "8/1r2pK2/5p2/B4P2/8/4k3/8/8 b - - 17 6",
        "8/8/4K3/8/b4p2/5P2/1R2Pk2/8 w - - 17 6",
    ]


def check(arm, lines, n, guest=True):
    dst = OUT / arm
    if arm == "S":
        subprocess.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", "-I", dst/"heracles/engine",
                        HOME/"trials/probe.c", "-o", dst/"probe"], check=True)
        host = subprocess.check_output([dst/"probe", str(n)], input="\n".join(lines)+"\n",
                                       text=True).splitlines()
    else:
        host = probe(arm, lines, n)
    assert len(host) == sum(not line.startswith(("+", "!")) for line in lines)
    if not guest:
        return dict(nodes=n, lines=lines, host=host)
    return guest_check(arm, lines, n, host, HeraclesMacWorker(str(dst/"mac.dsk")))


def guest_check(arm, lines, n, host, mac):
    """Drive one booted guest against a known trace, then close it."""
    answers = []
    try:
        assert mac.tt_bytes == (2048 if arm == "S" else 1536)*1024
        for line in lines:
            if line.startswith("+"):
                mac.play_move(line[1:])
                continue
            if line != "?":
                mac.reset_snapshot()
                mac.new_game()
                if line.startswith("!"):
                    assert line == "!" + START
                    continue
                mac.set_fen(line)
            ans = mac.search(0, 0, max_nodes=n)
            actual = [str(ans[x]) for x in ("move", "score", "depth", "nodes")]
            expected = host[len(answers)].split()[-4:]
            assert actual == expected, (arm, n, line, len(answers), actual, expected)
            answers.append(ans["ticks"])
    finally:
        mac.close()
    assert len(answers) == len(host)
    print(arm, len(host), n, "ticks", sum(answers), "mean depth",
          round(sum(int(r.split()[-2]) for r in host)/len(host),3), flush=True)
    return dict(nodes=n, lines=lines, host=host, ticks=answers)


def late_lines(rows):
    lines = []
    for prefix in rows:
        lines.append("!" + START)
        for i, move in enumerate(prefix):
            lines.append("+" + move)
            if len(prefix)-i-1 in (0, 2, 4):
                lines.append("?")
    return lines


def compare(arm, against, host, late, interp=False):
    path = GOLDEN / (against + ".json")
    if path.exists():
        expected = json.loads((GOLDEN/"builds.json").read_text())[against]
        assert digest(path) == expected["reference"]
    else:
        if late:
            raise ValueError("Late traces require a frozen reference")
        path = OUT/against/"reference.json"
    ref = json.loads(path.read_text())["suites"]
    if late:
        assert digest(GOLDEN/"late.json") == expected["late"]
        extra = json.loads((GOLDEN/"late.json").read_text())
        lines = late_lines([row.split() for row in extra["moves"]])
        ref.append(dict(nodes=102400, lines=lines, **extra[against]))
    suites = []
    for suite in ref:
        if interp:
            # Test the guest assembly without relaxed JIT or alignment flags.
            # Use the same 0.95 scale, boot image and fixed stops as the JIT.
            mac = HeraclesMacWorker(str(OUT/arm/"mac.dsk"), core="interp")
            got = guest_check(arm, suite["lines"], suite["nodes"], suite["host"], mac)
            print("Interpreter minus reference JIT ticks:", sum(got["ticks"])-sum(suite["ticks"]))
        else:
            got = check(arm, suite["lines"], suite["nodes"], not host)
            for i, (actual, target) in enumerate(zip(got["host"], suite["host"], strict=True)):
                assert actual == target, (arm, got["nodes"], i, actual, target)
        suites.append(got)
    print("PASS", sum(len(r["host"]) for r in suites), "traces against", against)
    return suites


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("arm")
    ap.add_argument("--against", help="Existing reference to match exactly")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--host", action="store_true", help="Check host only; do not create a new reference")
    mode.add_argument("--interp", action="store_true", help="Check Mac interpreter against frozen submissions")
    ap.add_argument("--late", action="store_true", help="Also replay the frozen reversible histories")
    args = ap.parse_args()
    dst = OUT/args.arm
    if (args.host or args.late or args.interp) and not args.against:
        ap.error("--host, --interp and --late require --against")
    if args.against:
        suites = compare(args.arm, args.against, args.host, args.late, args.interp)
        if args.host or args.late or args.interp:
            return
    else:
        fixed = json.loads((OUT/"Bcheck/trace-102400-56.json").read_text())
        suites = [check(args.arm, fixed["lines"], 102400)]
        if args.arm != "S":
            suites.extend(check(args.arm, special(), n) for n in [64,1024,16384])
    path = dst/"reference.json"
    data = dict(uci=digest(dst/"uci"), disk=digest(dst/"mac.dsk"),
                manifest=digest(dst/"manifest.json"), suites=suites)
    path.write_text(json.dumps(data, indent=2)+"\n")
    print(path, digest(path))


if __name__ == "__main__":
    main()
