"""Audit P11. Reuse P10's P8-relative gates with an independent SEE decoder."""
from contextlib import contextmanager
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

import play_virtual as run
from play_virtual import (ARMS, HERE, OUT, PLAYER, WIDE, arm, digest, folder, forward,
                          guarded, load, ports, price, read, save)
from restore_virtual import HASH, RECORDS, extract
import seal_exit as audit
from seal_exit import hashes, verify_build
import words

PROTOCOL = "831023cd4c0c7baebe4246960dae0f5cdf7682221a4ace4aa6a91a96eeeed212"


@contextmanager
def bind():
    def install(k, root):
        def transform(src):
            assert forward.transform(src, k) == load(root/"plans.json")["arms"][k]
        return transform
    with run.context(), patch.object(price, "install", install), patch.multiple(
            audit, folder=folder, OUT=OUT, RECORDS=RECORDS, arm=arm, machine=words, extract=extract):
        yield


def preflight(root, collect):
    if collect:
        for n in ("protocol", "plans", "native", "choice"):
            shutil.copyfile(OUT/(n+".json"), root/(n+".json"))
        t = folder(PLAYER, "fault-test")
        r = load(t/"oracle.json")
        verify_build(t, r["build"])
        assert r["kernels"] == price.witness(t, PLAYER)
        save(root/"fault.json", r)
        save(root/(PLAYER+"-parent.json"), words.parent(t, PLAYER))
    assert digest(root/"protocol.json") == PROTOCOL
    protocol = load(root/"protocol.json")
    assert protocol == dict(parent=ports.HASH, design=digest(root/"plans.json"),
                            native=digest(root/"native.json"), fault=digest(root/"fault.json"),
                            files={f: digest(HERE/f) for f in run.FILES},
                            player=digest(HERE.parent/"returns/play_exit.py"))
    assert load(root/"plans.json") == dict(arms=forward.plans(), proof=forward.proof())
    native, baseline = load(root/"native.json"), read(ports.stage, "first")
    assert native == dict(baseline, probe=native["probe"], virtual=digest(HERE/"overlay.py"),
                          input=ports.stage.HASH)
    r = load(root/"fault.json")
    assert r["build"]["arm"] == arm("fault-test") and r["build"]["player"] == PLAYER
    assert r["cases"] is None and r["alias"] == [0x10111, 0x11111, 0x11111, 0x11111]
    size = words.verify(PLAYER, "fault", load(root/(PLAYER+"-parent.json")), r["kernels"])
    print("X-ray fault reproduced", run.XRAY, "linked bytes", size, flush=True)


def trial(root, p, k, collect):
    if collect:
        d, t = folder(p, k), folder(p, k+"-test")
        name = p+"-"+k
        row = load(d/"measured.json")
        assert row["panel"] == load(d/"screen.json") and digest(d/"probe") == row["panel"]["host"]
        assert row["oracle"] == load(t/"oracle.json")
        verify_build(d, row["panel"]["build"])
        verify_build(t, row["oracle"]["build"])
        assert run.signatures(d, p) == row["oracle"]["kernels"] == price.witness(t, p)
        old = words.parent(t, p)
        ref = root/(p+"-parent.json")
        if not ref.exists():
            save(ref, old)
        assert old == load(ref)
        shutil.copyfile(d/"changes.patch", root/(name+".patch"))
        shutil.copyfile(d/"measured.json", root/(name+"-panel.json"))
    row, sources = audit.trial(root, p, k, False)
    assert row["oracle"]["alias"] == [0x10000, 0x11111, 0x11111, 0x11111]
    return row, sources


def evaluate(root, collect=False, short=False):
    preflight(root, collect)
    trials = {k: trial(root, PLAYER, k, collect) for k in ARMS}
    pick = run.choose({k: t for k, (t, _) in trials.items()})
    panels = {k: digest(root/(PLAYER+"-"+k+"-panel.json")) for k in ARMS}
    assert load(root/"choice.json") == dict(pick, panels=panels, protocol=PROTOCOL)
    print("Advance", pick["advance"], "overlay vs peel", pick["incremental"], flush=True)
    if short:
        return
    timed = ["fault-test", *(k+"-test" for k in ARMS), *ARMS]
    qualified = {PLAYER: [], WIDE: []}
    for k in pick["advance"]:
        for p in (PLAYER, WIDE):
            row, sources = trials[k] if p == PLAYER else trial(root, p, k, collect)
            assert row["hunk"] == pick["hunks"][k]
            timed.append(p+"-"+k)
            if not audit.qualify(root, p, k, row, sources, None, collect):
                break
            qualified[p].append(k)
    if collect:
        save(root/"times.json", {k: load(OUT/(k+"-wall.json"))["seconds"] for k in timed})
    times = load(root/"times.json")
    assert set(timed) == set(times) and min(times.values()) > 0
    return dict(qualified=qualified, incremental=pick["incremental"], checker=digest(HERE/"words.py"))


def main():
    guarded()
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] in (["panels"], ["freeze"]):
        price.init()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"evidence"
            root.mkdir()
            result = evaluate(root, True, sys.argv[1] == "panels")
            if sys.argv[1] == "freeze":
                assert not RECORDS.exists()
                save(root/"selection.json", result)
                save(root/"hashes.json", hashes(root))
                for p, keys in result["qualified"].items():
                    for k in keys:
                        extract(p, k, Path(tmp)/(p+"-"+k), root)
                root.rename(RECORDS)
                print("Manifest", digest(RECORDS/"hashes.json"), result)
    elif sys.argv[1:] in ([], ["rebuild"]):
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        result = load(RECORDS/"selection.json")
        if len(sys.argv) == 1:
            assert evaluate(RECORDS) == result
        else:
            price.init()
            for p, keys in result["qualified"].items():
                for k in keys:
                    audit.rebuild(p, k)
    else:
        raise SystemExit("usage: seal_virtual.py [panels|freeze|rebuild]")


if __name__ == "__main__":
    with bind():
        main()
