"""Bake T1 settings into 3.3 + fast. Compare against the exact runtime player."""
import json
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

from lab import OUT, apply, digest, edit, guarded, make, source
from v34.calibrate import DIR, ENGINE, SPACE, head, prepare
from gates import positions, same, sequence
from integer import export


def selected():
    result = json.loads((DIR/"result.json").read_text())
    assert result["eligible"] and result["plan"]["engine"] == digest(ENGINE)
    return result["frozen"][result["choice"]]


def install(src, cfg):
    eng = src/"engine"
    assert set(cfg) == set(SPACE)
    assert all(lo <= cfg[k] <= hi for k, (_, _, lo, hi) in SPACE.items())
    h = head(cfg["gain"], cfg["tempo"])
    data = eng/"nnue_data_v33.h"
    data.write_text(export(data.read_text(), h[:, 1:].ravel(), h[:, 0]))
    s = eng/"search.c"
    edit(s, "#define RFP_IMP_BONUS 20", f'#define RFP_IMP_BONUS {cfg["rfp_imp"]}')
    tables = {
        "RFP_MARGIN": [cfg["rfp_mul"]*d for d in range(7)],
        "RAZOR_MARGIN": [cfg["razor_base"]+150*d for d in range(3)],
        "FUT_MARGIN": [90+cfg["fut_mul"]*d for d in range(5)],
        "LAZY_PAD": [cfg["lazy_base"]+60*d for d in range(5)],
        "NMP_BASE_R": [cfg["nmp_base"]+d//3 for d in range(32)],
    }
    text = s.read_text()
    for key, table in tables.items():
        pattern = rf"(AB_LINK const \w+ {key}\[{len(table)}\]\s*=\s*)\{{[^}}]*\}}"
        text, count = re.subn(pattern, r"\1{"+", ".join(map(str, table))+"}", text)
        assert count == 1, key
    s.write_text(text)
    pad = cfg["q_lazy"]
    edit(eng/"eval.c", "mat_stm >= beta + 450 || mat_stm <= alpha - 450",
         f"mat_stm >= beta + {pad} || mat_stm <= alpha - {pad}")
    if cfg["corr_gain"] != 16:
        edit(eng/"correction.h", "raw + (c >> 4)", f'raw + (((int32_t)c * {cfg["corr_gain"]}) >> 8)')


def compare(exe, cfg):
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        files = {}
        s = prepare(cfg, Path(tmp), files, {})
        cmds = [f"setoption name HeadFile value {files[s['head']]}",
                "setoption name SW_ALPHARED1 value 1", "setoption name SW_CORR value 1"]
        cmds += [f"setoption name {k} value {v}" for k, v in s["tp"].items()]
        pos = positions()
        check = same("T1 frozen", sequence(exe, ["ucinewgame"], pos),
                     sequence(ENGINE, [*cmds, "ucinewgame"], pos))
        assert check["identical"]
        return dict(**check, fixed=digest(exe), runtime=digest(ENGINE), settings=cfg)


def smoke():
    # Exercise every export path before the tune. No games, no selection.
    cfg = dict(gain=83, tempo=12, rfp_mul=67, rfp_imp=17, razor_base=87,
               nmp_base=4, fut_mul=101, lazy_base=364, q_lazy=407, corr_gain=21)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        src = source(Path(tmp))
        apply(src, "correction.patch", "correction.h")
        install(src, cfg)
        exe = src/"uci"
        sp.run(["gcc", "-O3", "-std=c99", "-DHERACLES_V33", "-DC3=1", "engine_unity.c",
                "uci.c", "-o", exe], cwd=src/"engine", check=True)
        compare(exe, cfg)


def freeze():
    cfg = selected()
    d = OUT/"tuned"
    if not d.exists():
        make("tuned")
    check = compare(d/"uci", cfg)
    (d/"gate.json").write_text(json.dumps(check, indent=2)+"\n")


if __name__ == "__main__":
    guarded()
    smoke() if sys.argv[1:] == ["smoke"] else freeze()
