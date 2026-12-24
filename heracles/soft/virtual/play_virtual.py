"""P11 registered trials; reuse P10's independent player gates against P8."""
from contextlib import closing, contextmanager
import sys
from unittest.mock import patch

import forward
from forward import ARMS, HERE, OUT, PLAYER, WIDE, digest, guarded, lab, load, ports, read, save
import play_exit as price
from play_exit import NAMES, base, checks, fixed, gates, oracle

FILES = ("plan.md", "forward.py", "overlay.py", "play_virtual.py")
XRAY = "r6k/8/8/R7/8/8/8/7K w - - 0 1"
CASES = [XRAY, "7k/8/8/p7/8/8/8/7K w - - 0 1", "7k/8/8/r7/8/8/8/7K w - - 0 1",
         "8/8/8/k7/8/8/8/7K w - - 0 1"]
EXTRA = """
    if (mode >= 6 && mode <= 9) {
        HMove m = MAKE_MOVE(MAKE_SQ(0,4), MAKE_SQ(mode == 7,3), 0);
        cmp_copy = *b;
        if (mode == 6 && !is_pseudo_legal(b,m)) return 0;
        int a = original_see_ge(b, m, 0);
        if (memcmp(b,&cmp_copy,sizeof *b)) return 0;
        int v = dirty_see_ge(b, m, 0);
        if (memcmp(b,&cmp_copy,sizeof *b)) return 0;
        int p = p8_call_see_ge(b, m, 0);
        if (memcmp(b,&cmp_copy,sizeof *b)) return 0;
        int c = see_ge(b, m, 0);
        if (memcmp(b,&cmp_copy,sizeof *b)) return 0;
        return 0x10000UL + 4096*a + 256*v + 16*p + c;
    }
"""


def arm(k):
    return "p1-P11-"+k


def folder(p, k):
    return lab.directory(p, arm(k))


def protocol(root):
    return dict(parent=ports.HASH, native=digest(root/"native.json"), design=digest(root/"plans.json"),
                files={f: digest(HERE/f) for f in FILES}, player=digest(HERE.parent/"returns/play_exit.py"),
                fault=digest(folder(PLAYER, "fault-test")/"oracle.json"))


def install(k):
    def edit(src):
        assert forward.transform(src, k) == load(OUT/"plans.json")["arms"][k]
    return edit


def signatures(d, p):
    old = read(ports, p+"-three-panel")["kernels"]
    result = {s: checks.normalized(d, s) for s in NAMES}
    assert [s for s in NAMES if result[s] != old[s]] == ["see_ge"]
    return result


def diagnostic(k):
    def transform(src):
        price.diagnostic(k)(src)
        anchor = "    if (mode == 5) return p8_exchanges(b);"
        oracle.edit(src/"engine/search.c", anchor, EXTRA+anchor)
    return transform


def test(p, k):
    t = folder(p, k+"-test")
    b = lab.build(p, arm(k+"-test"), diagnostic(k))
    sig = price.witness(t, p)
    path = t/"oracle.json"
    if not path.exists():
        with closing(lab.bench.guest.HeraclesMacWorker(str(t/"mac.dsk"), core="interp")) as worker:
            alias = []
            for m, fen in enumerate(CASES, 6):
                worker.set_fen(fen)
                alias.append(worker.perft(m)[0])
            print(p, k, "xray and aliases", [hex(x) for x in alias], flush=True)
            r = None if k == "fault" else oracle.exercise(worker, NAMES)
        save(path, dict(build=b, kernels=sig, cases=r, alias=alias))
    expected = [0x10111 if k == "fault" else 0x10000, *([0x11111]*3)]
    old = None if k == "fault" else read(ports, p+"-three-oracle")["cases"]
    r = fixed(path, dict(build=b, kernels=sig, cases=old, alias=expected))
    print(p, k, "linked SEE bytes", sig["see_ge"]["size"], flush=True)
    return r


def choose(rows):
    assert set(rows) == set(ARMS)
    def order(k):
        t = rows[k]["panel"]
        return t["ticks"], t["build"]["bytes"], k
    advance = sorted((k for k in rows if rows[k]["passed"]), key=order)[:1]
    return dict(advance=advance, incremental=gates.wins(rows["virtual"]["panel"], rows["peel"]["panel"]),
                hunks={k: t["hunk"] for k, t in rows.items()})


@contextmanager
def context():
    with patch.multiple(price, OUT=OUT, ARMS=ARMS, arm=arm, folder=folder, choose=choose,
                        test=test, signatures=signatures, install=install):
        yield


def run(dry):
    price.init()
    native = load(OUT/"native.json")
    assert native["suites"] == read(ports.stage, "first")["suites"]
    assert native["virtual"] == digest(HERE/"overlay.py")
    fixed(OUT/"plans.json", dict(arms=forward.plans(), proof=forward.proof()))
    for k in ("fault", *ARMS):
        price.timed(k+"-test", lambda: test(PLAYER, k))
    if dry:
        return
    fixed(OUT/"protocol.json", protocol(OUT))
    print("Locked", digest(OUT/"protocol.json"), flush=True)
    for k in ARMS:
        price.timed(k, lambda: price.panel(PLAYER, k))
    choice = price.lock()
    print(choice, flush=True)
    for k in choice["advance"]:
        for p in (PLAYER, WIDE):
            done = price.timed(p+"-"+k, lambda: price.qualify(p, k))
            if not done["passed"]:
                break


if __name__ == "__main__":
    assert sys.argv[1:] in ([], ["preflight"])
    with context():
        run(bool(sys.argv[1:]))
