#!/usr/bin/env bash
set -euo pipefail

# Keep the original Linux entry point and local System 6 image if available.
SYS6_BASE="${SYS6_BASE:-/home/corban/chessmaster/eval/runs/anchor_rr_chess/cm2000macii_gate_01dec/sys6/sys6_800k.img}"
if [[ -f "$SYS6_BASE" ]]; then export SYS6_BASE; fi
exec python3 "$(dirname "${BASH_SOURCE[0]}")/build_mac.py" "$@"
