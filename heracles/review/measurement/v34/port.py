"""F3: freeze a factor set, compare to the live seats, then price on Max Plus."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

from lab import FLAGS, LAB, OUT, digest, edit, guarded, make, source
from search import FACTORS, POLICIES, policies, settings
from gates import positions, same, sequence
from v34.bench import bench, guest, trace
from v34.clock import price


def factors(tag):
    selected = tag.removeprefix("f3-").split("+")
    assert selected and set(selected) <= set(FACTORS)
    return selected


def spec(selected):
    return settings(dict(parent=4, nodes=98304), [1 if f in selected else -1 for f in FACTORS])


def switches(selected):
    mask = spec(selected)["bits"]
    assert mask & 4
    return [f"-DHERACLES_FEATURES={mask:#x}"]


def install(src, selected):
    if set(POLICIES).intersection(selected):
        s = src/"engine/search.c"
        policies(s)
        # The runtime tuner owns clamp16. A fixed build only needs the
        # range for the policy bonus, not the parameter lookup tables.
        edit(s, "clamp16(reward, -64, 64)", "reward < -64 ? -64 : reward > 64 ? 64 : reward")
        for key in POLICIES:
            edit(s, "tp_"+key, str(int(key in selected)))


def check(name, selected):
    exe = OUT/"switch/uci"
    assert digest(exe) == json.loads((OUT/"switch/gate.json").read_text())["uci"]
    head = OUT/"K90T8.txt"
    cmds = ["setoption name SW_ALPHARED1 value 1", f"setoption name HeadFile value {head}"]
    for key in selected:
        option = key if key in POLICIES else "SW_"+key
        cmds.append(f"setoption name {option} value 1")
    pos = positions()
    ref = sequence(exe, [*cmds, "ucinewgame"], pos)
    fixed = OUT/name/"uci"
    result = same(name, sequence(fixed, ["ucinewgame"], pos), ref)
    assert result["identical"] and result["searches"] == 199
    return dict(**result, switches=selected, uci=digest(fixed), switchboard=digest(exe))


def joint_gate(exe, keys):
    """Compare a mixed player to the original histories, keys and exclusion mechanism."""
    assert set(keys) <= {"CONTH", "SE", "main", "q32", "big10", "scale", "blend"}
    mask = spec([s for s in keys if s in FACTORS])["bits"]
    if "main" in keys:
        mask |= 0x20
    flags = ["-DHERACLES_V33", "-DSB_CHECK_PKEY", f"-DHERACLES_FEATURES={mask:#x}"]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        src = source(Path(tmp))/"engine"
        search = src/"search.c"
        if "main" in keys:
            # Keep the old key computation and gravity. Bypass only Q reads.
            edit(search, "stand_pat = sb_adjust(b, ply, stand_pat);", "")
        if "q32" in keys:
            flags.extend(FLAGS["q32"])
            shutil.copy(OUT/"q32/heracles/engine/quiet.h", src)
            edit(search, "/* Modes 1 and 2", '#include "quiet.h"\n/* Modes 1 and 2')
            edit(search, "eval_position_lazy(b, alpha, beta)", "quiet_stand(b, alpha, beta, ply, mode)")
        for name in ("big10", "scale", "blend"):
            if name in keys:
                flags.extend(FLAGS[name])
                paths = ["nnue_data_v33.h"] if name == "big10" else ["nnue.c", "blend.h", "pesto.h"]
                for path in paths:
                    shutil.copy(OUT/name/"heracles/engine"/path, src)
        ref = src/"uci"
        sp.run(["gcc", "-O3", "-std=c99", *flags, "engine_unity.c", "uci.c", "-o", ref],
               cwd=src, check=True)
        pos = positions()
        test = same("integrated", sequence(exe, ["ucinewgame"], pos), sequence(ref, ["ucinewgame"], pos))
        assert test["identical"] and test["searches"] == 199
        # UCI's last iteration can differ from the submitted move. Include
        # the short stops and history-dependent suites from the timed build.
        jit = json.loads((exe.parent/"jit.json").read_text())
        checked = src/"checked"
        sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", *flags, "-I", src,
                LAB/"trials/probe.c", "-o", checked], check=True)
        submissions = 0
        for suite, work, lines, _ in guest.check.suites():
            rows = trace(checked, work, lines)
            assert hashlib.sha256("\n".join(rows).encode()).hexdigest() == jit["suites"][suite]["trace"]
            submissions += len(rows)
        assert submissions == 299
        return dict(**test, switches=keys, flags=flags, reference=digest(ref), uci=digest(exe),
                    reference_probe=digest(checked), probe=jit["host"], submissions=submissions)


def measure(selected, standalone=False):
    name = ("solo-" if standalone else "f3-") + "+".join(selected)
    folder = OUT/name
    if not folder.exists():
        make(name)
    gate = check(name, selected)
    if not (folder/"jit.json").exists():
        bench(name)
    if standalone:
        ref = OUT/("f3-"+"+".join(selected))
        a, b = (json.loads((d/"jit.json").read_text()) for d in (ref, folder))
        assert {k: r["trace"] for k, r in a["suites"].items()} == {k: r["trace"] for k, r in b["suites"].items()}
        gate["reference"] = digest(ref/"uci")
    gate["price"] = round(141*math.log2(price(name)/price("base")), 2)
    (folder/"gate.json").write_text(json.dumps(gate, indent=2)+"\n")
    print(gate, flush=True)
    return gate


def prices():
    guarded()
    f3 = json.loads((OUT/"F3/result.json").read_text())
    design = json.loads((OUT/"F3/design.json").read_text())
    assert design["parent"] == 4 and f3["pairs"] == 768 and f3["nodes"] == 98304
    assert digest(OUT/"switch/uci") == design["engine_sha256"]
    result = {}
    for key, effect in f3["effects"].items():
        if effect["ci95"][0] > 0:
            original = measure([key])
            solo = measure([key], True)
            rec = min(original, solo, key=lambda v: v["price"]).copy()
            rec["ports"] = [original, solo]
            rec.update(elo=effect["elo"], qualified=effect["elo"] > rec["price"])
            result[key] = rec
    (OUT/"F3/prices.json").write_text(json.dumps(result, indent=2)+"\n")
    keep = [k for k, v in result.items() if v["qualified"]]
    print("F3 through price gate:", keep, flush=True)
    if len(keep) > 1:
        ports = [measure(keep), measure(keep, True)]
        (OUT/"F3/combined.json").write_text(json.dumps(ports, indent=2)+"\n")


if __name__ == "__main__":
    if sys.argv[1:]:
        raise SystemExit(__doc__)
    prices()
