"""Full L1d and L2b gates, including the composed-call regression."""
import sys
import time

from pilot import OUT, PLAYER, WIDE, folder, init, load, save
import abi_lasso
import cascade
import decide
from guest_lasso import run
from join import installer


def verify(player, phase):
    if phase not in ("safe", "joint"):
        raise ValueError(phase)
    key = load(OUT/decide.DECISIONS[phase])["chosen"]
    start = time.monotonic()
    run(player, key, installer(key))
    trial = folder(player, key)
    if (trial/"cascade.json").exists():
        rows = load(trial/"cascade.json")["rows"]
    else:
        rows = cascade.cascade(player, key)
    assert rows == [[1, 1, 0, 0]]*2
    abi_lasso.check(player, key)
    checked = time.monotonic()
    result = decide.qualify(player, phase)
    if not (trial/"cost.json").exists():
        save(trial/"cost.json", dict(test_seconds=checked-start, gate_seconds=time.monotonic()-checked,
                                      disk=result["jit"]["disk"]))


if __name__ == "__main__":
    init()
    player = {"64": PLAYER, "112": WIDE}[sys.argv[1]]
    for phase in sys.argv[2:] or ("safe", "joint"):
        verify(player, phase)
