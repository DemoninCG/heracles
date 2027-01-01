"""Shared paths for the optional Chessmaster 2000 tests."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "heracles/match"))
from mac_driver import MAXPLUS_DEFAULT, ROM_DEFAULT, check_inputs

CM_ROOT = Path(os.environ.get("CHESSMASTER_ROOT", "/home/corban/chessmaster"))
_disk = ROOT / "game.dc42"
_legacy = CM_ROOT / "eval/runs/anchor_rr_chess/cm2000macii_gate_01dec/sys6/game.dc42"
if not _disk.exists() and _legacy.is_file():
    _disk = _legacy
DISK = os.environ.get("CM2000_DISK", str(_disk))


def command(core):
    if not Path(DISK).is_file():
        raise FileNotFoundError(f"Set CM2000_DISK to a Chessmaster 2000 image (missing {DISK})")
    check_inputs(ROM_DEFAULT, DISK)
    return [MAXPLUS_DEFAULT, "--rom", ROM_DEFAULT, "--disk", DISK, "--core", core, "--ctl"]
